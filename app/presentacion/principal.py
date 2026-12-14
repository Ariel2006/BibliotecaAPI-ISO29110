"""Página de inicio: cada rol ve solo lo que puede hacer o resolver."""
from flask import Blueprint, current_app, render_template
from flask_login import current_user, login_required

from app.datos import repositorios as repo
from app.datos.modelos import Evaluacion, Norma, Organizacion, Usuario
from app.negocio import biblioteca as bib
from app.negocio import evaluaciones as ev
from app.negocio import seguridad

bp = Blueprint("principal", __name__)


@bp.route("/")
@login_required
def inicio():
    softquality = current_app.config.get("SOFTQUALITY_ACTIVO", True)
    familias = repo.familias_activas()
    familia = familias[0] if familias else None
    datos = {
        "perfil": seguridad.perfil_rol(current_user.rol, softquality),
        "familias": familias,
        "familia": familia,
        "capitulos": bib.capitulos(familia) if familia else [],
        "proyectos": _proyectos_calidad() if softquality and current_user.ve_softquality else [],
    }
    if current_user.es_admin:
        datos.update(_datos_administrador())
    elif current_user.puede_evaluar:
        datos.update(_datos_evaluador(softquality))
    else:
        datos.update(_datos_consultor())
    return render_template("inicio.html", **datos)


def _total_items() -> int:
    return sum(n.total_items for n in Norma.query.all())


def _proyectos_calidad() -> list[dict]:
    from app.datos.softquality import Proyecto
    from app.negocio import softquality as sq
    return sq.resumen_proyectos(Proyecto.query.order_by(Proyecto.organizacion_id, Proyecto.codigo).all())


def _con_avance(evaluaciones, limite=None) -> list[dict]:
    """Evaluaciones con al menos un ítem respondido (abrir una lista vacía no cuenta como avance)."""
    filas = []
    for e in evaluaciones:
        res = ev.resumen_evaluacion(e)
        if res["conteo"]["sin_evaluar"] < res["conteo"]["total"]:
            filas.append({"evaluacion": e, "resultado": res})
            if limite and len(filas) >= limite:
                break
    return filas


def _datos_administrador() -> dict:
    usuarios = repo.usuarios()
    por_rol = [{"rol": rol, "nombre": seguridad.PERFILES_ROL[rol]["nombre"],
                "descripcion": seguridad.DESCRIPCION_ROLES[rol],
                "activos": sum(1 for u in usuarios if u.rol == rol and u.activo),
                "inactivos": sum(1 for u in usuarios if u.rol == rol and not u.activo)}
               for rol in Usuario.ROLES]
    return {
        "kpis": [
            (Norma.query.count(), "Partes cargadas"),
            (_total_items(), "Ítems de verificación"),
            (sum(1 for u in usuarios if u.activo), "Usuarios activos"),
            (Organizacion.query.count(), "Organizaciones registradas"),
        ],
        "por_rol": por_rol,
        "recientes": _con_avance(Evaluacion.query.order_by(Evaluacion.fecha.desc()).limit(60), limite=6),
    }


def _datos_evaluador(softquality: bool) -> dict:
    abiertas = (Evaluacion.query.filter_by(estado_registro="abierta")
                .order_by(Evaluacion.fecha.desc()).all())
    en_curso = _con_avance(abiertas)
    resumenes = [ev.resumen_organizacion(o) for o in repo.organizaciones()]
    kpis = [
        (len(resumenes), "Organizaciones registradas"),
        (len(en_curso), "Evaluaciones en curso"),
        (sum(r["total_brechas"] for r in resumenes), "Brechas por atender"),
    ]
    if softquality:
        from app.datos.softquality import Proyecto
        kpis.append((Proyecto.query.count(), "Proyectos en SoftQuality"))
    else:
        kpis.append((Evaluacion.query.count() - len(en_curso), "Evaluaciones cerradas"))
    return {"kpis": kpis, "en_curso": en_curso}


def _datos_consultor() -> dict:
    resumenes = [ev.resumen_organizacion(o) for o in repo.organizaciones()]
    return {
        "kpis": [
            (Norma.query.count(), "Partes en la biblioteca"),
            (_total_items(), "Ítems de verificación"),
            (sum(1 for r in resumenes if r["filas"]), "Organizaciones evaluadas"),
            (Evaluacion.query.count(), "Evaluaciones registradas"),
        ],
        "organizaciones": resumenes,
    }
