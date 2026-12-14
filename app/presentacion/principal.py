"""Página de inicio."""
from flask import Blueprint, render_template
from flask_login import login_required

from app.datos import repositorios as repo
from app.datos.modelos import Evaluacion, Norma, Organizacion
from app.negocio import biblioteca as bib

bp = Blueprint("principal", __name__)


@bp.route("/")
@login_required
def inicio():
    familias = repo.familias_activas()
    familia = familias[0] if familias else None
    recientes = Evaluacion.query.order_by(Evaluacion.fecha.desc()).limit(6).all()
    estadisticas = {
        "normas": Norma.query.count(),
        "items_verificacion": sum(n.total_items for n in Norma.query.all()),
        "organizaciones": Organizacion.query.count(),
        "evaluaciones": Evaluacion.query.count(),
    }
    return render_template("inicio.html", familias=familias, familia=familia,
                           capitulos=bib.capitulos(familia) if familia else [],
                           recientes=recientes, estadisticas=estadisticas)
