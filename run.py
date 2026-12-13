"""Punto de entrada.

Desarrollo:   flask --app run.py run          (o: python run.py)
Producción:   gunicorn "run:app"              (ver README)
"""
import os

from dotenv import load_dotenv

load_dotenv()

from app import create_app  # noqa: E402

app = create_app(os.environ.get("APP_ENV", "desarrollo"))

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")))
