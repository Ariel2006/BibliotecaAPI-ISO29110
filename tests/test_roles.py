"""Cada rol ve solo lo que puede hacer (RF-15, RNF-03).

Matriz probada:
- Administrador: contenido, usuarios, depuración de organizaciones/proyectos, tablero y reportes. No evalúa.
- Evaluador: verificación (M4), SoftQuality (M8), tablero y reportes. No administra.
- Consultor: biblioteca, tablero, estado de calidad y reportes. No modifica nada.
"""
import pytest
from flask import g

from app.datos.modelos import Organizacion
from app.negocio import demo, demo_softquality, seguridad


@pytest.fixture()
def datos(app):
    demo.cargar_demo()
    proyecto = demo_softquality.cargar_demo_softquality()
    org = Organizacion.query.first()
    norma = org.evaluaciones[0].norma
    return {"org": org, "norma": norma, "proyecto": proyecto, "evaluacion": org.evaluaciones[-1]}


def _como(cliente):
    """Varios clientes en la misma prueba comparten el contexto de la app: se descarta el
    usuario que Flask-Login dejó en caché para que cada petición use su propia sesión."""
    g.pop("_login_user", None)
    return cliente


CUENTAS = {"administrador": ("admin@isoguia.local", "Admin2026"),
           "evaluador": ("evaluador@isoguia.local", "Evaluador2026"),
           "consultor": ("consultor@isoguia.local", "Consultor2026")}


def _entrar(app, rol):
    cliente = app.test_client()
    correo, clave = CUENTAS[rol]
    _como(cliente).post("/login", data={"correo": correo, "password": clave})
    return cliente


def _menu(cliente):
    html = cliente.get("/").get_data(as_text=True)
    inicio, fin = html.index('<nav class="menu"'), html.index("</nav>", html.index('<nav class="menu"'))
    return html, html[inicio:fin]


# --- Menú e inicio ----------------------------------------------------------------------

def test_ro01_menu_del_administrador(datos, admin):
    html, menu = _menu(admin)
    assert "M7 Administración" in menu
    assert "M4 Verificación" not in menu and "M8 SoftQuality" not in menu
    assert "Su rol: Administrador" in html and "Usuarios por rol" in html
    assert "Evaluaciones en curso" not in html


def test_ro02_menu_del_evaluador(datos, evaluador):
    html, menu = _menu(evaluador)
    assert "M4 Verificación" in menu and "M8 SoftQuality" in menu
    assert "M7 Administración" not in menu
    assert "Su rol: Evaluador" in html and "Evaluaciones en curso" in html
    assert "Usuarios por rol" not in html


def test_ro03_menu_del_consultor(datos, consultor):
    html, menu = _menu(consultor)
    assert "M8 SoftQuality" in menu
    assert "M4 Verificación" not in menu and "M7 Administración" not in menu
    assert "Su rol: Consultor" in html and "Estado de las organizaciones" in html
    assert "/evaluar/" not in html and "Registrar una organización" not in html


def test_ro04_cada_inicio_lista_lo_que_puede_y_no_puede(app, datos):
    for rol in CUENTAS:
        cliente = _entrar(app, rol)
        html = _como(cliente).get("/").get_data(as_text=True)
        assert f"Su rol: {seguridad.PERFILES_ROL[rol]['nombre']}" in html
        perfil = seguridad.perfil_rol(rol)
        for permiso in perfil["puede"] + perfil["no_puede"]:
            texto = permiso["texto"].replace("«", "&laquo;").replace("»", "&raquo;")
            assert permiso["texto"] in html or texto in html, (rol, permiso["texto"])


# --- Accesos por URL (aunque se escriba la dirección a mano) ------------------------------

def test_ro05_administrador_no_evalua(datos, admin):
    org, norma, ev = datos["org"], datos["norma"], datos["evaluacion"]
    assert admin.get("/organizaciones").status_code == 403
    assert admin.get(f"/evaluar/{norma.id}?org={org.id}").status_code == 403
    item = norma.apartados[0].items[0]
    assert admin.post(f"/evaluaciones/{ev.id}/items/{item.id}", data={"valor": "C"}).status_code == 403
    assert admin.get("/softquality/").status_code == 403
    # Supervisa: tablero y reportes sí
    assert admin.get(f"/tablero/organizacion/{org.id}").status_code == 200
    assert admin.get("/reportes/").status_code == 200


def test_ro06_administrador_depura_desde_administracion(datos, admin):
    html = admin.get("/admin/").get_data(as_text=True)
    assert "Organizaciones registradas" in html and "Proyectos de SoftQuality" in html
    r = admin.post(f"/softquality/proyectos/{datos['proyecto'].id}/eliminar")
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin/#proyectos")
    r = admin.post(f"/organizaciones/{datos['org'].id}/eliminar")
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin/#organizaciones")


def test_ro07_evaluador_no_administra_ni_elimina(datos, evaluador):
    assert evaluador.get("/admin/").status_code == 403
    assert evaluador.post(f"/organizaciones/{datos['org'].id}/eliminar").status_code == 403
    assert evaluador.post(f"/softquality/proyectos/{datos['proyecto'].id}/eliminar").status_code == 403
    assert evaluador.get(f"/evaluar/{datos['norma'].id}?org={datos['org'].id}").status_code == 200


def test_ro08_consultor_solo_consulta(datos, consultor):
    org, norma = datos["org"], datos["norma"]
    assert consultor.get("/organizaciones").status_code == 403
    assert consultor.get(f"/evaluar/{norma.id}?org={org.id}").status_code == 403
    tablero = consultor.get(f"/tablero/organizacion/{org.id}").get_data(as_text=True)
    assert "/evaluar/" not in tablero and "Ver detalle" in tablero
    detalle = consultor.get(f"/tablero/organizacion/{org.id}/norma/{norma.id}").get_data(as_text=True)
    assert "/evaluar/" not in detalle and "PDF de la lista completa" in detalle
    ficha = consultor.get(f"/biblioteca/norma/{norma.id}").get_data(as_text=True)
    assert "Evaluar esta norma" not in ficha and "Ver cumplimiento" in ficha


def test_ro09_reportes_para_todos_los_roles(app, datos):
    for rol in CUENTAS:
        cliente = _entrar(app, rol)
        html = _como(cliente).get("/reportes/").get_data(as_text=True)
        assert "Calidad de los proyectos" in html
        assert _como(cliente).get(f"/softquality/proyectos/{datos['proyecto'].id}/informe.pdf").status_code == 200


def test_ro10_perfil_explica_el_rol(datos, consultor):
    html = consultor.get("/perfil").get_data(as_text=True)
    assert "Qué hace su rol" in html and "Registrar, modificar ni eliminar información." in html


def test_ro11_sin_softquality_no_se_menciona(app, evaluador):
    app.config["SOFTQUALITY_ACTIVO"] = False
    html, menu = _menu(evaluador)
    assert "SoftQuality" not in menu and "SoftQuality" not in html
    assert all(not p.get("sq") for p in seguridad.perfil_rol("evaluador", False)["puede"])


def test_ro12_error_403_indica_el_rol(datos, consultor):
    html = consultor.get("/organizaciones").get_data(as_text=True)
    assert "Ingresó como consultor" in html
