"""Filtros de plantilla (formato de fechas, porcentajes y texto enriquecido)."""
import re

from markupsafe import Markup, escape

from app.negocio import cumplimiento
from app.negocio import softquality


def parrafos(texto):
    """Convierte texto plano en párrafos y listas HTML de forma segura.

    - Una línea en blanco separa párrafos.
    - Las líneas que empiezan con "- " forman una lista con viñetas.
    - **texto** se muestra en negrita.
    """
    if not texto:
        return Markup("")
    html, lista = [], []

    def cerrar_lista():
        if lista:
            html.append("<ul>" + "".join(f"<li>{li}</li>" for li in lista) + "</ul>")
            lista.clear()

    def formato(linea):
        seguro = str(escape(linea))
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", seguro)

    for bloque in re.split(r"\n\s*\n", str(texto).strip()):
        lineas = [l.rstrip() for l in bloque.splitlines() if l.strip()]
        parrafo = []
        for linea in lineas:
            if linea.lstrip().startswith(("- ", "• ")):
                if parrafo:
                    html.append(f"<p>{formato(' '.join(parrafo))}</p>")
                    parrafo = []
                lista.append(formato(linea.lstrip()[2:]))
            else:
                cerrar_lista()
                parrafo.append(linea.strip())
        if parrafo:
            cerrar_lista()
            html.append(f"<p>{formato(' '.join(parrafo))}</p>")
        cerrar_lista()
    return Markup("".join(html))


def lineas(texto):
    return [l.strip() for l in (texto or "").splitlines() if l.strip()]


def fecha(valor, formato="%d/%m/%Y"):
    return valor.strftime(formato) if valor else "—"


def fecha_hora(valor):
    return valor.strftime("%d/%m/%Y %H:%M") if valor else "—"


def anio(texto):
    """Primer año (4 dígitos) de un texto de edición: '2025 (1.ª edición…)' -> '2025'."""
    encontrado = re.search(r"(19|20)\d{2}", texto or "")
    return encontrado.group(0) if encontrado else (texto or "—")


_TITULOS = {"ing.", "ing", "dr.", "dra.", "lic.", "msc.", "mgtr.", "mgs.", "phd.", "sr.", "sra.", "de", "del", "la", "y"}


def partes_nombre(nombre: str) -> tuple[str, str]:
    """«Docente evaluador (Ing. Diego Gamboa)» → («Ing. Diego Gamboa», «Docente evaluador»)."""
    nombre = (nombre or "").strip()
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", nombre)
    if m and m.group(1).strip():
        return m.group(2).strip(), m.group(1).strip()
    return nombre, ""


def iniciales(nombre: str) -> str:
    """Iniciales para el avatar, sin títulos ni conectores: «Ing. Diego Gamboa» → «DG»."""
    principal, _ = partes_nombre(nombre)
    palabras = [p for p in re.split(r"\s+", principal) if p and p.lower() not in _TITULOS]
    letras = "".join(p[0] for p in palabras if p[0].isalpha())[:2]
    return (letras or "?").upper()


def nombre_corto(nombre: str) -> str:
    """Quita la aclaración final entre paréntesis: «DevAndina Software (organización de ejemplo)» → «DevAndina Software»."""
    nombre = (nombre or "").strip()
    corto = re.sub(r"\s*\([^()]*\)\s*$", "", nombre).strip()
    return corto or nombre


def aclaracion(nombre: str) -> str:
    """Texto final entre paréntesis: «DevAndina Software (organización de ejemplo)» → «organización de ejemplo»."""
    m = re.search(r"\(([^()]*)\)\s*$", (nombre or "").strip())
    return m.group(1).strip() if m else ""


def registrar_filtros(app):
    app.jinja_env.filters["nombre_principal"] = lambda n: partes_nombre(n)[0]
    app.jinja_env.filters["nombre_detalle"] = lambda n: partes_nombre(n)[1]
    app.jinja_env.filters["iniciales"] = iniciales
    app.jinja_env.filters["nombre_corto"] = nombre_corto
    app.jinja_env.filters["aclaracion"] = aclaracion
    app.jinja_env.filters["anio"] = anio
    app.jinja_env.filters["parrafos"] = parrafos
    app.jinja_env.filters["lineas"] = lineas
    app.jinja_env.filters["fecha"] = fecha
    app.jinja_env.filters["fecha_hora"] = fecha_hora
    app.jinja_env.filters["pct"] = cumplimiento.formatear_porcentaje
    app.jinja_env.filters["clase_estado"] = lambda e: cumplimiento.CLASE_ESTADO.get(e, "no-iniciado")
    app.jinja_env.filters["color_estado"] = lambda e: cumplimiento.COLOR_ESTADO.get(e, "#8a8f98")
    app.jinja_env.filters["etiqueta_valor"] = lambda v: cumplimiento.ETIQUETAS.get(v, "Sin evaluar")
    app.jinja_env.filters["sq"] = lambda valor, categoria: softquality.clase(categoria, valor)
    app.jinja_env.filters["horas"] = lambda v: "—" if v is None else f"{v:g}".replace(".", ",")
    app.jinja_env.filters["interpretacion"] = lambda e: cumplimiento.INTERPRETACION.get(e, "")
