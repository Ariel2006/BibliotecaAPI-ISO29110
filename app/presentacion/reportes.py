"""M6 Reportes: exportación del estado de cada norma a PDF u hoja de cálculo."""
import re
from datetime import datetime

from flask import Blueprint, Response, abort, current_app, render_template
from flask_login import current_user, login_required

from app.datos import repositorios as repo
from app.negocio import evaluaciones as ev
from app.negocio import reportes

bp = Blueprint("reportes", __name__, url_prefix="/reportes")

TIPOS = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _nombre_archivo(base, extension):
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:60] or "reporte"
    return f"{limpio}_{datetime.now().strftime('%Y%m%d_%H%M')}.{extension}"


def _descarga(contenido, nombre, extension):
    return Response(contenido, mimetype=TIPOS[extension],
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


def _responsable():
    return f"{current_user.nombre} ({current_user.rol})"


@bp.route("/")
@login_required
def indice():
    filas = []
    for org in repo.organizaciones():
        resumen = ev.resumen_organizacion(org)
        filas.append({"org": org, "resumen": resumen})
    proyectos = []
    if current_app.config.get("SOFTQUALITY_ACTIVO", True):
        from app.datos.softquality import Proyecto
        from app.negocio import softquality as sq
        proyectos = sq.resumen_proyectos(Proyecto.query.order_by(Proyecto.organizacion_id, Proyecto.codigo).all())
    return render_template("reportes/indice.html", filas=filas, proyectos=proyectos)


@bp.route("/organizacion/<int:org_id>.<formato>")
@login_required
def organizacion(org_id, formato):
    if formato not in TIPOS:
        abort(404)
    org = repo.organizacion_por_id(org_id) or abort(404)
    resumen = ev.resumen_organizacion(org)
    if formato == "pdf":
        contenido = reportes.pdf_organizacion(resumen, _responsable())
    else:
        contenido = reportes.xlsx_organizacion(resumen, _responsable())
    return _descarga(contenido, _nombre_archivo(f"estado_{org.nombre}", formato), formato)


@bp.route("/evaluacion/<int:eval_id>.pdf")
@login_required
def evaluacion(eval_id):
    evaluacion_obj = repo.evaluacion_por_id(eval_id) or abort(404)
    contenido = reportes.pdf_evaluacion(evaluacion_obj, _responsable())
    nombre = _nombre_archivo(f"lista_{evaluacion_obj.norma.codigo}_{evaluacion_obj.organizacion.nombre}", "pdf")
    return _descarga(contenido, nombre, "pdf")
