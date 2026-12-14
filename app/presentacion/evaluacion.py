"""M4 Lista de verificación: organizaciones, evaluaciones, respuestas y evidencias."""
import os

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_login import current_user, login_required

from app.datos import repositorios as repo
from app.datos.modelos import Evidencia, Respuesta
from app.extensiones import db
from app.negocio import evaluaciones as ev
from app.negocio.seguridad import requiere_admin, requiere_evaluador

bp = Blueprint("evaluacion", __name__)


# --- Organizaciones -------------------------------------------------------------

@bp.route("/organizaciones", methods=["GET", "POST"])
@requiere_evaluador
def organizaciones():
    if request.method == "POST":
        if not current_user.puede_evaluar:
            abort(403)
        try:
            org = ev.crear_organizacion(request.form, current_user)
            session["org_id"] = org.id
            flash(f"Organización «{org.nombre}» registrada y seleccionada como activa.", "ok")
            return redirect(url_for("evaluacion.organizaciones"))
        except ev.ErrorNegocio as error:
            flash(str(error), "error")
    filas = []
    for org in repo.organizaciones():
        resumen = ev.resumen_organizacion(org)
        filas.append({"org": org, "resumen": resumen})
    return render_template("evaluacion/organizaciones.html", filas=filas, perfiles=ev.PERFILES,
                           datos=request.form if request.method == "POST" else {})


@bp.route("/organizaciones/<int:org_id>/editar", methods=["GET", "POST"])
@requiere_evaluador
def editar_organizacion(org_id):
    org = repo.organizacion_por_id(org_id) or abort(404)
    if request.method == "POST":
        try:
            ev.actualizar_organizacion(org, request.form)
            flash("Organización actualizada.", "ok")
            return redirect(url_for("evaluacion.organizaciones"))
        except ev.ErrorNegocio as error:
            flash(str(error), "error")
    return render_template("evaluacion/organizacion_form.html", org=org, perfiles=ev.PERFILES)


@bp.route("/organizaciones/<int:org_id>/eliminar", methods=["POST"])
@requiere_admin
def eliminar_organizacion(org_id):
    org = repo.organizacion_por_id(org_id) or abort(404)
    nombre = org.nombre
    db.session.delete(org)
    db.session.commit()
    if session.get("org_id") == org_id:
        session.pop("org_id", None)
    flash(f"Organización «{nombre}» eliminada con su historial.", "ok")
    return redirect(url_for("admin.panel") + "#organizaciones")


@bp.route("/organizaciones/<int:org_id>/activar", methods=["POST"])
@login_required
def activar_organizacion(org_id):
    org = repo.organizacion_por_id(org_id) or abort(404)
    session["org_id"] = org.id
    flash(f"Organización activa: {org.nombre}.", "ok")
    siguiente = request.form.get("siguiente")
    if siguiente and siguiente.startswith("/") and not siguiente.startswith("//"):
        return redirect(siguiente)
    return redirect(url_for("tablero.organizacion", org_id=org.id))


# --- Evaluaciones ---------------------------------------------------------------

@bp.route("/evaluar/<int:norma_id>")
@requiere_evaluador
def evaluar(norma_id):
    """Abre la lista de verificación de una norma para la organización indicada.

    Desde la ficha basta un clic para llegar aquí (RNF-01). Solo el evaluador
    la abre; el administrador y el consultor ven el resultado en el tablero y
    la lista completa en el PDF del reporte.
    """
    norma = repo.norma_por_id(norma_id) or abort(404)
    org_id = request.args.get("org", type=int) or session.get("org_id")
    org = repo.organizacion_por_id(org_id) if org_id else None
    if org is None:
        flash("Seleccione o registre la organización que desea evaluar.", "info")
        return redirect(url_for("evaluacion.organizaciones"))
    session["org_id"] = org.id
    eval_id = request.args.get("evaluacion", type=int)
    if eval_id:
        evaluacion = repo.evaluacion_por_id(eval_id)
        if evaluacion is None or evaluacion.organizacion_id != org.id or evaluacion.norma_id != norma.id:
            abort(404)
    elif current_user.puede_evaluar:
        evaluacion = ev.obtener_o_crear_abierta(org, norma, current_user)
    else:
        evaluacion = repo.evaluacion_vigente(org.id, norma.id)
        if evaluacion is None:
            flash("Esta norma aún no tiene evaluaciones para la organización.", "info")
            return redirect(url_for("biblioteca.ficha", norma_id=norma.id))
    editable = current_user.puede_evaluar and evaluacion.abierta
    return render_template(
        "evaluacion/checklist.html", norma=norma, org=org, evaluacion=evaluacion,
        bloques=ev.checklist(evaluacion), resumen=ev.resumen_evaluacion(evaluacion), editable=editable,
        historial=repo.evaluaciones_de(org.id, norma.id),
    )


def _respuesta_json(evaluacion, respuesta):
    res = ev.resumen_evaluacion(evaluacion)
    return {
        "ok": True,
        "item_id": respuesta.item_id,
        "valor": respuesta.valor,
        "fecha": respuesta.fecha.isoformat() if respuesta.fecha else "",
        "porcentaje": res["porcentaje"],
        "porcentaje_texto": res["porcentaje_texto"],
        "estado": res["estado"],
        "clase_estado": res["clase_estado"],
        "conteo": res["conteo"],
    }


@bp.route("/evaluaciones/<int:eval_id>/items/<int:item_id>", methods=["POST"])
@requiere_evaluador
def guardar_item(eval_id, item_id):
    """Guarda un ítem.

    Con JavaScript la lista envía JSON en cada cambio y recibe el porcentaje
    actualizado. Sin JavaScript, cada ítem es un formulario normal que vuelve
    a la lista (degradación elegante).
    """
    evaluacion = repo.evaluacion_por_id(eval_id) or abort(404)
    es_json = request.is_json
    datos = request.get_json(silent=True) if es_json else request.form.to_dict()
    datos = {k: v for k, v in (datos or {}).items() if k != "csrf_token"}
    if not es_json and "valor" not in datos:
        datos["valor"] = ""
    try:
        respuesta = ev.registrar_respuesta(evaluacion, item_id, datos)
    except ev.ErrorNegocio as error:
        if es_json:
            return jsonify({"ok": False, "error": str(error)}), 400
        flash(str(error), "error")
        return redirect(url_for("evaluacion.evaluar", norma_id=evaluacion.norma_id, org=evaluacion.organizacion_id))
    if es_json:
        return jsonify(_respuesta_json(evaluacion, respuesta))
    flash(f"Ítem {respuesta.item.codigo} guardado.", "ok")
    return redirect(url_for("evaluacion.evaluar", norma_id=evaluacion.norma_id,
                            org=evaluacion.organizacion_id) + f"#item-{item_id}")


@bp.route("/evaluaciones/<int:eval_id>/cerrar", methods=["POST"])
@requiere_evaluador
def cerrar(eval_id):
    evaluacion = repo.evaluacion_por_id(eval_id) or abort(404)
    try:
        ev.cerrar_evaluacion(evaluacion)
        flash("Evaluación cerrada y guardada en el historial.", "ok")
    except ev.ErrorNegocio as error:
        flash(str(error), "error")
    return redirect(url_for("tablero.norma", org_id=evaluacion.organizacion_id, norma_id=evaluacion.norma_id))


@bp.route("/evaluaciones/nueva", methods=["POST"])
@requiere_evaluador
def nueva():
    org = repo.organizacion_por_id(request.form.get("org_id", type=int)) or abort(404)
    norma = repo.norma_por_id(request.form.get("norma_id", type=int)) or abort(404)
    copiar = request.form.get("copiar") == "1"
    evaluacion = ev.nueva_evaluacion(org, norma, current_user, copiar_respuestas=copiar)
    flash("Nueva evaluación iniciada" + (" a partir de la anterior." if copiar else "."), "ok")
    return redirect(url_for("evaluacion.evaluar", norma_id=norma.id, org=org.id, evaluacion=evaluacion.id))


# --- Evidencias -------------------------------------------------------------------

@bp.route("/evaluaciones/<int:eval_id>/items/<int:item_id>/evidencias", methods=["POST"])
@requiere_evaluador
def agregar_evidencia(eval_id, item_id):
    evaluacion = repo.evaluacion_por_id(eval_id) or abort(404)
    volver = url_for("evaluacion.evaluar", norma_id=evaluacion.norma_id, org=evaluacion.organizacion_id) + f"#item-{item_id}"
    try:
        respuesta = Respuesta.query.filter_by(evaluacion_id=eval_id, item_id=item_id).first()
        if respuesta is None:
            respuesta = ev.registrar_respuesta(evaluacion, item_id, {})
        descripcion = request.form.get("descripcion", "")
        if request.form.get("tipo") == "enlace":
            ev.agregar_evidencia_enlace(respuesta, request.form.get("url"), descripcion, current_user)
        else:
            ev.agregar_evidencia_archivo(respuesta, request.files.get("archivo"), descripcion, current_user)
        flash("Evidencia agregada.", "ok")
    except ev.ErrorNegocio as error:
        flash(str(error), "error")
    return redirect(volver)


@bp.route("/evidencias/<int:evidencia_id>")
@requiere_evaluador
def descargar_evidencia(evidencia_id):
    evidencia = db.session.get(Evidencia, evidencia_id) or abort(404)
    if evidencia.tipo == "enlace":
        return redirect(evidencia.ruta)
    carpeta = current_app.config["UPLOAD_FOLDER"]
    if not os.path.isfile(os.path.join(carpeta, evidencia.ruta)):
        abort(404)
    return send_from_directory(carpeta, evidencia.ruta, as_attachment=True,
                               download_name=evidencia.nombre_original or evidencia.ruta)


@bp.route("/evidencias/<int:evidencia_id>/eliminar", methods=["POST"])
@requiere_evaluador
def eliminar_evidencia(evidencia_id):
    evidencia = db.session.get(Evidencia, evidencia_id) or abort(404)
    evaluacion = evidencia.respuesta.evaluacion
    item_id = evidencia.respuesta.item_id
    try:
        ev.eliminar_evidencia(evidencia)
        flash("Evidencia eliminada.", "ok")
    except ev.ErrorNegocio as error:
        flash(str(error), "error")
    return redirect(url_for("evaluacion.evaluar", norma_id=evaluacion.norma_id,
                            org=evaluacion.organizacion_id) + f"#item-{item_id}")
