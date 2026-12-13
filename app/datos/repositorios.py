"""Consultas de acceso a datos reutilizadas por la capa de negocio."""
from sqlalchemy import func

from app.datos.modelos import (
    Evaluacion,
    Familia,
    ItemVerificacion,
    Norma,
    Organizacion,
    Respuesta,
    Usuario,
)
from app.extensiones import db


# --- Familias y normas -------------------------------------------------------

def familias_activas():
    return Familia.query.filter_by(activa=True).order_by(Familia.orden, Familia.codigo).all()


def familia_por_id(familia_id):
    return db.session.get(Familia, familia_id)


def familia_por_codigo(codigo):
    return Familia.query.filter_by(codigo=codigo).first()


def normas_de_familia(familia_id):
    return Norma.query.filter_by(familia_id=familia_id).order_by(Norma.orden, Norma.codigo).all()


def norma_por_codigo(codigo, familia_id=None):
    consulta = Norma.query.filter_by(codigo=codigo)
    if familia_id is not None:
        consulta = consulta.filter_by(familia_id=familia_id)
    return consulta.first()


def norma_por_id(norma_id):
    return db.session.get(Norma, norma_id)


def item_por_id(item_id):
    return db.session.get(ItemVerificacion, item_id)


# --- Organizaciones y evaluaciones ------------------------------------------

def organizaciones():
    return Organizacion.query.order_by(Organizacion.nombre).all()


def organizacion_por_id(org_id):
    return db.session.get(Organizacion, org_id)


def evaluacion_por_id(evaluacion_id):
    return db.session.get(Evaluacion, evaluacion_id)


def evaluacion_abierta(org_id, norma_id):
    return (
        Evaluacion.query.filter_by(organizacion_id=org_id, norma_id=norma_id, estado_registro="abierta")
        .order_by(Evaluacion.fecha.desc())
        .first()
    )


def evaluaciones_de(org_id, norma_id):
    """Historial completo (RF-14), de la más antigua a la más reciente."""
    return (
        Evaluacion.query.filter_by(organizacion_id=org_id, norma_id=norma_id)
        .order_by(Evaluacion.fecha.asc(), Evaluacion.id.asc())
        .all()
    )


def evaluacion_vigente(org_id, norma_id):
    """La evaluación abierta si existe; si no, la última cerrada."""
    abierta = evaluacion_abierta(org_id, norma_id)
    if abierta:
        return abierta
    return (
        Evaluacion.query.filter_by(organizacion_id=org_id, norma_id=norma_id)
        .order_by(Evaluacion.fecha.desc(), Evaluacion.id.desc())
        .first()
    )


def normas_evaluadas(org_id):
    filas = (
        db.session.query(Evaluacion.norma_id)
        .filter(Evaluacion.organizacion_id == org_id)
        .distinct()
        .all()
    )
    ids = [f[0] for f in filas]
    if not ids:
        return []
    return Norma.query.filter(Norma.id.in_(ids)).order_by(Norma.orden, Norma.codigo).all()


def respuestas_por_item(evaluacion_id):
    respuestas = Respuesta.query.filter_by(evaluacion_id=evaluacion_id).all()
    return {r.item_id: r for r in respuestas}


# --- Usuarios ---------------------------------------------------------------

def usuario_por_correo(correo):
    return Usuario.query.filter(func.lower(Usuario.correo) == (correo or "").strip().lower()).first()


def usuarios():
    return Usuario.query.order_by(Usuario.nombre).all()


def contar_administradores_activos():
    return Usuario.query.filter_by(rol="administrador", activo=True).count()
