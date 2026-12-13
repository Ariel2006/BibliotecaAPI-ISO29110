"""Pruebas unitarias del cálculo del porcentaje y del estado (sección 4.5, Tabla 4).

Casos CP-01 a CP-16 del plan de pruebas.
"""
import pytest

from app.negocio import cumplimiento as cm
from app.negocio.cumplimiento import Conteo


def test_cp01_formula_basica():
    # (C + 0,5P) / (T - NA) * 100 = (6 + 1) / (10 - 2) * 100 = 87,5
    assert cm.porcentaje(Conteo(total=10, c=6, p=2, nc=0, na=2)) == pytest.approx(87.5)


def test_cp02_no_aplica_no_cuenta_en_el_denominador():
    con_na = Conteo(total=10, c=4, na=2)
    assert cm.porcentaje(con_na) == pytest.approx(50.0)  # 4 / 8


def test_cp03_parciales_valen_la_mitad():
    assert cm.porcentaje(Conteo(total=4, p=4)) == pytest.approx(50.0)


def test_cp04_items_sin_evaluar_cuentan_en_T():
    # 3 de 10 cumplen y 7 sin evaluar -> 30 %
    assert cm.porcentaje(Conteo(total=10, c=3)) == pytest.approx(30.0)


def test_cp05_sin_items_evaluados_es_no_iniciado():
    conteo = Conteo(total=67)
    assert cm.estado(conteo) == cm.NO_INICIADO
    assert cm.porcentaje(conteo) == 0.0


def test_cp06_todo_no_cumple_es_en_inicio_porque_ya_se_reviso():
    conteo = Conteo(total=5, nc=5)
    assert cm.porcentaje(conteo) == 0.0
    assert cm.estado(conteo) == cm.EN_INICIO


@pytest.mark.parametrize("c,p,total,esperado", [
    (1, 0, 100, cm.EN_INICIO),        # 1 %
    (39, 0, 100, cm.EN_INICIO),       # 39 %
    (79, 1, 200, cm.EN_INICIO),       # 39,75 % (no se redondea a 40)
    (40, 0, 100, cm.EN_PROGRESO),     # 40 %
    (79, 0, 100, cm.EN_PROGRESO),     # 79 %
    (159, 1, 200, cm.EN_PROGRESO),    # 79,75 %
    (80, 0, 100, cm.CASI_CONFORME),   # 80 %
    (99, 0, 100, cm.CASI_CONFORME),   # 99 %
    (199, 1, 200, cm.CASI_CONFORME),  # 99,75 % (no es Conforme)
    (100, 0, 100, cm.CONFORME),       # 100 %
])
def test_cp07_umbrales_de_la_tabla_4(c, p, total, esperado):
    assert cm.estado(Conteo(total=total, c=c, p=p, nc=total - c - p)) == esperado


def test_cp08_conforme_con_no_aplica():
    conteo = Conteo(total=10, c=8, na=2)
    assert cm.porcentaje(conteo) == pytest.approx(100.0)
    assert cm.estado(conteo) == cm.CONFORME


def test_cp09_todo_no_aplica_no_divide_por_cero():
    conteo = Conteo(total=4, na=4)
    assert cm.porcentaje(conteo) is None
    assert cm.estado(conteo) == cm.NO_APLICABLE
    assert cm.resultado(conteo)["porcentaje_texto"] == "—"


def test_cp10_contar_normaliza_valores_y_ignora_vacios():
    conteo = cm.contar(["c", "P", " nc ", "NA", None, ""], total=8)
    assert (conteo.c, conteo.p, conteo.nc, conteo.na, conteo.sin_evaluar) == (1, 1, 1, 1, 4)


def test_cp11_valor_invalido_lanza_error():
    with pytest.raises(cm.ValorInvalido):
        cm.normalizar_valor("SI")


def test_cp12_conteo_inconsistente_lanza_error():
    with pytest.raises(ValueError):
        Conteo(total=2, c=3)
    with pytest.raises(ValueError):
        Conteo(total=-1)


def test_cp13_suma_de_conteos_para_la_organizacion():
    total = Conteo(total=10, c=10) + Conteo(total=10, nc=10)
    assert total.total == 20 and cm.porcentaje(total) == pytest.approx(50.0)


def test_cp14_formato_espanol_del_porcentaje():
    assert cm.formatear_porcentaje(82.307) == "82,3 %"
    assert cm.formatear_porcentaje(100.0) == "100 %"
    assert cm.formatear_porcentaje(None) == "—"


def test_cp15_resultado_incluye_interpretacion_y_color():
    r = cm.resultado(Conteo(total=10, c=5))
    assert r["estado"] == cm.EN_PROGRESO
    assert r["interpretacion"] == cm.INTERPRETACION[cm.EN_PROGRESO]
    assert r["color_estado"].startswith("#")


def test_cp16_caso_de_la_demo_perfil_basico():
    # 67 ítems: C=49, P=9, NC=7, NA=2 -> 53,5 / 65 = 82,31 % -> Casi conforme
    conteo = Conteo(total=67, c=49, p=9, nc=7, na=2)
    assert cm.porcentaje(conteo) == pytest.approx(82.3077, rel=1e-4)
    assert cm.estado(conteo) == cm.CASI_CONFORME
