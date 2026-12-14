"""Pruebas de autenticación, contraseñas cifradas y control de acceso por rol (RNF-03, RF-15).

Casos SE-01 a SE-10.
"""
import pytest

from app import create_app
from app.datos import repositorios as repo
from app.datos.modelos import Norma, Organizacion


def test_se01_rutas_protegidas_redirigen_al_login(anonimo):
    for ruta in ("/", "/biblioteca/", "/organizaciones", "/tablero/general", "/reportes/", "/admin/"):
        r = anonimo.get(ruta)
        assert r.status_code == 302 and "/login" in r.headers["Location"], ruta


def test_se02_login_correcto_e_incorrecto(app):
    c = app.test_client()
    assert c.post("/login", data={"correo": "admin@isoguia.local", "password": "mala123"}).status_code == 401
    assert c.post("/login", data={"correo": "ADMIN@isoguia.local", "password": "Admin2026"}).status_code == 302


def test_se03_contrasena_guardada_cifrada(app):
    usuario = repo.usuario_por_correo("admin@isoguia.local")
    assert "Admin2026" not in usuario.password_hash
    assert usuario.password_hash.startswith(("scrypt:", "pbkdf2:"))
    assert usuario.verificar_password("Admin2026")


def test_se04_bloqueo_tras_intentos_fallidos(app):
    c = app.test_client()
    for _ in range(app.config["INTENTOS_LOGIN_MAXIMOS"]):
        c.post("/login", data={"correo": "evaluador@isoguia.local", "password": "incorrecta1"})
    r = c.post("/login", data={"correo": "evaluador@isoguia.local", "password": "Evaluador2026"})
    assert r.status_code == 429


def test_se05_consultor_no_administra_ni_evalua(app, consultor):
    assert consultor.get("/admin/").status_code == 403
    norma = Norma.query.filter_by(codigo="29110-1-1").one()
    org = Organizacion(nombre="Org de prueba", numero_personas=5)
    from app.extensiones import db
    db.session.add(org)
    db.session.commit()
    assert consultor.post("/organizaciones", data={"nombre": "X" * 5, "numero_personas": 3}).status_code == 403
    assert consultor.post("/evaluaciones/nueva", data={"org_id": org.id, "norma_id": norma.id}).status_code == 403


def test_se06_evaluador_no_entra_a_administracion(evaluador):
    assert evaluador.get("/admin/").status_code == 403
    assert evaluador.get("/admin/usuarios").status_code == 403


def test_se07_admin_gestiona_usuarios_y_valida_contrasena(admin):
    r = admin.post("/admin/usuarios", data={"nombre": "Nueva Persona", "correo": "nueva@isoguia.local",
                                            "rol": "consultor", "password": "corta"})
    assert "al menos 8" in r.get_data(as_text=True)
    r = admin.post("/admin/usuarios", data={"nombre": "Nueva Persona", "correo": "nueva@isoguia.local",
                                            "rol": "consultor", "password": "Segura2026"})
    assert r.status_code == 302
    assert repo.usuario_por_correo("nueva@isoguia.local").rol == "consultor"


def test_se08_no_se_puede_quedar_sin_administradores(app, admin):
    from app.negocio import seguridad
    for correo in ("docente@isoguia.local",):
        u = repo.usuario_por_correo(correo)
        u.rol = "consultor"
    from app.extensiones import db
    db.session.commit()
    yo = repo.usuario_por_correo("admin@isoguia.local")
    with pytest.raises(seguridad.ErrorUsuario):
        seguridad.actualizar_usuario(yo, yo.nombre, "consultor", True, None, yo)


def test_se09_csrf_activo_fuera_de_pruebas(tmp_path):
    app = create_app("pruebas", WTF_CSRF_ENABLED=True, UPLOAD_FOLDER=str(tmp_path),
                     SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'csrf.db'}")
    r = app.test_client().post("/login", data={"correo": "x@y.z", "password": "x"})
    assert r.status_code == 400  # falta el token CSRF


def test_se10_cabeceras_de_seguridad(admin):
    r = admin.get("/")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_salir_borra_la_sesion_recordada(app):
    """Con «Mantener la sesión iniciada», «Salir» debe cerrar la sesión de verdad."""
    cliente = app.test_client()
    r = cliente.post("/login", data={"correo": "consultor@isoguia.local", "password": "Consultor2026", "recordar": "1"})
    assert r.status_code == 302
    assert cliente.get_cookie("remember_token") is not None
    r = cliente.post("/logout")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    assert cliente.get_cookie("remember_token") is None
    r = cliente.get("/login")
    assert r.status_code == 200 and "Sesión cerrada" in r.get_data(as_text=True)
    assert cliente.get("/").status_code == 302          # ya no entra solo


def test_login_no_muestra_credenciales_de_prueba(app):
    html = app.test_client().get("/login").get_data(as_text=True)
    assert "Consultor2026" not in html and "Docente2026" not in html


def test_nombre_e_iniciales_del_usuario_en_la_cabecera(app, admin):
    from app.presentacion.filtros import iniciales, partes_nombre
    assert partes_nombre("Docente evaluador (Ing. Diego Gamboa)") == ("Ing. Diego Gamboa", "Docente evaluador")
    assert partes_nombre("Evaluadora de prueba") == ("Evaluadora de prueba", "")
    assert iniciales("Docente evaluador (Ing. Diego Gamboa)") == "DG"
    assert iniciales("Evaluadora de prueba") == "EP"
    html = admin.get("/").get_data(as_text=True)
    assert 'class="perfil__avatar"' in html and 'class="btn-salir"' in html
