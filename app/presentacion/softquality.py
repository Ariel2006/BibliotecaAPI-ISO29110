"""M8 SoftQuality: proyectos, requisitos, tareas, pruebas, defectos y evidencias.

Permisos: administradores y evaluadores registran y editan; los consultores
solo consultan. Eliminar un proyecto completo queda reservado al administrador.
"""
import io
import os
from datetime import date

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from flask_login import current_user, login_required

from app.datos import repositorios as repo
from app.datos.softquality import (
    ESTADOS_DEFECTO,
    ESTADOS_PROYECTO,
    ESTADOS_REQUISITO,
    ESTADOS_TAREA,
    PRIORIDADES,
    RESULTADOS_PRUEBA,
    SEVERIDADES,
    TIPOS_PRUEBA,
    TIPOS_REQUISITO,
    CasoPrueba,
    Defecto,
    EvidenciaCalidad,
    Proyecto,
    Requisito,
    Tarea,
)
from app.extensiones import db
from app.negocio import reportes_sq
from app.negocio import softquality as sq
from app.negocio.seguridad import requiere_admin, requiere_calidad, requiere_evaluador

bp = Blueprint("softquality", __name__, url_prefix="/softquality")


# --- Definición de formularios (se renderizan con una sola plantilla) ------------------

def _c(nombre, etiqueta, tipo="texto", requerido=False, opciones=None, ayuda="", ancho=1, **extra):
    return {"nombre": nombre, "etiqueta": etiqueta, "tipo": tipo, "requerido": requerido,
            "opciones": opciones or [], "ayuda": ayuda, "ancho": ancho, **extra}


def _pares(valores):
    return [(v, v) for v in valores]


def _opciones_requisitos(proyecto, vacio="— Sin requisito —"):
    return [("", vacio)] + [(str(r.id), f"{r.codigo} · {r.titulo}") for r in proyecto.requisitos]


def campos_proyecto():
    return [
        _c("organizacion_id", "Organización", "select", True,
           [(str(o.id), o.nombre) for o in repo.organizaciones()],
           "Organización (VSE) registrada en M4 a la que pertenece el proyecto.", 2),
        _c("nombre", "Nombre del proyecto", requerido=True, ancho=2),
        _c("cliente", "Cliente"),
        _c("responsable", "Gerente del proyecto (GP)"),
        _c("estado", "Estado", "select", True, _pares(ESTADOS_PROYECTO)),
        _c("fecha_inicio", "Fecha de inicio", "fecha"),
        _c("fecha_fin_plan", "Fin planificado", "fecha"),
        _c("fecha_fin_real", "Fin real", "fecha", ayuda="Se completa sola al pasar a Entregado o Cerrado."),
        _c("objetivo", "Objetivo", "area", ancho=2),
        _c("descripcion", "Descripción y alcance", "area", ancho=2),
    ]


def campos_requisito(proyecto):
    return [
        _c("tipo", "Tipo", "select", True, list(TIPOS_REQUISITO.items()),
           "El código (RF-01 o RNF-01) se asigna solo."),
        _c("prioridad", "Prioridad", "select", True, _pares(PRIORIDADES)),
        _c("titulo", "Título", requerido=True, ancho=2),
        _c("descripcion", "Descripción", "area", ancho=2),
        _c("criterio_aceptacion", "Criterio de aceptación", "area", ancho=2,
           ayuda="Condición verificable que el cliente usará para aceptar el requisito."),
        _c("estado", "Estado", "select", True, _pares(ESTADOS_REQUISITO),
           "«Verificado» exige casos aprobados y ningún defecto abierto."),
        _c("origen", "Origen", ayuda="Quién lo solicitó o de qué documento proviene."),
    ]


def campos_tarea(proyecto):
    actividades = [("", "— Sin actividad —")] + [(c, f"{c} · {n}") for c, n, _p in sq.actividades_perfil_basico()]
    return [
        _c("titulo", "Título", requerido=True, ancho=2),
        _c("actividad", "Actividad del Perfil Básico", "select", opciones=actividades,
           ayuda="Liga la tarea a GP.1–GP.4 o IS.1–IS.6 de ISO/IEC 29110-5-1-2."),
        _c("requisito_id", "Requisito relacionado", "select", opciones=_opciones_requisitos(proyecto)),
        _c("responsable", "Responsable"),
        _c("estado", "Estado", "select", True, _pares(ESTADOS_TAREA)),
        _c("fecha_inicio", "Inicio", "fecha"),
        _c("fecha_limite", "Fecha límite", "fecha"),
        _c("fecha_fin", "Finalizada el", "fecha", ayuda="Se completa sola al marcarla como completada."),
        _c("horas_estimadas", "Horas estimadas", "numero"),
        _c("horas_reales", "Horas reales", "numero"),
        _c("descripcion", "Descripción", "area", ancho=2),
    ]


def campos_caso(proyecto):
    return [
        _c("titulo", "Título", requerido=True, ancho=2),
        _c("requisito_id", "Requisito que verifica", "select", opciones=_opciones_requisitos(proyecto),
           ayuda="Necesario para la cobertura y la matriz de trazabilidad."),
        _c("tipo", "Tipo de prueba", "select", True, _pares(TIPOS_PRUEBA)),
        _c("prioridad", "Prioridad", "select", True, _pares(PRIORIDADES)),
        _c("precondiciones", "Precondiciones", "area", ancho=2),
        _c("pasos", "Pasos", "area", ancho=2, ayuda="Un paso por línea."),
        _c("resultado_esperado", "Resultado esperado", "area", True, ancho=2),
    ]


def campos_defecto(proyecto):
    return [
        _c("titulo", "Título", requerido=True, ancho=2),
        _c("severidad", "Severidad", "select", True, _pares(SEVERIDADES)),
        _c("estado", "Estado", "select", True, _pares(ESTADOS_DEFECTO),
           "Para «Verificado» o «Cerrado» indique la solución."),
        _c("caso_id", "Caso de prueba que lo detectó", "select",
           opciones=[("", "— Ninguno —")] + [(str(c.id), f"{c.codigo} · {c.titulo}") for c in proyecto.casos]),
        _c("requisito_id", "Requisito afectado", "select", opciones=_opciones_requisitos(proyecto, "— Según el caso —")),
        _c("responsable", "Responsable de la corrección"),
        _c("fecha_reporte", "Fecha de reporte", "fecha"),
        _c("fecha_cierre", "Fecha de cierre", "fecha", ayuda="Se completa sola al verificar, cerrar o rechazar."),
        _c("descripcion", "Descripción y pasos para reproducirlo", "area", ancho=2),
        _c("solucion", "Solución aplicada", "area", ancho=2),
    ]


# Registro de las entidades del proyecto que comparten las rutas genéricas
ENTIDADES = {
    "requisitos": {"modelo": Requisito, "campos": campos_requisito, "guardar": sq.guardar_requisito,
                   "singular": "requisito", "titulo": "Requisitos"},
    "tareas": {"modelo": Tarea, "campos": campos_tarea, "guardar": sq.guardar_tarea,
               "singular": "tarea", "titulo": "Tareas"},
    "casos": {"modelo": CasoPrueba, "campos": campos_caso, "guardar": sq.guardar_caso,
              "singular": "caso de prueba", "titulo": "Pruebas"},
    "defectos": {"modelo": Defecto, "campos": campos_defecto, "guardar": sq.guardar_defecto,
                 "singular": "defecto", "titulo": "Defectos"},
}


def _valores(objeto, campos):
    """Valores actuales de un objeto para rellenar el formulario."""
    valores = {}
    for campo in campos:
        valor = getattr(objeto, campo["nombre"], None) if objeto is not None else None
        if isinstance(valor, date):
            valor = valor.isoformat()
        elif isinstance(valor, float):
            valor = f"{valor:g}"
        valores[campo["nombre"]] = "" if valor is None else str(valor)
    return valores


def _proyecto(proyecto_id) -> Proyecto:
    return db.session.get(Proyecto, proyecto_id) or abort(404)


def _objeto(entidad, objeto_id):
    if entidad not in ENTIDADES:
        abort(404)
    return db.session.get(ENTIDADES[entidad]["modelo"], objeto_id) or abort(404)


def _volver(proyecto, entidad, objeto=None):
    if entidad == "casos" and objeto is not None:
        return url_for("softquality.caso", caso_id=objeto.id)
    return url_for(f"softquality.{entidad}", proyecto_id=proyecto.id)


# --- Proyectos ---------------------------------------------------------------------------

@bp.route("/")
@requiere_calidad
def indice():
    org_id = request.args.get("org", type=int)
    consulta = Proyecto.query
    if org_id:
        consulta = consulta.filter_by(organizacion_id=org_id)
    proyectos = consulta.order_by(Proyecto.organizacion_id, Proyecto.codigo).all()
    filas = sq.resumen_proyectos(proyectos)
    totales = {
        "proyectos": len(filas),
        "listos": sum(f["m"]["estado_calidad"] == "Listo para entregar" for f in filas),
        "riesgo": sum(f["m"]["estado_calidad"] == "En riesgo" for f in filas),
        "defectos": sum(f["m"]["defectos"]["abiertos"] for f in filas),
        "casos": sum(f["m"]["pruebas"]["total"] for f in filas),
    }
    return render_template("softquality/indice.html", filas=filas, totales=totales,
                           organizaciones=repo.organizaciones(), org_id=org_id)


@bp.route("/proyectos/nuevo", methods=["GET", "POST"])
@bp.route("/proyectos/<int:proyecto_id>/editar", methods=["GET", "POST"])
@requiere_evaluador
def proyecto_form(proyecto_id=None):
    proyecto = _proyecto(proyecto_id) if proyecto_id else None
    campos = campos_proyecto()
    if request.method == "POST":
        org = repo.organizacion_por_id(request.form.get("organizacion_id", type=int))
        try:
            proyecto = sq.guardar_proyecto(request.form, org, current_user, proyecto)
            flash(f"Proyecto {proyecto.codigo} guardado.", "ok")
            return redirect(url_for("softquality.proyecto", proyecto_id=proyecto.id))
        except sq.ErrorCalidad as error:
            db.session.rollback()
            flash(str(error), "error")
        valores = request.form.to_dict()
    else:
        valores = _valores(proyecto, campos)
        if proyecto is None:
            valores["organizacion_id"] = str(request.args.get("org") or session.get("org_id") or "")
            valores["estado"] = "Planificación"
            valores["fecha_inicio"] = date.today().isoformat()
    if not repo.organizaciones():
        flash("Primero registre una organización en M4 Verificación.", "info")
        return redirect(url_for("evaluacion.organizaciones"))
    return render_template("softquality/formulario.html", campos=campos, valores=valores, proyecto=proyecto,
                           titulo=f"Editar {proyecto.codigo}" if proyecto else "Nuevo proyecto",
                           cancelar=url_for("softquality.proyecto", proyecto_id=proyecto.id) if proyecto
                           else url_for("softquality.indice"), pestana=None)


@bp.route("/proyectos/<int:proyecto_id>/eliminar", methods=["POST"])
@requiere_admin
def eliminar_proyecto(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    nombre = f"{proyecto.codigo} · {proyecto.nombre}"
    sq.eliminar_proyecto(proyecto)
    flash(f"Proyecto {nombre} eliminado con todos sus registros.", "ok")
    return redirect(url_for("admin.panel") + "#proyectos")


@bp.route("/proyectos/<int:proyecto_id>")
@requiere_calidad
def proyecto(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    m = sq.metricas(proyecto)
    return render_template("softquality/tablero.html", proyecto=proyecto, m=m, pestana="tablero",
                           graficos=sq.datos_graficos(proyecto, m))


# --- Listas por entidad ------------------------------------------------------------------

@bp.route("/proyectos/<int:proyecto_id>/requisitos")
@requiere_evaluador
def requisitos(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    filtro = request.args.get("estado", "")
    lista = [r for r in proyecto.requisitos if not filtro or r.estado == filtro]
    return render_template("softquality/requisitos.html", proyecto=proyecto, requisitos=lista, filtro=filtro,
                           estados=ESTADOS_REQUISITO, verificacion=sq.estado_verificacion,
                           clase_verificacion=sq.CLASE_VERIFICACION, pestana="requisitos")


@bp.route("/proyectos/<int:proyecto_id>/tareas")
@requiere_evaluador
def tareas(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    vista = "kanban" if request.args.get("vista") == "kanban" else "tabla"
    actividad = request.args.get("actividad", "")
    lista = [t for t in proyecto.tareas if not actividad or t.actividad == actividad]
    m = sq.metricas(proyecto)
    return render_template("softquality/tareas.html", proyecto=proyecto, tareas=lista, vista=vista,
                           actividad=actividad, actividades=sq.actividades_perfil_basico(),
                           estados=ESTADOS_TAREA, m=m, pestana="tareas")


@bp.route("/tareas/<int:tarea_id>/estado", methods=["POST"])
@requiere_evaluador
def estado_tarea(tarea_id):
    tarea = db.session.get(Tarea, tarea_id) or abort(404)
    try:
        sq.cambiar_estado_tarea(tarea, request.form.get("estado", ""))
        flash(f"{tarea.codigo} ahora está «{tarea.estado}».", "ok")
    except sq.ErrorCalidad as error:
        db.session.rollback()
        flash(str(error), "error")
    vista = request.form.get("vista", "tabla")
    return redirect(url_for("softquality.tareas", proyecto_id=tarea.proyecto_id, vista=vista))


@bp.route("/proyectos/<int:proyecto_id>/casos")
@requiere_evaluador
def casos(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    filtro = request.args.get("resultado", "")
    lista = [c for c in proyecto.casos if not filtro or c.ultimo_resultado == filtro]
    return render_template("softquality/casos.html", proyecto=proyecto, casos=lista, filtro=filtro,
                           resultados=RESULTADOS_PRUEBA + ("Sin ejecutar",), m=sq.metricas(proyecto),
                           pestana="casos")


@bp.route("/casos/<int:caso_id>", methods=["GET", "POST"])
@requiere_evaluador
def caso(caso_id):
    caso = db.session.get(CasoPrueba, caso_id) or abort(404)
    if request.method == "POST":
        if not current_user.puede_evaluar:
            abort(403)
        try:
            ejecucion, defecto = sq.registrar_ejecucion(caso, request.form)
            mensaje = f"Ejecución registrada: {ejecucion.resultado}."
            if defecto:
                mensaje += f" Se creó el defecto {defecto.codigo}."
            flash(mensaje, "ok")
            return redirect(url_for("softquality.caso", caso_id=caso.id))
        except sq.ErrorCalidad as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("softquality/caso.html", proyecto=caso.proyecto, caso=caso, pestana="casos",
                           resultados=RESULTADOS_PRUEBA, severidades=SEVERIDADES, hoy=date.today().isoformat(),
                           datos=request.form if request.method == "POST" else {})


@bp.route("/proyectos/<int:proyecto_id>/defectos")
@requiere_evaluador
def defectos(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    filtro = request.args.get("estado", "")
    if filtro == "abiertos":
        lista = [d for d in proyecto.defectos if d.abierto]
    else:
        lista = [d for d in proyecto.defectos if not filtro or d.estado == filtro]
    orden_sev = {s: i for i, s in enumerate(SEVERIDADES)}
    lista.sort(key=lambda d: (not d.abierto, orden_sev.get(d.severidad, 9), d.codigo))
    return render_template("softquality/defectos.html", proyecto=proyecto, defectos=lista, filtro=filtro,
                           estados=ESTADOS_DEFECTO, m=sq.metricas(proyecto), pestana="defectos")


@bp.route("/proyectos/<int:proyecto_id>/trazabilidad")
@requiere_calidad
def trazabilidad(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    return render_template("softquality/trazabilidad.html", proyecto=proyecto, pestana="trazabilidad",
                           matriz=sq.matriz_trazabilidad(proyecto), clase_verificacion=sq.CLASE_VERIFICACION)


# --- Formularios genéricos de requisitos, tareas, casos y defectos ---------------------------

@bp.route("/proyectos/<int:proyecto_id>/<entidad>/nuevo", methods=["GET", "POST"])
@bp.route("/<entidad>/<int:objeto_id>/editar", methods=["GET", "POST"])
@requiere_evaluador
def formulario(entidad, proyecto_id=None, objeto_id=None):
    if entidad not in ENTIDADES:
        abort(404)
    cfg = ENTIDADES[entidad]
    objeto = _objeto(entidad, objeto_id) if objeto_id else None
    proyecto = objeto.proyecto if objeto else _proyecto(proyecto_id)
    if not proyecto.editable:
        flash("El proyecto está cerrado; cambie su estado para volver a editarlo.", "error")
        return redirect(_volver(proyecto, entidad, objeto))
    campos = cfg["campos"](proyecto)
    if request.method == "POST":
        try:
            objeto = cfg["guardar"](request.form, proyecto, objeto)
            flash(f"{objeto.codigo} guardado.", "ok")
            if request.form.get("otro") == "1":
                return redirect(url_for("softquality.formulario", entidad=entidad, proyecto_id=proyecto.id))
            return redirect(_volver(proyecto, entidad, objeto))
        except sq.ErrorCalidad as error:
            db.session.rollback()
            flash(str(error), "error")
            if objeto is not None and objeto_id is None:
                objeto = None
        valores = request.form.to_dict()
    else:
        valores = _valores(objeto, campos)
        if objeto is None:
            valores.update({k: v for k, v in request.args.items() if k in {c["nombre"] for c in campos}})
            for campo in campos:
                if campo["tipo"] == "select" and campo["requerido"] and not valores.get(campo["nombre"]):
                    valores[campo["nombre"]] = campo["opciones"][0][0]
    titulo = f"Editar {objeto.codigo}" if objeto else f"Nuevo {cfg['singular']}"
    return render_template("softquality/formulario.html", campos=campos, valores=valores, proyecto=proyecto,
                           titulo=titulo, entidad=entidad, nuevo=objeto is None,
                           cancelar=_volver(proyecto, entidad, objeto), pestana=entidad)


@bp.route("/<entidad>/<int:objeto_id>/eliminar", methods=["POST"])
@requiere_evaluador
def eliminar(entidad, objeto_id):
    objeto = _objeto(entidad, objeto_id)
    proyecto, codigo = objeto.proyecto, objeto.codigo
    try:
        sq.eliminar(objeto)
        flash(f"{codigo} eliminado.", "ok")
    except sq.ErrorCalidad as error:
        db.session.rollback()
        flash(str(error), "error")
    return redirect(url_for(f"softquality.{entidad}", proyecto_id=proyecto.id))


# --- Evidencias ----------------------------------------------------------------------------

@bp.route("/proyectos/<int:proyecto_id>/evidencias", methods=["GET", "POST"])
@requiere_evaluador
def evidencias(proyecto_id):
    proyecto = _proyecto(proyecto_id)
    if request.method == "POST":
        if not current_user.puede_evaluar:
            abort(403)
        try:
            evidencia = sq.agregar_evidencia(proyecto, request.form, request.files.get("archivo"), current_user)
            flash(f"Evidencia EV-{evidencia.id} agregada.", "ok")
            return redirect(url_for("softquality.evidencias", proyecto_id=proyecto.id))
        except sq.ErrorCalidad as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("softquality/evidencias.html", proyecto=proyecto, pestana="evidencias",
                           grupos_items=sq.items_perfil_basico(), productos=sq.productos_perfil_basico(),
                           datos=request.form if request.method == "POST" else {})


@bp.route("/evidencias/<int:evidencia_id>")
@requiere_evaluador
def descargar_evidencia(evidencia_id):
    evidencia = db.session.get(EvidenciaCalidad, evidencia_id) or abort(404)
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
    evidencia = db.session.get(EvidenciaCalidad, evidencia_id) or abort(404)
    proyecto_id = evidencia.proyecto_id
    try:
        sq.eliminar_evidencia(evidencia)
        flash("Evidencia eliminada.", "ok")
    except sq.ErrorCalidad as error:
        db.session.rollback()
        flash(str(error), "error")
    return redirect(url_for("softquality.evidencias", proyecto_id=proyecto_id))


@bp.route("/evidencias/<int:evidencia_id>/enviar", methods=["POST"])
@requiere_evaluador
def enviar_evidencia(evidencia_id):
    evidencia = db.session.get(EvidenciaCalidad, evidencia_id) or abort(404)
    try:
        evaluacion = sq.enviar_a_lista(evidencia, current_user)
        flash(f"Evidencia EV-{evidencia.id} agregada al ítem {evidencia.item.codigo} de la evaluación "
              f"#{evaluacion.id} ({evaluacion.norma.codigo}).", "ok")
    except sq.ErrorCalidad as error:
        db.session.rollback()
        flash(str(error), "error")
    except Exception as error:  # evaluación cerrada u otra regla del M4
        db.session.rollback()
        flash(str(error), "error")
    return redirect(url_for("softquality.evidencias", proyecto_id=evidencia.proyecto_id))


# --- Informe del proyecto (M6 aplicado a SoftQuality) ------------------------------------------

@bp.route("/proyectos/<int:proyecto_id>/informe.<formato>")
@login_required
def informe(proyecto_id, formato):
    proyecto = _proyecto(proyecto_id)
    if formato not in ("pdf", "xlsx"):
        abort(404)
    responsable = current_user.nombre
    nombre = f"SoftQuality_{proyecto.codigo}_{date.today():%Y%m%d}.{formato}"
    if formato == "pdf":
        contenido, tipo = reportes_sq.pdf_proyecto(proyecto, responsable), "application/pdf"
    else:
        contenido = reportes_sq.xlsx_proyecto(proyecto, responsable)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return send_file(io.BytesIO(contenido), mimetype=tipo, as_attachment=True, download_name=nombre)
