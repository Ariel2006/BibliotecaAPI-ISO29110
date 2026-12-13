#!/usr/bin/env bash
# ISO-Guía 29110: instala (la primera vez) y ejecuta el sistema en Linux o macOS.
# Requisito: Python 3.10 o superior.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || { echo "[ERROR] Se necesita Python 3.10 o superior."; exit 1; }
[ -x .venv/bin/python ] || { echo "Creando el entorno virtual .venv ..."; "$PY" -m venv .venv; }
# shellcheck disable=SC1091
source .venv/bin/activate
echo "Instalando dependencias ..."
python -m pip install --disable-pip-version-check -q -r requirements.txt
echo "Preparando la base de datos (contenido, usuarios de prueba y datos de ejemplo) ..."
flask --app run.py inicializar
echo
echo " Sistema listo en http://127.0.0.1:${PUERTO:-5000}"
echo " Usuario del docente: docente@isoguia.local / Docente2026"
echo " Para detenerlo presione Ctrl+C."
echo
exec flask --app run.py run --port "${PUERTO:-5000}"
