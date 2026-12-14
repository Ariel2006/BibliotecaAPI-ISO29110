"""Pruebas de la biblioteca (M1–M3), el tablero (M5), los reportes (M6) y la administración (M7).

Casos BR-01 a BR-10.
"""
import io

from openpyxl import load_workbook

from app.datos.modelos import Familia, Norma
from app.negocio import biblioteca as bib
from app.negocio import demo


def test_br01_indice_agrupa_por_tipo_de_documento(admin):
    html = admin.get("/biblioteca/").get_data(as_text=True)
    for grupo in ("Visión general", "Perfiles", "Evaluación y certificación", "Guías de gestión e ingeniería"):
        assert grupo in html


def test_br02_busqueda_sin_tildes_ni_mayusculas(app):
    res = bib.buscar("CERTIFICACION")
    assert any(r["norma"].codigo == "29110-3-2" for r in res["normas"])
    res = bib.buscar("plan proyecto")
    assert res["items_total"] > 0


def test_br03_mapa_tiene_un_nodo_por_norma_y_enlaza_a_la_ficha(app, admin):
    familia = Familia.query.first()
    mapa = bib.mapa(familia)
    assert len(mapa["nodos"]) == 14 and len(mapa["columnas"]) == 4
    html = admin.get("/biblioteca/mapa").get_data(as_text=True)
    norma = Norma.query.filter_by(codigo="29110-4-1").one()
    assert f'/biblioteca/norma/{norma.id}' in html


def test_br04_ficha_con_boton_de_descarga_y_tipo_de_acceso(admin):
    norma = Norma.query.filter_by(codigo="29110-4-1").one()
    html = admin.get(f"/biblioteca/norma/{norma.id}").get_data(as_text=True)
    assert "Descargar o consultar norma" in html
    assert norma.enlace_oficial in html
    assert 'rel="noopener noreferrer"' in html
    assert "De pago (catálogo ISO)" in html


def test_br05_navegacion_por_capitulos(app):
    familia = Familia.query.first()
    primera = Norma.query.filter_by(codigo="29110-1-1").one()
    anterior, siguiente = bib.vecinos(familia, primera)
    assert anterior is None and siguiente.codigo == "29110-1-2"


def test_br06_reporte_pdf_de_la_organizacion(app, admin):
    demo.cargar_demo()
    from app.datos.modelos import Organizacion
    org = Organizacion.query.filter(Organizacion.nombre.like("DevAndina%")).one()
    r = admin.get(f"/reportes/organizacion/{org.id}.pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    assert r.data.startswith(b"%PDF") and len(r.data) > 5000
    assert "attachment" in r.headers["Content-Disposition"]


def test_br07_reporte_xlsx_con_formula_de_cumplimiento(app, admin):
    demo.cargar_demo()
    from app.datos.modelos import Organizacion
    org = Organizacion.query.filter(Organizacion.nombre.like("DevAndina%")).one()
    r = admin.get(f"/reportes/organizacion/{org.id}.xlsx")
    libro = load_workbook(io.BytesIO(r.data))
    assert {"Resumen", "Brechas", "29110-5-1-2"} <= set(libro.sheetnames)
    hoja = libro["Resumen"]
    assert hoja["I11"].value.startswith("=IF(") and "0.5*E11" in hoja["I11"].value
    assert "Responsable del reporte" in [c.value for c in hoja["A"]]


def test_br08_tablero_muestra_historial_y_brechas(app, admin):
    demo.cargar_demo()
    from app.datos.modelos import Organizacion
    org = Organizacion.query.filter(Organizacion.nombre.like("DevAndina%")).one()
    basico = Norma.query.filter_by(codigo="29110-5-1-2").one()
    html = admin.get(f"/tablero/organizacion/{org.id}/norma/{basico.id}").get_data(as_text=True)
    assert "Evolución en el tiempo" in html and "Brechas pendientes" in html
    assert html.count("data-grafico=") == 2


def test_br09_admin_crea_norma_apartado_e_item(admin):
    familia = Familia.query.first()
    r = admin.post(f"/admin/familias/{familia.id}/normas/nueva", data={
        "codigo": "29110-9-9", "designacion": "ISO/IEC 29110-9-9:2030", "titulo": "Parte de prueba",
        "tipo_acceso": "institucional", "enlace_oficial": "https://biblioteca.espe.edu.ec/"})
    assert r.status_code == 302
    norma = Norma.query.filter_by(codigo="29110-9-9").one()
    admin.post(f"/admin/normas/{norma.id}/apartados/nuevo", data={"codigo": "X.1", "nombre": "Apartado X"})
    apartado = norma.apartados[0]
    admin.post(f"/admin/apartados/{apartado.id}/items/nuevo", data={"codigo": "X.1.1", "enunciado": "Ítem de prueba"})
    assert norma.total_items == 1
    r = admin.post(f"/admin/normas/{norma.id}/eliminar")
    assert Norma.query.filter_by(codigo="29110-9-9").first() is None


def test_br10_importar_archivo_desde_administracion(admin):
    from .conftest import EJEMPLO_25010
    datos = {"archivo": (io.BytesIO(EJEMPLO_25010.read_bytes()), "iso25010.yaml")}
    r = admin.post("/admin/importar", data=datos, content_type="multipart/form-data")
    assert r.status_code == 302
    assert Familia.query.filter_by(codigo="ISO/IEC 25010").one().normas[0].total_items == 9


def test_inicio_muestra_total_de_items(app, consultor):
    """La tarjeta «Ítems de verificación» debe mostrar un número (no el método dict.items)."""
    html = consultor.get("/").get_data(as_text=True)
    assert "built-in method" not in html
    from app.datos.modelos import Norma
    total = sum(n.total_items for n in Norma.query.all())
    assert f'<div class="kpi__valor">{total}</div><div class="kpi__etiqueta">Ítems de verificación' in html
