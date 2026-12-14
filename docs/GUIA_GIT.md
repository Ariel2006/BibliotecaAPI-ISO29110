# Guía para versionar el proyecto en GitHub

Proyecto individual: todos los commits son del autor. La guía de la actividad evalúa el aporte mediante el historial de commits, por eso conviene subir el trabajo en **commits pequeños y ordenados** (uno por módulo o requisito) en lugar de uno solo.

## 1. Repositorio del proyecto

- URL: https://github.com/Ariel2006/BibliotecaAPI-ISO29110
- Autor de los commits: Ariel Alexander Jara Caiza (`Ariel2006`).

Para seguir trabajando desde otro equipo:

```bash
git clone https://github.com/Ariel2006/BibliotecaAPI-ISO29110.git iso-guia-29110
cd iso-guia-29110
git config user.name "Ariel Alexander Jara Caiza"
git config user.email "67701292+Ariel2006@users.noreply.github.com"   # o el correo de su cuenta de GitHub
# ...cambios...
git add -A
git commit -m "GP.2.3 Completa campos pendientes del informe y la carpeta"
git push
```

La primera vez que haga `git push` desde Windows, Git abrirá una ventana para iniciar sesión en GitHub.

## 2. Estrategia de control de versiones (Plan del proyecto, GP.1.10)

- Rama `main`: solo recibe cambios que pasan las pruebas (`pytest`).
- Una rama por tarea cuando el cambio es grande: `feature/m4-lista-verificacion`, `docs/informe-tecnico`.
- Mensajes de commit con el código de la tarea del Perfil Básico o del requisito: `IS.4.3 RF-07 marcar ítems con cuatro valores`.
- Etiquetas de línea base: `v0.1-requisitos`, `v0.2-diseno`, `v1.0-entrega`.
- Respaldo (GP.2.5): GitHub es la copia remota; además, cada viernes se guarda un `git bundle` fuera del repositorio (`git bundle create respaldo-AAAAMMDD.bundle --all`).

## 3. Secuencia de commits usada para la primera carga

```bash
git add .gitignore LICENSE README.md requirements*.txt .env.example pytest.ini
git commit -m "GP.1.15 Estructura inicial del repositorio y dependencias"

git add app/config.py app/extensiones.py app/__init__.py run.py instance/.gitkeep
git commit -m "IS.4.3 Configuración y fábrica de la aplicación Flask"

git add app/datos docs/diagramas
git commit -m "IS.3.3 Modelo de datos (Tabla 5 ampliada) y diagramas"

git add app/negocio/cumplimiento.py tests/test_cumplimiento.py
git commit -m "IS.4.4 RF-09 RF-10 Cálculo de cumplimiento y estados con pruebas unitarias"

git add contenido app/negocio/importador.py tests/conftest.py tests/__init__.py tests/test_contenido.py
git commit -m "IS.4.3 RF-01 RF-02 Contenido de las 14 partes en YAML e importador"

git add app/negocio/biblioteca.py app/presentacion/biblioteca.py app/templates/biblioteca app/templates/base.html app/templates/_macros.html app/static app/presentacion/filtros.py
git commit -m "IS.4.3 M1-M3 Biblioteca, ficha, mapa y acceso a documentos"

git add app/negocio/evaluaciones.py app/presentacion/evaluacion.py app/templates/evaluacion tests/test_evaluacion.py
git commit -m "IS.4.3 M4 Organizaciones, lista de verificación y evidencias"

git add app/presentacion/tablero.py app/templates/tablero app/presentacion/principal.py app/templates/inicio.html
git commit -m "IS.4.3 M5 Tablero de estado e historial"

git add app/negocio/reportes.py app/presentacion/reportes.py app/templates/reportes
git commit -m "IS.4.3 M6 Reportes PDF y hoja de cálculo"

git add app/negocio/contenido.py app/negocio/seguridad.py app/presentacion/admin.py app/presentacion/auth.py app/presentacion/__init__.py app/templates/admin app/templates/auth app/templates/errores tests/test_seguridad.py tests/test_biblioteca_reportes.py
git commit -m "IS.4.3 M7 Administración, usuarios y seguridad"

git add app/negocio/__init__.py app/negocio/demo.py app/cli.py Dockerfile docker-compose.yml .dockerignore docs/GUIA_GIT.md
git commit -m "IS.6.6 Datos de demostración, comandos de consola y despliegue"

git add app/datos/softquality.py app/datos/__init__.py app/negocio/softquality.py app/negocio/reportes_sq.py \
        app/negocio/demo_softquality.py app/presentacion/softquality.py app/presentacion/__init__.py \
        app/presentacion/filtros.py app/templates/softquality app/templates/base.html app/templates/inicio.html \
        app/static app/cli.py app/__init__.py app/config.py .env.example tests/test_softquality.py docs/diagramas README.md
git commit -m "IS.4.3 M8 SoftQuality: proyectos, requisitos, tareas, pruebas, defectos y evidencias (SC-06)"

git add instalar_y_ejecutar.bat instalar_y_ejecutar.sh .gitattributes
git commit -m "IS.6.6 Instalador de un clic para Windows, Linux y macOS (entregable 2)"

git add docs
git commit -m "IS.6.6 Documentación entregable: informe, carpeta de evidencias, manuales y reportes"

git push -u origin main
```

## 4. Antes de entregar

```bash
pip install -r requirements-dev.txt
pytest --cov=app          # deben pasar las 109 pruebas
git tag v1.0-entrega && git push --tags
```
