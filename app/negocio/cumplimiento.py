"""Reglas de cálculo del porcentaje y del estado de aplicación (sección 4.5).

    Cumplimiento (%) = [ (C + 0,5 × P) / (T − NA) ] × 100

C: ítems que cumplen; P: cumplen parcialmente; T: total de ítems de la norma
(o del grupo que se calcula); NA: ítems que no aplican. Los ítems todavía sin
responder cuentan dentro de T y aportan 0, de modo que el indicador refleja el
avance real.

Este módulo no depende de Flask ni de la base de datos: son funciones puras,
fáciles de probar (tests/test_cumplimiento.py).

Decisiones documentadas en el informe técnico:
1. Los umbrales de la Tabla 4 se comparan con el valor exacto (sin redondear):
   [0, 40) En inicio, [40, 80) En progreso, [80, 100) Casi conforme, 100 Conforme.
   Así 39,6 % es "En inicio" aunque se muestre redondeado.
2. "No iniciado" se asigna solo cuando no hay ningún ítem evaluado. Si hay
   ítems evaluados y el resultado es 0 % (todo No cumple) el estado es
   "En inicio": la organización ya revisó la norma.
3. Si todos los ítems evaluados son "No aplica" y no queda ninguno aplicable
   (T − NA = 0), la fórmula no está definida: el porcentaje es None y el estado
   "No aplicable".
4. "Conforme" se decide con aritmética entera (2C + P == 2(T − NA)) para evitar
   errores de redondeo de coma flotante.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

VALORES = ("C", "P", "NC", "NA")
ETIQUETAS = {
    "C": "Cumple",
    "P": "Cumple parcialmente",
    "NC": "No cumple",
    "NA": "No aplica",
}

NO_INICIADO = "No iniciado"
EN_INICIO = "En inicio"
EN_PROGRESO = "En progreso"
CASI_CONFORME = "Casi conforme"
CONFORME = "Conforme"
NO_APLICABLE = "No aplicable"

ESTADOS = (NO_INICIADO, EN_INICIO, EN_PROGRESO, CASI_CONFORME, CONFORME)

INTERPRETACION = {
    NO_INICIADO: "La organización aún no ha revisado la norma.",
    EN_INICIO: "Existen prácticas aisladas; se requiere un plan de implantación.",
    EN_PROGRESO: "La mayoría de las prácticas está en marcha; persisten brechas relevantes.",
    CASI_CONFORME: "Faltan ajustes menores antes de una evaluación formal.",
    CONFORME: "Todos los ítems aplicables se cumplen con evidencia; listo para evaluación o auditoría.",
    NO_APLICABLE: "Todos los ítems evaluados se marcaron como No aplica.",
}

# Clase CSS / color asociado a cada estado (presentación y reportes)
CLASE_ESTADO = {
    NO_INICIADO: "no-iniciado",
    EN_INICIO: "en-inicio",
    EN_PROGRESO: "en-progreso",
    CASI_CONFORME: "casi-conforme",
    CONFORME: "conforme",
    NO_APLICABLE: "no-aplicable",
}

COLOR_ESTADO = {
    NO_INICIADO: "#8a8f98",
    EN_INICIO: "#c0392b",
    EN_PROGRESO: "#d68910",
    CASI_CONFORME: "#2874a6",
    CONFORME: "#1e8449",
    NO_APLICABLE: "#6c5b7b",
}


class ValorInvalido(ValueError):
    pass


def normalizar_valor(valor: Optional[str]) -> Optional[str]:
    """Convierte la entrada en C, P, NC, NA o None. Lanza ValorInvalido."""
    if valor is None:
        return None
    texto = str(valor).strip().upper()
    if texto in ("", "-", "NINGUNO", "SIN EVALUAR"):
        return None
    if texto not in VALORES:
        raise ValorInvalido(f"Valor de respuesta no válido: {valor!r}")
    return texto


@dataclass(frozen=True)
class Conteo:
    total: int
    c: int = 0
    p: int = 0
    nc: int = 0
    na: int = 0

    def __post_init__(self):
        for nombre in ("total", "c", "p", "nc", "na"):
            if getattr(self, nombre) < 0:
                raise ValueError(f"{nombre} no puede ser negativo")
        if self.c + self.p + self.nc + self.na > self.total:
            raise ValueError("Hay más respuestas que ítems en total")

    @property
    def evaluados(self) -> int:
        return self.c + self.p + self.nc + self.na

    @property
    def sin_evaluar(self) -> int:
        return self.total - self.evaluados

    @property
    def aplicables(self) -> int:
        return self.total - self.na

    def __add__(self, otro: "Conteo") -> "Conteo":
        return Conteo(
            total=self.total + otro.total,
            c=self.c + otro.c,
            p=self.p + otro.p,
            nc=self.nc + otro.nc,
            na=self.na + otro.na,
        )

    def como_dict(self) -> dict:
        return {
            "total": self.total, "C": self.c, "P": self.p, "NC": self.nc, "NA": self.na,
            "evaluados": self.evaluados, "sin_evaluar": self.sin_evaluar,
        }


def contar(valores: Iterable[Optional[str]], total: Optional[int] = None) -> Conteo:
    """Cuenta respuestas. `total` es T; por defecto, la cantidad de valores."""
    lista = [normalizar_valor(v) for v in valores]
    t = len(lista) if total is None else total
    return Conteo(
        total=t,
        c=lista.count("C"),
        p=lista.count("P"),
        nc=lista.count("NC"),
        na=lista.count("NA"),
    )


def porcentaje(conteo: Conteo) -> Optional[float]:
    """Aplica la fórmula de la sección 4.5. None si T − NA = 0."""
    if conteo.aplicables == 0:
        return None
    return (conteo.c + 0.5 * conteo.p) / conteo.aplicables * 100.0


def estado(conteo: Conteo) -> str:
    """Asigna el estado de aplicación de la Tabla 4."""
    if conteo.evaluados == 0:
        return NO_INICIADO
    if conteo.aplicables == 0:
        return NO_APLICABLE
    numerador = 2 * conteo.c + conteo.p          # 2 × (C + 0,5P)
    denominador = 2 * conteo.aplicables          # 2 × (T − NA)
    if numerador == denominador:
        return CONFORME
    # Comparaciones exactas sin coma flotante: pct >= k  <=>  100·num >= k·den
    if 100 * numerador >= 80 * denominador:
        return CASI_CONFORME
    if 100 * numerador >= 40 * denominador:
        return EN_PROGRESO
    return EN_INICIO


def resultado(conteo: Conteo) -> dict:
    pct = porcentaje(conteo)
    est = estado(conteo)
    return {
        "conteo": conteo.como_dict(),
        "porcentaje": None if pct is None else round(pct, 2),
        "porcentaje_texto": formatear_porcentaje(pct),
        "estado": est,
        "clase_estado": CLASE_ESTADO[est],
        "color_estado": COLOR_ESTADO[est],
        "interpretacion": INTERPRETACION[est],
    }


def formatear_porcentaje(pct: Optional[float]) -> str:
    if pct is None:
        return "—"
    texto = f"{pct:.1f}".replace(".", ",")
    if texto.endswith(",0"):
        texto = texto[:-2]
    return f"{texto} %"
