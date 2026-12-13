"""Configuración de la aplicación ISO-Guía 29110.

Los valores sensibles se leen de variables de entorno (archivo .env en
desarrollo). Ver .env.example.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _url_base_datos() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{BASE_DIR / 'instance' / 'isoguia.db'}"
    # Algunos proveedores (Render, Heroku) entregan el esquema antiguo.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-cambiar-esta-clave-en-produccion")
    SQLALCHEMY_DATABASE_URI = _url_base_datos()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Evidencias adjuntas (RF-08)
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(BASE_DIR / "instance" / "evidencias"))
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB por archivo
    # M8 SoftQuality se puede ocultar sin tocar el código (SOFTQUALITY_ACTIVO=0)
    SOFTQUALITY_ACTIVO = os.environ.get("SOFTQUALITY_ACTIVO", "1") != "0"
    EXTENSIONES_PERMITIDAS = {
        "pdf", "png", "jpg", "jpeg", "gif", "txt", "md", "csv",
        "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "zip",
    }

    # Contenido de normas en archivos YAML/JSON (sección 4.8 de la guía)
    CONTENIDO_DIR = BASE_DIR / "contenido" / "familias"

    # Seguridad de la sesión (RNF-03)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    WTF_CSRF_TIME_LIMIT = None
    INTENTOS_LOGIN_MAXIMOS = 5
    BLOQUEO_LOGIN_MINUTOS = 10

    NOMBRE_SISTEMA = "ISO-Guía 29110"
    # Muestra las credenciales de prueba en la pantalla de inicio de sesión
    # (útil para la revisión del docente; desactivar con MOSTRAR_USUARIOS_PRUEBA=0).
    MOSTRAR_USUARIOS_PRUEBA = os.environ.get("MOSTRAR_USUARIOS_PRUEBA", "1") == "1"


class DesarrolloConfig(Config):
    DEBUG = True


class ProduccionConfig(Config):
    # Requiere HTTPS. Para pruebas locales sin HTTPS use COOKIE_SEGURA=0.
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SEGURA", "1") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


class PruebasConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    INTENTOS_LOGIN_MAXIMOS = 3


CONFIGURACIONES = {
    "desarrollo": DesarrolloConfig,
    "produccion": ProduccionConfig,
    "pruebas": PruebasConfig,
}
