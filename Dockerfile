FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=produccion \
    PORT=8000

WORKDIR /app
COPY requirements.txt requirements-postgres.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt

COPY . .
RUN useradd --create-home isoguia && mkdir -p instance/evidencias && chown -R isoguia /app
USER isoguia

EXPOSE 8000
# Al arrancar: crea tablas, carga/actualiza el contenido y los datos de prueba, y sirve con gunicorn.
CMD ["sh", "-c", "flask --app run.py inicializar && gunicorn --bind 0.0.0.0:${PORT} --workers 2 run:app"]
