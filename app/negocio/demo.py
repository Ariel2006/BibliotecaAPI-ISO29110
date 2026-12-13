"""Datos de demostración: usuarios de prueba y organizaciones de ejemplo.

La organización «DevAndina Software» es FICTICIA; sirve para mostrar el
tablero, el historial (RF-14) y los reportes. La segunda organización es la
autoevaluación del propio proyecto (individual) frente al Perfil Básico
(sección 7 de la guía); el autor debe ajustarla a su situación real.
"""
from __future__ import annotations

import random
from datetime import date, datetime

from app.datos import repositorios as repo
from app.datos.modelos import Evaluacion, Evidencia, Organizacion, Respuesta, Usuario
from app.extensiones import db
from app.negocio import evaluaciones as ev

USUARIOS_PRUEBA = (
    ("Docente evaluador (Ing. Diego Gamboa)", "docente@isoguia.local", "administrador", "Docente2026"),
    ("Administrador del sistema", "admin@isoguia.local", "administrador", "Admin2026"),
    ("Evaluadora de prueba", "evaluador@isoguia.local", "evaluador", "Evaluador2026"),
    ("Consultor de prueba", "consultor@isoguia.local", "consultor", "Consultor2026"),
)

RESPONSABLES = {
    "GP": "María Torres (GP)", "LT": "Luis Cando (LT)", "AN": "Andrea Pozo (AN)",
    "DIS": "Andrea Pozo (DIS)", "PR": "Kevin Simbaña (PR)", "ET": "Equipo de trabajo",
    "CL": "Cliente: Cooperativa San Pedro", "GN": "Gerencia DevAndina",
}


def crear_usuarios_prueba() -> list[Usuario]:
    creados = []
    for nombre, correo, rol, password in USUARIOS_PRUEBA:
        if repo.usuario_por_correo(correo):
            continue
        usuario = Usuario(nombre=nombre, correo=correo, rol=rol, activo=True)
        usuario.establecer_password(password)
        db.session.add(usuario)
        creados.append(usuario)
    db.session.commit()
    return creados


def _responsable(rol: str) -> str:
    primero = (rol or "ET").replace(" ", "").split(",")[0]
    return RESPONSABLES.get(primero, "Equipo de trabajo")


def _asignar(evaluacion, orden_items, c_frac, p_frac, na_codigos=(), fecha=None, con_evidencia=0.5,
             semilla=1, observacion_c=None):
    """Asigna valores en un orden fijo para que el avance sea coherente en el tiempo."""
    rnd = random.Random(semilla)
    n = len(orden_items)
    n_c, n_p = round(n * c_frac), round(n * p_frac)
    for i, item in enumerate(orden_items):
        if item.codigo in na_codigos:
            valor = "NA"
        elif i < n_c:
            valor = "C"
        elif i < n_c + n_p:
            valor = "P"
        else:
            valor = "NC"
        producto = (item.producto_esperado or "el producto de trabajo").rstrip(".")
        if valor == "C":
            obs = observacion_c(item) if observacion_c else f"Se verificó: {producto}."
            accion = ""
        elif valor == "P":
            obs = f"Se realiza de manera informal; falta registrar o aprobar: {producto}."
            accion = f"Formalizar {producto[0].lower() + producto[1:]} y registrarlo en el repositorio del proyecto."
        elif valor == "NC":
            obs = f"No se encontró evidencia de: {producto}."
            accion = f"Elaborar {producto[0].lower() + producto[1:]} y revisarlo con el rol {item.rol_responsable or 'responsable'}."
        else:
            obs = "No aplica al tipo de proyecto evaluado (justificado por el evaluador)."
            accion = ""
        r = Respuesta(evaluacion=evaluacion, item=item, valor=valor, observacion=obs, accion_mejora=accion,
                      responsable=_responsable(item.rol_responsable), fecha=fecha)
        db.session.add(r)
        if valor == "C" and rnd.random() < con_evidencia:
            db.session.add(Evidencia(
                respuesta=r, tipo="enlace",
                ruta=f"https://example.com/devandina/evidencias/{item.codigo.replace('.', '-').lower()}",
                descripcion=f"Evidencia de ejemplo para {item.codigo} (enlace ficticio)",
            ))


def _evaluacion(org, norma, usuario, fecha: datetime, cerrada: bool) -> Evaluacion:
    e = Evaluacion(organizacion=org, norma=norma, evaluador=usuario, fecha=fecha,
                   estado_registro="cerrada" if cerrada else "abierta",
                   fecha_cierre=fecha if cerrada else None)
    db.session.add(e)
    db.session.flush()
    return e


def cargar_demo() -> list[Organizacion]:
    """Crea las organizaciones de ejemplo si no existen (idempotente)."""
    if Organizacion.query.filter(Organizacion.nombre.like("DevAndina%")).first():
        return []
    evaluador = repo.usuario_por_correo("evaluador@isoguia.local") or Usuario.query.first()
    basico = repo.norma_por_codigo("29110-5-1-2")
    if basico is None:
        raise RuntimeError("Cargue primero el contenido de la familia ISO/IEC 29110.")

    org = Organizacion(
        nombre="DevAndina Software (organización ficticia de ejemplo)", numero_personas=8,
        perfil_objetivo="Básico", sector="Desarrollo de software a medida",
        descripcion=("Empresa ficticia creada para demostrar el sistema: desarrolla aplicaciones web para "
                     "cooperativas de ahorro y crédito con un único equipo de 8 personas."),
        creada_por=evaluador,
    )
    db.session.add(org)
    db.session.flush()

    orden = list(basico.items)
    random.Random(29110).shuffle(orden)
    # Historial del Perfil Básico (RF-14): tres evaluaciones con avance progresivo.
    hitos = [
        (datetime(2026, 10, 15, 10, 0), True, 0.30, 0.16, ()),
        (datetime(2026, 11, 12, 10, 0), True, 0.52, 0.22, ("IS.5.7", "IS.5.8")),
        (datetime(2026, 12, 3, 10, 0), False, 0.76, 0.14, ("IS.5.7", "IS.5.8")),
    ]
    for k, (fecha, cerrada, c, p, na) in enumerate(hitos, start=1):
        e = _evaluacion(org, basico, evaluador, fecha, cerrada)
        _asignar(e, orden, c, p, na_codigos=na, fecha=fecha.date(), semilla=k)
        db.session.flush()
        ev.actualizar_instantanea(e)

    otros = [
        ("29110-1-1", datetime(2026, 10, 15, 9, 0), True, 1.0, 0.0),
        ("29110-5-1-1", datetime(2026, 10, 15, 9, 30), True, 0.85, 0.15),
        ("29110-3-2", datetime(2026, 12, 3, 11, 0), False, 0.20, 0.20),
        ("29110-5-4", datetime(2026, 12, 3, 11, 30), False, 0.45, 0.20),
    ]
    for k, (codigo, fecha, cerrada, c, p) in enumerate(otros, start=10):
        norma = repo.norma_por_codigo(codigo)
        if norma is None:
            continue
        e = _evaluacion(org, norma, evaluador, fecha, cerrada)
        items = list(norma.items)
        random.Random(k).shuffle(items)
        _asignar(e, items, c, p, fecha=fecha.date(), semilla=k)
        db.session.flush()
        ev.actualizar_instantanea(e)

    equipo = Organizacion(
        nombre="Proyecto ISO-Guía 29110 – ESPE (autoevaluación)", numero_personas=1,
        perfil_objetivo="Básico", sector="Proyecto académico individual",
        descripcion=("Autoevaluación del propio proyecto frente al Perfil Básico, como exige la metodología de "
                     "la actividad. Proyecto individual: una persona asume todos los roles del equipo de trabajo. "
                     "Las observaciones remiten a la carpeta de evidencias."),
        creada_por=evaluador,
    )
    db.session.add(equipo)
    db.session.flush()
    e = _evaluacion(equipo, basico, evaluador, datetime.now().replace(microsecond=0), cerrada=False)
    pendientes = {"GP.4.1": "P", "IS.6.6": "P", "GP.2.6": "NA"}
    for item in basico.items:
        valor = pendientes.get(item.codigo, "C")
        obs = {
            "C": f"Evidencia en la carpeta del proyecto: {item.producto_esperado or 'producto de trabajo'}.",
            "P": "Pendiente de la firma del cliente (docente) en la entrega final.",
            "NA": "No fue necesario recuperar el repositorio desde un respaldo durante el proyecto.",
        }[valor]
        db.session.add(Respuesta(evaluacion=e, item=item, valor=valor, observacion=obs,
                                 responsable="Ariel Alexander Jara Caiza", fecha=date.today(),
                                 accion_mejora="Obtener la firma del acta de aceptación." if valor == "P" else ""))
    db.session.flush()
    ev.actualizar_instantanea(e)
    db.session.commit()
    return [org, equipo]
