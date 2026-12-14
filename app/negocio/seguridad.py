"""Control de acceso por rol (RNF-03, RF-15) y gestión de usuarios."""
from __future__ import annotations

import re
import time
from collections import defaultdict
from functools import wraps

from flask import abort, current_app
from flask_login import current_user

from app.datos import repositorios as repo
from app.datos.modelos import Usuario, ahora
from app.extensiones import db

ROLES = Usuario.ROLES
DESCRIPCION_ROLES = {
    "administrador": "Mantiene el contenido de las normas y las cuentas de usuario; supervisa tableros y "
                     "reportes. No evalúa.",
    "evaluador": "Registra organizaciones, aplica las listas de verificación con sus evidencias y gestiona "
                 "la calidad de los proyectos en SoftQuality.",
    "consultor": "Solo consulta: biblioteca, tableros, estado de calidad de los proyectos y reportes.",
}

# Qué hace cada rol, en lenguaje de usuario. Se muestra en el inicio y en «Mi perfil»,
# y es la misma matriz que documenta el README. Las entradas con "sq" solo aparecen
# si el módulo M8 SoftQuality está activo.
PERFILES_ROL = {
    "administrador": {
        "nombre": "Administrador",
        "mision": "Mantiene la plataforma: el contenido de las normas, las listas de verificación y las "
                  "cuentas de usuario. Supervisa el avance, pero no evalúa.",
        "puede": [
            {"texto": "Registrar, editar, importar y exportar familias, normas, apartados e ítems de verificación."},
            {"texto": "Crear usuarios, asignarles un rol, cambiar su contraseña y desactivarlos."},
            {"texto": "Eliminar organizaciones que ya no se usan, con su historial."},
            {"texto": "Eliminar proyectos de SoftQuality que ya no se usan.", "sq": True},
            {"texto": "Supervisar el cumplimiento en el tablero y descargar todos los reportes."},
        ],
        "no_puede": [
            {"texto": "Marcar ítems, adjuntar evidencias ni cerrar evaluaciones: eso le corresponde al evaluador."},
            {"texto": "Registrar requisitos, pruebas o defectos en SoftQuality.", "sq": True},
        ],
        "accesos": [
            {"titulo": "Contenido de las normas", "texto": "Familias, normas, apartados e ítems.",
             "endpoint": "admin.panel"},
            {"titulo": "Usuarios y roles", "texto": "Crear cuentas, asignar rol y desactivar accesos.",
             "endpoint": "admin.usuarios"},
            {"titulo": "Importar o exportar", "texto": "Cargar una familia nueva desde YAML o JSON.",
             "endpoint": "admin.importar"},
            {"titulo": "Supervisar el tablero", "texto": "Cumplimiento de todas las organizaciones.",
             "endpoint": "tablero.general"},
            {"titulo": "Reportes", "texto": "PDF y hoja de cálculo de cada organización.",
             "endpoint": "reportes.indice"},
        ],
    },
    "evaluador": {
        "nombre": "Evaluador",
        "mision": "Aplica la norma en las organizaciones: registra cada organización, marca los ítems de la "
                  "lista de verificación con su evidencia y da seguimiento a la calidad de sus proyectos.",
        "puede": [
            {"texto": "Registrar y editar las organizaciones o proyectos que evalúa."},
            {"texto": "Aplicar la lista de verificación: marcar cada ítem, anotar responsable y observación, "
                      "y adjuntar evidencias."},
            {"texto": "Cerrar una evaluación y abrir una nueva para medir el avance en el tiempo."},
            {"texto": "Gestionar en SoftQuality proyectos, requisitos, tareas, pruebas, defectos y evidencias.",
             "sq": True},
            {"texto": "Ver el tablero y descargar los reportes."},
        ],
        "no_puede": [
            {"texto": "Modificar el contenido de las normas ni de las listas de verificación."},
            {"texto": "Administrar usuarios ni eliminar organizaciones o proyectos."},
        ],
        "accesos": [
            {"titulo": "Organizaciones", "texto": "Registrar la organización y dejarla activa.",
             "endpoint": "evaluacion.organizaciones"},
            {"titulo": "Evaluar una norma", "texto": "Abrir la ficha y pulsar «Evaluar esta norma».",
             "endpoint": "biblioteca.indice"},
            {"titulo": "Tablero", "texto": "Porcentaje, estado, brechas e historial.",
             "endpoint": "tablero.indice"},
            {"titulo": "SoftQuality", "texto": "Requisitos, pruebas, defectos y evidencias.",
             "endpoint": "softquality.indice", "sq": True},
            {"titulo": "Reportes", "texto": "Exportar el estado en PDF u hoja de cálculo.",
             "endpoint": "reportes.indice"},
        ],
    },
    "consultor": {
        "nombre": "Consultor",
        "mision": "Consulta la información sin modificarla: conoce las normas, revisa cuánto cumple cada "
                  "organización y descarga los reportes.",
        "puede": [
            {"texto": "Consultar la biblioteca, las fichas y el mapa de la familia ISO/IEC 29110."},
            {"texto": "Ver el tablero de cumplimiento de cada organización y su historial."},
            {"texto": "Ver el estado de calidad y la trazabilidad de los proyectos.", "sq": True},
            {"texto": "Descargar los reportes en PDF y hoja de cálculo."},
        ],
        "no_puede": [
            {"texto": "Registrar, modificar ni eliminar información."},
            {"texto": "Abrir las listas de verificación para marcarlas (las ve completas en el PDF del reporte)."},
        ],
        "accesos": [
            {"titulo": "Biblioteca", "texto": "Las 14 partes de la familia, con su ficha.",
             "endpoint": "biblioteca.indice"},
            {"titulo": "Mapa de la familia", "texto": "Llegar a cualquier ficha con un clic.",
             "endpoint": "biblioteca.mapa"},
            {"titulo": "Tablero", "texto": "Cumplimiento de cada organización.",
             "endpoint": "tablero.general"},
            {"titulo": "Calidad de proyectos", "texto": "Estado de calidad y trazabilidad.",
             "endpoint": "softquality.indice", "sq": True},
            {"titulo": "Reportes", "texto": "Descargar PDF y hoja de cálculo.",
             "endpoint": "reportes.indice"},
        ],
    },
}


def perfil_rol(rol: str, softquality: bool = True) -> dict:
    """Perfil del rol con las entradas de SoftQuality filtradas según el interruptor del módulo."""
    base = PERFILES_ROL.get(rol, PERFILES_ROL["consultor"])
    def filtrar(lista):
        return [e for e in lista if softquality or not e.get("sq")]
    return {"rol": rol, "nombre": base["nombre"], "mision": base["mision"],
            "puede": filtrar(base["puede"]), "no_puede": filtrar(base["no_puede"]),
            "accesos": filtrar(base["accesos"])}


_PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErrorUsuario(Exception):
    pass


def requiere_rol(*roles):
    """Decorador: permite el acceso solo a los roles indicados (403 en otro caso)."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if current_user.rol not in roles:
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


requiere_admin = requiere_rol("administrador")
requiere_evaluador = requiere_rol("evaluador")
# M8: el evaluador gestiona y el consultor consulta el estado de calidad.
requiere_calidad = requiere_rol("evaluador", "consultor")


# --- Contraseñas y usuarios ---------------------------------------------------

def validar_password(password: str) -> None:
    if len(password or "") < 8:
        raise ErrorUsuario("La contraseña debe tener al menos 8 caracteres.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ErrorUsuario("La contraseña debe combinar letras y números.")


def crear_usuario(nombre: str, correo: str, rol: str, password: str, activo: bool = True) -> Usuario:
    nombre, correo = (nombre or "").strip(), (correo or "").strip().lower()
    if len(nombre) < 3:
        raise ErrorUsuario("El nombre debe tener al menos 3 caracteres.")
    if not _PATRON_CORREO.match(correo):
        raise ErrorUsuario("Correo electrónico no válido.")
    if rol not in ROLES:
        raise ErrorUsuario("Rol no válido.")
    if repo.usuario_por_correo(correo):
        raise ErrorUsuario("Ya existe un usuario con ese correo.")
    validar_password(password)
    usuario = Usuario(nombre=nombre, correo=correo, rol=rol, activo=activo)
    usuario.establecer_password(password)
    db.session.add(usuario)
    db.session.commit()
    return usuario


def actualizar_usuario(usuario: Usuario, nombre: str, rol: str, activo: bool, password: str | None,
                       actor: Usuario) -> Usuario:
    nombre = (nombre or "").strip()
    if len(nombre) < 3:
        raise ErrorUsuario("El nombre debe tener al menos 3 caracteres.")
    if rol not in ROLES:
        raise ErrorUsuario("Rol no válido.")
    deja_de_ser_admin = usuario.rol == "administrador" and (rol != "administrador" or not activo)
    if deja_de_ser_admin and repo.contar_administradores_activos() <= 1:
        raise ErrorUsuario("Debe quedar al menos un administrador activo.")
    if usuario.id == actor.id and not activo:
        raise ErrorUsuario("No puede desactivar su propia cuenta.")
    usuario.nombre, usuario.rol, usuario.activo = nombre, rol, activo
    if password:
        validar_password(password)
        usuario.establecer_password(password)
    db.session.commit()
    return usuario


def eliminar_usuario(usuario: Usuario, actor: Usuario) -> None:
    if usuario.id == actor.id:
        raise ErrorUsuario("No puede eliminar su propia cuenta.")
    if usuario.rol == "administrador" and repo.contar_administradores_activos() <= 1:
        raise ErrorUsuario("Debe quedar al menos un administrador activo.")
    db.session.delete(usuario)
    db.session.commit()


# --- Inicio de sesión con bloqueo por intentos fallidos ------------------------

_intentos: dict[str, list[float]] = defaultdict(list)


def _clave(correo: str) -> str:
    return (correo or "").strip().lower()


def bloqueado(correo: str) -> bool:
    ventana = current_app.config["BLOQUEO_LOGIN_MINUTOS"] * 60
    ahora_s = time.time()
    _intentos[_clave(correo)] = [t for t in _intentos[_clave(correo)] if ahora_s - t < ventana]
    return len(_intentos[_clave(correo)]) >= current_app.config["INTENTOS_LOGIN_MAXIMOS"]


def autenticar(correo: str, password: str) -> Usuario | None:
    """Devuelve el usuario si las credenciales son válidas; registra fallos."""
    if bloqueado(correo):
        raise ErrorUsuario(
            f"Demasiados intentos fallidos. Espere {current_app.config['BLOQUEO_LOGIN_MINUTOS']} minutos.")
    usuario = repo.usuario_por_correo(correo)
    if usuario and usuario.activo and usuario.verificar_password(password or ""):
        _intentos.pop(_clave(correo), None)
        usuario.ultimo_acceso = ahora()
        db.session.commit()
        return usuario
    _intentos[_clave(correo)].append(time.time())
    return None


def reiniciar_intentos():
    _intentos.clear()
