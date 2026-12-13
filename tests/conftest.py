"""Fixtures compartidas por las pruebas automatizadas (pytest)."""
from pathlib import Path

import pytest

from app import create_app
from app.extensiones import db as _db
from app.negocio import demo, importador, seguridad

RAIZ = Path(__file__).resolve().parent.parent
CONTENIDO_29110 = RAIZ / "contenido" / "familias" / "iso-iec-29110"
EJEMPLO_25010 = RAIZ / "contenido" / "ejemplos" / "iso-iec-25010-ejemplo.yaml"


@pytest.fixture()
def app(tmp_path):
    app = create_app("pruebas", UPLOAD_FOLDER=str(tmp_path / "evidencias"),
                     SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'pruebas.db'}")
    with app.app_context():
        _db.create_all()
        importador.cargar(importador.leer_ruta(CONTENIDO_29110))
        demo.crear_usuarios_prueba()
        seguridad.reiniciar_intentos()
        yield app
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture()
def db(app):
    return _db


def _cliente(app, correo, password):
    cliente = app.test_client()
    respuesta = cliente.post("/login", data={"correo": correo, "password": password})
    assert respuesta.status_code == 302, "no se pudo iniciar sesión en la prueba"
    return cliente


@pytest.fixture()
def admin(app):
    return _cliente(app, "admin@isoguia.local", "Admin2026")


@pytest.fixture()
def evaluador(app):
    return _cliente(app, "evaluador@isoguia.local", "Evaluador2026")


@pytest.fixture()
def consultor(app):
    return _cliente(app, "consultor@isoguia.local", "Consultor2026")


@pytest.fixture()
def anonimo(app):
    return app.test_client()
