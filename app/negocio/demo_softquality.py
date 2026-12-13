"""Proyecto de ejemplo de SoftQuality para la organización ficticia DevAndina.

Todos los datos son FICTICIOS y sirven para demostrar el módulo M8. Las fechas
se calculan a partir del día en que se cargan, para que el tablero muestre
siempre un proyecto «en pruebas» con alguna tarea atrasada y un defecto de
severidad alta abierto (estado de calidad «En riesgo»).
"""
from __future__ import annotations

from datetime import date, timedelta

from app.datos.modelos import Apartado, ItemVerificacion, Norma, Organizacion, Usuario
from app.datos.softquality import CasoPrueba, Defecto, EjecucionPrueba, EvidenciaCalidad, Proyecto, Requisito, Tarea
from app.extensiones import db
from app.negocio import softquality as sq

GP, LT, AN, PR = "María Torres (GP)", "Luis Cando (LT)", "Andrea Pozo (AN)", "Kevin Simbaña (PR)"

REQUISITOS = [
    # código, tipo, título, prioridad, estado, criterio de aceptación
    ("RF-01", "funcional", "Registro de socios con validación de cédula", "Alta", "Verificado",
     "El sistema rechaza cédulas ecuatorianas con dígito verificador incorrecto y no permite socios duplicados."),
    ("RF-02", "funcional", "Inicio de sesión con bloqueo tras cinco intentos fallidos", "Alta", "Verificado",
     "Al quinto intento fallido la cuenta se bloquea 15 minutos y se notifica al socio."),
    ("RF-03", "funcional", "Simulador de crédito con tabla de amortización", "Alta", "Implementado",
     "La cuota calculada coincide al centavo con la hoja de cálculo oficial de la cooperativa."),
    ("RF-04", "funcional", "Solicitud de crédito en línea con carga de documentos", "Alta", "Implementado",
     "Se aceptan PDF y JPG de hasta 5 MB; los demás archivos se rechazan con un mensaje claro."),
    ("RF-05", "funcional", "Seguimiento del estado de la solicitud", "Media", "Implementado",
     "El socio ve el estado (recibida, en análisis, aprobada, rechazada) y la fecha de cada cambio."),
    ("RF-06", "funcional", "Aprobación de solicitudes por el oficial de crédito", "Alta", "Aprobado",
     "Solo el rol «oficial» puede aprobar o rechazar, y debe registrar el motivo."),
    ("RF-07", "funcional", "Notificaciones por correo electrónico", "Media", "Aprobado",
     "Cada cambio de estado envía un correo al socio en menos de cinco minutos."),
    ("RF-08", "funcional", "Pago de cuotas con tarjeta de crédito", "Baja", "Rechazado",
     "Fuera del alcance acordado con el cliente (se hará en una segunda fase)."),
    ("RNF-01", "no_funcional", "Tiempo de respuesta menor a 2 segundos en consultas", "Media", "Implementado",
     "El 95 % de las consultas responde en menos de 2 s con 50 usuarios concurrentes."),
    ("RNF-02", "no_funcional", "Contraseñas cifradas y comunicación por HTTPS", "Alta", "Verificado",
     "Las contraseñas se guardan con hash y todas las páginas redirigen a HTTPS."),
    ("RNF-03", "no_funcional", "Formularios accesibles según WCAG 2.1 nivel AA", "Media", "Propuesto",
     "Los formularios se pueden completar solo con teclado y tienen etiquetas asociadas."),
]

# código, requisito, título, tipo, historial de ejecuciones [(días atrás, resultado, obtenido)]
CASOS = [
    ("CP-001", "RF-01", "Registrar un socio con cédula válida", "Funcional", [(20, "Aprobado", "")]),
    ("CP-002", "RF-01", "Rechazar una cédula con dígito verificador incorrecto", "Funcional", [(20, "Aprobado", "")]),
    ("CP-003", "RF-02", "Iniciar sesión con credenciales correctas", "Funcional", [(19, "Aprobado", "")]),
    ("CP-004", "RF-02", "Bloquear la cuenta al quinto intento fallido", "Seguridad",
     [(19, "Fallido", "La cuenta no se bloqueó tras cinco intentos."), (12, "Aprobado", "")]),
    ("CP-005", "RF-03", "Calcular la cuota de un crédito de 5 000 USD a 24 meses", "Funcional",
     [(9, "Fallido", "La cuota difiere en 0,02 USD de la hoja oficial por el redondeo.")]),
    ("CP-006", "RF-03", "Generar la tabla de amortización completa", "Funcional", [(9, "Aprobado", "")]),
    ("CP-007", "RF-04", "Cargar un PDF de 2 MB en la solicitud", "Funcional", [(7, "Aprobado", "")]),
    ("CP-008", "RF-04", "Rechazar un archivo de 8 MB", "Funcional",
     [(7, "Bloqueado", "El servidor de pruebas no tiene configurado el límite de carga.")]),
    ("CP-009", "RF-05", "Consultar el historial de estados de una solicitud", "Funcional", []),
    ("CP-010", "RF-06", "Aprobar una solicitud como oficial de crédito", "Aceptación", []),
    ("CP-011", "RNF-01", "Medir el tiempo de respuesta con 50 usuarios (JMeter)", "Rendimiento",
     [(6, "Aprobado", "Percentil 95: 1,4 s.")]),
    ("CP-012", "RNF-02", "Comprobar hash de contraseñas y redirección a HTTPS", "Seguridad", [(18, "Aprobado", "")]),
]

# código, actividad, título, responsable, estado, requisito, inicio, límite (días relativos a hoy), h. est., h. reales
TAREAS = [
    ("T-001", "GP.1", "Elaborar el plan del proyecto", GP, "Completada", None, -40, -36, 8, 9),
    ("T-002", "GP.1", "Revisar y acordar el plan con el cliente", GP, "Completada", None, -36, -35, 2, 2),
    ("T-003", "IS.1", "Reunión de inicio con el equipo", GP, "Completada", None, -35, -35, 2, 2),
    ("T-004", "IS.2", "Especificar requisitos con criterios de aceptación", AN, "Completada", None, -35, -30, 12, 14),
    ("T-005", "IS.2", "Validar la especificación con la cooperativa", AN, "Completada", None, -30, -28, 3, 3),
    ("T-006", "IS.3", "Diseñar la arquitectura y el modelo de datos", LT, "Completada", None, -28, -24, 10, 12),
    ("T-007", "IS.4", "Construir registro e inicio de sesión", PR, "Completada", "RF-02", -24, -18, 16, 18),
    ("T-008", "IS.4", "Construir el simulador de crédito", PR, "Completada", "RF-03", -18, -12, 12, 15),
    ("T-009", "IS.4", "Construir la solicitud en línea", PR, "Completada", "RF-04", -14, -8, 14, 14),
    ("T-010", "IS.4", "Construir el seguimiento de solicitudes", PR, "En curso", "RF-05", -8, 2, 10, 6),
    ("T-011", "IS.4", "Construir la aprobación por el oficial de crédito", LT, "En curso", "RF-06", -10, -3, 12, 9),
    ("T-012", "IS.5", "Diseñar los casos de prueba", AN, "Completada", None, -22, -19, 8, 8),
    ("T-013", "IS.5", "Ejecutar el primer ciclo de pruebas", AN, "Completada", None, -20, -6, 6, 7),
    ("T-014", "IS.5", "Corregir los defectos del primer ciclo", PR, "En curso", "RF-03", -6, 3, 6, 3),
    ("T-015", "GP.2", "Registrar el avance semanal del proyecto", GP, "En curso", None, -35, 20, 6, 4),
    ("T-016", "GP.3", "Revisar riesgos y acciones correctivas", GP, "Pendiente", None, 1, 4, 2, 0),
    ("T-017", "IS.6", "Preparar la guía de usuario y la entrega", AN, "Pendiente", None, 8, 16, 8, 0),
    ("T-018", "GP.4", "Firmar el acta de aceptación y cerrar el proyecto", GP, "Pendiente", None, 18, 20, 2, 0),
]

# código, severidad, estado, título, caso, días del reporte, días del cierre, solución
DEFECTOS = [
    ("DEF-001", "Media", "Cerrado", "El bloqueo por intentos fallidos no se activa", "CP-004", 19, 13,
     "Se corrigió el contador de intentos en la capa de negocio y se añadió una prueba automática."),
    ("DEF-002", "Alta", "En corrección", "Diferencia de 0,02 USD en la cuota por redondeo", "CP-005", 9, None, ""),
    ("DEF-003", "Media", "Abierto", "El límite de 5 MB no se valida en el servidor", "CP-008", 7, None, ""),
    ("DEF-004", "Baja", "Corregido", "El texto del botón «Simular» se corta en pantallas pequeñas", None, 8, None,
     "Se ajustó el ancho mínimo del botón; falta verificarlo en el siguiente ciclo."),
    ("DEF-005", "Baja", "Rechazado", "El simulador no acepta plazos de 120 meses", "CP-006", 9, 8,
     "No es un defecto: el plazo máximo acordado con la cooperativa es de 72 meses."),
]

EVIDENCIAS = [
    ("GP.1.11", "Plan del proyecto aprobado", "Plan v1.2 firmado por la cooperativa (documento ficticio)",
     "https://example.org/devandina/creditos/plan-del-proyecto-v1.2.pdf"),
    ("IS.2.4", "Especificación de requisitos validada", "Acta de validación de requisitos con el cliente (ficticia)",
     "https://example.org/devandina/creditos/acta-validacion-requisitos.pdf"),
    ("IS.5.4", "Informe de pruebas", "Informe del primer ciclo de pruebas (ficticio)",
     "https://example.org/devandina/creditos/informe-pruebas-ciclo-1.pdf"),
    ("GP.2.1", "Registro de estado del progreso", "Reportes de avance semanales (ficticios)",
     "https://example.org/devandina/creditos/avance-semanal"),
]


def cargar_demo_softquality() -> Proyecto | None:
    """Crea el proyecto de ejemplo en DevAndina si aún no tiene proyectos (idempotente)."""
    org = Organizacion.query.filter(Organizacion.nombre.like("DevAndina%")).first()
    if org is None or org.proyectos:
        return None
    hoy = date.today()
    dia = lambda n: hoy + timedelta(days=n)  # noqa: E731
    autor = Usuario.query.filter_by(correo="evaluador@isoguia.local").first()
    proyecto = Proyecto(
        organizacion=org, codigo="PRY-001", nombre="Sistema de créditos en línea",
        cliente="Cooperativa de Ahorro y Crédito San Pedro (ficticia)", responsable=GP, estado="En pruebas",
        objetivo="Permitir que los socios simulen, soliciten y sigan sus créditos sin acudir a la agencia.",
        descripcion=("Aplicación web para la cooperativa: registro de socios, simulador de crédito, solicitud con "
                     "documentos, seguimiento y aprobación por el oficial de crédito.\n\n"
                     "- Fuera del alcance: pagos con tarjeta (segunda fase)."),
        fecha_inicio=dia(-40), fecha_fin_plan=dia(20), creado_por=autor,
    )
    db.session.add(proyecto)
    reqs = {}
    for orden, (codigo, tipo, titulo, prioridad, estado, criterio) in enumerate(REQUISITOS):
        reqs[codigo] = Requisito(proyecto=proyecto, codigo=codigo, tipo=tipo, titulo=titulo, prioridad=prioridad,
                                 estado=estado, criterio_aceptacion=criterio, orden=orden,
                                 origen="Reunión de requisitos con la cooperativa")
        db.session.add(reqs[codigo])
    casos = {}
    for codigo, req, titulo, tipo, historial in CASOS:
        caso = CasoPrueba(proyecto=proyecto, codigo=codigo, requisito=reqs[req], titulo=titulo, tipo=tipo,
                          prioridad=reqs[req].prioridad, precondiciones="Usuario de prueba creado en el entorno QA.",
                          pasos="Abrir la pantalla correspondiente\nIngresar los datos del caso\nConfirmar la operación",
                          resultado_esperado=reqs[req].criterio_aceptacion)
        for dias, resultado, obtenido in historial:
            caso.ejecuciones.append(EjecucionPrueba(fecha=dia(-dias), resultado=resultado,
                                                    resultado_obtenido=obtenido, ejecutor=AN,
                                                    version="0.9.0" if dias > 10 else "0.9.3"))
        casos[codigo] = caso
        db.session.add(caso)
    for codigo, actividad, titulo, resp, estado, req, ini, lim, est, real in TAREAS:
        db.session.add(Tarea(proyecto=proyecto, codigo=codigo, actividad=actividad, titulo=titulo, responsable=resp,
                             estado=estado, requisito=reqs.get(req), fecha_inicio=dia(ini), fecha_limite=dia(lim),
                             fecha_fin=dia(lim) if estado == "Completada" else None,
                             horas_estimadas=est, horas_reales=real))
    for codigo, sev, estado, titulo, caso, rep, cierre, solucion in DEFECTOS:
        c = casos.get(caso)
        db.session.add(Defecto(proyecto=proyecto, codigo=codigo, severidad=sev, estado=estado, titulo=titulo,
                               caso=c, requisito=c.requisito if c else reqs["RF-03"], fecha_reporte=dia(-rep),
                               fecha_cierre=dia(-cierre) if cierre else None, solucion=solucion,
                               responsable=PR, descripcion="Detectado durante el primer ciclo de pruebas."))
    for item_codigo, producto, descripcion, url in EVIDENCIAS:
        item = (ItemVerificacion.query.join(Apartado, ItemVerificacion.apartado_id == Apartado.id)
                .join(Norma, Apartado.norma_id == Norma.id)
                .filter(ItemVerificacion.codigo == item_codigo, Norma.codigo == sq.CODIGO_PERFIL_BASICO).first())
        if item is not None:
            db.session.add(EvidenciaCalidad(proyecto=proyecto, item=item, tipo="enlace", ruta=url,
                                            producto=producto, descripcion=descripcion, subido_por=autor))
    db.session.commit()
    return proyecto
