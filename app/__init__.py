"""ISO-Guía 29110: biblioteca digital, listas de verificación y tablero de estado
de aplicación de la familia ISO/IEC 29110, con el módulo M8 SoftQuality para
gestionar la calidad de los proyectos de software de cada organización.

Arquitectura en tres capas:
    app/presentacion  -> rutas Flask (blueprints) y plantillas Jinja
    app/negocio       -> reglas de cálculo, servicios, importación y reportes
    app/datos         -> modelos SQLAlchemy y consultas
"""
import os

from flask import Flask, render_template, session
from flask_login import current_user
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.config import CONFIGURACIONES
from app.extensiones import csrf, db, login_manager

__version__ = "1.1.0"


@event.listens_for(Engine, "connect")
def _activar_claves_foraneas_sqlite(conexion, _registro):
    if conexion.__class__.__module__.startswith("sqlite3"):
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(nombre_config: str | None = None, **sobrescribir) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    nombre_config = nombre_config or os.environ.get("APP_ENV", "desarrollo")
    app.config.from_object(CONFIGURACIONES[nombre_config])
    app.config.update(sobrescribir)
    if nombre_config == "produccion" and app.config["SECRET_KEY"].startswith("dev-"):
        app.logger.warning("SECRET_KEY no está configurada: defina la variable de entorno antes de publicar.")
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.datos.modelos import Usuario

    @login_manager.user_loader
    def cargar_usuario(usuario_id):
        return db.session.get(Usuario, int(usuario_id))

    from app.presentacion import registrar_blueprints
    registrar_blueprints(app)

    from app.presentacion.filtros import registrar_filtros
    registrar_filtros(app)

    from app.cli import registrar_comandos
    registrar_comandos(app)

    _registrar_contexto(app)
    _registrar_errores(app)
    _cabeceras_seguridad(app)

    with app.app_context():
        db.create_all()
    return app


def _registrar_contexto(app):
    from app.datos import repositorios as repo
    from app.negocio import cumplimiento

    @app.context_processor
    def contexto_global():
        org_activa = None
        if current_user.is_authenticated and session.get("org_id"):
            org_activa = repo.organizacion_por_id(session["org_id"])
            if org_activa is None:
                session.pop("org_id", None)
        return {
            "nombre_sistema": app.config["NOMBRE_SISTEMA"],
            "version_sistema": __version__,
            "org_activa": org_activa,
            "ETIQUETAS_VALOR": cumplimiento.ETIQUETAS,
            "INTERPRETACION_ESTADO": cumplimiento.INTERPRETACION,
        }


def _registrar_errores(app):
    @app.errorhandler(403)
    def prohibido(_e):
        rol = current_user.rol if current_user.is_authenticated else ""
        return render_template("errores/error.html", codigo=403,
                               mensaje="Su rol no tiene permiso para realizar esta acción.",
                               detalle=(f"Ingresó como {rol}. En el inicio verá lo que este rol puede hacer."
                                        if rol else "")), 403

    @app.errorhandler(404)
    def no_encontrado(_e):
        return render_template("errores/error.html", codigo=404,
                               mensaje="La página solicitada no existe."), 404

    @app.errorhandler(413)
    def muy_grande(_e):
        return render_template("errores/error.html", codigo=413,
                               mensaje="El archivo supera el tamaño máximo de 10 MB."), 413

    @app.errorhandler(500)
    def error_interno(_e):
        db.session.rollback()
        return render_template("errores/error.html", codigo=500,
                               mensaje="Ocurrió un error inesperado. Intente nuevamente."), 500


def _cabeceras_seguridad(app):
    @app.after_request
    def agregar_cabeceras(respuesta):
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        respuesta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        respuesta.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        )
        return respuesta
