"""Capa de negocio del módulo M8 SoftQuality (gestión de calidad de proyectos).

Reglas principales
------------------
- Los códigos se generan solos por proyecto: RF-01 / RNF-01, T-001, CP-001,
  DEF-001 y PRY-001 por organización.
- Un requisito solo puede pasar a «Verificado» si tiene casos de prueba, el
  último resultado de todos ellos es «Aprobado» y no tiene defectos abiertos
  (puerta de calidad).
- Registrar una ejecución «Fallida» puede crear el defecto en el mismo paso.
- Un proyecto «Cerrado» queda como registro histórico de solo lectura.
- Las métricas y los criterios de salida se calculan siempre a partir de los
  datos (no se guardan), de modo que el tablero nunca queda desactualizado.
- Las evidencias pueden ligarse a un ítem de la lista de verificación del
  Perfil Básico (ISO/IEC 29110-5-1-2) y enviarse a la evaluación abierta de
  la organización: así lo que se produce en el proyecto alimenta el M4.
"""
from __future__ import annotations

import os
import re
import shutil
import uuid
from datetime import date, datetime
from urllib.parse import urlparse

from flask import current_app
from werkzeug.utils import secure_filename

from app.datos.modelos import Evidencia, ItemVerificacion, Norma, Respuesta, ahora
from app.datos.softquality import (
    DEFECTO_RESUELTO,
    ESTADOS_DEFECTO,
    ESTADOS_PROYECTO,
    ESTADOS_REQUISITO,
    ESTADOS_TAREA,
    PRIORIDADES,
    RESULTADOS_PRUEBA,
    SEVERIDADES,
    TIPOS_PRUEBA,
    TIPOS_REQUISITO,
    CasoPrueba,
    Defecto,
    EjecucionPrueba,
    EvidenciaCalidad,
    Proyecto,
    Requisito,
    Tarea,
)
from app.extensiones import db
from app.negocio import evaluaciones as ev

CODIGO_PERFIL_BASICO = "29110-5-1-2"

# Si la norma del Perfil Básico no está cargada se usa esta lista (Tabla 7 de la guía).
ACTIVIDADES_RESPALDO = (
    ("GP.1", "Planificación del proyecto", "Gestión del Proyecto (GP)"),
    ("GP.2", "Ejecución del plan del proyecto", "Gestión del Proyecto (GP)"),
    ("GP.3", "Evaluación y control del proyecto", "Gestión del Proyecto (GP)"),
    ("GP.4", "Cierre del proyecto", "Gestión del Proyecto (GP)"),
    ("IS.1", "Inicio de la implementación", "Implementación de Software (IS)"),
    ("IS.2", "Análisis de requisitos de software", "Implementación de Software (IS)"),
    ("IS.3", "Diseño arquitectónico y detallado", "Implementación de Software (IS)"),
    ("IS.4", "Construcción del software", "Implementación de Software (IS)"),
    ("IS.5", "Integración y pruebas del software", "Implementación de Software (IS)"),
    ("IS.6", "Entrega del producto", "Implementación de Software (IS)"),
)

# Clase visual (reutiliza los colores de estado del sistema) por categoría y valor.
CLASES = {
    "proyecto": {"Planificación": "no-iniciado", "En ejecución": "casi-conforme", "En pruebas": "en-progreso",
                 "Entregado": "conforme", "Cerrado": "conforme", "Suspendido": "no-aplicable"},
    "requisito": {"Propuesto": "no-iniciado", "Aprobado": "casi-conforme", "Implementado": "en-progreso",
                  "Verificado": "conforme", "Rechazado": "no-aplicable"},
    "tarea": {"Pendiente": "no-iniciado", "En curso": "casi-conforme", "Bloqueada": "en-inicio",
              "Completada": "conforme"},
    "resultado": {"Aprobado": "conforme", "Fallido": "en-inicio", "Bloqueado": "en-progreso",
                  "Sin ejecutar": "no-iniciado"},
    "severidad": {"Crítica": "en-inicio", "Alta": "en-progreso", "Media": "casi-conforme", "Baja": "no-iniciado"},
    "defecto": {"Abierto": "en-inicio", "En corrección": "en-progreso", "Corregido": "casi-conforme",
                "Verificado": "conforme", "Cerrado": "conforme", "Rechazado": "no-aplicable"},
    "calidad": {"Listo para entregar": "conforme", "En curso": "en-progreso", "En riesgo": "en-inicio",
                "Sin datos": "no-iniciado"},
    "prioridad": {"Alta": "en-inicio", "Media": "en-progreso", "Baja": "no-iniciado"},
}
COLORES = {"no-iniciado": "#9aa1ab", "en-inicio": "#b03a2e", "en-progreso": "#b9770e",
           "casi-conforme": "#2471a3", "conforme": "#1e8449", "no-aplicable": "#6c5b7b"}

UMBRAL_APROBACION_RIESGO = 70.0   # % de casos aprobados bajo el cual el proyecto está en riesgo


class ErrorCalidad(Exception):
    """Error de validación o de regla de negocio de SoftQuality."""


def clase(categoria: str, valor: str) -> str:
    return CLASES.get(categoria, {}).get(valor, "no-iniciado")


def color(categoria: str, valor: str) -> str:
    return COLORES[clase(categoria, valor)]


# --- Catálogos dependientes del contenido -------------------------------------------

def norma_perfil_basico() -> Norma | None:
    return Norma.query.filter_by(codigo=CODIGO_PERFIL_BASICO).first()


def actividades_perfil_basico() -> list[tuple[str, str, str]]:
    """Actividades GP.1–IS.6 leídas del contenido cargado (extensible)."""
    norma = norma_perfil_basico()
    if norma and norma.apartados:
        return [(a.codigo, a.nombre, a.proceso or "") for a in norma.apartados]
    return list(ACTIVIDADES_RESPALDO)


def items_perfil_basico() -> list[dict]:
    """Ítems de la lista de verificación del Perfil Básico agrupados por actividad."""
    norma = norma_perfil_basico()
    if norma is None:
        return []
    return [{"apartado": a, "items": list(a.items)} for a in norma.apartados]


def productos_perfil_basico() -> list[str]:
    """Productos de trabajo distintos que pide el Perfil Básico (sugerencias)."""
    vistos = []
    for bloque in items_perfil_basico():
        for item in bloque["items"]:
            for parte in re.split(r"[;,]\s*(?=[A-ZÁÉÍÓÚ])", item.producto_esperado or ""):
                nombre = re.sub(r"\s*\[.*?\]", "", parte).strip(" .")
                if nombre and nombre not in vistos:
                    vistos.append(nombre)
    return sorted(vistos, key=str.lower)


# --- Lectura y validación de datos ----------------------------------------------------

def _texto(datos, campo, etiqueta, requerido=False, minimo=0, maximo=None):
    valor = (datos.get(campo) or "").strip()
    if requerido and not valor:
        raise ErrorCalidad(f"El campo «{etiqueta}» es obligatorio.")
    if valor and len(valor) < minimo:
        raise ErrorCalidad(f"El campo «{etiqueta}» debe tener al menos {minimo} caracteres.")
    if maximo and len(valor) > maximo:
        raise ErrorCalidad(f"El campo «{etiqueta}» admite como máximo {maximo} caracteres.")
    return valor


def _opcion(datos, campo, etiqueta, opciones, defecto=None):
    valor = (datos.get(campo) or "").strip() or defecto
    if valor not in opciones:
        raise ErrorCalidad(f"Valor no válido para «{etiqueta}».")
    return valor


def _fecha(datos, campo, etiqueta):
    valor = (datos.get(campo) or "").strip()
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError as error:
        raise ErrorCalidad(f"«{etiqueta}» debe tener el formato AAAA-MM-DD.") from error


def _horas(datos, campo, etiqueta):
    valor = (str(datos.get(campo) or "")).strip().replace(",", ".")
    if not valor:
        return 0.0
    try:
        numero = float(valor)
    except ValueError as error:
        raise ErrorCalidad(f"«{etiqueta}» debe ser un número.") from error
    if numero < 0 or numero > 10000:
        raise ErrorCalidad(f"«{etiqueta}» debe estar entre 0 y 10 000 horas.")
    return round(numero, 2)


def _del_proyecto(modelo, proyecto, valor, etiqueta):
    """Devuelve el objeto referenciado validando que pertenezca al proyecto."""
    if valor in (None, "", "0"):
        return None
    try:
        objeto = db.session.get(modelo, int(valor))
    except (TypeError, ValueError):
        objeto = None
    if objeto is None or objeto.proyecto_id != proyecto.id:
        raise ErrorCalidad(f"«{etiqueta}» no pertenece a este proyecto.")
    return objeto


def _orden_fechas(inicio, fin, etiqueta_fin):
    if inicio and fin and fin < inicio:
        raise ErrorCalidad(f"«{etiqueta_fin}» no puede ser anterior a la fecha de inicio.")


def siguiente_codigo(prefijo: str, existentes, ancho: int = 3) -> str:
    """PRY-001, RF-01, T-001…: el mayor número usado con ese prefijo + 1."""
    patron = re.compile(rf"^{re.escape(prefijo)}-(\d+)$")
    numeros = [int(m.group(1)) for c in existentes if (m := patron.match(c or ""))]
    return f"{prefijo}-{(max(numeros) + 1) if numeros else 1:0{ancho}d}"


def _exigir_editable(proyecto: Proyecto):
    if not proyecto.editable:
        raise ErrorCalidad("El proyecto está cerrado; cambie su estado para volver a editarlo.")


# --- Proyectos ----------------------------------------------------------------------

def guardar_proyecto(datos, organizacion, usuario=None, proyecto: Proyecto | None = None) -> Proyecto:
    if organizacion is None:
        raise ErrorCalidad("Seleccione la organización a la que pertenece el proyecto.")
    nombre = _texto(datos, "nombre", "Nombre del proyecto", requerido=True, minimo=3, maximo=200)
    estado = _opcion(datos, "estado", "Estado", ESTADOS_PROYECTO, "Planificación")
    inicio = _fecha(datos, "fecha_inicio", "Fecha de inicio")
    fin_plan = _fecha(datos, "fecha_fin_plan", "Fecha de fin planificada")
    fin_real = _fecha(datos, "fecha_fin_real", "Fecha de fin real")
    _orden_fechas(inicio, fin_plan, "Fecha de fin planificada")
    _orden_fechas(inicio, fin_real, "Fecha de fin real")
    if proyecto is None:
        proyecto = Proyecto(organizacion=organizacion, creado_por=usuario,
                            codigo=siguiente_codigo("PRY", [p.codigo for p in organizacion.proyectos]))
        db.session.add(proyecto)
    elif proyecto.organizacion_id != organizacion.id:
        proyecto.organizacion = organizacion
        proyecto.codigo = siguiente_codigo("PRY", [p.codigo for p in organizacion.proyectos if p is not proyecto])
    proyecto.nombre = nombre
    proyecto.estado = estado
    proyecto.cliente = _texto(datos, "cliente", "Cliente", maximo=200)
    proyecto.responsable = _texto(datos, "responsable", "Gerente del proyecto", maximo=120)
    proyecto.descripcion = _texto(datos, "descripcion", "Descripción")
    proyecto.objetivo = _texto(datos, "objetivo", "Objetivo")
    proyecto.fecha_inicio, proyecto.fecha_fin_plan = inicio, fin_plan
    if estado in ("Entregado", "Cerrado") and fin_real is None:
        fin_real = date.today()
    proyecto.fecha_fin_real = fin_real
    db.session.commit()
    return proyecto


def eliminar_proyecto(proyecto: Proyecto) -> None:
    carpeta = current_app.config["UPLOAD_FOLDER"]
    for evidencia in proyecto.evidencias:
        if evidencia.tipo == "archivo":
            ruta = os.path.join(carpeta, evidencia.ruta)
            if os.path.isfile(ruta):
                os.remove(ruta)
    db.session.delete(proyecto)
    db.session.commit()


# --- Requisitos ----------------------------------------------------------------------

def estado_verificacion(requisito: Requisito) -> str:
    """Estado derivado de las pruebas: Sin pruebas, Pendiente, Con fallas o Aprobado."""
    if requisito.estado == "Rechazado":
        return "No aplica"
    if not requisito.casos:
        return "Sin pruebas"
    resultados = [c.ultimo_resultado for c in requisito.casos]
    if any(r in ("Fallido", "Bloqueado") for r in resultados) or any(d.abierto for d in requisito.defectos):
        return "Con fallas"
    if any(r == "Sin ejecutar" for r in resultados):
        return "Pendiente de ejecución"
    return "Aprobado"


def _puede_verificarse(requisito: Requisito) -> None:
    if not requisito.casos:
        raise ErrorCalidad(f"{requisito.codigo} no puede marcarse como «Verificado»: no tiene casos de prueba.")
    pendientes = [c.codigo for c in requisito.casos if c.ultimo_resultado != "Aprobado"]
    if pendientes:
        raise ErrorCalidad(f"{requisito.codigo} no puede marcarse como «Verificado»: el último resultado de "
                           f"{', '.join(pendientes)} no es «Aprobado».")
    abiertos = [d.codigo for d in requisito.defectos if d.abierto]
    if abiertos:
        raise ErrorCalidad(f"{requisito.codigo} no puede marcarse como «Verificado»: tiene defectos abiertos "
                           f"({', '.join(abiertos)}).")


def guardar_requisito(datos, proyecto: Proyecto, requisito: Requisito | None = None) -> Requisito:
    _exigir_editable(proyecto)
    titulo = _texto(datos, "titulo", "Título", requerido=True, minimo=3, maximo=255)
    tipo = _opcion(datos, "tipo", "Tipo", tuple(TIPOS_REQUISITO), "funcional")
    estado = _opcion(datos, "estado", "Estado", ESTADOS_REQUISITO, "Propuesto")
    prioridad = _opcion(datos, "prioridad", "Prioridad", PRIORIDADES, "Media")
    prefijo = "RF" if tipo == "funcional" else "RNF"
    estado_anterior = requisito.estado if requisito is not None else None
    # El código se calcula antes de crear el objeto (evita autoflush de un registro incompleto)
    if requisito is None:
        codigo = siguiente_codigo(prefijo, [r.codigo for r in proyecto.requisitos], 2)
        requisito = Requisito(proyecto=proyecto, codigo=codigo, tipo=tipo, titulo=titulo,
                              orden=len(proyecto.requisitos))
        db.session.add(requisito)
    elif requisito.tipo != tipo:
        requisito.codigo = siguiente_codigo(prefijo, [r.codigo for r in proyecto.requisitos if r is not requisito], 2)
    requisito.tipo, requisito.titulo, requisito.prioridad = tipo, titulo, prioridad
    requisito.descripcion = _texto(datos, "descripcion", "Descripción")
    requisito.criterio_aceptacion = _texto(datos, "criterio_aceptacion", "Criterio de aceptación")
    requisito.origen = _texto(datos, "origen", "Origen", maximo=160)
    if estado == "Verificado" and estado_anterior != "Verificado":
        _puede_verificarse(requisito)
    requisito.estado = estado
    db.session.commit()
    return requisito


# --- Tareas --------------------------------------------------------------------------

def guardar_tarea(datos, proyecto: Proyecto, tarea: Tarea | None = None) -> Tarea:
    _exigir_editable(proyecto)
    titulo = _texto(datos, "titulo", "Título", requerido=True, minimo=3, maximo=255)
    estado = _opcion(datos, "estado", "Estado", ESTADOS_TAREA, "Pendiente")
    actividad = (datos.get("actividad") or "").strip()
    if actividad and actividad not in [a[0] for a in actividades_perfil_basico()]:
        raise ErrorCalidad("La actividad debe ser una del Perfil Básico (GP.1 a IS.6).")
    requisito = _del_proyecto(Requisito, proyecto, datos.get("requisito_id"), "Requisito")
    inicio = _fecha(datos, "fecha_inicio", "Fecha de inicio")
    limite = _fecha(datos, "fecha_limite", "Fecha límite")
    fin = _fecha(datos, "fecha_fin", "Fecha de finalización")
    _orden_fechas(inicio, limite, "Fecha límite")
    _orden_fechas(inicio, fin, "Fecha de finalización")
    if estado == "Completada" and fin is None:
        fin = date.today()
    if estado != "Completada":
        fin = None
    if tarea is None:
        tarea = Tarea(proyecto=proyecto, codigo=siguiente_codigo("T", [t.codigo for t in proyecto.tareas]))
        db.session.add(tarea)
    tarea.titulo, tarea.estado, tarea.actividad, tarea.requisito = titulo, estado, actividad, requisito
    tarea.descripcion = _texto(datos, "descripcion", "Descripción")
    tarea.responsable = _texto(datos, "responsable", "Responsable", maximo=120)
    tarea.fecha_inicio, tarea.fecha_limite, tarea.fecha_fin = inicio, limite, fin
    tarea.horas_estimadas = _horas(datos, "horas_estimadas", "Horas estimadas")
    tarea.horas_reales = _horas(datos, "horas_reales", "Horas reales")
    db.session.commit()
    return tarea


def cambiar_estado_tarea(tarea: Tarea, estado: str) -> Tarea:
    _exigir_editable(tarea.proyecto)
    if estado not in ESTADOS_TAREA:
        raise ErrorCalidad("Estado de tarea no válido.")
    tarea.estado = estado
    if estado == "Completada":
        tarea.fecha_fin = tarea.fecha_fin or date.today()
    else:
        tarea.fecha_fin = None
    db.session.commit()
    return tarea


# --- Casos y ejecuciones de prueba -----------------------------------------------------

def guardar_caso(datos, proyecto: Proyecto, caso: CasoPrueba | None = None) -> CasoPrueba:
    _exigir_editable(proyecto)
    titulo = _texto(datos, "titulo", "Título", requerido=True, minimo=3, maximo=255)
    tipo = _opcion(datos, "tipo", "Tipo de prueba", TIPOS_PRUEBA, "Funcional")
    prioridad = _opcion(datos, "prioridad", "Prioridad", PRIORIDADES, "Media")
    requisito = _del_proyecto(Requisito, proyecto, datos.get("requisito_id"), "Requisito")
    if caso is None:
        caso = CasoPrueba(proyecto=proyecto, codigo=siguiente_codigo("CP", [c.codigo for c in proyecto.casos]))
        db.session.add(caso)
    caso.titulo, caso.tipo, caso.prioridad, caso.requisito = titulo, tipo, prioridad, requisito
    caso.precondiciones = _texto(datos, "precondiciones", "Precondiciones")
    caso.pasos = _texto(datos, "pasos", "Pasos")
    caso.resultado_esperado = _texto(datos, "resultado_esperado", "Resultado esperado")
    db.session.commit()
    return caso


def registrar_ejecucion(caso: CasoPrueba, datos) -> tuple[EjecucionPrueba, Defecto | None]:
    """Guarda una ejecución. Si falló y se pide, crea el defecto ligado."""
    proyecto = caso.proyecto
    _exigir_editable(proyecto)
    resultado = _opcion(datos, "resultado", "Resultado", RESULTADOS_PRUEBA)
    fecha = _fecha(datos, "fecha", "Fecha de ejecución") or date.today()
    if fecha > date.today():
        raise ErrorCalidad("La fecha de ejecución no puede estar en el futuro.")
    obtenido = _texto(datos, "resultado_obtenido", "Resultado obtenido")
    if resultado != "Aprobado" and not obtenido:
        raise ErrorCalidad("Describa el resultado obtenido cuando la prueba no se aprueba.")
    ejecucion = EjecucionPrueba(caso=caso, resultado=resultado, fecha=fecha, resultado_obtenido=obtenido,
                                ejecutor=_texto(datos, "ejecutor", "Ejecutor", maximo=120),
                                version=_texto(datos, "version", "Versión", maximo=40))
    db.session.add(ejecucion)
    defecto = None
    if resultado == "Fallido" and str(datos.get("crear_defecto", "")) in ("1", "on", "true"):
        severidad = _opcion(datos, "severidad", "Severidad", SEVERIDADES, "Media")
        defecto = Defecto(
            proyecto=proyecto, caso=caso, requisito=caso.requisito, severidad=severidad, estado="Abierto",
            codigo=siguiente_codigo("DEF", [d.codigo for d in proyecto.defectos]),
            titulo=f"Falla en {caso.codigo}: {caso.titulo}"[:255],
            descripcion=f"Esperado: {caso.resultado_esperado or '—'}\nObtenido: {obtenido}",
            fecha_reporte=fecha,
        )
        db.session.add(defecto)
    if resultado != "Aprobado" and caso.requisito is not None and caso.requisito.estado == "Verificado":
        caso.requisito.estado = "Implementado"     # la verificación deja de ser válida
    db.session.commit()
    return ejecucion, defecto


# --- Defectos ------------------------------------------------------------------------

def guardar_defecto(datos, proyecto: Proyecto, defecto: Defecto | None = None) -> Defecto:
    _exigir_editable(proyecto)
    titulo = _texto(datos, "titulo", "Título", requerido=True, minimo=3, maximo=255)
    severidad = _opcion(datos, "severidad", "Severidad", SEVERIDADES, "Media")
    estado = _opcion(datos, "estado", "Estado", ESTADOS_DEFECTO, "Abierto")
    caso = _del_proyecto(CasoPrueba, proyecto, datos.get("caso_id"), "Caso de prueba")
    requisito = _del_proyecto(Requisito, proyecto, datos.get("requisito_id"), "Requisito")
    if requisito is None and caso is not None:
        requisito = caso.requisito
    reporte = _fecha(datos, "fecha_reporte", "Fecha de reporte") or date.today()
    cierre = _fecha(datos, "fecha_cierre", "Fecha de cierre")
    _orden_fechas(reporte, cierre, "Fecha de cierre")
    if estado in DEFECTO_RESUELTO + ("Rechazado",):
        cierre = cierre or max(date.today(), reporte)
    else:
        cierre = None
    if estado in DEFECTO_RESUELTO and not _texto(datos, "solucion", "Solución"):
        raise ErrorCalidad("Indique la solución aplicada para verificar o cerrar el defecto.")
    if defecto is None:
        defecto = Defecto(proyecto=proyecto, codigo=siguiente_codigo("DEF", [d.codigo for d in proyecto.defectos]))
        db.session.add(defecto)
    defecto.titulo, defecto.severidad, defecto.estado = titulo, severidad, estado
    defecto.caso, defecto.requisito = caso, requisito
    defecto.descripcion = _texto(datos, "descripcion", "Descripción")
    defecto.solucion = _texto(datos, "solucion", "Solución")
    defecto.responsable = _texto(datos, "responsable", "Responsable", maximo=120)
    defecto.fecha_reporte, defecto.fecha_cierre = reporte, cierre
    if defecto.abierto and requisito is not None and requisito.estado == "Verificado":
        requisito.estado = "Implementado"
    db.session.commit()
    return defecto


def eliminar(objeto) -> None:
    """Elimina un requisito, tarea, caso o defecto de un proyecto editable."""
    _exigir_editable(objeto.proyecto)
    db.session.delete(objeto)
    db.session.commit()


# --- Evidencias de calidad y vínculo con la lista 29110 --------------------------------

def _item_perfil(valor) -> ItemVerificacion | None:
    if valor in (None, "", "0"):
        return None
    try:
        item = db.session.get(ItemVerificacion, int(valor))
    except (TypeError, ValueError):
        item = None
    if item is None or item.apartado.norma.codigo != CODIGO_PERFIL_BASICO:
        raise ErrorCalidad("El ítem elegido no pertenece a la lista de verificación del Perfil Básico.")
    return item


def agregar_evidencia(proyecto: Proyecto, datos, archivo, usuario) -> EvidenciaCalidad:
    _exigir_editable(proyecto)
    item = _item_perfil(datos.get("item_id"))
    producto = _texto(datos, "producto", "Producto del Perfil Básico", maximo=160)
    if not producto and item is not None:
        producto = re.sub(r"\s*\[.*?\]", "", item.producto_esperado or "").strip()[:160]
    descripcion = _texto(datos, "descripcion", "Descripción", maximo=500)
    if (datos.get("tipo") or "archivo") == "enlace":
        url = (datos.get("url") or "").strip()
        partes = urlparse(url)
        if partes.scheme not in ("http", "https") or not partes.netloc:
            raise ErrorCalidad("El enlace debe comenzar con http:// o https://")
        evidencia = EvidenciaCalidad(proyecto=proyecto, tipo="enlace", ruta=url[:500])
    else:
        if archivo is None or not archivo.filename:
            raise ErrorCalidad("Seleccione un archivo.")
        original = secure_filename(archivo.filename) or "evidencia"
        if "." not in original or original.rsplit(".", 1)[1].lower() not in current_app.config["EXTENSIONES_PERMITIDAS"]:
            raise ErrorCalidad("Tipo de archivo no permitido.")
        carpeta = current_app.config["UPLOAD_FOLDER"]
        os.makedirs(carpeta, exist_ok=True)
        interno = f"sq_{uuid.uuid4().hex}.{original.rsplit('.', 1)[1].lower()}"
        archivo.save(os.path.join(carpeta, interno))
        evidencia = EvidenciaCalidad(proyecto=proyecto, tipo="archivo", ruta=interno, nombre_original=original)
    evidencia.item, evidencia.producto, evidencia.descripcion, evidencia.subido_por = item, producto, descripcion, usuario
    db.session.add(evidencia)
    db.session.commit()
    return evidencia


def eliminar_evidencia(evidencia: EvidenciaCalidad) -> None:
    _exigir_editable(evidencia.proyecto)
    if evidencia.tipo == "archivo":
        ruta = os.path.join(current_app.config["UPLOAD_FOLDER"], evidencia.ruta)
        if os.path.isfile(ruta):
            os.remove(ruta)
    db.session.delete(evidencia)
    db.session.commit()


def enviar_a_lista(evidencia: EvidenciaCalidad, usuario):
    """Copia la evidencia al ítem 29110 en la evaluación abierta de la organización."""
    if evidencia.item is None:
        raise ErrorCalidad("Asigne primero el ítem del Perfil Básico al que respalda esta evidencia.")
    proyecto = evidencia.proyecto
    evaluacion = ev.obtener_o_crear_abierta(proyecto.organizacion, evidencia.item.apartado.norma, usuario)
    respuesta = Respuesta.query.filter_by(evaluacion_id=evaluacion.id, item_id=evidencia.item_id).first()
    if respuesta is None:
        respuesta = ev.registrar_respuesta(evaluacion, evidencia.item_id, {})
    marca = f"SoftQuality {proyecto.codigo} · EV-{evidencia.id}:"
    if Evidencia.query.filter(Evidencia.respuesta_id == respuesta.id,
                              Evidencia.descripcion.like(f"%EV-{evidencia.id}:%")).first():
        raise ErrorCalidad("Esta evidencia ya está en la lista de verificación vigente.")
    texto = f"{marca} {evidencia.producto or ''} {('— ' + evidencia.descripcion) if evidencia.descripcion else ''}"
    copia = Evidencia(respuesta=respuesta, tipo=evidencia.tipo, descripcion=" ".join(texto.split())[:500],
                      subido_por=usuario, nombre_original=evidencia.nombre_original)
    if evidencia.tipo == "archivo":
        carpeta = current_app.config["UPLOAD_FOLDER"]
        origen = os.path.join(carpeta, evidencia.ruta)
        if not os.path.isfile(origen):
            raise ErrorCalidad("No se encontró el archivo de la evidencia en el servidor.")
        copia.ruta = f"{uuid.uuid4().hex}.{evidencia.ruta.rsplit('.', 1)[1]}"
        shutil.copyfile(origen, os.path.join(carpeta, copia.ruta))
    else:
        copia.ruta = evidencia.ruta
    db.session.add(copia)
    evidencia.enviada_en = ahora()
    db.session.commit()
    return evaluacion


# --- Métricas, criterios de salida y trazabilidad ---------------------------------------

def _pct(parte, total):
    return round(parte / total * 100, 1) if total else None


def metricas(proyecto: Proyecto, hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    reqs = list(proyecto.requisitos)
    vigentes = [r for r in reqs if r.estado != "Rechazado"]
    casos = list(proyecto.casos)
    tareas = list(proyecto.tareas)
    defectos = list(proyecto.defectos)

    # Requisitos
    por_estado_req = {e: sum(r.estado == e for r in reqs) for e in ESTADOS_REQUISITO}
    aprobados = [r for r in vigentes if r.estado in ("Aprobado", "Implementado", "Verificado")]
    verificados = [r for r in vigentes if r.estado == "Verificado"]
    sin_casos = [r for r in vigentes if not r.casos]

    # Pruebas
    ultimos = {c.id: c.ultimo_resultado for c in casos}
    por_resultado = {k: sum(v == k for v in ultimos.values()) for k in RESULTADOS_PRUEBA + ("Sin ejecutar",)}
    ejecutados = len(casos) - por_resultado["Sin ejecutar"]
    casos_sin_req = [c for c in casos if c.requisito is None]

    # Defectos (los rechazados no cuentan como defectos reales)
    validos = [d for d in defectos if d.estado != "Rechazado"]
    abiertos = [d for d in validos if d.abierto]
    resueltos = [d for d in validos if d.estado in DEFECTO_RESUELTO]
    abiertos_sev = {s: sum(d.severidad == s for d in abiertos) for s in SEVERIDADES}
    criticos_altos = abiertos_sev["Crítica"] + abiertos_sev["Alta"]
    dias = [(d.fecha_cierre - d.fecha_reporte).days for d in resueltos if d.fecha_cierre and d.fecha_reporte]

    # Tareas y esfuerzo
    por_estado_tarea = {e: sum(t.estado == e for t in tareas) for e in ESTADOS_TAREA}
    completadas = [t for t in tareas if t.estado == "Completada"]
    atrasadas = [t for t in tareas if t.estado != "Completada" and t.fecha_limite and t.fecha_limite < hoy]
    est_total = sum(t.horas_estimadas or 0 for t in tareas)
    est_comp = sum(t.horas_estimadas or 0 for t in completadas)
    real_comp = sum(t.horas_reales or 0 for t in completadas)
    real_total = sum(t.horas_reales or 0 for t in tareas)
    avance = _pct(est_comp, est_total) if est_total else _pct(len(completadas), len(tareas))
    desviacion = round((real_comp - est_comp) / est_comp * 100, 1) if est_comp else None

    actividades = []
    for codigo, nombre, proceso in actividades_perfil_basico():
        del_codigo = [t for t in tareas if t.actividad == codigo]
        actividades.append({"codigo": codigo, "nombre": nombre, "proceso": proceso, "total": len(del_codigo),
                            "completadas": sum(t.estado == "Completada" for t in del_codigo)})

    # Cronograma: avance real frente al tiempo transcurrido
    tiempo = None
    if proyecto.fecha_inicio and proyecto.fecha_fin_plan and proyecto.fecha_fin_plan > proyecto.fecha_inicio:
        dur = (proyecto.fecha_fin_plan - proyecto.fecha_inicio).days
        tiempo = round(min(max((hoy - proyecto.fecha_inicio).days, 0), dur) / dur * 100, 1)

    resultado = {
        "requisitos": {
            "total": len(reqs), "vigentes": len(vigentes), "por_estado": por_estado_req,
            "aprobados_pct": _pct(len(aprobados), len(vigentes)),
            "verificados_pct": _pct(len(verificados), len(vigentes)),
            "sin_casos": sin_casos,
        },
        "pruebas": {
            "total": len(casos), "ejecutados": ejecutados, "por_resultado": por_resultado,
            "cobertura_pct": _pct(len(vigentes) - len(sin_casos), len(vigentes)),
            "ejecucion_pct": _pct(ejecutados, len(casos)),
            "aprobacion_pct": _pct(por_resultado["Aprobado"], ejecutados),
            "sin_requisito": casos_sin_req,
            "ejecuciones": sum(len(c.ejecuciones) for c in casos),
        },
        "defectos": {
            "total": len(validos), "abiertos": len(abiertos), "abiertos_por_severidad": abiertos_sev,
            "criticos_altos": criticos_altos, "rechazados": len(defectos) - len(validos),
            "densidad": round(len(validos) / len(vigentes), 2) if vigentes else None,
            "cierre_pct": _pct(len(resueltos), len(validos)),
            "dias_promedio_cierre": round(sum(dias) / len(dias), 1) if dias else None,
            "por_estado": {e: sum(d.estado == e for d in defectos) for e in ESTADOS_DEFECTO},
        },
        "tareas": {
            "total": len(tareas), "por_estado": por_estado_tarea, "completadas": len(completadas),
            "completadas_pct": _pct(len(completadas), len(tareas)), "atrasadas": atrasadas,
            "horas_estimadas": round(est_total, 1), "horas_reales": round(real_total, 1),
            "desviacion_esfuerzo_pct": desviacion, "por_actividad": actividades,
        },
        "cronograma": {"avance_pct": avance, "tiempo_pct": tiempo,
                       "indice": round(avance / tiempo, 2) if (avance is not None and tiempo) else None},
    }
    resultado["criterios"] = criterios_salida(resultado)
    resultado["estado_calidad"] = estado_calidad(resultado)
    resultado["alertas"] = alertas(resultado)
    return resultado


def criterios_salida(m: dict) -> list[dict]:
    """Condiciones para declarar el producto listo para la entrega (IS.5/IS.6)."""
    r, p, d, t = m["requisitos"], m["pruebas"], m["defectos"], m["tareas"]
    hay_reqs = r["vigentes"] > 0
    return [
        {"nombre": "Todos los requisitos vigentes tienen al menos un caso de prueba",
         "cumple": hay_reqs and not r["sin_casos"],
         "detalle": f"Cobertura {_fmt(p['cobertura_pct'])} ({_n(len(r['sin_casos']), 'requisito', 'requisitos')} sin casos)"},
        {"nombre": "Todos los casos de prueba fueron ejecutados",
         "cumple": p["total"] > 0 and p["ejecutados"] == p["total"],
         "detalle": f"{p['ejecutados']} de {p['total']} {'ejecutado' if p['total'] == 1 else 'ejecutados'}"},
        {"nombre": "El último resultado de todos los casos es «Aprobado»",
         "cumple": p["total"] > 0 and p["por_resultado"]["Aprobado"] == p["total"],
         "detalle": f"{_n(p['por_resultado']['Aprobado'], 'aprobado', 'aprobados')} · "
                    f"{_n(p['por_resultado']['Fallido'], 'fallido', 'fallidos')} · "
                    f"{_n(p['por_resultado']['Bloqueado'], 'bloqueado', 'bloqueados')}"},
        {"nombre": "No hay defectos críticos ni de severidad alta abiertos",
         "cumple": d["criticos_altos"] == 0,
         "detalle": f"{_n(d['criticos_altos'], 'crítico o alto abierto', 'críticos o altos abiertos')} · "
                    f"{_n(d['abiertos'], 'abierto', 'abiertos')} en total"},
        {"nombre": "Todos los requisitos vigentes están verificados",
         "cumple": hay_reqs and r["verificados_pct"] == 100.0,
         "detalle": f"Verificados {_fmt(r['verificados_pct'])}"},
        {"nombre": "Todas las tareas del plan están completadas",
         "cumple": t["total"] > 0 and t["completadas"] == t["total"],
         "detalle": f"{t['completadas']} de {t['total']} {'completada' if t['total'] == 1 else 'completadas'} · "
                    f"{_n(len(t['atrasadas']), 'atrasada', 'atrasadas')}"},
    ]


def estado_calidad(m: dict) -> str:
    if m["requisitos"]["vigentes"] == 0:
        return "Sin datos"
    if all(c["cumple"] for c in m["criterios"]):
        return "Listo para entregar"
    aprobacion = m["pruebas"]["aprobacion_pct"]
    if (m["defectos"]["criticos_altos"] > 0 or m["tareas"]["atrasadas"]
            or (aprobacion is not None and aprobacion < UMBRAL_APROBACION_RIESGO)):
        return "En riesgo"
    return "En curso"


def alertas(m: dict) -> list[str]:
    salida = []
    if m["defectos"]["criticos_altos"]:
        salida.append(_n(m["defectos"]["criticos_altos"], "defecto crítico o de severidad alta abierto.",
                         "defectos críticos o de severidad alta abiertos."))
    if m["tareas"]["atrasadas"]:
        codigos = ", ".join(t.codigo for t in m["tareas"]["atrasadas"][:6])
        salida.append(f"{_n(len(m['tareas']['atrasadas']), 'tarea atrasada', 'tareas atrasadas')}: {codigos}.")
    if m["requisitos"]["sin_casos"]:
        codigos = ", ".join(r.codigo for r in m["requisitos"]["sin_casos"][:8])
        salida.append(f"Requisitos sin casos de prueba: {codigos}.")
    aprob = m["pruebas"]["aprobacion_pct"]
    if aprob is not None and aprob < UMBRAL_APROBACION_RIESGO:
        salida.append(f"La tasa de aprobación de pruebas ({_fmt(aprob)}) está bajo el umbral del "
                      f"{UMBRAL_APROBACION_RIESGO:.0f} %.")
    if m["pruebas"]["sin_requisito"]:
        n = len(m["pruebas"]["sin_requisito"])
        salida.append(f"{_n(n, 'caso de prueba no está ligado', 'casos de prueba no están ligados')} a un requisito.")
    desv = m["tareas"]["desviacion_esfuerzo_pct"]
    if desv is not None and desv > 20:
        salida.append(f"El esfuerzo real supera al estimado en {_fmt(desv)} en las tareas completadas.")
    return salida


def _n(cantidad: int, singular: str, plural: str) -> str:
    """«1 tarea atrasada» / «2 tareas atrasadas»."""
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def _fmt(valor):
    return "—" if valor is None else f"{valor:.1f} %".replace(".", ",")


def matriz_trazabilidad(proyecto: Proyecto) -> dict:
    filas = []
    for r in proyecto.requisitos:
        derivado = estado_verificacion(r)
        filas.append({
            "requisito": r, "tareas": list(r.tareas), "casos": list(r.casos),
            "defectos_abiertos": [d for d in r.defectos if d.abierto],
            "verificacion": derivado,
            "inconsistente": r.estado == "Verificado" and derivado != "Aprobado",
        })
    return {"filas": filas,
            "casos_sin_requisito": [c for c in proyecto.casos if c.requisito is None],
            "tareas_sin_requisito": [t for t in proyecto.tareas if t.requisito is None]}


CLASE_VERIFICACION = {"No aplica": "no-aplicable", "Sin pruebas": "no-iniciado", "Pendiente de ejecución": "en-progreso",
                      "Con fallas": "en-inicio", "Aprobado": "conforme"}


def datos_graficos(proyecto: Proyecto, m: dict) -> dict:
    r, p, d = m["requisitos"], m["pruebas"], m["defectos"]
    return {
        "requisitos": {"etiquetas": list(r["por_estado"]), "valores": list(r["por_estado"].values()),
                       "colores": [color("requisito", e) for e in r["por_estado"]]},
        "pruebas": {"etiquetas": list(p["por_resultado"]), "valores": list(p["por_resultado"].values()),
                    "colores": [color("resultado", e) for e in p["por_resultado"]]},
        "defectos": {"etiquetas": list(d["abiertos_por_severidad"]),
                     "valores": list(d["abiertos_por_severidad"].values()),
                     "colores": [color("severidad", s) for s in d["abiertos_por_severidad"]],
                     "titulo": "Defectos abiertos"},
        "actividades": {"etiquetas": [a["codigo"] for a in m["tareas"]["por_actividad"]],
                        "nombres": [a["nombre"] for a in m["tareas"]["por_actividad"]],
                        "completadas": [a["completadas"] for a in m["tareas"]["por_actividad"]],
                        "pendientes": [a["total"] - a["completadas"] for a in m["tareas"]["por_actividad"]]},
    }


def resumen_proyectos(proyectos) -> list[dict]:
    filas = []
    for proyecto in proyectos:
        m = metricas(proyecto)
        filas.append({"proyecto": proyecto, "m": m})
    return filas
