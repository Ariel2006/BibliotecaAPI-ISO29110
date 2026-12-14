"""M7 Administración: contenido (familias, normas, apartados, ítems) y usuarios."""
from datetime import datetime

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.datos import repositorios as repo
from app.datos.modelos import Apartado, Familia, ItemVerificacion, Usuario
from app.extensiones import db
from app.negocio import contenido as cont
from app.negocio import importador, seguridad
from app.negocio.importador import TIPOS_ACCESO
from app.negocio.seguridad import requiere_admin

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/")
@requiere_admin
def panel():
    familias = Familia.query.order_by(Familia.orden, Familia.codigo).all()
    proyectos = []
    if current_app.config.get("SOFTQUALITY_ACTIVO", True):
        from app.datos.softquality import Proyecto
        proyectos = Proyecto.query.order_by(Proyecto.organizacion_id, Proyecto.codigo).all()
    return render_template("admin/panel.html", familias=familias, usuarios=repo.usuarios(),
                           organizaciones=repo.organizaciones(), proyectos=proyectos)


# --- Familias e importación -----------------------------------------------------------

@bp.route("/familias/nueva", methods=["GET", "POST"])
@bp.route("/familias/<int:familia_id>/editar", methods=["GET", "POST"])
@requiere_admin
def familia_form(familia_id=None):
    familia = db.session.get(Familia, familia_id) if familia_id else None
    if familia_id and familia is None:
        abort(404)
    if request.method == "POST":
        try:
            familia = cont.guardar_familia(request.form, familia)
            flash("Familia guardada.", "ok")
            return redirect(url_for("admin.normas", familia_id=familia.id))
        except cont.ErrorContenido as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/familia_form.html", familia=familia)


@bp.route("/familias/<int:familia_id>/eliminar", methods=["POST"])
@requiere_admin
def familia_eliminar(familia_id):
    familia = db.session.get(Familia, familia_id) or abort(404)
    try:
        cont.eliminar_familia(familia)
        flash("Familia eliminada.", "ok")
    except cont.ErrorContenido as error:
        flash(str(error), "error")
    return redirect(url_for("admin.panel"))


@bp.route("/familias/<int:familia_id>/exportar.<formato>")
@requiere_admin
def familia_exportar(familia_id, formato):
    familia = db.session.get(Familia, familia_id) or abort(404)
    if formato not in ("yaml", "json"):
        abort(404)
    texto = importador.exportar_texto(familia, formato)
    nombre = f"{familia.codigo.replace('/', '-').replace(' ', '_')}_{datetime.now():%Y%m%d}.{formato}"
    tipo = "application/json" if formato == "json" else "application/x-yaml"
    return Response(texto, mimetype=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@bp.route("/importar", methods=["GET", "POST"])
@requiere_admin
def importar():
    if request.method == "POST":
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename.lower().endswith((".yaml", ".yml", ".json")):
            flash("Seleccione un archivo .yaml, .yml o .json.", "error")
        else:
            try:
                datos = importador.leer_texto(archivo.read().decode("utf-8"), archivo.filename)
                resultado = importador.cargar(datos, eliminar_faltantes=request.form.get("eliminar") == "1")
                flash(resultado.resumen(), "ok")
                for aviso in resultado.avisos:
                    flash(aviso, "info")
                familia = repo.familia_por_codigo(resultado.familia)
                return redirect(url_for("admin.normas", familia_id=familia.id))
            except UnicodeDecodeError:
                flash("El archivo debe estar codificado en UTF-8.", "error")
            except importador.ErrorImportacion as error:
                for mensaje in error.errores[:15]:
                    flash(mensaje, "error")
    return render_template("admin/importar.html")


# --- Normas ---------------------------------------------------------------------------

@bp.route("/familias/<int:familia_id>/normas")
@requiere_admin
def normas(familia_id):
    familia = db.session.get(Familia, familia_id) or abort(404)
    return render_template("admin/normas.html", familia=familia)


@bp.route("/familias/<int:familia_id>/normas/nueva", methods=["GET", "POST"])
@bp.route("/normas/<int:norma_id>/editar", methods=["GET", "POST"])
@requiere_admin
def norma_form(familia_id=None, norma_id=None):
    norma = repo.norma_por_id(norma_id) if norma_id else None
    if norma_id and norma is None:
        abort(404)
    familia = norma.familia if norma else (db.session.get(Familia, familia_id) or abort(404))
    if request.method == "POST":
        try:
            norma = cont.guardar_norma(request.form, familia, norma)
            flash("Norma guardada.", "ok")
            return redirect(url_for("admin.norma_form", norma_id=norma.id))
        except cont.ErrorContenido as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/norma_form.html", norma=norma, familia=familia, tipos_acceso=TIPOS_ACCESO)


@bp.route("/normas/<int:norma_id>/eliminar", methods=["POST"])
@requiere_admin
def norma_eliminar(norma_id):
    norma = repo.norma_por_id(norma_id) or abort(404)
    familia_id = norma.familia_id
    try:
        cont.eliminar_norma(norma)
        flash("Norma eliminada.", "ok")
    except cont.ErrorContenido as error:
        flash(str(error), "error")
        return redirect(url_for("admin.norma_form", norma_id=norma_id))
    return redirect(url_for("admin.normas", familia_id=familia_id))


# --- Apartados ------------------------------------------------------------------------

@bp.route("/normas/<int:norma_id>/apartados/nuevo", methods=["GET", "POST"])
@bp.route("/apartados/<int:apartado_id>/editar", methods=["GET", "POST"])
@requiere_admin
def apartado_form(norma_id=None, apartado_id=None):
    apartado = db.session.get(Apartado, apartado_id) if apartado_id else None
    if apartado_id and apartado is None:
        abort(404)
    norma = apartado.norma if apartado else (repo.norma_por_id(norma_id) or abort(404))
    if request.method == "POST":
        try:
            apartado = cont.guardar_apartado(request.form, norma, apartado)
            flash("Apartado guardado.", "ok")
            return redirect(url_for("admin.apartado_form", apartado_id=apartado.id))
        except cont.ErrorContenido as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/apartado_form.html", apartado=apartado, norma=norma)


@bp.route("/apartados/<int:apartado_id>/eliminar", methods=["POST"])
@requiere_admin
def apartado_eliminar(apartado_id):
    apartado = db.session.get(Apartado, apartado_id) or abort(404)
    norma_id = apartado.norma_id
    cont.eliminar_apartado(apartado)
    flash("Apartado eliminado junto con sus ítems.", "ok")
    return redirect(url_for("admin.norma_form", norma_id=norma_id))


# --- Ítems ----------------------------------------------------------------------------

@bp.route("/apartados/<int:apartado_id>/items/nuevo", methods=["GET", "POST"])
@bp.route("/items/<int:item_id>/editar", methods=["GET", "POST"])
@requiere_admin
def item_form(apartado_id=None, item_id=None):
    item = db.session.get(ItemVerificacion, item_id) if item_id else None
    if item_id and item is None:
        abort(404)
    apartado = item.apartado if item else (db.session.get(Apartado, apartado_id) or abort(404))
    if request.method == "POST":
        try:
            cont.guardar_item(request.form, apartado, item)
            flash("Ítem guardado.", "ok")
            return redirect(url_for("admin.apartado_form", apartado_id=apartado.id))
        except cont.ErrorContenido as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/item_form.html", item=item, apartado=apartado)


@bp.route("/items/<int:item_id>/eliminar", methods=["POST"])
@requiere_admin
def item_eliminar(item_id):
    item = db.session.get(ItemVerificacion, item_id) or abort(404)
    apartado_id = item.apartado_id
    cont.eliminar_item(item)
    flash("Ítem eliminado.", "ok")
    return redirect(url_for("admin.apartado_form", apartado_id=apartado_id))


# --- Usuarios -------------------------------------------------------------------------

@bp.route("/usuarios", methods=["GET", "POST"])
@requiere_admin
def usuarios():
    if request.method == "POST":
        try:
            seguridad.crear_usuario(request.form.get("nombre"), request.form.get("correo"),
                                    request.form.get("rol"), request.form.get("password"))
            flash("Usuario creado.", "ok")
            return redirect(url_for("admin.usuarios"))
        except seguridad.ErrorUsuario as error:
            flash(str(error), "error")
    return render_template("admin/usuarios.html", usuarios=repo.usuarios(), roles=seguridad.ROLES,
                           descripcion_roles=seguridad.DESCRIPCION_ROLES, datos=request.form)


@bp.route("/usuarios/<int:usuario_id>/editar", methods=["GET", "POST"])
@requiere_admin
def usuario_form(usuario_id):
    usuario = db.session.get(Usuario, usuario_id) or abort(404)
    if request.method == "POST":
        try:
            seguridad.actualizar_usuario(usuario, request.form.get("nombre"), request.form.get("rol"),
                                         request.form.get("activo") == "1", request.form.get("password") or None,
                                         current_user)
            flash("Usuario actualizado.", "ok")
            return redirect(url_for("admin.usuarios"))
        except seguridad.ErrorUsuario as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("admin/usuario_form.html", usuario=usuario, roles=seguridad.ROLES,
                           descripcion_roles=seguridad.DESCRIPCION_ROLES)


@bp.route("/usuarios/<int:usuario_id>/eliminar", methods=["POST"])
@requiere_admin
def usuario_eliminar(usuario_id):
    usuario = db.session.get(Usuario, usuario_id) or abort(404)
    try:
        seguridad.eliminar_usuario(usuario, current_user)
        flash("Usuario eliminado.", "ok")
    except seguridad.ErrorUsuario as error:
        flash(str(error), "error")
    return redirect(url_for("admin.usuarios"))
