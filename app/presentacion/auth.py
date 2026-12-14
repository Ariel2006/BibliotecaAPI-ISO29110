"""Inicio y cierre de sesión; cambio de contraseña propia."""
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensiones import db
from app.negocio import seguridad

bp = Blueprint("auth", __name__)


def _destino_seguro(destino):
    if not destino:
        return None
    partes = urlparse(destino)
    if partes.netloc or partes.scheme or not destino.startswith("/"):
        return None
    return destino


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("principal.inicio"))
    if request.method == "POST":
        correo = request.form.get("correo", "")
        password = request.form.get("password", "")
        try:
            usuario = seguridad.autenticar(correo, password)
        except seguridad.ErrorUsuario as error:
            flash(str(error), "error")
            return render_template("auth/login.html", correo=correo), 429
        if usuario is None:
            flash("Correo o contraseña incorrectos.", "error")
            return render_template("auth/login.html", correo=correo), 401
        session.clear()
        login_user(usuario, remember=bool(request.form.get("recordar")))
        flash(f"Bienvenido, {usuario.nombre}.", "ok")
        return redirect(_destino_seguro(request.args.get("next")) or url_for("principal.inicio"))
    return render_template("auth/login.html", correo="")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # Primero se vacía la sesión y luego se cierra con Flask-Login: así queda marcada
    # la cookie «Mantener la sesión iniciada» para borrarse. Además se borra aquí mismo,
    # para que el usuario no vuelva a entrar solo al llegar a la pantalla de inicio.
    session.clear()
    logout_user()
    flash("Su sesión se cerró correctamente. ¡Hasta pronto!", "salida")
    respuesta = redirect(url_for("auth.login"))
    respuesta.delete_cookie(current_app.config.get("REMEMBER_COOKIE_NAME", "remember_token"),
                            path=current_app.config.get("REMEMBER_COOKIE_PATH", "/"),
                            domain=current_app.config.get("REMEMBER_COOKIE_DOMAIN"),
                            secure=current_app.config.get("REMEMBER_COOKIE_SECURE", False), httponly=True)
    return respuesta


@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    if request.method == "POST":
        actual = request.form.get("actual", "")
        nueva = request.form.get("nueva", "")
        confirmar = request.form.get("confirmar", "")
        if not current_user.verificar_password(actual):
            flash("La contraseña actual no es correcta.", "error")
        elif nueva != confirmar:
            flash("La nueva contraseña y su confirmación no coinciden.", "error")
        else:
            try:
                seguridad.validar_password(nueva)
                current_user.establecer_password(nueva)
                db.session.commit()
                flash("Contraseña actualizada.", "ok")
                return redirect(url_for("auth.perfil"))
            except seguridad.ErrorUsuario as error:
                flash(str(error), "error")
    return render_template("auth/perfil.html", descripcion_roles=seguridad.DESCRIPCION_ROLES,
                           perfil=seguridad.perfil_rol(current_user.rol,
                                                       current_app.config.get("SOFTQUALITY_ACTIVO", True)))
