# ISO-Guía 29110

Biblioteca digital, lista de verificación y tablero de estado de aplicación de la familia **ISO/IEC 29110** (perfiles de ciclo de vida para entidades muy pequeñas, VSE).

Proyecto final del segundo parcial · Aseguramiento de la Calidad del Software · Universidad de las Fuerzas Armadas ESPE · Docente: Ing. Diego Gamboa Mgtr.

Proyecto individual.

| Persona | Rol en el proyecto (Perfil Básico) |
|---|---|
| Ariel Alexander Jara Caiza | Todos los roles del equipo de trabajo: GP, LT, AN, DIS y PR |
| Ing. Diego Gamboa (docente) | Cliente (CL) |

---

## Qué hace

| Módulo | Función | Dónde está |
|---|---|---|
| **M1 Biblioteca o guía** | Índice por capítulos (grupos de documentos), navegación anterior/siguiente, buscador por palabra clave (sin tildes ni mayúsculas) y mapa gráfico navegable. | `app/presentacion/biblioteca.py`, `app/negocio/biblioteca.py` |
| **M2 Ficha de cada norma** | Código, título, edición vigente (y la citada en la guía), propósito, introducción propia con cita, audiencia, perfiles, contenido principal, normas vinculadas y fuentes. | `templates/biblioteca/ficha.html` |
| **M3 Acceso al documento** | Botón «Descargar o consultar norma» al catálogo oficial de ISO, con tipo de acceso (gratuito, de pago o institucional), nota y fecha de verificación del enlace. No se guardan copias de documentos. | misma ficha |
| **M4 Lista de verificación** | Ítems por proceso → actividad → tarea; valores Cumple / Cumple parcialmente / No cumple / No aplica; responsable, fecha, observación, acción de mejora y evidencias (archivo o enlace). Guardado inmediato. | `app/presentacion/evaluacion.py`, `app/negocio/evaluaciones.py` |
| **M5 Tablero de estado** | Porcentaje y estado por norma, por proceso, por actividad y por organización; gráficos; brechas; historial de evaluaciones. | `app/presentacion/tablero.py` |
| **M6 Reportes** | PDF y hoja de cálculo (.xlsx, con la fórmula en celdas) con fecha de generación y responsable. | `app/negocio/reportes.py` |
| **M7 Administración** | CRUD de familias, normas, apartados, ítems y usuarios; roles administrador / evaluador / consultor (ver [Usuarios de prueba y roles](#usuarios-de-prueba-y-roles)); importación y exportación YAML/JSON; depuración de organizaciones y proyectos. | `app/presentacion/admin.py`, `app/negocio/importador.py` |
| **M8 SoftQuality** | Gestión de calidad de los proyectos de cada organización: requisitos con criterio de aceptación, tareas ligadas a las actividades GP/IS del Perfil Básico (tabla y kanban), casos y ejecuciones de prueba, registro de defectos, evidencias que se envían a la lista de verificación, matriz de trazabilidad, indicadores, criterios de salida e informe PDF/XLSX. | `app/presentacion/softquality.py`, `app/negocio/softquality.py`, `app/negocio/reportes_sq.py` |

### Cálculo del estado (sección 4.5 de la guía)

```
Cumplimiento (%) = [ (C + 0,5 × P) / (T − NA) ] × 100
```

| Rango | Estado |
|---|---|
| 0 % sin ítems evaluados | No iniciado |
| > 0 % y < 40 % (o 0 % con ítems evaluados) | En inicio |
| 40 % a < 80 % | En progreso |
| 80 % a < 100 % | Casi conforme |
| 100 % | Conforme |

Decisiones documentadas en `app/negocio/cumplimiento.py`: los ítems sin responder cuentan en T; los umbrales se comparan sin redondear (39,6 % es «En inicio»); si todos los ítems son «No aplica» el estado es «No aplicable». Los rangos son una convención académica y no sustituyen a un organismo certificador.

### M8 SoftQuality: reglas principales

- **Códigos automáticos** por proyecto: `RF-01`/`RNF-01`, `T-001`, `CP-001`, `DEF-001` y `PRY-001` por organización.
- **Puerta de calidad:** un requisito solo pasa a «Verificado» si tiene casos de prueba, el último resultado de todos es «Aprobado» y no tiene defectos abiertos. Si después una prueba falla, vuelve a «Implementado».
- **Ejecución fallida → defecto:** al registrar una ejecución «Fallida» se puede crear el defecto ligado al caso y al requisito en el mismo paso.
- **Indicadores:** cobertura de requisitos por pruebas, tasa de aprobación, defectos abiertos por severidad, densidad de defectos, avance del plan frente al tiempo y desviación de esfuerzo.
- **Criterios de salida** (IS.5/IS.6): todos los requisitos con casos, todos los casos ejecutados y aprobados, sin defectos críticos ni altos abiertos, requisitos verificados y tareas completadas. El estado de calidad es «Listo para entregar», «En curso», «En riesgo» o «Sin datos».
- **Integración con M4:** cada evidencia del proyecto puede ligarse a un ítem de ISO/IEC 29110-5-1-2 y enviarse a la evaluación abierta de la organización.
- Un proyecto «Cerrado» queda en solo lectura. El evaluador gestiona el módulo, el consultor ve el tablero de calidad y la trazabilidad, y solo el administrador elimina proyectos (desde M7).
- El módulo se puede ocultar sin tocar el código con la variable de entorno `SOFTQUALITY_ACTIVO=0`.

## Tecnología y arquitectura

- **Python 3.10+**, **Flask 3**, **SQLAlchemy 2** (SQLite por defecto; PostgreSQL opcional), **Jinja2**, **Flask-Login** (sesiones), **Flask-WTF** (protección CSRF), **Werkzeug** (contraseñas con hash *scrypt*), **ReportLab** (PDF), **openpyxl** (Excel), **Chart.js 4** (incluido localmente, funciona sin internet), **pytest**.
- Tres capas: `app/presentacion` (rutas y plantillas) → `app/negocio` (reglas, servicios, reportes) → `app/datos` (modelos y consultas).
- El contenido de las normas vive en **archivos YAML** (`contenido/familias/iso-iec-29110/`), legibles y corregibles por el docente sin recompilar.

![Arquitectura](docs/diagramas/arquitectura.png)

Modelo de datos: [docs/diagramas/modelo_er.png](docs/diagramas/modelo_er.png).

## Instalación rápida

**La forma más simple (Windows):** descargue o clone el repositorio y haga doble clic en `instalar_y_ejecutar.bat`. La primera vez crea el entorno virtual, instala las dependencias y prepara la base de datos; luego abre el sistema en el navegador. En Linux o macOS: `./instalar_y_ejecutar.sh`. Requiere Python 3.10 o superior.

### Windows (PowerShell)

```powershell
git clone https://github.com/Ariel2006/BibliotecaAPI-ISO29110.git iso-guia-29110
cd iso-guia-29110
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
flask --app run.py inicializar      # tablas + contenido + usuarios de prueba + datos de ejemplo
flask --app run.py run              # http://127.0.0.1:5000
```

### Linux / macOS

```bash
git clone https://github.com/Ariel2006/BibliotecaAPI-ISO29110.git iso-guia-29110 && cd iso-guia-29110
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
flask --app run.py inicializar
flask --app run.py run
```

### Docker (con PostgreSQL)

```bash
docker compose up --build           # http://localhost:8000
```

## Usuarios de prueba y roles

Hay **tres roles**. Cada cuenta entra con uno de ellos y el sistema le muestra **solo lo que ese rol puede hacer**: cambian el menú, la página de inicio y los botones de cada pantalla.

| Cuenta (correo) | Contraseña | Rol | Para qué usarla |
|---|---|---|---|
| `docente@isoguia.local` | `Docente2026` | Administrador | Cuenta del Ing. Diego Gamboa para revisar la administración |
| `admin@isoguia.local` | `Admin2026` | Administrador | Mantener el contenido y los usuarios |
| `evaluador@isoguia.local` | `Evaluador2026` | Evaluador | Evaluar organizaciones y gestionar la calidad (SoftQuality) |
| `consultor@isoguia.local` | `Consultor2026` | Consultor | Solo consultar resultados |

Por seguridad, la pantalla de inicio de sesión no muestra estas credenciales. Cámbielas en un despliegue público (Administración › Usuarios).

### Administrador: mantiene la plataforma (no evalúa)

- **Ve en el menú:** Inicio · Biblioteca · Mapa · M5 Tablero · M6 Reportes · M7 Administración.
- **Puede:**
  - registrar, editar, importar y exportar familias, normas, apartados e ítems de verificación;
  - crear usuarios, asignarles un rol, cambiar su contraseña y desactivarlos;
  - eliminar organizaciones y proyectos de SoftQuality que ya no se usan;
  - supervisar el cumplimiento en el tablero y descargar todos los reportes.
- **No puede:** marcar ítems, adjuntar evidencias ni cerrar evaluaciones, ni registrar requisitos, pruebas o defectos. Eso le corresponde al evaluador.

### Evaluador: aplica la norma en las organizaciones

- **Ve en el menú:** Inicio · Biblioteca · Mapa · M4 Verificación · M5 Tablero · M6 Reportes · M8 SoftQuality.
- **Puede:**
  - registrar y editar las organizaciones que evalúa;
  - aplicar la lista de verificación: marcar cada ítem, anotar responsable y observación, y adjuntar evidencias;
  - cerrar una evaluación y abrir una nueva para medir el avance en el tiempo;
  - gestionar en SoftQuality proyectos, requisitos, tareas, pruebas, defectos y evidencias;
  - ver el tablero y descargar los reportes.
- **No puede:** modificar el contenido de las normas, administrar usuarios ni eliminar organizaciones o proyectos.

### Consultor: solo consulta

- **Ve en el menú:** Inicio · Biblioteca · Mapa · M5 Tablero · M6 Reportes · M8 SoftQuality (solo el tablero de calidad y la trazabilidad).
- **Puede:**
  - consultar la biblioteca, las fichas y el mapa de la familia ISO/IEC 29110;
  - ver el tablero de cumplimiento de cada organización y su historial;
  - ver el estado de calidad y la trazabilidad de los proyectos;
  - descargar los reportes en PDF y hoja de cálculo.
- **No puede:** registrar, modificar ni eliminar información. Tampoco abre las listas de verificación para marcarlas; las ve completas en el PDF del reporte.

### Resumen de permisos

| Acción | Administrador | Evaluador | Consultor |
|---|:---:|:---:|:---:|
| Consultar biblioteca, fichas y mapa (M1–M3) | Sí | Sí | Sí |
| Editar normas, apartados e ítems; importar y exportar (M7) | Sí | — | — |
| Crear usuarios y asignar roles (M7) | Sí | — | — |
| Registrar y editar organizaciones (M4) | — | Sí | — |
| Marcar ítems, adjuntar evidencias y cerrar evaluaciones (M4) | — | Sí | — |
| Ver el tablero y descargar reportes (M5, M6) | Sí | Sí | Sí |
| Gestionar requisitos, tareas, pruebas, defectos y evidencias (M8) | — | Sí | — |
| Ver el estado de calidad y la trazabilidad (M8) | En M6 Reportes | Sí | Sí |
| Eliminar organizaciones y proyectos | Sí | — | — |

**¿Por qué el administrador no evalúa?** Por **separación de funciones**, un principio de aseguramiento de la calidad: quien define los ítems contra los que se evalúa no debe calificar, y quien evalúa no puede cambiar las reglas. Si se necesita que una persona haga ambas cosas, se le crean dos cuentas.

**Cómo se aplica:** el menú y los botones se ocultan según el rol, y además cada ruta está protegida en el servidor. Si alguien escribe a mano la dirección de una pantalla de otro rol, el sistema responde «403: Su rol no tiene permiso». Lo comprueban las pruebas de `tests/test_roles.py`. Los permisos están definidos en un solo lugar: `PERFILES_ROL` en `app/negocio/seguridad.py`. Esa misma lista se muestra en la página de inicio y en «Mi perfil».

## Comandos útiles

| Comando | Para qué |
|---|---|
| `flask --app run.py inicializar [--sin-demo]` | Crea tablas, carga el contenido, usuarios de prueba, organizaciones de ejemplo y el proyecto de ejemplo de SoftQuality (DevAndina, PRY-001). Es idempotente. |
| `flask --app run.py cargar-contenido [ruta] [--sincronizar]` | Vuelve a cargar los YAML tras corregirlos (actualiza por código, conserva evaluaciones). |
| `flask --app run.py crear-usuario` | Crea un usuario pidiendo la contraseña de forma oculta. |
| `flask --app run.py verificar-enlaces` | Comprueba (con internet) que los enlaces oficiales respondan y actualiza la fecha de verificación. |
| `pytest --cov=app` | Ejecuta las 109 pruebas automatizadas con cobertura. |

## Agregar otra familia de normas (sin tocar el código)

1. Copie `contenido/ejemplos/iso-iec-25010-ejemplo.yaml` o exporte una familia existente desde **Administración › Exportar YAML**.
2. Edite familia, grupos, normas, apartados e ítems.
3. Impórtelo desde **Administración › Importar YAML/JSON** o con `flask --app run.py cargar-contenido archivo.yaml`.

## Despliegue en la nube (Render, gratis)

El repositorio incluye `render.yaml`, así que Render configura todo solo:

1. Entre a [render.com](https://render.com) e inicie sesión con su cuenta de GitHub.
2. En el panel elija **New › Blueprint** y seleccione este repositorio (autorice el acceso si lo pide).
3. Render lee `render.yaml` y muestra el servicio `iso-guia-29110` en el plan **Free**: pulse **Deploy Blueprint**.
4. Espere a que el estado diga **Live** (unos minutos) y abra la URL que muestra Render (`https://….onrender.com`).
5. Entre con `docente@isoguia.local` / `Docente2026` y comparta la URL con el docente.

Limitaciones del plan gratuito: el servicio se suspende tras 15 minutos sin visitas y tarda alrededor de un minuto en despertar; además, como usa SQLite en un disco temporal, los cambios hechos en línea se pierden al reiniciarse (el contenido y los datos de ejemplo se vuelven a cargar solos). Para datos permanentes, defina `DATABASE_URL` con una base PostgreSQL y use `requirements-postgres.txt`, o despliegue con el `Dockerfile`.

## Estructura

```
app/
  presentacion/   blueprints: auth, principal, biblioteca (M1–M3), evaluacion (M4), tablero (M5), reportes (M6), softquality (M8), admin (M7)
  negocio/        cumplimiento, evaluaciones, biblioteca, importador, contenido, reportes, seguridad, demo,
                  softquality, reportes_sq, demo_softquality
  datos/          modelos (SQLAlchemy), softquality (tablas sq_*) y repositorios
  templates/      vistas Jinja
  static/         CSS, JS y Chart.js
contenido/        familias/iso-iec-29110 (familia.yaml + normas/*.yaml) y ejemplos/
docs/diagramas/   arquitectura, modelo entidad-relación y modelo de SoftQuality (Graphviz)
tests/            pruebas unitarias y de integración (pytest)
```

## Derechos de autor

Las normas ISO e IEC están protegidas por derechos de autor. El sistema **no almacena ni redistribuye** documentos: cada botón lleva a la ficha oficial del catálogo de ISO, que indica si la descarga es gratuita. Las introducciones son paráfrasis propias del autor con cita APA de la fuente.

## Documentación del proyecto

| Entregable de la guía | Archivo |
|---|---|
| 3. Informe técnico (APA 7) | [docs/entregables/03_Informe_tecnico_ISO-Guia_29110.pdf](docs/entregables/03_Informe_tecnico_ISO-Guia_29110.pdf) |
| 4. Carpeta de evidencias del Perfil Básico | [docs/entregables/04_Carpeta_evidencias_Perfil_Basico.pdf](docs/entregables/04_Carpeta_evidencias_Perfil_Basico.pdf) |
| 5. Manual de usuario | [docs/entregables/05_Manual_de_usuario.pdf](docs/entregables/05_Manual_de_usuario.pdf) |
| 5. Manual técnico de instalación | [docs/entregables/05_Manual_tecnico_de_instalacion.pdf](docs/entregables/05_Manual_tecnico_de_instalacion.pdf) |
| 6. Reporte de evaluación de DevAndina (generado por el sistema) | [PDF](docs/entregables/06_Reporte_evaluacion_DevAndina.pdf) · [hoja de cálculo](docs/entregables/06_Reporte_evaluacion_DevAndina.xlsx) |
| Propuesta del módulo M8 SoftQuality (SC-06) | [docs/entregables/07_Propuesta_modulo_SoftQuality.pdf](docs/entregables/07_Propuesta_modulo_SoftQuality.pdf) |
| Guía de control de versiones | [docs/GUIA_GIT.md](docs/GUIA_GIT.md) |
| Diagramas (arquitectura y modelo de datos) | [docs/diagramas](docs/diagramas) |

## Uso de inteligencia artificial

El autor utilizó un asistente de inteligencia artificial (Claude, de Anthropic) como apoyo para generar la estructura inicial del código, redactar borradores del contenido y de la documentación, y proponer casos de prueba. El autor revisó, ajustó y validó el resultado; el detalle está en el informe técnico.

## Licencia

MIT — ver `LICENSE`.
