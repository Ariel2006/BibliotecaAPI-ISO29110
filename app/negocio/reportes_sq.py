"""Informe de calidad de un proyecto SoftQuality en PDF y en hoja de cálculo.

El informe reúne los productos del Perfil Básico que el módulo genera a partir
de los datos: especificación de requisitos (IS.2), matriz de trazabilidad,
casos y resultados de prueba (IS.5), registro de defectos y estado de avance
del plan (GP.2/GP.3). En la hoja de cálculo los indicadores del resumen son
fórmulas sobre las demás hojas, para que el lector pueda comprobarlos.
"""
from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import CondPageBreak, SimpleDocTemplate, Spacer, Table, TableStyle

from app.datos.softquality import TIPOS_REQUISITO
from app.negocio import softquality as sq
from app.negocio.reportes import (
    _BORDE,
    _anchos,
    _cab,
    _cabecera,
    _estilo_tabla,
    _estilos,
    _p,
)
from app.negocio.reportes import GRIS


def _f(valor):
    return valor.strftime("%d/%m/%Y") if valor else "—"


def _pct(valor):
    return "—" if valor is None else f"{valor:.1f} %".replace(".", ",")


def _num(valor):
    return "—" if valor is None else f"{valor:g}".replace(".", ",")


def indicadores(m: dict) -> list[tuple[str, str, str]]:
    """(indicador, valor, cómo se calcula) — se usa en el PDF y en la pantalla."""
    r, p, d, t, c = m["requisitos"], m["pruebas"], m["defectos"], m["tareas"], m["cronograma"]
    return [
        ("Cobertura de requisitos por pruebas", _pct(p["cobertura_pct"]),
         "Requisitos vigentes con al menos un caso / requisitos vigentes × 100"),
        ("Requisitos verificados", _pct(r["verificados_pct"]), "Requisitos «Verificado» / requisitos vigentes × 100"),
        ("Casos ejecutados", _pct(p["ejecucion_pct"]), "Casos con al menos una ejecución / casos × 100"),
        ("Tasa de aprobación de pruebas", _pct(p["aprobacion_pct"]),
         "Casos cuyo último resultado es «Aprobado» / casos ejecutados × 100"),
        ("Defectos abiertos (críticos/altos)", f"{d['abiertos']} ({d['criticos_altos']})",
         "Defectos en estado Abierto, En corrección o Corregido"),
        ("Densidad de defectos", _num(d["densidad"]), "Defectos válidos / requisitos vigentes"),
        ("Defectos resueltos", _pct(d["cierre_pct"]), "Defectos Verificados o Cerrados / defectos válidos × 100"),
        ("Tiempo medio de cierre", f"{_num(d['dias_promedio_cierre'])} días",
         "Promedio de (fecha de cierre - fecha de reporte) de los defectos resueltos"),
        ("Avance del plan", _pct(c["avance_pct"]),
         "Horas estimadas de tareas completadas / horas estimadas totales × 100"),
        ("Tiempo transcurrido", _pct(c["tiempo_pct"]), "Días transcurridos / duración planificada × 100"),
        ("Índice de avance", _num(c["indice"]), "Avance del plan / tiempo transcurrido (1 o más = al día)"),
        ("Desviación de esfuerzo", _pct(t["desviacion_esfuerzo_pct"]),
         "(Horas reales - estimadas) / estimadas × 100, en tareas completadas"),
    ]


# --- PDF ----------------------------------------------------------------------------------

def _pie(responsable, proyecto):
    def dibujar(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(doc.leftMargin, 1.0 * cm,
                          f"ISO-Guía 29110 · M8 SoftQuality · {proyecto.codigo} · Generado por {responsable}")
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 1.0 * cm, f"Página {doc.page}")
        canvas.restoreState()
    return dibujar


def _tabla(filas, anchos, est, cabecera):
    datos = [_cab(cabecera, est)] + [[_p(v, est["celda"]) for v in fila] for fila in filas]
    if not filas:
        datos.append([_p("Sin registros.", est["celda"])] + [""] * (len(cabecera) - 1))
    tabla = Table(datos, colWidths=[a * cm for a in anchos], repeatRows=1)
    estilo = _estilo_tabla()
    if not filas:
        estilo.add("SPAN", (0, 1), (-1, 1))
    tabla.setStyle(estilo)
    return tabla


def pdf_proyecto(proyecto, responsable: str) -> bytes:
    m = sq.metricas(proyecto)
    traz = sq.matriz_trazabilidad(proyecto)
    est = _estilos()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.6 * cm,
                            title=f"Informe de calidad {proyecto.codigo}", author=responsable)
    h = [
        _p("Informe de calidad del proyecto — SoftQuality", est["titulo"]),
        _p(f"{proyecto.codigo} · {proyecto.nombre} · {proyecto.organizacion.nombre} · "
           f"generado el {datetime.now():%d/%m/%Y %H:%M} por {responsable}", est["subtitulo"]),
    ]
    datos = [("Cliente", proyecto.cliente or "—"), ("Gerente del proyecto", proyecto.responsable or "—"),
             ("Estado del proyecto", proyecto.estado),
             ("Fechas", f"Inicio {_f(proyecto.fecha_inicio)} · fin planificado {_f(proyecto.fecha_fin_plan)} · "
                        f"fin real {_f(proyecto.fecha_fin_real)}"),
             ("Objetivo", proyecto.objetivo or "—"),
             ("Estado de calidad", m["estado_calidad"])]
    t = Table([[_p(k, est["celda_b"]), _p(v, est["celda"])] for k, v in datos], colWidths=[5 * cm, 21.5 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced6")),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef1f4")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    h += [t, Spacer(1, 8)]

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("1. Indicadores de calidad", est["h2"]))
    h.append(_tabla([list(fila) for fila in indicadores(m)], [7, 3.5, 16], est, ["Indicador", "Valor", "Cálculo"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("2. Criterios de salida para la entrega", est["h2"]))
    h.append(_tabla([[c["nombre"], "Cumple" if c["cumple"] else "No cumple", c["detalle"]] for c in m["criterios"]],
                    [11, 3, 12.5], est, ["Criterio", "Resultado", "Detalle"]))
    if m["alertas"]:
        h += [Spacer(1, 4), _p("Alertas: " + " ".join(m["alertas"]), est["nota"])]

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("3. Especificación de requisitos (IS.2)", est["h2"]))
    h.append(_tabla([[r.codigo, TIPOS_REQUISITO.get(r.tipo, r.tipo), r.titulo, r.prioridad, r.estado,
                      r.criterio_aceptacion or "—"] for r in proyecto.requisitos],
                    [1.8, 2.2, 7.5, 1.8, 2.4, 10.8], est,
                    ["Código", "Tipo", "Requisito", "Prioridad", "Estado", "Criterio de aceptación"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("4. Matriz de trazabilidad", est["h2"]))
    filas = []
    for f in traz["filas"]:
        filas.append([f"{f['requisito'].codigo} · {f['requisito'].titulo}", f["requisito"].estado,
                      ", ".join(f"{t.codigo} ({t.estado})" for t in f["tareas"]) or "—",
                      ", ".join(f"{c.codigo} ({c.ultimo_resultado})" for c in f["casos"]) or "—",
                      ", ".join(d.codigo for d in f["defectos_abiertos"]) or "—",
                      f["verificacion"] + (" (no coincide con el estado)" if f["inconsistente"] else "")])
    h.append(_tabla(filas, [6.5, 2.4, 5.6, 5.6, 2.6, 3.8], est,
                    ["Requisito", "Estado", "Tareas", "Casos de prueba (último resultado)", "Defectos abiertos",
                     "Verificación según pruebas"]))
    if traz["casos_sin_requisito"]:
        h.append(_p("Casos sin requisito: " + ", ".join(c.codigo for c in traz["casos_sin_requisito"]), est["nota"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("5. Casos y resultados de prueba (IS.5)", est["h2"]))
    filas = []
    for c in proyecto.casos:
        u = c.ultima_ejecucion
        filas.append([c.codigo, c.requisito.codigo if c.requisito else "—", c.titulo, c.tipo,
                      str(len(c.ejecuciones)), c.ultimo_resultado, _f(u.fecha) if u else "—",
                      (u.ejecutor or "—") if u else "—", (u.version or "—") if u else "—"])
    h.append(_tabla(filas, [1.8, 2, 8.2, 2.4, 1.6, 2.6, 2.3, 3.2, 2.4], est,
                    ["Caso", "Requisito", "Título", "Tipo", "Ejec.", "Último resultado", "Fecha", "Ejecutor",
                     "Versión"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("6. Registro de defectos", est["h2"]))
    h.append(_tabla([[d.codigo, d.severidad, d.estado, d.titulo, d.caso.codigo if d.caso else "—",
                      d.requisito.codigo if d.requisito else "—", _f(d.fecha_reporte), _f(d.fecha_cierre),
                      d.solucion or "—"] for d in proyecto.defectos],
                    [1.9, 1.7, 2.3, 7.2, 1.6, 1.8, 2.1, 2.1, 5.8], est,
                    ["Defecto", "Severidad", "Estado", "Título", "Caso", "Requisito", "Reporte", "Cierre",
                     "Solución"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("7. Plan del proyecto y estado de avance (GP.2 / GP.3)", est["h2"]))
    h.append(_tabla([[t.codigo, t.actividad or "—", t.titulo, t.requisito.codigo if t.requisito else "—",
                      t.responsable or "—", t.estado + (" (atrasada)" if t.atrasada else ""),
                      _f(t.fecha_limite), _num(t.horas_estimadas), _num(t.horas_reales)] for t in proyecto.tareas],
                    [1.6, 1.5, 8.4, 1.9, 3.6, 3.3, 2.2, 2, 2], est,
                    ["Tarea", "Actividad", "Título", "Requisito", "Responsable", "Estado", "Límite", "H. est.",
                     "H. reales"]))

    h += [CondPageBreak(3.5 * cm)]
    h.append(_p("8. Evidencias de calidad", est["h2"]))
    h.append(_tabla([[f"EV-{e.id}", e.producto or "—", e.item.codigo if e.item else "—",
                      e.descripcion or "—", e.nombre_original if e.tipo == "archivo" else e.ruta,
                      _f(e.enviada_en)] for e in proyecto.evidencias],
                    [1.6, 5.5, 2, 7.5, 6.6, 3.3], est,
                    ["Id", "Producto del Perfil Básico", "Ítem 29110", "Descripción", "Archivo o enlace",
                     "Enviada a la lista"]))
    h += [Spacer(1, 8), _p("Los criterios de salida y el estado de calidad son reglas del módulo SoftQuality "
                           "derivadas de las tareas IS.5 e IS.6 del Perfil Básico (ISO/IEC 29110-5-1-2); "
                           "no sustituyen la aceptación formal del cliente.", est["nota"])]
    doc.build(h, onFirstPage=_pie(responsable, proyecto), onLaterPages=_pie(responsable, proyecto))
    return buffer.getvalue()


# --- Hoja de cálculo -----------------------------------------------------------------------

def _hoja(libro, titulo, cabecera, filas, anchos):
    hoja = libro.create_sheet(titulo)
    _cabecera(hoja, 1, cabecera)
    for i, fila in enumerate(filas, start=2):
        for j, valor in enumerate(fila, start=1):
            celda = hoja.cell(row=i, column=j, value=valor)
            celda.border = _BORDE
            celda.alignment = Alignment(wrap_text=True, vertical="top")
    _anchos(hoja, anchos)
    hoja.freeze_panes = "A2"
    return max(2, len(filas) + 1)    # última fila de datos (mínimo 2 para rangos válidos)


def xlsx_proyecto(proyecto, responsable: str) -> bytes:
    libro = Workbook()
    res = libro.active
    res.title = "Resumen"

    n_req = _hoja(libro, "Requisitos",
                  ["Código", "Tipo", "Título", "Prioridad", "Estado", "Criterio de aceptación", "Origen",
                   "N.º casos", "Verificación según pruebas"],
                  [[r.codigo, TIPOS_REQUISITO.get(r.tipo, r.tipo), r.titulo, r.prioridad, r.estado,
                    r.criterio_aceptacion, r.origen, len(r.casos), sq.estado_verificacion(r)]
                   for r in proyecto.requisitos], [9, 13, 40, 10, 13, 45, 20, 10, 22])
    n_cas = _hoja(libro, "Casos de prueba",
                  ["Código", "Requisito", "Título", "Tipo", "Prioridad", "N.º ejecuciones", "Último resultado",
                   "Fecha última ejecución", "Ejecutor", "Resultado esperado"],
                  [[c.codigo, c.requisito.codigo if c.requisito else "", c.titulo, c.tipo, c.prioridad,
                    len(c.ejecuciones), c.ultimo_resultado,
                    c.ultima_ejecucion.fecha if c.ultima_ejecucion else None,
                    c.ultima_ejecucion.ejecutor if c.ultima_ejecucion else "", c.resultado_esperado]
                   for c in proyecto.casos], [9, 11, 40, 13, 10, 12, 15, 14, 20, 40])
    n_def = _hoja(libro, "Defectos",
                  ["Código", "Severidad", "Estado", "Título", "Caso", "Requisito", "Fecha de reporte",
                   "Fecha de cierre", "Días hasta el cierre", "Responsable", "Solución"],
                  [[d.codigo, d.severidad, d.estado, d.titulo, d.caso.codigo if d.caso else "",
                    d.requisito.codigo if d.requisito else "", d.fecha_reporte, d.fecha_cierre, None,
                    d.responsable, d.solucion] for d in proyecto.defectos],
                  [10, 11, 14, 40, 9, 11, 13, 13, 12, 20, 40])
    hoja_def = libro["Defectos"]
    for i in range(2, len(proyecto.defectos) + 2):
        hoja_def.cell(row=i, column=9, value=f'=IF(H{i}="","",H{i}-G{i})')
        for col in (7, 8):
            hoja_def.cell(row=i, column=col).number_format = "DD/MM/YYYY"
    n_tar = _hoja(libro, "Tareas",
                  ["Código", "Actividad", "Título", "Requisito", "Responsable", "Estado", "Inicio", "Fecha límite",
                   "Finalizada", "Horas estimadas", "Horas reales"],
                  [[t.codigo, t.actividad, t.titulo, t.requisito.codigo if t.requisito else "", t.responsable,
                    t.estado, t.fecha_inicio, t.fecha_limite, t.fecha_fin, t.horas_estimadas or 0,
                    t.horas_reales or 0] for t in proyecto.tareas],
                  [9, 10, 40, 11, 20, 13, 12, 12, 12, 12, 12])
    for i in range(2, len(proyecto.tareas) + 2):
        for col in (7, 8, 9):
            libro["Tareas"].cell(row=i, column=col).number_format = "DD/MM/YYYY"
    traz = sq.matriz_trazabilidad(proyecto)
    _hoja(libro, "Trazabilidad",
          ["Requisito", "Estado", "Tareas", "Casos de prueba (último resultado)", "Defectos abiertos",
           "Verificación según pruebas"],
          [[f"{f['requisito'].codigo} · {f['requisito'].titulo}", f["requisito"].estado,
            ", ".join(f"{t.codigo} ({t.estado})" for t in f["tareas"]),
            ", ".join(f"{c.codigo} ({c.ultimo_resultado})" for c in f["casos"]),
            ", ".join(d.codigo for d in f["defectos_abiertos"]), f["verificacion"]] for f in traz["filas"]],
          [45, 13, 35, 40, 18, 22])
    _hoja(libro, "Evidencias",
          ["Id", "Producto del Perfil Básico", "Ítem 29110", "Descripción", "Tipo", "Archivo o enlace",
           "Enviada a la lista"],
          [[f"EV-{e.id}", e.producto, e.item.codigo if e.item else "", e.descripcion, e.tipo,
            e.nombre_original if e.tipo == "archivo" else e.ruta, e.enviada_en] for e in proyecto.evidencias],
          [8, 35, 11, 45, 9, 40, 18])

    # --- Resumen con fórmulas -------------------------------------------------------------
    res["A1"] = f"Informe de calidad — {proyecto.codigo} · {proyecto.nombre}"
    res["A1"].font = Font(bold=True, size=14, color="14532D")
    meta = [("Organización", proyecto.organizacion.nombre), ("Cliente", proyecto.cliente),
            ("Gerente del proyecto", proyecto.responsable), ("Estado del proyecto", proyecto.estado),
            ("Fecha de generación", datetime.now().strftime("%d/%m/%Y %H:%M")), ("Responsable del reporte", responsable)]
    for i, (k, v) in enumerate(meta, start=3):
        res.cell(row=i, column=1, value=k).font = Font(bold=True)
        res.cell(row=i, column=2, value=v)

    R = f"Requisitos!E2:E{n_req}"
    RH = f"Requisitos!H2:H{n_req}"
    CG = f"'Casos de prueba'!G2:G{n_cas}"
    CA = f"'Casos de prueba'!A2:A{n_cas}"
    DB_ = f"Defectos!B2:B{n_def}"
    DC = f"Defectos!C2:C{n_def}"
    TF = f"Tareas!F2:F{n_tar}"
    abiertos = f'(({DC}="Abierto")+({DC}="En corrección")+({DC}="Corregido"))'
    filas = [
        ("Requisitos vigentes", f'=SUMPRODUCT(({R}<>"")*({R}<>"Rechazado"))', None),           # B12
        ("Requisitos vigentes con casos", f'=SUMPRODUCT(({R}<>"")*({R}<>"Rechazado")*({RH}>0))', None),
        ("Cobertura de requisitos por pruebas (%)", '=IF(B12=0,"—",B13/B12*100)', "0.0"),
        ("Requisitos verificados (%)", f'=IF(B12=0,"—",COUNTIF({R},"Verificado")/B12*100)', "0.0"),
        ("Casos de prueba", f'=COUNTA({CA})', None),                                               # B16
        ("Casos ejecutados", f'=SUMPRODUCT(({CA}<>"")*({CG}<>"Sin ejecutar"))', None),            # B17
        ("Casos aprobados (último resultado)", f'=COUNTIF({CG},"Aprobado")', None),               # B18
        ("Tasa de aprobación (%)", '=IF(B17=0,"—",B18/B17*100)', "0.0"),
        ("Defectos válidos", f'=SUMPRODUCT(({DC}<>"")*({DC}<>"Rechazado"))', None),               # B20
        ("Defectos abiertos", f'=SUMPRODUCT({abiertos})', None),
        ("Defectos críticos o altos abiertos", f'=SUMPRODUCT((({DB_}="Crítica")+({DB_}="Alta"))*{abiertos})', None),
        ("Densidad de defectos (por requisito)", '=IF(B12=0,"—",B20/B12)', "0.00"),
        ("Tareas", f'=COUNTA(Tareas!A2:A{n_tar})', None),                                          # B24
        ("Tareas completadas (%)", f'=IF(B24=0,"—",COUNTIF({TF},"Completada")/B24*100)', "0.0"),
        ("Horas estimadas", f'=SUM(Tareas!J2:J{n_tar})', "0.0"),
        ("Horas reales", f'=SUM(Tareas!K2:K{n_tar})', "0.0"),
    ]
    _cabecera(res, 11, ["Indicador", "Valor (fórmula)"])
    for i, (nombre, formula, formato) in enumerate(filas, start=12):
        res.cell(row=i, column=1, value=nombre).border = _BORDE
        celda = res.cell(row=i, column=2, value=formula)
        celda.border = _BORDE
        if formato:
            celda.number_format = formato
    fila = 12 + len(filas) + 1
    m = sq.metricas(proyecto)
    res.cell(row=fila, column=1, value="Criterios de salida (calculados por el sistema)").font = Font(bold=True, color="14532D")
    for k, c in enumerate(m["criterios"], start=fila + 1):
        res.cell(row=k, column=1, value=c["nombre"])
        res.cell(row=k, column=2, value="Cumple" if c["cumple"] else "No cumple")
    res.cell(row=fila + len(m["criterios"]) + 2, column=1, value="Estado de calidad").font = Font(bold=True)
    res.cell(row=fila + len(m["criterios"]) + 2, column=2, value=m["estado_calidad"])
    _anchos(res, [52, 30])
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()

