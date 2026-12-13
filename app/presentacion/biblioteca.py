"""M1 Biblioteca o guía, M2 Ficha de cada norma y M3 Acceso al documento."""
from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import login_required

from app.datos import repositorios as repo
from app.negocio import biblioteca as bib

bp = Blueprint("biblioteca", __name__, url_prefix="/biblioteca")

ETIQUETA_ACCESO = {
    "gratuito": ("Gratuito", "El documento oficial se obtiene sin costo desde ISO."),
    "pago": ("De pago (catálogo ISO)", "Documento protegido por derechos de autor; se adquiere en el catálogo oficial."),
    "institucional": ("Copia institucional", "Disponible en la copia adquirida por la universidad."),
}


def _familia_actual():
    familias = repo.familias_activas()
    if not familias:
        return None, []
    familia_id = request.args.get("familia", type=int)
    familia = next((f for f in familias if f.id == familia_id), familias[0])
    return familia, familias


@bp.route("/")
@login_required
def indice():
    familia, familias = _familia_actual()
    if familia is None:
        return render_template("biblioteca/vacia.html")
    return render_template("biblioteca/indice.html", familia=familia, familias=familias,
                           capitulos=bib.capitulos(familia))


@bp.route("/mapa")
@login_required
def mapa():
    familia, familias = _familia_actual()
    if familia is None:
        return render_template("biblioteca/vacia.html")
    return render_template("biblioteca/mapa.html", familia=familia, familias=familias,
                           mapa=bib.mapa(familia), capitulos=bib.capitulos(familia))


@bp.route("/buscar")
@login_required
def buscar():
    consulta = (request.args.get("q") or "").strip()
    familia_id = request.args.get("familia", type=int)
    resultados = bib.buscar(consulta, familia_id) if consulta else None
    return render_template("biblioteca/buscar.html", consulta=consulta, resultados=resultados,
                           resaltar=bib.resaltar, familias=repo.familias_activas(), familia_id=familia_id)


@bp.route("/norma/<int:norma_id>")
@login_required
def ficha(norma_id):
    norma = repo.norma_por_id(norma_id) or abort(404)
    anterior, siguiente = bib.vecinos(norma.familia, norma)
    return render_template(
        "biblioteca/ficha.html", norma=norma, familia=norma.familia, anterior=anterior,
        siguiente=siguiente, capitulos=bib.capitulos(norma.familia),
        acceso=ETIQUETA_ACCESO.get(norma.tipo_acceso, ETIQUETA_ACCESO["pago"]),
        organizaciones=repo.organizaciones()[:6],
    )


@bp.route("/norma/codigo/<path:codigo>")
@login_required
def ficha_por_codigo(codigo):
    norma = repo.norma_por_codigo(codigo) or abort(404)
    return redirect(url_for("biblioteca.ficha", norma_id=norma.id))
