"""Servicios de la biblioteca digital (M1): capítulos, búsqueda y mapa."""
from __future__ import annotations

import re
import unicodedata

from app.datos import repositorios as repo


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para buscar 'evaluacion' y hallar 'evaluación'."""
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def capitulos(familia) -> list[dict]:
    """Índice tipo libro: cada grupo de documentos es un capítulo."""
    resultado = []
    sin_grupo = [n for n in familia.normas if n.grupo is None]
    for numero, grupo in enumerate(familia.grupos, start=1):
        resultado.append({"numero": numero, "grupo": grupo, "normas": list(grupo.normas)})
    if sin_grupo:
        resultado.append({"numero": len(resultado) + 1, "grupo": None, "normas": sin_grupo})
    return resultado


def secuencia_lectura(familia) -> list:
    """Orden de lectura de las fichas (para 'anterior' / 'siguiente')."""
    return [n for cap in capitulos(familia) for n in cap["normas"]]


def vecinos(familia, norma):
    orden = secuencia_lectura(familia)
    ids = [n.id for n in orden]
    if norma.id not in ids:
        return None, None
    i = ids.index(norma.id)
    anterior = orden[i - 1] if i > 0 else None
    siguiente = orden[i + 1] if i < len(orden) - 1 else None
    return anterior, siguiente


CAMPOS_BUSQUEDA = (
    ("codigo", "Código"), ("designacion", "Designación"), ("titulo", "Título"),
    ("titulo_oficial", "Título oficial"), ("palabras_clave", "Palabras clave"),
    ("proposito", "Propósito"), ("audiencia", "Audiencia"), ("introduccion", "Introducción"),
    ("contenido_principal", "Contenido principal"), ("perfiles_relacionados", "Perfiles"),
)


def _fragmento(texto: str, termino_norm: str, ancho: int = 90) -> str:
    plano = re.sub(r"\s+", " ", texto or "")
    pos = normalizar(plano).find(termino_norm)
    if pos < 0:
        return plano[: ancho * 2]
    inicio = max(0, pos - ancho)
    fin = min(len(plano), pos + len(termino_norm) + ancho)
    return ("… " if inicio > 0 else "") + plano[inicio:fin] + (" …" if fin < len(plano) else "")


def buscar(consulta: str, familia_id: int | None = None) -> dict:
    """Búsqueda por palabra clave en fichas e ítems de verificación.

    Todas las palabras de la consulta deben aparecer (búsqueda AND), sin
    distinguir mayúsculas ni tildes. El volumen de datos es pequeño, por lo
    que se filtra en memoria y funciona igual en SQLite y PostgreSQL.
    """
    terminos = [normalizar(t) for t in (consulta or "").split() if len(t.strip()) >= 2]
    if not terminos:
        return {"normas": [], "items_encontrados": [], "terminos": [], "items_total": 0}

    familias = [repo.familia_por_id(familia_id)] if familia_id else repo.familias_activas()
    normas_res, items_res = [], []
    for familia in [f for f in familias if f]:
        for norma in familia.normas:
            campos = {campo: getattr(norma, campo) or "" for campo, _ in CAMPOS_BUSQUEDA}
            todo = normalizar(" ".join(campos.values()))
            if all(t in todo for t in terminos):
                donde = [etq for campo, etq in CAMPOS_BUSQUEDA if terminos[0] in normalizar(campos[campo])]
                texto_base = norma.introduccion or norma.proposito
                for campo, _ in CAMPOS_BUSQUEDA:
                    if terminos[0] in normalizar(campos[campo]):
                        texto_base = campos[campo]
                        break
                normas_res.append({"norma": norma, "donde": donde,
                                   "fragmento": _fragmento(texto_base, terminos[0])})
            for apartado in norma.apartados:
                for item in apartado.items:
                    texto = " ".join([item.codigo, item.enunciado or "", item.producto_esperado or "",
                                      apartado.nombre or ""])
                    if all(t in normalizar(texto) for t in terminos):
                        items_res.append({"norma": norma, "apartado": apartado, "item": item})
    return {"normas": normas_res, "items_encontrados": items_res[:60], "terminos": terminos,
            "items_total": len(items_res)}


def resaltar(texto: str, terminos: list[str]) -> list[tuple[str, bool]]:
    """Divide el texto en segmentos (texto, resaltado) sin generar HTML."""
    if not texto or not terminos:
        return [(texto or "", False)]
    norm = normalizar(texto)
    marcas = [False] * len(texto)
    for t in terminos:
        inicio = norm.find(t)
        while inicio >= 0:
            for k in range(inicio, min(len(texto), inicio + len(t))):
                marcas[k] = True
            inicio = norm.find(t, inicio + 1)
    segmentos, actual, estado = [], "", marcas[0] if marcas else False
    for ch, m in zip(texto, marcas):
        if m != estado:
            segmentos.append((actual, estado))
            actual, estado = "", m
        actual += ch
    segmentos.append((actual, estado))
    return [s for s in segmentos if s[0]]


def mapa(familia) -> dict:
    """Calcula la disposición del mapa gráfico de la familia (RF-03).

    Columnas = grupos de documentos; filas = normas de cada grupo. Devuelve
    coordenadas para dibujar un SVG navegable en la plantilla.
    """
    caps = capitulos(familia)
    ancho_col, alto_nodo, sep_v, margen_sup, margen_izq, ancho_nodo = 250, 62, 16, 70, 20, 222
    max_filas = max((len(c["normas"]) for c in caps), default=1)
    columnas, nodos, posicion = [], [], {}
    for ci, cap in enumerate(caps):
        x = margen_izq + ci * ancho_col
        nombre = cap["grupo"].nombre if cap["grupo"] else "Otros"
        columnas.append({"x": x, "ancho": ancho_nodo, "nombre": nombre, "numero": cap["numero"]})
        for fi, norma in enumerate(cap["normas"]):
            y = margen_sup + fi * (alto_nodo + sep_v)
            nodos.append({"norma": norma, "x": x, "y": y, "ancho": ancho_nodo, "alto": alto_nodo})
            posicion[norma.id] = (x, y)
    aristas, vistos = [], set()
    for nodo in nodos:
        origen = nodo["norma"]
        for destino in origen.relacionadas:
            if destino.id not in posicion:
                continue
            clave = tuple(sorted((origen.id, destino.id)))
            if clave in vistos:
                continue
            vistos.add(clave)
            x1, y1 = posicion[origen.id]
            x2, y2 = posicion[destino.id]
            if x1 == x2:
                continue  # misma columna: la relación se ve en la ficha
            if x1 > x2:
                (x1, y1), (x2, y2) = (x2, y2), (x1, y1)
            aristas.append({
                "origen": origen.id, "destino": destino.id,
                "x1": x1 + ancho_nodo, "y1": y1 + alto_nodo / 2,
                "x2": x2, "y2": y2 + alto_nodo / 2,
            })
    ancho = margen_izq * 2 + max(1, len(caps)) * ancho_col - (ancho_col - ancho_nodo)
    alto = margen_sup + max_filas * (alto_nodo + sep_v) + 10
    return {"columnas": columnas, "nodos": nodos, "aristas": aristas, "ancho": ancho, "alto": alto}
