"""Generación de reportes (M6): PDF con ReportLab y hoja de cálculo con openpyxl.

Cada reporte registra la fecha de generación y el responsable (RF-13).
"""
from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.negocio import cumplimiento as cm_
from app.negocio import evaluaciones as ev

MARCA = colors.HexColor("#163a66")  # color de marca (azul marino)
GRIS = colors.HexColor("#5b6470")
GRIS_CLARO = colors.HexColor("#eef1f4")
NOTA_TABLA4 = ("Los rangos de estado son una convención académica (Tabla 4 de la guía de la actividad); "
               "no sustituyen el dictamen de un organismo certificador acreditado.")


def _p(texto, estilo):
    # Las fuentes estándar de PDF no incluyen «★»: se representa con «*».
    texto = str(texto or "").replace("★", "*")
    return Paragraph(escape(texto).replace("\n", "<br/>"), estilo)


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle("titulo", parent=base["Title"], fontSize=17, textColor=MARCA, spaceAfter=4),
        "subtitulo": ParagraphStyle("subtitulo", parent=base["Normal"], fontSize=10, textColor=GRIS,
                                    alignment=TA_CENTER, spaceAfter=10),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=13, textColor=MARCA, spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", parent=base["Heading3"], fontSize=11, spaceBefore=8, spaceAfter=4),
        "normal": ParagraphStyle("normal", parent=base["Normal"], fontSize=9, leading=12),
        "celda": ParagraphStyle("celda", parent=base["Normal"], fontSize=8, leading=10),
        "celda_b": ParagraphStyle("celda_b", parent=base["Normal"], fontSize=8, leading=10, fontName="Helvetica-Bold"),
        "nota": ParagraphStyle("nota", parent=base["Normal"], fontSize=7.5, leading=10, textColor=GRIS),
        "cab": ParagraphStyle("cab", parent=base["Normal"], fontSize=7.5, leading=9, fontName="Helvetica-Bold",
                              textColor=colors.white),
    }


def _cab(titulos, est):
    """Fila de cabecera con ajuste de línea (evita textos que se salen de la celda)."""
    return [_p(t, est["cab"]) for t in titulos]


def _estilo_tabla(cabecera_fondo=MARCA):
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cabecera_fondo),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced6")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS_CLARO]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ])


def _pie(responsable, titulo):
    def dibujar(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        ancho = doc.pagesize[0]
        canvas.drawString(doc.leftMargin, 1.1 * cm,
                          f"ISO-Guía 29110 · {titulo} · Generado por {responsable}")
        canvas.drawRightString(ancho - doc.rightMargin, 1.1 * cm, f"Página {doc.page}")
        canvas.restoreState()
    return dibujar


def _grafico_barras(filas):
    """Barras horizontales del porcentaje de cada norma."""
    n = max(1, len(filas))
    alto = 30 + n * 22
    dibujo = Drawing(16 * cm, alto)
    graf = HorizontalBarChart()
    graf.x, graf.y = 95, 15
    graf.height, graf.width = alto - 30, 16 * cm - 125
    datos = [f["resultado"]["porcentaje"] or 0 for f in filas]
    graf.data = [list(reversed(datos))]
    graf.categoryAxis.categoryNames = list(reversed([f["norma"].codigo for f in filas]))
    graf.categoryAxis.labels.fontSize = 7.5
    graf.valueAxis.valueMin, graf.valueAxis.valueMax, graf.valueAxis.valueStep = 0, 100, 20
    graf.valueAxis.labels.fontSize = 7
    graf.bars.strokeColor = None
    for i, f in enumerate(reversed(filas)):
        graf.bars[(0, i)].fillColor = colors.HexColor(f["resultado"]["color_estado"])
    dibujo.add(graf)
    for i, f in enumerate(reversed(filas)):
        y = graf.y + (i + 0.5) * graf.height / n - 3
        x = graf.x + graf.width * (f["resultado"]["porcentaje"] or 0) / 100 + 3
        dibujo.add(String(min(x, graf.x + graf.width - 28), y, f["resultado"]["porcentaje_texto"], fontSize=7))
    return dibujo


def pdf_organizacion(resumen: dict, responsable: str) -> bytes:
    """Reporte de estado de todas las normas evaluadas de una organización."""
    org = resumen["organizacion"]
    est = _estilos()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.8 * cm,
                            title=f"Reporte de estado - {org.nombre}", author=responsable)
    fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
    hist = []
    hist.append(_p("Reporte de estado de aplicación de normas", est["titulo"]))
    hist.append(_p("Sistema ISO-Guía 29110 · Lista de verificación y tablero de estado", est["subtitulo"]))

    datos = [
        ["Organización / proyecto", org.nombre, "Fecha de generación", fecha],
        ["Tamaño del equipo", f"{org.numero_personas} personas" + ("" if org.es_vse else " (no es VSE)"),
         "Responsable del reporte", responsable],
        ["Perfil objetivo", org.perfil_objetivo, "Sector", org.sector or "—"],
    ]
    t = Table([[_p(c, est["celda_b"] if i % 2 == 0 else est["celda"]) for i, c in enumerate(f)] for f in datos],
              colWidths=[3.6 * cm, 5 * cm, 3.6 * cm, 5.2 * cm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced6")),
        ("BACKGROUND", (0, 0), (0, -1), GRIS_CLARO), ("BACKGROUND", (2, 0), (2, -1), GRIS_CLARO),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    hist += [t, Spacer(1, 8)]

    g = resumen["global"]
    kpis = [["Cumplimiento global", "Estado global", "Normas evaluadas", "Normas conformes", "Brechas abiertas"],
            [g["porcentaje_texto"], g["estado"], str(len(resumen["filas"])),
             str(resumen["normas_conformes"]), str(resumen["total_brechas"])]]
    tk = Table(kpis, colWidths=[3.48 * cm] * 5)
    tk.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), MARCA), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("FONTSIZE", (0, 1), (-1, 1), 12),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9ced6")),
        ("TOPPADDING", (0, 1), (-1, 1), 6), ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
    ]))
    hist += [tk, Spacer(1, 4),
             _p("El porcentaje global aplica la fórmula (C + 0,5×P) / (T − NA) × 100 sobre los ítems de todas "
                "las normas evaluadas.", est["nota"])]

    if not resumen["filas"]:
        hist.append(_p("La organización todavía no tiene evaluaciones registradas.", est["normal"]))
    else:
        hist.append(_p("Porcentaje de cumplimiento por norma", est["h2"]))
        hist.append(_grafico_barras(resumen["filas"]))
        hist.append(_p("Estado de cada norma", est["h2"]))
        filas = [_cab(["Norma", "%", "Estado", "C", "P", "NC", "NA", "Sin\nevaluar", "Evaluación", "Evaluador"], est)]
        for f in resumen["filas"]:
            r, e = f["resultado"], f["evaluacion"]
            c = r["conteo"]
            filas.append([
                _p(f"{f['norma'].designacion}\n{f['norma'].titulo}", est["celda"]),
                r["porcentaje_texto"], _p(r["estado"], est["celda"]),
                c["C"], c["P"], c["NC"], c["NA"], c["sin_evaluar"],
                _p(f"{e.fecha.strftime('%d/%m/%Y')}\n({'abierta' if e.abierta else 'cerrada'})", est["celda"]),
                _p(e.evaluador.nombre if e.evaluador else "—", est["celda"]),
            ])
        tabla = Table(filas, colWidths=[4.3 * cm, 1.3 * cm, 2.1 * cm, 0.8 * cm, 0.8 * cm, 0.9 * cm,
                                        0.9 * cm, 1.5 * cm, 1.9 * cm, 2.6 * cm], repeatRows=1)
        estilo = _estilo_tabla()
        for i, f in enumerate(resumen["filas"], start=1):
            estilo.add("TEXTCOLOR", (1, i), (1, i), colors.HexColor(f["resultado"]["color_estado"]))
            estilo.add("FONTNAME", (1, i), (1, i), "Helvetica-Bold")
        tabla.setStyle(estilo)
        hist.append(tabla)
        hist.append(Spacer(1, 4))
        hist.append(_p(NOTA_TABLA4, est["nota"]))

        for f in resumen["filas"]:
            hist.append(PageBreak())
            hist += _seccion_norma(f, est)

    doc.build(hist, onFirstPage=_pie(responsable, org.nombre), onLaterPages=_pie(responsable, org.nombre))
    return buffer.getvalue()


def _seccion_norma(fila, est):
    norma, r = fila["norma"], fila["resultado"]
    partes = [_p(f"{norma.designacion} — {norma.titulo}", est["h2"]),
              _p(f"Cumplimiento: {r['porcentaje_texto']} · Estado: {r['estado']}. {r['interpretacion']}", est["normal"]),
              Spacer(1, 6)]
    if len(fila["historial"]) > 1:
        evol = " → ".join(
            f"{h.fecha.strftime('%d/%m/%Y')}: {cm_.formatear_porcentaje(h.porcentaje)}" for h in fila["historial"])
        partes.append(_p(f"Historial de evaluaciones: {evol}", est["normal"]))
        partes.append(Spacer(1, 6))
    filas = [_cab(["Proceso / actividad", "%", "Estado", "C", "P", "NC", "NA", "Total"], est)]
    for pr in r["por_proceso"]:
        c = pr["conteo"]
        filas.append([_p(pr["nombre"], est["celda_b"]), pr["porcentaje_texto"], _p(pr["estado"], est["celda"]),
                      c["C"], c["P"], c["NC"], c["NA"], c["total"]])
        for ap in [a for a in r["por_apartado"] if a["proceso"] == pr["nombre"]]:
            c = ap["conteo"]
            filas.append([_p(f"   {ap['codigo']} {ap['nombre']}", est["celda"]), ap["porcentaje_texto"],
                          _p(ap["estado"], est["celda"]), c["C"], c["P"], c["NC"], c["NA"], c["total"]])
    t = Table(filas, colWidths=[7.2 * cm, 1.4 * cm, 2.4 * cm, 0.9 * cm, 0.9 * cm, 0.9 * cm, 0.9 * cm, 1.1 * cm],
              repeatRows=1)
    t.setStyle(_estilo_tabla())
    partes += [_p("Resultado por proceso y actividad", est["h3"]), t]

    partes.append(_p(f"Brechas pendientes ({len(r['brechas'])})", est["h3"]))
    if not r["brechas"]:
        partes.append(_p("No hay ítems con No cumple o Cumple parcialmente.", est["normal"]))
    else:
        filas = [_cab(["Ítem", "Requisito", "Valor", "Observación", "Acción de mejora", "Responsable"], est)]
        for b in r["brechas"]:
            it, resp = b["item"], b["respuesta"]
            filas.append([_p(it.codigo, est["celda_b"]), _p(it.enunciado, est["celda"]),
                          _p(cm_.ETIQUETAS.get(resp.valor, "—"), est["celda"]), _p(resp.observacion, est["celda"]),
                          _p(resp.accion_mejora or "Por definir", est["celda"]),
                          _p(resp.responsable or "—", est["celda"])])
        t = Table(filas, colWidths=[1.4 * cm, 4.6 * cm, 1.9 * cm, 3.4 * cm, 3.6 * cm, 2.4 * cm], repeatRows=1)
        estilo = _estilo_tabla(colors.HexColor("#7b241c"))
        t.setStyle(estilo)
        partes.append(t)
    if r["items_sin_evidencia"]:
        codigos = ", ".join(i.codigo for i in r["items_sin_evidencia"][:40])
        partes.append(Spacer(1, 4))
        partes.append(_p(f"Ítems marcados como Cumple sin evidencia adjunta ({len(r['items_sin_evidencia'])}): "
                         f"{codigos}{' …' if len(r['items_sin_evidencia']) > 40 else ''}", est["nota"]))
    return partes


def pdf_evaluacion(evaluacion, responsable: str) -> bytes:
    """Detalle completo de la lista de verificación de una evaluación."""
    est = _estilos()
    res = ev.resumen_evaluacion(evaluacion)
    norma, org = evaluacion.norma, evaluacion.organizacion
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.6 * cm,
                            title=f"Lista de verificación {norma.codigo} - {org.nombre}", author=responsable)
    hist = [
        _p(f"Lista de verificación · {norma.designacion}", est["titulo"]),
        _p(f"{norma.titulo} · {org.nombre} · Evaluación #{evaluacion.id} "
           f"({'abierta' if evaluacion.abierta else 'cerrada'}) del {evaluacion.fecha.strftime('%d/%m/%Y')} · "
           f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')} por {responsable}", est["subtitulo"]),
        _p(f"Cumplimiento: {res['porcentaje_texto']} · Estado: {res['estado']} · "
           f"C={res['conteo']['C']}  P={res['conteo']['P']}  NC={res['conteo']['NC']}  NA={res['conteo']['NA']}  "
           f"Sin evaluar={res['conteo']['sin_evaluar']}  T={res['conteo']['total']}", est["normal"]),
        Spacer(1, 8),
    ]
    filas = [_cab(["Código", "Ítem a verificar", "Evidencia esperada", "Rol", "Valor", "Responsable", "Fecha",
                   "Observación / acción de mejora", "Evid."], est)]
    filas_proceso, filas_apartado = [], []
    for bloque in ev.checklist(evaluacion):
        filas_proceso.append(len(filas))
        filas.append([_p(bloque["proceso"], est["celda_b"]), "", "", "", "", "", "", "", ""])
        for ap in bloque["apartados"]:
            filas_apartado.append(len(filas))
            filas.append([_p(ap["apartado"].codigo, est["celda_b"]), _p(ap["apartado"].nombre, est["celda_b"]),
                          "", "", "", "", "", "", ""])
            for fila in ap["filas"]:
                it, r = fila["item"], fila["respuesta"]
                obs = ""
                if r:
                    obs = r.observacion or ""
                    if r.accion_mejora:
                        obs += ("\n" if obs else "") + f"Acción: {r.accion_mejora}"
                filas.append([
                    _p(it.codigo, est["celda"]), _p(it.enunciado, est["celda"]),
                    _p(it.producto_esperado, est["celda"]), _p(it.rol_responsable, est["celda"]),
                    _p(cm_.ETIQUETAS.get(r.valor, "Sin evaluar") if r else "Sin evaluar", est["celda"]),
                    _p(r.responsable if r else "", est["celda"]),
                    _p(r.fecha.strftime("%d/%m/%Y") if r and r.fecha else "", est["celda"]),
                    _p(obs, est["celda"]), str(len(r.evidencias)) if r else "0",
                ])
    t = Table(filas, colWidths=[1.6 * cm, 6.2 * cm, 3.6 * cm, 1.6 * cm, 2.2 * cm, 2.4 * cm, 1.8 * cm,
                                6.0 * cm, 1.0 * cm], repeatRows=1)
    estilo = _estilo_tabla()
    for i in filas_proceso:
        estilo.add("BACKGROUND", (0, i), (-1, i), colors.HexColor("#c9d9ef"))
        estilo.add("SPAN", (0, i), (-1, i))
    for i in filas_apartado:
        estilo.add("BACKGROUND", (0, i), (-1, i), colors.HexColor("#e6eef9"))
        estilo.add("SPAN", (1, i), (-1, i))
    t.setStyle(estilo)
    hist += [t, Spacer(1, 6),
             _p("* = ítem mínimo de la Tabla 7 de la guía de la actividad (cuando aplica). " + NOTA_TABLA4, est["nota"])]
    doc.build(hist, onFirstPage=_pie(responsable, norma.codigo), onLaterPages=_pie(responsable, norma.codigo))
    return buffer.getvalue()


# --- Hoja de cálculo ------------------------------------------------------------

_BORDE = Border(*(Side(style="thin", color="C9CED6"),) * 4)
_CAB = PatternFill("solid", fgColor="163A66")
_FUENTE_CAB = Font(bold=True, color="FFFFFF")


def _cabecera(hoja, fila, valores):
    for col, valor in enumerate(valores, start=1):
        celda = hoja.cell(row=fila, column=col, value=valor)
        celda.fill, celda.font, celda.border = _CAB, _FUENTE_CAB, _BORDE
        celda.alignment = Alignment(wrap_text=True, vertical="center")


def _anchos(hoja, anchos):
    for i, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho


def xlsx_organizacion(resumen: dict, responsable: str) -> bytes:
    """Libro con resumen (fórmulas de la sección 4.5), brechas y una hoja por norma."""
    org = resumen["organizacion"]
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resumen"
    hoja["A1"] = "Reporte de estado de aplicación de normas — ISO-Guía 29110"
    hoja["A1"].font = Font(bold=True, size=14, color="163A66")
    meta = [("Organización / proyecto", org.nombre), ("Tamaño del equipo", org.numero_personas),
            ("Perfil objetivo", org.perfil_objetivo), ("Fecha de generación", datetime.now().strftime("%d/%m/%Y %H:%M")),
            ("Responsable del reporte", responsable)]
    for i, (k, v) in enumerate(meta, start=3):
        hoja.cell(row=i, column=1, value=k).font = Font(bold=True)
        hoja.cell(row=i, column=2, value=v)

    inicio = 10
    _cabecera(hoja, inicio, ["Código", "Designación", "Título", "C", "P", "NC", "NA", "Total (T)",
                             "Cumplimiento (%)", "Estado", "Evaluación", "Evaluador"])
    for k, f in enumerate(resumen["filas"], start=1):
        fila = inicio + k
        c = f["resultado"]["conteo"]
        e = f["evaluacion"]
        valores = [f["norma"].codigo, f["norma"].designacion, f["norma"].titulo, c["C"], c["P"], c["NC"],
                   c["NA"], c["total"]]
        for col, v in enumerate(valores, start=1):
            hoja.cell(row=fila, column=col, value=v).border = _BORDE
        # Fórmula de la sección 4.5, reproducible por el docente en la hoja.
        hoja.cell(row=fila, column=9, value=f'=IF(H{fila}-G{fila}=0,"",ROUND((D{fila}+0.5*E{fila})/(H{fila}-G{fila})*100,2))')
        hoja.cell(row=fila, column=10, value=(
            f'=IF(D{fila}+E{fila}+F{fila}+G{fila}=0,"No iniciado",IF(H{fila}-G{fila}=0,"No aplicable",'
            f'IF((D{fila}+0.5*E{fila})=(H{fila}-G{fila}),"Conforme",'
            f'IF((D{fila}+0.5*E{fila})*100>=80*(H{fila}-G{fila}),"Casi conforme",'
            f'IF((D{fila}+0.5*E{fila})*100>=40*(H{fila}-G{fila}),"En progreso","En inicio")))))'))
        hoja.cell(row=fila, column=11, value=f"{e.fecha.strftime('%d/%m/%Y')} ({'abierta' if e.abierta else 'cerrada'})")
        hoja.cell(row=fila, column=12, value=e.evaluador.nombre if e.evaluador else "")
        for col in range(9, 13):
            hoja.cell(row=fila, column=col).border = _BORDE
    ultima = inicio + len(resumen["filas"])
    if resumen["filas"]:
        total = ultima + 1
        hoja.cell(row=total, column=3, value="Organización (todas las normas)").font = Font(bold=True)
        for col in range(4, 9):
            letra = get_column_letter(col)
            hoja.cell(row=total, column=col, value=f"=SUM({letra}{inicio + 1}:{letra}{ultima})").font = Font(bold=True)
        hoja.cell(row=total, column=9,
                  value=f'=IF(H{total}-G{total}=0,"",ROUND((D{total}+0.5*E{total})/(H{total}-G{total})*100,2))').font = Font(bold=True)
        grafico = BarChart()
        grafico.type = "bar"
        grafico.title = "Cumplimiento por norma (%)"
        grafico.y_axis.scaling.min, grafico.y_axis.scaling.max = 0, 100
        grafico.add_data(Reference(hoja, min_col=9, min_row=inicio, max_row=ultima), titles_from_data=True)
        grafico.set_categories(Reference(hoja, min_col=1, min_row=inicio + 1, max_row=ultima))
        grafico.height, grafico.width = 8, 16
        hoja.add_chart(grafico, f"B{total + 3}")
    hoja.cell(row=3, column=4, value="Fórmula: Cumplimiento (%) = (C + 0,5×P) / (T − NA) × 100").font = Font(italic=True)
    hoja.cell(row=4, column=4, value=NOTA_TABLA4).font = Font(italic=True, color="5B6470")
    _anchos(hoja, [14, 26, 34, 6, 6, 6, 6, 9, 15, 15, 20, 22])

    brechas = libro.create_sheet("Brechas")
    _cabecera(brechas, 1, ["Norma", "Ítem", "Requisito", "Valor", "Observación", "Acción de mejora",
                           "Responsable", "Fecha"])
    fila = 2
    for f in resumen["filas"]:
        for b in f["resultado"]["brechas"]:
            it, r = b["item"], b["respuesta"]
            for col, v in enumerate([f["norma"].codigo, it.codigo, it.enunciado, cm_.ETIQUETAS[r.valor],
                                     r.observacion, r.accion_mejora, r.responsable,
                                     r.fecha.strftime("%d/%m/%Y") if r.fecha else ""], start=1):
                c = brechas.cell(row=fila, column=col, value=v)
                c.alignment = Alignment(wrap_text=True, vertical="top")
                c.border = _BORDE
            fila += 1
    _anchos(brechas, [13, 10, 50, 18, 40, 40, 20, 12])

    for f in resumen["filas"]:
        nombre = f["norma"].codigo[:31]
        h = libro.create_sheet(nombre)
        h["A1"] = f"{f['norma'].designacion} — {f['norma'].titulo}"
        h["A1"].font = Font(bold=True, size=12, color="163A66")
        h["A2"] = f"Cumplimiento: {f['resultado']['porcentaje_texto']} · Estado: {f['resultado']['estado']}"
        _cabecera(h, 4, ["Proceso", "Apartado", "Código", "Ítem a verificar", "Evidencia esperada", "Rol",
                         "Valor", "Responsable", "Fecha", "Observación", "Acción de mejora", "N.º evidencias"])
        fila = 5
        for bloque in ev.checklist(f["evaluacion"]):
            for ap in bloque["apartados"]:
                for x in ap["filas"]:
                    it, r = x["item"], x["respuesta"]
                    vals = [bloque["proceso"], f"{ap['apartado'].codigo} {ap['apartado'].nombre}", it.codigo,
                            it.enunciado, it.producto_esperado, it.rol_responsable,
                            (r.valor if r and r.valor else ""), (r.responsable if r else ""),
                            (r.fecha.strftime("%d/%m/%Y") if r and r.fecha else ""),
                            (r.observacion if r else ""), (r.accion_mejora if r else ""),
                            (len(r.evidencias) if r else 0)]
                    for col, v in enumerate(vals, start=1):
                        c = h.cell(row=fila, column=col, value=v)
                        c.alignment = Alignment(wrap_text=True, vertical="top")
                        c.border = _BORDE
                    fila += 1
        _anchos(h, [22, 26, 9, 48, 28, 10, 7, 18, 11, 36, 36, 10])
        h.freeze_panes = "D5"

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
