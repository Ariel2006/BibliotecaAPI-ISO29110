"""Pruebas del módulo M8 SoftQuality (gestión de calidad de proyectos)."""
import io
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from app.datos.modelos import Evidencia, Organizacion, Respuesta
from app.datos.softquality import CasoPrueba, Defecto, EvidenciaCalidad, Proyecto, Requisito, Tarea
from app.negocio import demo, demo_softquality
from app.negocio import softquality as sq


@pytest.fixture()
def org(db):
    o = Organizacion(nombre="VSE de prueba", numero_personas=5)
    db.session.add(o)
    db.session.commit()
    return o


@pytest.fixture()
def proyecto(org):
    return sq.guardar_proyecto({"nombre": "Proyecto de prueba", "estado": "En ejecución",
                                "fecha_inicio": "2026-11-01", "fecha_fin_plan": "2026-12-31"}, org)


@pytest.fixture()
def demo_sq(app):
    demo.cargar_demo()
    return demo_softquality.cargar_demo_softquality()


# --- Reglas de negocio ---------------------------------------------------------------

def test_codigos_secuenciales():
    assert sq.siguiente_codigo("T", []) == "T-001"
    assert sq.siguiente_codigo("RF", ["RF-01", "RF-07", "RNF-09"], 2) == "RF-08"
    assert sq.siguiente_codigo("CP", ["CP-009", "otro"]) == "CP-010"


def test_codigos_por_tipo_de_requisito(proyecto):
    r1 = sq.guardar_requisito({"titulo": "Registrar socios", "tipo": "funcional"}, proyecto)
    r2 = sq.guardar_requisito({"titulo": "Responder en 2 s", "tipo": "no_funcional"}, proyecto)
    r3 = sq.guardar_requisito({"titulo": "Iniciar sesión", "tipo": "funcional"}, proyecto)
    assert (r1.codigo, r2.codigo, r3.codigo) == ("RF-01", "RNF-01", "RF-02")
    assert proyecto.codigo == "PRY-001"


def test_validaciones_de_proyecto(org):
    with pytest.raises(sq.ErrorCalidad):
        sq.guardar_proyecto({"nombre": "ab"}, org)
    with pytest.raises(sq.ErrorCalidad):
        sq.guardar_proyecto({"nombre": "Fechas al revés", "fecha_inicio": "2026-12-10",
                             "fecha_fin_plan": "2026-12-01"}, org)
    with pytest.raises(sq.ErrorCalidad):
        sq.guardar_proyecto({"nombre": "Sin organización"}, None)


def test_puerta_de_calidad_para_verificar_requisito(db, proyecto):
    req = sq.guardar_requisito({"titulo": "Simular crédito"}, proyecto)
    with pytest.raises(sq.ErrorCalidad, match="no tiene casos"):
        sq.guardar_requisito({"titulo": "Simular crédito", "estado": "Verificado"}, proyecto, req)
    db.session.rollback()
    caso = sq.guardar_caso({"titulo": "Calcular cuota", "requisito_id": str(req.id),
                            "resultado_esperado": "Cuota correcta"}, proyecto)
    with pytest.raises(sq.ErrorCalidad, match="no es «Aprobado»"):
        sq.guardar_requisito({"titulo": "Simular crédito", "estado": "Verificado"}, proyecto, req)
    db.session.rollback()
    sq.registrar_ejecucion(caso, {"resultado": "Aprobado"})
    req = sq.guardar_requisito({"titulo": "Simular crédito", "estado": "Verificado"}, proyecto, req)
    assert req.estado == "Verificado"
    assert sq.estado_verificacion(req) == "Aprobado"


def test_ejecucion_fallida_crea_defecto_y_revierte_verificacion(proyecto):
    req = sq.guardar_requisito({"titulo": "Bloquear cuenta"}, proyecto)
    caso = sq.guardar_caso({"titulo": "Quinto intento", "requisito_id": req.id}, proyecto)
    sq.registrar_ejecucion(caso, {"resultado": "Aprobado"})
    sq.guardar_requisito({"titulo": "Bloquear cuenta", "estado": "Verificado"}, proyecto, req)
    ejecucion, defecto = sq.registrar_ejecucion(caso, {"resultado": "Fallido", "resultado_obtenido": "No bloquea",
                                                       "crear_defecto": "1", "severidad": "Alta"})
    assert ejecucion.resultado == "Fallido"
    assert defecto.codigo == "DEF-001" and defecto.estado == "Abierto" and defecto.requisito is req
    assert req.estado == "Implementado"          # la verificación anterior deja de valer
    assert caso.ultimo_resultado == "Fallido"
    assert sq.estado_verificacion(req) == "Con fallas"


def test_ejecucion_valida_datos(proyecto):
    caso = sq.guardar_caso({"titulo": "Caso sin requisito"}, proyecto)
    with pytest.raises(sq.ErrorCalidad, match="resultado obtenido"):
        sq.registrar_ejecucion(caso, {"resultado": "Fallido"})
    with pytest.raises(sq.ErrorCalidad, match="futuro"):
        sq.registrar_ejecucion(caso, {"resultado": "Aprobado",
                                      "fecha": (date.today() + timedelta(days=2)).isoformat()})
    with pytest.raises(sq.ErrorCalidad):
        sq.registrar_ejecucion(caso, {"resultado": "Excelente"})


def test_cierre_de_defecto_exige_solucion(proyecto):
    d = sq.guardar_defecto({"titulo": "Error de redondeo", "severidad": "Alta"}, proyecto)
    assert d.abierto and d.fecha_cierre is None
    with pytest.raises(sq.ErrorCalidad, match="solución"):
        sq.guardar_defecto({"titulo": "Error de redondeo", "estado": "Cerrado"}, proyecto, d)
    d = sq.guardar_defecto({"titulo": "Error de redondeo", "estado": "Cerrado", "solucion": "Se redondea a 2 decimales"},
                           proyecto, d)
    assert not d.abierto and d.fecha_cierre == date.today()
    d = sq.guardar_defecto({"titulo": "Error de redondeo", "estado": "Abierto"}, proyecto, d)
    assert d.fecha_cierre is None


def test_tareas_fechas_y_actividad(proyecto):
    t = sq.guardar_tarea({"titulo": "Plan del proyecto", "actividad": "GP.1", "estado": "Completada",
                          "horas_estimadas": "4,5"}, proyecto)
    assert t.fecha_fin == date.today() and t.horas_estimadas == 4.5
    with pytest.raises(sq.ErrorCalidad, match="Perfil Básico"):
        sq.guardar_tarea({"titulo": "Actividad inventada", "actividad": "XX.9"}, proyecto)
    vieja = sq.guardar_tarea({"titulo": "Tarea vencida", "fecha_inicio": "2026-01-01",
                              "fecha_limite": "2026-01-05"}, proyecto)
    assert vieja.atrasada
    sq.cambiar_estado_tarea(vieja, "Completada")
    assert not vieja.atrasada and vieja.fecha_fin is not None


def test_referencias_de_otro_proyecto_se_rechazan(org, proyecto):
    otro = sq.guardar_proyecto({"nombre": "Otro proyecto"}, org)
    req_otro = sq.guardar_requisito({"titulo": "Requisito ajeno"}, otro)
    assert otro.codigo == "PRY-002"
    with pytest.raises(sq.ErrorCalidad, match="no pertenece"):
        sq.guardar_caso({"titulo": "Caso", "requisito_id": req_otro.id}, proyecto)


def test_proyecto_cerrado_es_de_solo_lectura(org, proyecto):
    sq.guardar_proyecto({"nombre": proyecto.nombre, "estado": "Cerrado"}, org, proyecto=proyecto)
    assert proyecto.fecha_fin_real == date.today()
    with pytest.raises(sq.ErrorCalidad, match="cerrado"):
        sq.guardar_requisito({"titulo": "Nuevo"}, proyecto)


def test_estado_listo_para_entregar(proyecto):
    assert sq.metricas(proyecto)["estado_calidad"] == "Sin datos"
    req = sq.guardar_requisito({"titulo": "Único requisito", "estado": "Aprobado"}, proyecto)
    caso = sq.guardar_caso({"titulo": "Único caso", "requisito_id": req.id}, proyecto)
    sq.guardar_tarea({"titulo": "Implementar", "estado": "Completada", "horas_estimadas": 2,
                      "horas_reales": 3}, proyecto)
    m = sq.metricas(proyecto)
    assert m["estado_calidad"] == "En curso"
    assert m["pruebas"]["cobertura_pct"] == 100.0 and m["pruebas"]["aprobacion_pct"] is None
    sq.registrar_ejecucion(caso, {"resultado": "Aprobado"})
    sq.guardar_requisito({"titulo": "Único requisito", "estado": "Verificado"}, proyecto, req)
    m = sq.metricas(proyecto)
    assert all(c["cumple"] for c in m["criterios"])
    assert m["estado_calidad"] == "Listo para entregar"
    assert m["tareas"]["desviacion_esfuerzo_pct"] == 50.0


def test_metricas_del_proyecto_de_ejemplo(demo_sq):
    m = sq.metricas(demo_sq)
    assert m["requisitos"]["vigentes"] == 10           # RF-08 está rechazado
    assert m["pruebas"]["cobertura_pct"] == 80.0       # RF-07 y RNF-03 sin casos
    assert m["pruebas"]["ejecutados"] == 10 and m["pruebas"]["aprobacion_pct"] == 80.0
    assert m["defectos"]["total"] == 4 and m["defectos"]["abiertos"] == 3
    assert m["defectos"]["criticos_altos"] == 1 and m["defectos"]["densidad"] == 0.4
    assert [t.codigo for t in m["tareas"]["atrasadas"]] == ["T-011"]
    assert m["estado_calidad"] == "En riesgo"
    traz = sq.matriz_trazabilidad(demo_sq)
    assert not any(f["inconsistente"] for f in traz["filas"])
    rf08 = next(f for f in traz["filas"] if f["requisito"].codigo == "RF-08")
    assert rf08["verificacion"] == "No aplica"
    assert demo_softquality.cargar_demo_softquality() is None   # idempotente


def test_enviar_evidencia_a_la_lista_29110(app, demo_sq, db):
    evidencia = demo_sq.evidencias[0]
    evaluacion = sq.enviar_a_lista(evidencia, None)
    respuesta = Respuesta.query.filter_by(evaluacion_id=evaluacion.id, item_id=evidencia.item_id).one()
    copia = Evidencia.query.filter_by(respuesta_id=respuesta.id).filter(
        Evidencia.descripcion.like(f"%EV-{evidencia.id}:%")).one()
    assert copia.ruta == evidencia.ruta and evidencia.enviada_en is not None
    assert evaluacion.norma.codigo == "29110-5-1-2" and evaluacion.organizacion_id == demo_sq.organizacion_id
    with pytest.raises(sq.ErrorCalidad, match="ya está"):
        sq.enviar_a_lista(evidencia, None)


def test_evidencia_de_archivo_se_copia(app, proyecto, db):
    from werkzeug.datastructures import FileStorage
    item = sq.items_perfil_basico()[0]["items"][0]
    archivo = FileStorage(stream=io.BytesIO(b"%PDF-1.4 plan"), filename="plan.pdf")
    ev = sq.agregar_evidencia(proyecto, {"tipo": "archivo", "item_id": str(item.id)}, archivo, None)
    assert ev.producto                       # toma el producto esperado del ítem
    sq.enviar_a_lista(ev, None)
    copia = Evidencia.query.filter(Evidencia.descripcion.like(f"%EV-{ev.id}:%")).one()
    import os
    carpeta = app.config["UPLOAD_FOLDER"]
    assert copia.ruta != ev.ruta and os.path.isfile(os.path.join(carpeta, copia.ruta))
    with pytest.raises(sq.ErrorCalidad, match="no permitido"):
        sq.agregar_evidencia(proyecto, {"tipo": "archivo"}, FileStorage(io.BytesIO(b"x"), filename="virus.exe"), None)
    with pytest.raises(sq.ErrorCalidad, match="http"):
        sq.agregar_evidencia(proyecto, {"tipo": "enlace", "url": "javascript:alert(1)"}, None, None)


# --- Capa web y permisos -----------------------------------------------------------------

PAGINAS = ["/softquality/", "/softquality/proyectos/{p}", "/softquality/proyectos/{p}/requisitos",
           "/softquality/proyectos/{p}/tareas", "/softquality/proyectos/{p}/tareas?vista=kanban",
           "/softquality/proyectos/{p}/casos", "/softquality/proyectos/{p}/defectos",
           "/softquality/proyectos/{p}/evidencias", "/softquality/proyectos/{p}/trazabilidad"]


CONSULTA = {"/softquality/", "/softquality/proyectos/{p}", "/softquality/proyectos/{p}/trazabilidad"}


def test_consultor_ve_pero_no_modifica(demo_sq, consultor):
    """El consultor ve el estado de calidad y la trazabilidad; el detalle operativo es del evaluador."""
    for url in PAGINAS:
        esperado = 200 if url in CONSULTA else 403
        assert consultor.get(url.format(p=demo_sq.id)).status_code == esperado, url
    html = consultor.get(f"/softquality/proyectos/{demo_sq.id}").get_data(as_text=True)
    assert "Trazabilidad" in html and "/requisitos" not in html and "Editar proyecto" not in html
    assert consultor.get(f"/softquality/proyectos/{demo_sq.id}/requisitos/nuevo").status_code == 403
    assert consultor.post(f"/softquality/proyectos/{demo_sq.id}/requisitos/nuevo",
                          data={"titulo": "Intruso"}).status_code == 403
    caso = demo_sq.casos[0]
    assert consultor.post(f"/softquality/casos/{caso.id}", data={"resultado": "Aprobado"}).status_code == 403


def test_evaluador_flujo_completo_por_formularios(org, evaluador, db):
    r = evaluador.post("/softquality/proyectos/nuevo", data={"organizacion_id": org.id, "nombre": "App de turnos",
                                                             "estado": "Planificación"})
    assert r.status_code == 302
    p = Proyecto.query.filter_by(nombre="App de turnos").one()
    r = evaluador.post(f"/softquality/proyectos/{p.id}/requisitos/nuevo",
                       data={"titulo": "Reservar turno", "tipo": "funcional", "prioridad": "Alta", "estado": "Aprobado"})
    assert r.status_code == 302
    req = Requisito.query.filter_by(proyecto_id=p.id).one()
    evaluador.post(f"/softquality/proyectos/{p.id}/casos/nuevo",
                   data={"titulo": "Reservar con datos válidos", "requisito_id": req.id, "tipo": "Funcional",
                         "prioridad": "Alta", "resultado_esperado": "Turno confirmado"})
    caso = CasoPrueba.query.filter_by(proyecto_id=p.id).one()
    r = evaluador.post(f"/softquality/casos/{caso.id}", data={"resultado": "Fallido", "resultado_obtenido": "Error 500",
                                                              "crear_defecto": "1", "severidad": "Crítica"})
    assert r.status_code == 302
    assert Defecto.query.filter_by(proyecto_id=p.id, severidad="Crítica").count() == 1
    evaluador.post(f"/softquality/proyectos/{p.id}/tareas/nuevo", data={"titulo": "Construir reserva", "estado": "En curso",
                                                                       "actividad": "IS.4"})
    tarea = Tarea.query.filter_by(proyecto_id=p.id).one()
    evaluador.post(f"/softquality/tareas/{tarea.id}/estado", data={"estado": "Completada"})
    assert db.session.get(Tarea, tarea.id).estado == "Completada"
    html = evaluador.get(f"/softquality/proyectos/{p.id}").get_data(as_text=True)
    assert "En riesgo" in html                      # defecto crítico abierto
    # Validación mostrada al usuario, sin error 500
    r = evaluador.post(f"/softquality/proyectos/{p.id}/requisitos/nuevo", data={"titulo": ""})
    assert r.status_code == 200 and "obligatorio" in r.get_data(as_text=True)
    # Solo el administrador elimina proyectos completos
    assert evaluador.post(f"/softquality/proyectos/{p.id}/eliminar").status_code == 403


def test_admin_elimina_proyecto_con_sus_registros(demo_sq, admin, db):
    pid = demo_sq.id
    assert admin.post(f"/softquality/proyectos/{pid}/eliminar").status_code == 302
    assert db.session.get(Proyecto, pid) is None
    assert CasoPrueba.query.filter_by(proyecto_id=pid).count() == 0
    assert EvidenciaCalidad.query.filter_by(proyecto_id=pid).count() == 0


def test_informes_pdf_y_hoja_de_calculo(demo_sq, consultor):
    r = consultor.get(f"/softquality/proyectos/{demo_sq.id}/informe.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF") and r.mimetype == "application/pdf"
    r = consultor.get(f"/softquality/proyectos/{demo_sq.id}/informe.xlsx")
    assert r.status_code == 200
    libro = load_workbook(io.BytesIO(r.data))
    assert {"Resumen", "Requisitos", "Casos de prueba", "Defectos", "Tareas", "Trazabilidad", "Evidencias"} <= set(
        libro.sheetnames)
    formulas = [c.value for fila in libro["Resumen"].iter_rows() for c in fila
                if isinstance(c.value, str) and c.value.startswith("=")]
    assert len(formulas) >= 15
    assert consultor.get(f"/softquality/proyectos/{demo_sq.id}/informe.docx").status_code == 404


def test_anonimo_es_redirigido(anonimo):
    assert anonimo.get("/softquality/").status_code == 302


def test_evidencias_por_la_web(demo_sq, evaluador, db):
    item = sq.items_perfil_basico()[1]["items"][0]
    url = f"/softquality/proyectos/{demo_sq.id}/evidencias"
    r = evaluador.post(url, data={"tipo": "enlace", "url": "https://example.org/acta.pdf", "item_id": item.id,
                                  "descripcion": "Acta de reunión"})
    assert r.status_code == 302
    ev = EvidenciaCalidad.query.filter_by(proyecto_id=demo_sq.id, descripcion="Acta de reunión").one()
    r = evaluador.post(url, data={"tipo": "archivo"}, content_type="multipart/form-data")
    assert r.status_code == 200 and "Seleccione un archivo" in r.get_data(as_text=True)
    assert evaluador.get(f"/softquality/evidencias/{ev.id}").headers["Location"] == "https://example.org/acta.pdf"
    r = evaluador.post(f"/softquality/evidencias/{ev.id}/enviar", follow_redirects=True)
    assert "agregada al ítem" in r.get_data(as_text=True)
    r = evaluador.post(f"/softquality/evidencias/{ev.id}/enviar", follow_redirects=True)
    assert "ya está en la lista" in r.get_data(as_text=True)
    assert evaluador.post(f"/softquality/evidencias/{ev.id}/eliminar").status_code == 302
    assert db.session.get(EvidenciaCalidad, ev.id) is None


def test_editar_y_eliminar_por_la_web(demo_sq, evaluador, db):
    tarea = demo_sq.tareas[0]
    assert evaluador.get(f"/softquality/tareas/{tarea.id}/editar").status_code == 200
    r = evaluador.post(f"/softquality/tareas/{tarea.id}/editar",
                       data={"titulo": "Plan revisado", "estado": "Completada", "actividad": "GP.1"})
    assert r.status_code == 302 and db.session.get(Tarea, tarea.id).titulo == "Plan revisado"
    defecto = demo_sq.defectos[-1]
    assert evaluador.post(f"/softquality/defectos/{defecto.id}/eliminar").status_code == 302
    assert db.session.get(Defecto, defecto.id) is None
    assert evaluador.get("/softquality/inexistente/1/editar").status_code == 404
    assert evaluador.get(f"/softquality/proyectos/{demo_sq.id}/requisitos?estado=Verificado").status_code == 200
    assert evaluador.get(f"/softquality/proyectos/{demo_sq.id}/defectos?estado=abiertos").status_code == 200
    assert evaluador.get(f"/softquality/proyectos/{demo_sq.id}/casos?resultado=Fallido").status_code == 200


def test_modulo_se_puede_desactivar(tmp_path):
    from app import create_app
    from app.extensiones import db as _db
    from app.negocio import demo as _demo
    app = create_app("pruebas", SOFTQUALITY_ACTIVO=False, UPLOAD_FOLDER=str(tmp_path / "ev"),
                     SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'off.db'}")
    with app.app_context():
        _db.create_all()
        _demo.crear_usuarios_prueba()
        cliente = app.test_client()
        cliente.post("/login", data={"correo": "evaluador@isoguia.local", "password": "Evaluador2026"})
        inicio = cliente.get("/")
        assert inicio.status_code == 200 and "SoftQuality" not in inicio.get_data(as_text=True)
        assert cliente.get("/softquality/").status_code == 404
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()
