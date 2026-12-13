"""Pruebas de integración del flujo de evaluación (RF-05 a RF-12, RF-14, RNF-01, RNF-02, RNF-04).

Casos EV-01 a EV-12.
"""
import io
import time

import pytest

from app.datos import repositorios as repo
from app.datos.modelos import Evaluacion, Evidencia, Norma, Organizacion, Respuesta
from app.negocio import evaluaciones as ev


@pytest.fixture()
def org(app, evaluador):
    r = evaluador.post("/organizaciones", data={"nombre": "VSE de prueba", "numero_personas": "6",
                                                "perfil_objetivo": "Básico"})
    assert r.status_code == 302
    return Organizacion.query.filter_by(nombre="VSE de prueba").one()


@pytest.fixture()
def basico(app):
    return Norma.query.filter_by(codigo="29110-5-1-2").one()


def _guardar(cliente, evaluacion, item, **datos):
    return cliente.post(f"/evaluaciones/{evaluacion.id}/items/{item.id}", json=datos)


def test_ev01_registrar_organizacion_valida_datos(evaluador):
    r = evaluador.post("/organizaciones", data={"nombre": "AB", "numero_personas": "0"})
    assert "al menos 3 caracteres" in r.get_data(as_text=True)
    assert Organizacion.query.count() == 0


def test_ev02_desde_la_ficha_se_llega_a_la_lista_en_un_clic(evaluador, org, basico):
    ficha = evaluador.get(f"/biblioteca/norma/{basico.id}").get_data(as_text=True)
    enlace = f"/evaluar/{basico.id}?org={org.id}"
    assert enlace in ficha                                  # clic 1: «Evaluar esta norma»
    lista = evaluador.get(enlace)
    assert lista.status_code == 200
    assert 'name="valor" value="C"' in lista.get_data(as_text=True)  # clic 2: marcar «Cumple»
    assert repo.evaluacion_abierta(org.id, basico.id) is not None


def test_ev03_marcar_item_actualiza_porcentaje_y_estado(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    items = basico.items
    r = _guardar(evaluador, evaluacion, items[0], valor="C")
    datos = r.get_json()
    assert datos["ok"] and datos["valor"] == "C"
    assert datos["conteo"]["C"] == 1 and datos["conteo"]["total"] == 67
    assert datos["porcentaje"] == pytest.approx(100 / 67, abs=0.01)
    for item in items[1:]:
        _guardar(evaluador, evaluacion, item, valor="C")
    assert _guardar(evaluador, evaluacion, items[-1], valor="C").get_json()["estado"] == "Conforme"


def test_ev04_valor_invalido_y_item_de_otra_norma(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    assert _guardar(evaluador, evaluacion, basico.items[0], valor="QUIZAS").status_code == 400
    otra = Norma.query.filter_by(codigo="29110-1-1").one()
    assert _guardar(evaluador, evaluacion, otra.items[0], valor="C").status_code == 400


def test_ev05_observacion_responsable_fecha_y_accion_de_mejora(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    item = basico.items[3]
    _guardar(evaluador, evaluacion, item, valor="NC", observacion="Sin estimaciones",
             responsable="Gestor", fecha="2026-12-01", accion_mejora="Estimar tareas")
    r = Respuesta.query.filter_by(evaluacion_id=evaluacion.id, item_id=item.id).one()
    assert (r.valor, r.responsable, r.fecha.isoformat()) == ("NC", "Gestor", "2026-12-01")
    brechas = ev.resumen_evaluacion(evaluacion)["brechas"]
    assert [b["item"].codigo for b in brechas] == [item.codigo]
    assert brechas[0]["respuesta"].accion_mejora == "Estimar tareas"


def test_ev06_porcentaje_por_proceso(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    for item in basico.items:
        if item.apartado.proceso.startswith("Gestión"):
            _guardar(evaluador, evaluacion, item, valor="C")
    procesos = {p["nombre"]: p for p in ev.resumen_evaluacion(evaluacion)["por_proceso"]}
    assert procesos["Gestión del Proyecto (GP)"]["porcentaje"] == 100
    assert procesos["Implementación de Software (IS)"]["estado"] == "No iniciado"


def test_ev07_evidencias_enlace_y_archivo(evaluador, org, basico, app):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    item = basico.items[0]
    url = f"/evaluaciones/{evaluacion.id}/items/{item.id}/evidencias"
    evaluador.post(url, data={"tipo": "enlace", "url": "https://github.com/equipo/repo", "descripcion": "Repo"})
    evaluador.post(url, data={"tipo": "archivo", "descripcion": "Plan",
                              "archivo": (io.BytesIO(b"%PDF-1.4 plan"), "plan.pdf")},
                   content_type="multipart/form-data")
    evaluador.post(url, data={"tipo": "archivo", "archivo": (io.BytesIO(b"MZ"), "virus.exe")},
                   content_type="multipart/form-data")
    evaluador.post(url, data={"tipo": "enlace", "url": "javascript:alert(1)"})
    evidencias = Evidencia.query.all()
    assert sorted(e.tipo for e in evidencias) == ["archivo", "enlace"]
    archivo = next(e for e in evidencias if e.tipo == "archivo")
    descarga = evaluador.get(f"/evidencias/{archivo.id}")
    assert descarga.status_code == 200 and descarga.data.startswith(b"%PDF")


def test_ev08_cerrar_guarda_historial_y_bloquea_edicion(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    _guardar(evaluador, evaluacion, basico.items[0], valor="C")
    evaluador.post(f"/evaluaciones/{evaluacion.id}/cerrar")
    assert evaluacion.estado_registro == "cerrada" and evaluacion.porcentaje > 0
    assert _guardar(evaluador, evaluacion, basico.items[1], valor="C").status_code == 400


def test_ev09_nueva_evaluacion_copia_respuestas_y_crea_historial(evaluador, org, basico):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    primera = repo.evaluacion_abierta(org.id, basico.id)
    _guardar(evaluador, primera, basico.items[0], valor="P")
    evaluador.post("/evaluaciones/nueva", data={"org_id": org.id, "norma_id": basico.id, "copiar": "1"})
    historial = repo.evaluaciones_de(org.id, basico.id)
    assert len(historial) == 2 and not historial[0].abierta and historial[1].abierta
    copia = Respuesta.query.filter_by(evaluacion_id=historial[1].id, item_id=basico.items[0].id).one()
    assert copia.valor == "P"
    assert len(ev.serie_historial(org.id, basico.id)) == 2


def test_ev10_resumen_de_la_organizacion_agrega_todas_las_normas(evaluador, org, basico):
    vg = Norma.query.filter_by(codigo="29110-1-1").one()
    for norma, valor in ((basico, "C"), (vg, "NC")):
        evaluador.get(f"/evaluar/{norma.id}?org={org.id}")
        evaluacion = repo.evaluacion_abierta(org.id, norma.id)
        for item in norma.items:
            _guardar(evaluador, evaluacion, item, valor=valor)
    resumen = ev.resumen_organizacion(org)
    esperado = 67 / (67 + vg.total_items) * 100
    assert resumen["global"]["porcentaje"] == pytest.approx(esperado, abs=0.01)
    assert resumen["normas_conformes"] == 1


def test_ev11_persistencia_entre_sesiones(app, org, basico, evaluador):
    evaluador.get(f"/evaluar/{basico.id}?org={org.id}")
    evaluacion = repo.evaluacion_abierta(org.id, basico.id)
    _guardar(evaluador, evaluacion, basico.items[0], valor="C")
    norma_id, org_id = basico.id, org.id
    from app.extensiones import db
    db.session.expire_all()  # descarta lo que hay en memoria: todo se vuelve a leer de la base de datos
    otra = app.test_client()  # otra sesión de navegador, otro usuario
    otra.post("/login", data={"correo": "consultor@isoguia.local", "password": "Consultor2026"})
    html = otra.get(f"/evaluar/{norma_id}?org={org_id}").get_data(as_text=True)
    assert "1,5 %" in html  # 1/67 = 1,49 %
    assert Evaluacion.query.count() == 1


def test_ev12_rendimiento_ficha_y_lista_bajo_dos_segundos(evaluador, org, basico):
    for ruta in (f"/biblioteca/norma/{basico.id}", f"/evaluar/{basico.id}?org={org.id}"):
        inicio = time.perf_counter()
        assert evaluador.get(ruta).status_code == 200
        assert time.perf_counter() - inicio < 2.0, ruta
