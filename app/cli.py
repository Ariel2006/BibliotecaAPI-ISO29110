"""Comandos de consola (flask --app run.py <comando>)."""
import getpass
import urllib.request
from datetime import date
from pathlib import Path

import click
from flask import current_app

from app.datos.modelos import Norma
from app.extensiones import db
from app.negocio import demo, demo_softquality, importador, seguridad


def registrar_comandos(app):

    @app.cli.command("init-db")
    def init_db():
        """Crea las tablas de la base de datos (si no existen)."""
        db.create_all()
        click.echo("Tablas creadas.")

    @app.cli.command("cargar-contenido")
    @click.argument("ruta", required=False)
    @click.option("--sincronizar", is_flag=True, help="Elimina normas/apartados/ítems que ya no estén en los archivos.")
    def cargar_contenido(ruta, sincronizar):
        """Carga una familia desde un directorio o un archivo YAML/JSON."""
        rutas = [Path(ruta)] if ruta else sorted(p for p in Path(current_app.config["CONTENIDO_DIR"]).iterdir() if p.is_dir())
        for r in rutas:
            try:
                resultado = importador.cargar(importador.leer_ruta(r), eliminar_faltantes=sincronizar)
                click.echo(resultado.resumen())
                for aviso in resultado.avisos:
                    click.echo(f"  Aviso: {aviso}")
            except importador.ErrorImportacion as error:
                click.echo(f"Errores en {r}:", err=True)
                for mensaje in error.errores:
                    click.echo(f"  - {mensaje}", err=True)
                raise SystemExit(1)

    @app.cli.command("crear-usuario")
    @click.option("--nombre", prompt=True)
    @click.option("--correo", prompt=True)
    @click.option("--rol", type=click.Choice(seguridad.ROLES), prompt=True)
    def crear_usuario(nombre, correo, rol):
        """Crea un usuario pidiendo la contraseña de forma oculta."""
        password = getpass.getpass("Contraseña: ")
        try:
            seguridad.crear_usuario(nombre, correo, rol, password)
            click.echo("Usuario creado.")
        except seguridad.ErrorUsuario as error:
            click.echo(f"Error: {error}", err=True)
            raise SystemExit(1)

    @app.cli.command("demo")
    def cargar_demo():
        """Crea usuarios de prueba y organizaciones de ejemplo."""
        demo.crear_usuarios_prueba()
        orgs = demo.cargar_demo()
        proyecto = demo_softquality.cargar_demo_softquality()
        click.echo(f"Datos de demostración listos ({len(orgs)} organizaciones nuevas"
                   f"{', proyecto SoftQuality de ejemplo' if proyecto else ''}).")

    @app.cli.command("inicializar")
    @click.option("--sin-demo", is_flag=True, help="No crear las organizaciones de ejemplo.")
    @click.pass_context
    def inicializar(ctx, sin_demo):
        """Crea tablas, carga el contenido, usuarios de prueba y datos de ejemplo."""
        db.create_all()
        ctx.invoke(cargar_contenido)
        creados = demo.crear_usuarios_prueba()
        click.echo(f"Usuarios de prueba creados: {len(creados)}")
        if not sin_demo:
            orgs = demo.cargar_demo()
            click.echo(f"Organizaciones de ejemplo creadas: {len(orgs)}")
            if demo_softquality.cargar_demo_softquality():
                click.echo("Proyecto de ejemplo de SoftQuality creado (DevAndina, PRY-001).")
        click.echo("Listo. Ejecute: flask --app run.py run")

    @app.cli.command("verificar-enlaces")
    def verificar_enlaces():
        """Comprueba (requiere internet) que los enlaces oficiales respondan."""
        hoy = date.today()
        for norma in Norma.query.order_by(Norma.orden).all():
            if not norma.enlace_oficial:
                click.echo(f"{norma.codigo:<16} SIN ENLACE")
                continue
            try:
                peticion = urllib.request.Request(norma.enlace_oficial, method="GET",
                                                  headers={"User-Agent": "ISO-Guia-29110/1.0"})
                with urllib.request.urlopen(peticion, timeout=15) as respuesta:
                    codigo = respuesta.status
            except Exception as error:  # noqa: BLE001 - se informa cualquier fallo de red
                click.echo(f"{norma.codigo:<16} ERROR  {error}")
                continue
            if codigo < 400:
                norma.enlace_verificado = hoy
            click.echo(f"{norma.codigo:<16} HTTP {codigo}  {norma.enlace_oficial}")
        db.session.commit()
