"""Carga y exportación del contenido de normas desde archivos YAML o JSON.

Permite que el docente revise o corrija el contenido sin recompilar (sección
4.8) y que se incorporen otras familias de normas (ISO 9001, ISO/IEC 25010…)
solo registrando contenido (sección 4.1).

Formatos aceptados
------------------
1. Archivo único (.yaml/.yml/.json) con las claves `familia` y `normas`.
2. Directorio con `familia.yaml` y una carpeta `normas/` con un archivo por
   norma (es el formato de `contenido/familias/iso-iec-29110`).

La carga es idempotente: los elementos se identifican por su código, de modo
que volver a cargar un archivo corregido actualiza el contenido sin borrar las
evaluaciones existentes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

from app.datos.modelos import Apartado, Familia, GrupoDocumento, ItemVerificacion, Norma
from app.extensiones import db

TIPOS_ACCESO = ("gratuito", "pago", "institucional")

CAMPOS_NORMA = (
    "designacion", "titulo", "titulo_oficial", "edicion", "edicion_referencia", "tipo_documento",
    "tipo", "audiencia", "proposito", "introduccion", "contenido_principal", "perfiles_relacionados",
    "palabras_clave", "enlace_oficial", "enlace_descarga", "tipo_acceso", "nota_acceso", "fuentes",
)


class ErrorImportacion(Exception):
    def __init__(self, errores):
        self.errores = errores if isinstance(errores, list) else [errores]
        super().__init__("; ".join(self.errores))


@dataclass
class ResultadoImportacion:
    familia: str = ""
    creadas: int = 0
    actualizadas: int = 0
    apartados: int = 0
    items: int = 0
    eliminados: int = 0
    avisos: list = field(default_factory=list)

    def resumen(self) -> str:
        return (f"{self.familia}: {self.creadas} normas nuevas, {self.actualizadas} actualizadas, "
                f"{self.apartados} apartados y {self.items} ítems procesados.")


# --- Lectura ------------------------------------------------------------------

def leer_texto(texto: str, nombre_archivo: str = "contenido.yaml") -> dict:
    try:
        if nombre_archivo.lower().endswith(".json"):
            datos = json.loads(texto)
        else:
            datos = yaml.safe_load(texto)
    except (yaml.YAMLError, json.JSONDecodeError) as error:
        raise ErrorImportacion(f"El archivo no tiene un formato YAML/JSON válido: {error}")
    if not isinstance(datos, dict):
        raise ErrorImportacion("El archivo debe contener un objeto con las claves 'familia' y 'normas'.")
    return datos


def leer_directorio(ruta: str | Path) -> dict:
    ruta = Path(ruta)
    archivo_familia = ruta / "familia.yaml"
    if not archivo_familia.is_file():
        raise ErrorImportacion(f"No existe {archivo_familia}")
    datos = leer_texto(archivo_familia.read_text(encoding="utf-8"), archivo_familia.name)
    normas = list(datos.get("normas") or [])
    carpeta = ruta / "normas"
    if carpeta.is_dir():
        for archivo in sorted(carpeta.iterdir()):
            if archivo.suffix.lower() in (".yaml", ".yml", ".json"):
                norma = leer_texto(archivo.read_text(encoding="utf-8"), archivo.name)
                normas.append(norma.get("norma", norma))
    datos["normas"] = normas
    return datos


def leer_ruta(ruta: str | Path) -> dict:
    ruta = Path(ruta)
    if ruta.is_dir():
        return leer_directorio(ruta)
    return leer_texto(ruta.read_text(encoding="utf-8"), ruta.name)


# --- Validación ---------------------------------------------------------------

def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, list):
        return "\n".join(str(v).strip() for v in valor)
    return str(valor).strip()


def validar(datos: dict) -> list[str]:
    errores = []
    fam = datos.get("familia")
    if not isinstance(fam, dict):
        return ["Falta la sección 'familia'."]
    for campo in ("codigo", "nombre"):
        if not _texto(fam.get(campo)):
            errores.append(f"La familia no tiene '{campo}'.")
    grupos = {(_texto(g.get("codigo"))) for g in fam.get("grupos") or [] if isinstance(g, dict)}
    normas = datos.get("normas")
    if not isinstance(normas, list) or not normas:
        errores.append("La sección 'normas' debe ser una lista con al menos una norma.")
        return errores
    codigos = set()
    for i, n in enumerate(normas, start=1):
        if not isinstance(n, dict):
            errores.append(f"Norma #{i}: debe ser un objeto.")
            continue
        codigo = _texto(n.get("codigo"))
        ref = codigo or f"#{i}"
        if not codigo:
            errores.append(f"Norma #{i}: falta 'codigo'.")
        elif codigo in codigos:
            errores.append(f"Norma {codigo}: código repetido.")
        codigos.add(codigo)
        for campo in ("designacion", "titulo"):
            if not _texto(n.get(campo)):
                errores.append(f"Norma {ref}: falta '{campo}'.")
        acceso = _texto(n.get("tipo_acceso") or "pago").lower()
        if acceso not in TIPOS_ACCESO:
            errores.append(f"Norma {ref}: tipo_acceso debe ser uno de {', '.join(TIPOS_ACCESO)}.")
        grupo = _texto(n.get("grupo"))
        if grupo and grupo not in grupos:
            errores.append(f"Norma {ref}: el grupo '{grupo}' no está definido en la familia.")
        enlace = _texto(n.get("enlace_oficial"))
        if enlace and not enlace.startswith(("http://", "https://")):
            errores.append(f"Norma {ref}: enlace_oficial debe empezar con http(s)://")
        cod_ap = set()
        for a in n.get("apartados") or []:
            ca = _texto(a.get("codigo"))
            if not ca or not _texto(a.get("nombre")):
                errores.append(f"Norma {ref}: cada apartado necesita 'codigo' y 'nombre'.")
            if ca in cod_ap:
                errores.append(f"Norma {ref}: apartado {ca} repetido.")
            cod_ap.add(ca)
            cod_it = set()
            for it in a.get("items") or []:
                ci = _texto(it.get("codigo"))
                if not ci or not _texto(it.get("enunciado")):
                    errores.append(f"Norma {ref}, apartado {ca}: cada ítem necesita 'codigo' y 'enunciado'.")
                if ci in cod_it:
                    errores.append(f"Norma {ref}, apartado {ca}: ítem {ci} repetido.")
                cod_it.add(ci)
    for n in normas:
        if isinstance(n, dict):
            for rel in n.get("relacionadas") or []:
                if _texto(rel) not in codigos:
                    errores.append(f"Norma {_texto(n.get('codigo'))}: la norma relacionada '{rel}' no existe en el archivo.")
    return errores


# --- Carga --------------------------------------------------------------------

def _fecha(valor):
    if not valor:
        return None
    if isinstance(valor, date):
        return valor
    return datetime.strptime(str(valor), "%Y-%m-%d").date()


def cargar(datos: dict, eliminar_faltantes: bool = False) -> ResultadoImportacion:
    """Valida y registra el contenido dentro de una transacción."""
    errores = validar(datos)
    if errores:
        raise ErrorImportacion(errores)
    res = ResultadoImportacion()
    try:
        fam_d = datos["familia"]
        familia = Familia.query.filter_by(codigo=_texto(fam_d["codigo"])).first()
        if familia is None:
            familia = Familia(codigo=_texto(fam_d["codigo"]))
            db.session.add(familia)
        familia.nombre = _texto(fam_d["nombre"])
        familia.descripcion = _texto(fam_d.get("descripcion"))
        familia.fuentes = _texto(fam_d.get("fuentes"))
        familia.activa = bool(fam_d.get("activa", True))
        familia.orden = int(fam_d.get("orden", familia.orden or 0) or 0)
        res.familia = familia.codigo
        db.session.flush()

        grupos = {g.codigo: g for g in familia.grupos}
        for i, g_d in enumerate(fam_d.get("grupos") or []):
            cod = _texto(g_d["codigo"])
            grupo = grupos.get(cod)
            if grupo is None:
                grupo = GrupoDocumento(familia=familia, codigo=cod)
                db.session.add(grupo)
                grupos[cod] = grupo
            grupo.nombre = _texto(g_d.get("nombre")) or cod
            grupo.descripcion = _texto(g_d.get("descripcion"))
            grupo.audiencia = _texto(g_d.get("audiencia"))
            grupo.orden = int(g_d.get("orden", i + 1))
        db.session.flush()

        existentes = {n.codigo: n for n in familia.normas}
        procesadas = {}
        for i, n_d in enumerate(datos["normas"]):
            cod = _texto(n_d["codigo"])
            norma = existentes.get(cod)
            if norma is None:
                norma = Norma(familia=familia, codigo=cod)
                db.session.add(norma)
                res.creadas += 1
            else:
                res.actualizadas += 1
            for campo in CAMPOS_NORMA:
                if campo in n_d:
                    setattr(norma, campo, _texto(n_d.get(campo)))
            norma.tipo_acceso = (norma.tipo_acceso or "pago").lower()
            norma.enlace_verificado = _fecha(n_d.get("enlace_verificado")) or norma.enlace_verificado
            norma.orden = int(n_d.get("orden", i + 1))
            norma.grupo = grupos.get(_texto(n_d.get("grupo"))) if n_d.get("grupo") else None
            _cargar_apartados(norma, n_d.get("apartados") or [], res, eliminar_faltantes)
            procesadas[cod] = norma
        db.session.flush()

        for n_d in datos["normas"]:
            norma = procesadas[_texto(n_d["codigo"])]
            if "relacionadas" in n_d:
                norma.relacionadas = [procesadas[_texto(r)] for r in n_d.get("relacionadas") or []]

        if eliminar_faltantes:
            for cod, norma in existentes.items():
                if cod not in procesadas and not norma.evaluaciones:
                    db.session.delete(norma)
                    res.eliminados += 1
                elif cod not in procesadas:
                    res.avisos.append(f"La norma {cod} no está en el archivo pero tiene evaluaciones; se conserva.")
        db.session.commit()
    except ErrorImportacion:
        db.session.rollback()
        raise
    except Exception as error:  # pragma: no cover - errores inesperados de BD
        db.session.rollback()
        raise ErrorImportacion(f"No se pudo guardar el contenido: {error}")
    return res


def _cargar_apartados(norma, apartados_d, res, eliminar_faltantes):
    existentes = {a.codigo: a for a in norma.apartados}
    vistos = set()
    for i, a_d in enumerate(apartados_d):
        cod = _texto(a_d["codigo"])
        vistos.add(cod)
        apartado = existentes.get(cod)
        if apartado is None:
            apartado = Apartado(codigo=cod)
            norma.apartados.append(apartado)
        apartado.nombre = _texto(a_d.get("nombre"))
        apartado.proceso = _texto(a_d.get("proceso"))
        apartado.descripcion = _texto(a_d.get("descripcion"))
        apartado.orden = int(a_d.get("orden", i + 1))
        res.apartados += 1
        items_exist = {it.codigo: it for it in apartado.items}
        vistos_it = set()
        for j, it_d in enumerate(a_d.get("items") or []):
            ci = _texto(it_d["codigo"])
            vistos_it.add(ci)
            item = items_exist.get(ci)
            if item is None:
                item = ItemVerificacion(codigo=ci)
                apartado.items.append(item)
            item.enunciado = _texto(it_d.get("enunciado"))
            item.producto_esperado = _texto(it_d.get("producto_esperado") or it_d.get("evidencia"))
            item.rol_responsable = _texto(it_d.get("rol") or it_d.get("rol_responsable"))
            item.orden = int(it_d.get("orden", j + 1))
            res.items += 1
        if eliminar_faltantes:
            for ci, item in items_exist.items():
                if ci not in vistos_it:
                    apartado.items.remove(item)
                    res.eliminados += 1
    if eliminar_faltantes:
        for cod, apartado in existentes.items():
            if cod not in vistos:
                norma.apartados.remove(apartado)
                res.eliminados += 1


# --- Exportación --------------------------------------------------------------

def exportar(familia: Familia) -> dict:
    """Devuelve la familia completa en el formato de archivo único."""
    return {
        "familia": {
            "codigo": familia.codigo,
            "nombre": familia.nombre,
            "descripcion": familia.descripcion,
            "fuentes": familia.fuentes,
            "grupos": [
                {"codigo": g.codigo, "nombre": g.nombre, "descripcion": g.descripcion,
                 "audiencia": g.audiencia, "orden": g.orden}
                for g in familia.grupos
            ],
        },
        "normas": [
            {
                "codigo": n.codigo,
                "grupo": n.grupo.codigo if n.grupo else None,
                **{campo: getattr(n, campo) for campo in CAMPOS_NORMA},
                "enlace_verificado": n.enlace_verificado.isoformat() if n.enlace_verificado else None,
                "orden": n.orden,
                "relacionadas": [r.codigo for r in n.relacionadas],
                "apartados": [
                    {
                        "codigo": a.codigo, "nombre": a.nombre, "proceso": a.proceso,
                        "descripcion": a.descripcion, "orden": a.orden,
                        "items": [
                            {"codigo": it.codigo, "enunciado": it.enunciado,
                             "producto_esperado": it.producto_esperado,
                             "rol": it.rol_responsable, "orden": it.orden}
                            for it in a.items
                        ],
                    }
                    for a in n.apartados
                ],
            }
            for n in familia.normas
        ],
    }


def exportar_texto(familia: Familia, formato: str = "yaml") -> str:
    datos = exportar(familia)
    if formato == "json":
        return json.dumps(datos, ensure_ascii=False, indent=2)
    return yaml.safe_dump(datos, allow_unicode=True, sort_keys=False, width=100)
