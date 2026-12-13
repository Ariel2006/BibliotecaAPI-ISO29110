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
    "administrador": "Gestiona normas, apartados, ítems y usuarios; puede evaluar.",
    "evaluador": "Registra organizaciones, completa listas de verificación y genera reportes.",
    "consultor": "Solo consulta la biblioteca, los tableros y los reportes.",
}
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
requiere_evaluador = requiere_rol("administrador", "evaluador")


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
