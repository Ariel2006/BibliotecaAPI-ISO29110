"""Pruebas del contenido cargado y de la importación/exportación (RF-01, RF-02, RF-04, sección 5).

Casos CC-01 a CC-10.
"""
import json

import pytest

from app.datos.modelos import Familia, ItemVerificacion, Norma
from app.negocio import importador

from .conftest import CONTENIDO_29110, EJEMPLO_25010

PARTES_TABLA_6 = {
    "29110-1-1", "29110-1-2", "29110-2-1", "29110-3-1", "29110-3-2", "29110-4-1", "29110-5-1-1",
    "29110-5-1-2", "29110-5-1-3", "29110-5-1-4", "29110-5-3", "29110-5-4", "29110-5-6-1", "29110-5-6-2",
}


def test_cc01_estan_todas_las_partes_de_la_tabla_6(app):
    codigos = {n.codigo for n in Norma.query.all()}
    assert PARTES_TABLA_6 <= codigos


def test_cc02_cada_ficha_tiene_los_campos_del_modulo_m2(app):
    for n in Norma.query.all():
        for campo in ("codigo", "designacion", "titulo", "edicion", "proposito", "introduccion", "audiencia",
                      "perfiles_relacionados", "fuentes"):
            assert getattr(n, campo), f"{n.codigo} sin {campo}"
        assert "(" in n.introduccion and ")" in n.introduccion, f"{n.codigo}: la introducción debe citar la fuente"


def test_cc03_cada_norma_tiene_enlace_oficial_y_tipo_de_acceso(app):
    for n in Norma.query.all():
        assert n.enlace_oficial.startswith("https://www.iso.org/standard/")
        assert n.tipo_acceso in importador.TIPOS_ACCESO
        assert n.enlace_verificado is not None


def test_cc04_minimo_cinco_items_por_norma(app):
    for n in Norma.query.all():
        assert n.total_items >= 5, f"{n.codigo} tiene {n.total_items} ítems"


def test_cc05_perfil_basico_completo_con_items_de_la_tabla_7(app):
    basico = Norma.query.filter_by(codigo="29110-5-1-2").one()
    apartados = [a.codigo for a in basico.apartados]
    assert apartados == ["GP.1", "GP.2", "GP.3", "GP.4", "IS.1", "IS.2", "IS.3", "IS.4", "IS.5", "IS.6"]
    assert basico.total_items == 67
    base = [i for i in basico.items if i.enunciado.startswith("★")]
    assert len(base) >= 13  # 13 ítems mínimos de la Tabla 7
    assert {i.apartado.codigo for i in base} == set(apartados)


def test_cc06_recargar_el_contenido_es_idempotente(app):
    antes = ItemVerificacion.query.count()
    res = importador.cargar(importador.leer_ruta(CONTENIDO_29110))
    assert res.creadas == 0 and res.actualizadas == 14
    assert ItemVerificacion.query.count() == antes


def test_cc07_exportar_e_importar_conserva_el_contenido(app):
    familia = Familia.query.filter_by(codigo="ISO/IEC 29110").one()
    texto = importador.exportar_texto(familia, "json")
    datos = json.loads(texto)
    assert len(datos["normas"]) == 14
    res = importador.cargar(datos)
    assert res.creadas == 0
    assert importador.exportar(familia)["normas"][7]["codigo"] == "29110-5-1-2"


def test_cc08_otra_familia_se_agrega_sin_modificar_el_codigo(app):
    res = importador.cargar(importador.leer_ruta(EJEMPLO_25010))
    assert res.creadas == 1
    assert Familia.query.count() == 2
    nueva = Familia.query.filter_by(codigo="ISO/IEC 25010").one()
    assert nueva.normas[0].total_items == 9


@pytest.mark.parametrize("datos,mensaje", [
    ({}, "familia"),
    ({"familia": {"codigo": "X", "nombre": "X"}, "normas": []}, "al menos una norma"),
    ({"familia": {"codigo": "X", "nombre": "X"},
      "normas": [{"codigo": "A", "designacion": "A", "titulo": "A", "tipo_acceso": "robado"}]}, "tipo_acceso"),
    ({"familia": {"codigo": "X", "nombre": "X"},
      "normas": [{"codigo": "A", "designacion": "A", "titulo": "A", "relacionadas": ["B"]}]}, "no existe"),
    ({"familia": {"codigo": "X", "nombre": "X"},
      "normas": [{"codigo": "A", "designacion": "A", "titulo": "A", "enlace_oficial": "ftp://x"}]}, "http"),
])
def test_cc09_validacion_rechaza_contenido_incorrecto(app, datos, mensaje):
    with pytest.raises(importador.ErrorImportacion) as error:
        importador.cargar(datos)
    assert any(mensaje in e for e in error.value.errores)


def test_cc10_yaml_mal_formado(app):
    with pytest.raises(importador.ErrorImportacion):
        importador.leer_texto("familia: [sin cerrar", "malo.yaml")
