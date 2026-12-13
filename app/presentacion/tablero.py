"""M5 Tablero de estado: indicadores, gráficos, brechas e historial."""
from flask import Blueprint, abort, flash, redirect, render_template, session, url_for
from flask_login import login_required

from app.datos import repositorios as repo
from app.negocio import cumplimiento as cm
from app.negocio import evaluaciones as ev

bp = Blueprint("tablero", __name__, url_prefix="/tablero")


@bp.route("/")
@login_required
def indice():
    org_id = session.get("org_id")
    if org_id and repo.organizacion_por_id(org_id):
        return redirect(url_for("tablero.organizacion", org_id=org_id))
    return redirect(url_for("tablero.general"))


@bp.route("/general")
@login_required
def general():
    filas = [ev.resumen_organizacion(org) for org in repo.organizaciones()]
    datos_grafico = {
        "etiquetas": [f["organizacion"].nombre for f in filas],
        "valores": [f["global"]["porcentaje"] or 0 for f in filas],
        "colores": [f["global"]["color_estado"] for f in filas],
    }
    return render_template("tablero/general.html", filas=filas, datos_grafico=datos_grafico)


@bp.route("/organizacion/<int:org_id>")
@login_required
def organizacion(org_id):
    org = repo.organizacion_por_id(org_id) or abort(404)
    session["org_id"] = org.id
    resumen = ev.resumen_organizacion(org)
    familias = repo.familias_activas()
    evaluadas = {f["norma"].id for f in resumen["filas"]}
    pendientes = [n for fam in familias for n in fam.normas if n.id not in evaluadas]
    distribucion = {"C": 0, "P": 0, "NC": 0, "NA": 0, "sin_evaluar": 0}
    for f in resumen["filas"]:
        c = f["resultado"]["conteo"]
        for k in ("C", "P", "NC", "NA", "sin_evaluar"):
            distribucion[k] += c[k]
    datos_grafico = {
        "barras": {
            "etiquetas": [f["norma"].codigo for f in resumen["filas"]],
            "valores": [f["resultado"]["porcentaje"] or 0 for f in resumen["filas"]],
            "colores": [f["resultado"]["color_estado"] for f in resumen["filas"]],
            "estados": [f["resultado"]["estado"] for f in resumen["filas"]],
        },
        "distribucion": {
            "etiquetas": ["Cumple", "Cumple parcialmente", "No cumple", "No aplica", "Sin evaluar"],
            "valores": [distribucion[k] for k in ("C", "P", "NC", "NA", "sin_evaluar")],
        },
    }
    return render_template("tablero/organizacion.html", org=org, resumen=resumen, pendientes=pendientes,
                           datos_grafico=datos_grafico, estados=cm.ESTADOS)


@bp.route("/organizacion/<int:org_id>/norma/<int:norma_id>")
@login_required
def norma(org_id, norma_id):
    org = repo.organizacion_por_id(org_id) or abort(404)
    norma_obj = repo.norma_por_id(norma_id) or abort(404)
    vigente = repo.evaluacion_vigente(org.id, norma_obj.id)
    if vigente is None:
        flash("La norma aún no se ha evaluado para esta organización.", "info")
        return redirect(url_for("tablero.organizacion", org_id=org.id))
    resumen = ev.resumen_evaluacion(vigente)
    historial = ev.serie_historial(org.id, norma_obj.id)
    datos_grafico = {
        "apartados": {
            "etiquetas": [a["codigo"] for a in resumen["por_apartado"]],
            "nombres": [a["nombre"] for a in resumen["por_apartado"]],
            "valores": [a["porcentaje"] or 0 for a in resumen["por_apartado"]],
            "colores": [a["color_estado"] for a in resumen["por_apartado"]],
        },
        "historial": {
            "etiquetas": [h["fecha"] + (" (abierta)" if h["abierta"] else "") for h in historial],
            "valores": [h["porcentaje"] or 0 for h in historial],
        },
    }
    return render_template("tablero/norma.html", org=org, norma=norma_obj, evaluacion=vigente,
                           resumen=resumen, historial=historial, datos_grafico=datos_grafico,
                           evaluaciones=repo.evaluaciones_de(org.id, norma_obj.id),
                           serie_por_id={h["id"]: h for h in historial})
