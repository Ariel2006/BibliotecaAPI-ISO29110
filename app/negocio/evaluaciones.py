"""Servicios de evaluación: listas de verificación, cálculo e historial.

Usa la capa de datos (modelos/repositorios) y las reglas puras de
`cumplimiento`. La capa de presentación solo llama a estas funciones.
"""
from __future__ import annotations

import os
import uuid
from collections import OrderedDict
from datetime import date, datetime
from urllib.parse import urlparse

from flask import current_app
from werkzeug.utils import secure_filename

from app.datos import repositorios as repo
from app.datos.modelos import Evaluacion, Evidencia, Organizacion, Respuesta, ahora
from app.extensiones import db
from app.negocio import cumplimiento as cm


class ErrorNegocio(Exception):
    """Error de validación de una regla del negocio (se muestra al usuario)."""


# --- Organizaciones (RF-05) ---------------------------------------------------

PERFILES = ("Entrada", "Básico", "Intermedio", "Avanzado")


def validar_datos_organizacion(datos: dict) -> dict:
    nombre = (datos.get("nombre") or "").strip()
    if len(nombre) < 3:
        raise ErrorNegocio("El nombre de la organización debe tener al menos 3 caracteres.")
    try:
        personas = int(datos.get("numero_personas") or 0)
    except (TypeError, ValueError):
        raise ErrorNegocio("El tamaño del equipo debe ser un número entero.")
    if personas < 1 or personas > 10000:
        raise ErrorNegocio("El tamaño del equipo debe estar entre 1 y 10 000 personas.")
    perfil = (datos.get("perfil_objetivo") or "Básico").strip()
    if perfil not in PERFILES:
        raise ErrorNegocio("Perfil objetivo no válido.")
    return {
        "nombre": nombre[:200],
        "numero_personas": personas,
        "perfil_objetivo": perfil,
        "sector": (datos.get("sector") or "").strip()[:120],
        "descripcion": (datos.get("descripcion") or "").strip(),
    }


def crear_organizacion(datos: dict, usuario) -> Organizacion:
    limpios = validar_datos_organizacion(datos)
    org = Organizacion(**limpios, creada_por=usuario)
    db.session.add(org)
    db.session.commit()
    return org


def actualizar_organizacion(org: Organizacion, datos: dict) -> Organizacion:
    for clave, valor in validar_datos_organizacion(datos).items():
        setattr(org, clave, valor)
    db.session.commit()
    return org


# --- Evaluaciones -------------------------------------------------------------

def obtener_o_crear_abierta(org: Organizacion, norma, usuario) -> Evaluacion:
    evaluacion = repo.evaluacion_abierta(org.id, norma.id)
    if evaluacion:
        return evaluacion
    evaluacion = Evaluacion(organizacion=org, norma=norma, evaluador=usuario,
                            estado_registro="abierta", estado=cm.NO_INICIADO, porcentaje=None)
    db.session.add(evaluacion)
    db.session.commit()
    return evaluacion


def nueva_evaluacion(org: Organizacion, norma, usuario, copiar_respuestas: bool = True) -> Evaluacion:
    """Inicia una nueva evaluación. La abierta anterior (si existe) se cierra."""
    anterior = repo.evaluacion_vigente(org.id, norma.id)
    if anterior and anterior.abierta:
        cerrar_evaluacion(anterior)
    nueva = Evaluacion(organizacion=org, norma=norma, evaluador=usuario, estado_registro="abierta")
    db.session.add(nueva)
    db.session.flush()
    if copiar_respuestas and anterior:
        for r in anterior.respuestas:
            db.session.add(Respuesta(
                evaluacion=nueva, item_id=r.item_id, valor=r.valor, observacion=r.observacion,
                responsable=r.responsable, fecha=r.fecha, accion_mejora=r.accion_mejora,
            ))
    db.session.flush()
    actualizar_instantanea(nueva)
    db.session.commit()
    return nueva


def cerrar_evaluacion(evaluacion: Evaluacion) -> Evaluacion:
    if not evaluacion.abierta:
        raise ErrorNegocio("La evaluación ya está cerrada.")
    actualizar_instantanea(evaluacion)
    evaluacion.estado_registro = "cerrada"
    evaluacion.fecha_cierre = ahora()
    db.session.commit()
    return evaluacion


def _parsear_fecha(valor) -> date | None:
    if valor in (None, ""):
        return None
    if isinstance(valor, date):
        return valor
    try:
        return datetime.strptime(str(valor).strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ErrorNegocio("La fecha debe tener el formato AAAA-MM-DD.")


def registrar_respuesta(evaluacion: Evaluacion, item_id: int, datos: dict) -> Respuesta:
    """Guarda el valor y los datos de un ítem (RF-07, RF-08, RF-12)."""
    if not evaluacion.abierta:
        raise ErrorNegocio("La evaluación está cerrada; inicie una nueva para modificarla.")
    item = repo.item_por_id(item_id)
    if item is None or item.apartado.norma_id != evaluacion.norma_id:
        raise ErrorNegocio("El ítem no pertenece a la norma evaluada.")

    respuesta = Respuesta.query.filter_by(evaluacion_id=evaluacion.id, item_id=item.id).first()
    if respuesta is None:
        respuesta = Respuesta(evaluacion=evaluacion, item=item)
        db.session.add(respuesta)

    if "valor" in datos:
        try:
            respuesta.valor = cm.normalizar_valor(datos.get("valor"))
        except cm.ValorInvalido as error:
            raise ErrorNegocio(str(error))
    for campo, limite in (("observacion", 4000), ("responsable", 120), ("accion_mejora", 4000)):
        if campo in datos:
            setattr(respuesta, campo, (datos.get(campo) or "").strip()[:limite])
    if "fecha" in datos:
        respuesta.fecha = _parsear_fecha(datos.get("fecha"))
    if respuesta.valor and respuesta.fecha is None:
        respuesta.fecha = date.today()

    db.session.flush()
    actualizar_instantanea(evaluacion)
    db.session.commit()
    return respuesta


def actualizar_instantanea(evaluacion: Evaluacion) -> dict:
    res = resumen_evaluacion(evaluacion)
    evaluacion.porcentaje = res["porcentaje"]
    evaluacion.estado = res["estado"]
    return res


# --- Evidencias (RF-08) -------------------------------------------------------

def _extension_permitida(nombre: str) -> bool:
    if "." not in nombre:
        return False
    return nombre.rsplit(".", 1)[1].lower() in current_app.config["EXTENSIONES_PERMITIDAS"]


def agregar_evidencia_archivo(respuesta: Respuesta, archivo, descripcion: str, usuario) -> Evidencia:
    if not respuesta.evaluacion.abierta:
        raise ErrorNegocio("La evaluación está cerrada.")
    if archivo is None or not archivo.filename:
        raise ErrorNegocio("Seleccione un archivo.")
    original = secure_filename(archivo.filename) or "evidencia"
    if not _extension_permitida(original):
        raise ErrorNegocio("Tipo de archivo no permitido.")
    carpeta = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(carpeta, exist_ok=True)
    interno = f"{uuid.uuid4().hex}.{original.rsplit('.', 1)[1].lower()}"
    archivo.save(os.path.join(carpeta, interno))
    evidencia = Evidencia(respuesta=respuesta, tipo="archivo", ruta=interno, nombre_original=original,
                          descripcion=(descripcion or "").strip()[:500], subido_por=usuario)
    db.session.add(evidencia)
    db.session.commit()
    return evidencia


def agregar_evidencia_enlace(respuesta: Respuesta, url: str, descripcion: str, usuario) -> Evidencia:
    if not respuesta.evaluacion.abierta:
        raise ErrorNegocio("La evaluación está cerrada.")
    url = (url or "").strip()
    partes = urlparse(url)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        raise ErrorNegocio("El enlace debe comenzar con http:// o https://")
    evidencia = Evidencia(respuesta=respuesta, tipo="enlace", ruta=url[:500], nombre_original="",
                          descripcion=(descripcion or "").strip()[:500], subido_por=usuario)
    db.session.add(evidencia)
    db.session.commit()
    return evidencia


def eliminar_evidencia(evidencia: Evidencia) -> None:
    if not evidencia.respuesta.evaluacion.abierta:
        raise ErrorNegocio("La evaluación está cerrada.")
    if evidencia.tipo == "archivo":
        ruta = os.path.join(current_app.config["UPLOAD_FOLDER"], evidencia.ruta)
        if os.path.isfile(ruta):
            os.remove(ruta)
    db.session.delete(evidencia)
    db.session.commit()


# --- Cálculos (RF-09 a RF-12) --------------------------------------------------

def _conteo_items(items, respuestas_por_item) -> cm.Conteo:
    valores = [respuestas_por_item[i.id].valor if i.id in respuestas_por_item else None for i in items]
    return cm.contar(valores, total=len(items))


def resumen_evaluacion(evaluacion: Evaluacion) -> dict:
    """Porcentaje y estado de la norma, por proceso y por apartado; brechas."""
    norma = evaluacion.norma
    respuestas = {r.item_id: r for r in evaluacion.respuestas}
    items = norma.items
    conteo = _conteo_items(items, respuestas)
    res = cm.resultado(conteo)

    por_proceso: "OrderedDict[str, list]" = OrderedDict()
    por_apartado = []
    for apartado in norma.apartados:
        clave = apartado.proceso or "General"
        por_proceso.setdefault(clave, []).extend(apartado.items)
        r_ap = cm.resultado(_conteo_items(apartado.items, respuestas))
        r_ap.update({"codigo": apartado.codigo, "nombre": apartado.nombre, "proceso": clave})
        por_apartado.append(r_ap)

    procesos = []
    for nombre, its in por_proceso.items():
        r_pr = cm.resultado(_conteo_items(its, respuestas))
        r_pr["nombre"] = nombre
        procesos.append(r_pr)

    brechas, sin_evidencia = [], []
    for item in items:
        r = respuestas.get(item.id)
        if r is None or r.valor is None:
            continue
        if r.valor in ("NC", "P"):
            brechas.append({"item": item, "respuesta": r})
        if r.valor == "C" and not r.evidencias:
            sin_evidencia.append(item)

    res.update({
        "evaluacion": evaluacion,
        "por_proceso": procesos,
        "por_apartado": por_apartado,
        "brechas": brechas,
        "items_sin_evidencia": sin_evidencia,
    })
    return res


def resumen_organizacion(org: Organizacion) -> dict:
    """Resultado por norma (evaluación vigente) y agregado de la organización.

    El porcentaje de la organización aplica la misma fórmula sobre la suma de
    los ítems de todas las normas evaluadas (promedio ponderado por ítems).
    """
    filas = []
    total = cm.Conteo(total=0)
    for norma in repo.normas_evaluadas(org.id):
        vigente = repo.evaluacion_vigente(org.id, norma.id)
        res = resumen_evaluacion(vigente)
        conteo = cm.Conteo(total=res["conteo"]["total"], c=res["conteo"]["C"], p=res["conteo"]["P"],
                           nc=res["conteo"]["NC"], na=res["conteo"]["NA"])
        total = total + conteo
        historial = repo.evaluaciones_de(org.id, norma.id)
        filas.append({"norma": norma, "evaluacion": vigente, "resultado": res,
                      "historial": historial, "n_evaluaciones": len(historial)})
    global_res = cm.resultado(total)
    conformes = sum(1 for f in filas if f["resultado"]["estado"] == cm.CONFORME)
    brechas = sum(len(f["resultado"]["brechas"]) for f in filas)
    return {"organizacion": org, "filas": filas, "global": global_res,
            "normas_conformes": conformes, "total_brechas": brechas}


def serie_historial(org_id: int, norma_id: int) -> list[dict]:
    """Datos para el gráfico de evolución en el tiempo (RF-14)."""
    serie = []
    for ev in repo.evaluaciones_de(org_id, norma_id):
        res = resumen_evaluacion(ev) if ev.abierta else None
        pct = res["porcentaje"] if res else ev.porcentaje
        estado = res["estado"] if res else ev.estado
        serie.append({
            "id": ev.id,
            "fecha": (ev.fecha_cierre or ev.fecha).strftime("%Y-%m-%d"),
            "porcentaje": pct,
            "estado": estado,
            "abierta": ev.abierta,
        })
    return serie


def checklist(evaluacion: Evaluacion) -> list[dict]:
    """Estructura proceso → apartado → ítems con su respuesta (RF-06)."""
    respuestas = {r.item_id: r for r in evaluacion.respuestas}
    procesos: "OrderedDict[str, list]" = OrderedDict()
    for apartado in evaluacion.norma.apartados:
        procesos.setdefault(apartado.proceso or "General", []).append({
            "apartado": apartado,
            "filas": [{"item": i, "respuesta": respuestas.get(i.id)} for i in apartado.items],
        })
    return [{"proceso": nombre, "apartados": aps} for nombre, aps in procesos.items()]
