"""Administración del contenido (M7): familias, normas, apartados e ítems."""
from __future__ import annotations

from datetime import datetime

from app.datos import repositorios as repo
from app.datos.modelos import Apartado, Familia, GrupoDocumento, ItemVerificacion, Norma
from app.extensiones import db
from app.negocio.importador import CAMPOS_NORMA, TIPOS_ACCESO


class ErrorContenido(Exception):
    pass


def _req(datos, campo, etiqueta, minimo=1):
    valor = (datos.get(campo) or "").strip()
    if len(valor) < minimo:
        raise ErrorContenido(f"El campo «{etiqueta}» es obligatorio.")
    return valor


def _entero(datos, campo, defecto=0):
    try:
        return int(datos.get(campo) or defecto)
    except (TypeError, ValueError):
        raise ErrorContenido(f"«{campo}» debe ser un número entero.")


# --- Familias -------------------------------------------------------------------

def guardar_familia(datos: dict, familia: Familia | None = None) -> Familia:
    codigo = _req(datos, "codigo", "Código")
    otra = repo.familia_por_codigo(codigo)
    if otra and (familia is None or otra.id != familia.id):
        raise ErrorContenido("Ya existe una familia con ese código.")
    if familia is None:
        familia = Familia()
        db.session.add(familia)
    familia.codigo = codigo
    familia.nombre = _req(datos, "nombre", "Nombre")
    familia.descripcion = (datos.get("descripcion") or "").strip()
    familia.fuentes = (datos.get("fuentes") or "").strip()
    familia.activa = datos.get("activa") in ("1", "on", True, "true")
    familia.orden = _entero(datos, "orden")
    db.session.flush()
    # Grupos: una línea por grupo con el formato "codigo | nombre"
    texto_grupos = datos.get("grupos")
    if texto_grupos is not None:
        existentes = {g.codigo: g for g in familia.grupos}
        vistos = []
        for i, linea in enumerate(l for l in texto_grupos.splitlines() if l.strip()):
            partes = [p.strip() for p in linea.split("|")]
            cod = partes[0]
            nombre = partes[1] if len(partes) > 1 and partes[1] else cod
            grupo = existentes.get(cod) or GrupoDocumento(familia=familia, codigo=cod)
            grupo.nombre, grupo.orden = nombre, i + 1
            db.session.add(grupo)
            vistos.append(cod)
        for cod, grupo in existentes.items():
            if cod not in vistos:
                if grupo.normas:
                    raise ErrorContenido(f"El grupo «{grupo.nombre}» tiene normas; reasígnelas antes de quitarlo.")
                db.session.delete(grupo)
    db.session.commit()
    return familia


def eliminar_familia(familia: Familia) -> None:
    if any(n.evaluaciones for n in familia.normas):
        raise ErrorContenido("La familia tiene normas con evaluaciones registradas; no se puede eliminar. "
                             "Puede desactivarla.")
    db.session.delete(familia)
    db.session.commit()


# --- Normas ---------------------------------------------------------------------

def guardar_norma(datos: dict, familia: Familia, norma: Norma | None = None) -> Norma:
    codigo = _req(datos, "codigo", "Código")
    otra = repo.norma_por_codigo(codigo, familia.id)
    if otra and (norma is None or otra.id != norma.id):
        raise ErrorContenido("Ya existe una norma con ese código en la familia.")
    acceso = (datos.get("tipo_acceso") or "pago").strip()
    if acceso not in TIPOS_ACCESO:
        raise ErrorContenido("Tipo de acceso no válido.")
    for campo in ("enlace_oficial", "enlace_descarga"):
        url = (datos.get(campo) or "").strip()
        if url and not url.startswith(("http://", "https://")):
            raise ErrorContenido("Los enlaces deben empezar con http:// o https://")
    if norma is None:
        norma = Norma(familia=familia)
        db.session.add(norma)
    norma.codigo = codigo
    _req(datos, "designacion", "Designación")
    _req(datos, "titulo", "Título")
    for campo in CAMPOS_NORMA:
        if campo in datos:
            setattr(norma, campo, (datos.get(campo) or "").strip())
    norma.tipo_acceso = acceso
    norma.orden = _entero(datos, "orden", norma.orden or 0)
    grupo_id = datos.get("grupo_id")
    norma.grupo = next((g for g in familia.grupos if str(g.id) == str(grupo_id)), None)
    verificado = (datos.get("enlace_verificado") or "").strip()
    try:
        norma.enlace_verificado = datetime.strptime(verificado, "%Y-%m-%d").date() if verificado else None
    except ValueError:
        raise ErrorContenido("La fecha de verificación debe tener el formato AAAA-MM-DD.")
    ids = {int(x) for x in (datos.getlist("relacionadas") if hasattr(datos, "getlist") else datos.get("relacionadas") or [])}
    norma.relacionadas = [n for n in familia.normas if n.id in ids and n.id != norma.id]
    db.session.commit()
    return norma


def eliminar_norma(norma: Norma) -> None:
    if norma.evaluaciones:
        raise ErrorContenido("La norma tiene evaluaciones registradas; no se puede eliminar.")
    db.session.delete(norma)
    db.session.commit()


# --- Apartados e ítems ------------------------------------------------------------

def guardar_apartado(datos: dict, norma: Norma, apartado: Apartado | None = None) -> Apartado:
    codigo = _req(datos, "codigo", "Código")
    if any(a.codigo == codigo and (apartado is None or a.id != apartado.id) for a in norma.apartados):
        raise ErrorContenido("Ya existe un apartado con ese código en la norma.")
    if apartado is None:
        apartado = Apartado()
        norma.apartados.append(apartado)
    apartado.codigo = codigo
    apartado.nombre = _req(datos, "nombre", "Nombre")
    apartado.proceso = (datos.get("proceso") or "").strip()
    apartado.descripcion = (datos.get("descripcion") or "").strip()
    apartado.orden = _entero(datos, "orden", len(norma.apartados))
    db.session.commit()
    return apartado


def eliminar_apartado(apartado: Apartado) -> None:
    db.session.delete(apartado)
    db.session.commit()


def guardar_item(datos: dict, apartado: Apartado, item: ItemVerificacion | None = None) -> ItemVerificacion:
    codigo = _req(datos, "codigo", "Código")
    if any(i.codigo == codigo and (item is None or i.id != item.id) for i in apartado.items):
        raise ErrorContenido("Ya existe un ítem con ese código en el apartado.")
    if item is None:
        item = ItemVerificacion()
        apartado.items.append(item)
    item.codigo = codigo
    item.enunciado = _req(datos, "enunciado", "Enunciado", 5)
    item.producto_esperado = (datos.get("producto_esperado") or "").strip()
    item.rol_responsable = (datos.get("rol_responsable") or "").strip()
    item.orden = _entero(datos, "orden", len(apartado.items))
    db.session.commit()
    return item


def eliminar_item(item: ItemVerificacion) -> None:
    db.session.delete(item)
    db.session.commit()
