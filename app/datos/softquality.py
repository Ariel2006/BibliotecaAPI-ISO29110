"""Capa de datos del módulo M8 SoftQuality: gestión de calidad de proyectos.

SoftQuality permite que una entidad muy pequeña (VSE) lleve sus proyectos
de software con los productos que pide el Perfil Básico de ISO/IEC 29110-5-1-2:
requisitos, tareas del plan, casos y ejecuciones de prueba, registro de
defectos y evidencias. Cada proyecto pertenece a una organización ya
registrada en el módulo M4, de modo que sus evidencias pueden enviarse a la
lista de verificación de esa organización.

Todas las tablas llevan el prefijo «sq_» para separarlas del núcleo del
sistema. Se crean automáticamente con db.create_all(), sin migraciones.
"""
from datetime import date

from app.datos.modelos import ahora
from app.extensiones import db

# Catálogos (se validan en la capa de negocio)
ESTADOS_PROYECTO = ("Planificación", "En ejecución", "En pruebas", "Entregado", "Cerrado", "Suspendido")
TIPOS_REQUISITO = {"funcional": "Funcional", "no_funcional": "No funcional"}
PRIORIDADES = ("Alta", "Media", "Baja")
ESTADOS_REQUISITO = ("Propuesto", "Aprobado", "Implementado", "Verificado", "Rechazado")
ESTADOS_TAREA = ("Pendiente", "En curso", "Bloqueada", "Completada")
TIPOS_PRUEBA = ("Funcional", "Regresión", "Aceptación", "Integración", "Rendimiento", "Seguridad", "Usabilidad")
RESULTADOS_PRUEBA = ("Aprobado", "Fallido", "Bloqueado")
SEVERIDADES = ("Crítica", "Alta", "Media", "Baja")
ESTADOS_DEFECTO = ("Abierto", "En corrección", "Corregido", "Verificado", "Cerrado", "Rechazado")
DEFECTO_ABIERTO = ("Abierto", "En corrección", "Corregido")
DEFECTO_RESUELTO = ("Verificado", "Cerrado")


class Proyecto(db.Model):
    __tablename__ = "sq_proyecto"
    __table_args__ = (db.UniqueConstraint("organizacion_id", "codigo", name="uq_sq_proyecto_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    organizacion_id = db.Column(db.Integer, db.ForeignKey("organizacion.id", ondelete="CASCADE"), nullable=False)
    codigo = db.Column(db.String(20), nullable=False)               # PRY-001
    nombre = db.Column(db.String(200), nullable=False)
    cliente = db.Column(db.String(200), default="")
    descripcion = db.Column(db.Text, default="")
    objetivo = db.Column(db.Text, default="")
    responsable = db.Column(db.String(120), default="")             # gerente del proyecto (GP)
    estado = db.Column(db.String(20), default="Planificación", nullable=False)
    fecha_inicio = db.Column(db.Date)
    fecha_fin_plan = db.Column(db.Date)
    fecha_fin_real = db.Column(db.Date)
    creado_en = db.Column(db.DateTime, default=ahora)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuario.id", ondelete="SET NULL"))

    organizacion = db.relationship("Organizacion", backref=db.backref(
        "proyectos", cascade="all, delete-orphan", order_by="Proyecto.codigo"))
    creado_por = db.relationship("Usuario")
    requisitos = db.relationship("Requisito", back_populates="proyecto", cascade="all, delete-orphan",
                                 order_by="Requisito.orden")
    tareas = db.relationship("Tarea", back_populates="proyecto", cascade="all, delete-orphan",
                             order_by="Tarea.codigo")
    casos = db.relationship("CasoPrueba", back_populates="proyecto", cascade="all, delete-orphan",
                            order_by="CasoPrueba.codigo")
    defectos = db.relationship("Defecto", back_populates="proyecto", cascade="all, delete-orphan",
                               order_by="Defecto.codigo")
    evidencias = db.relationship("EvidenciaCalidad", back_populates="proyecto", cascade="all, delete-orphan",
                                 order_by="EvidenciaCalidad.creado_en")

    @property
    def editable(self) -> bool:
        """Un proyecto cerrado queda como registro histórico de solo lectura."""
        return self.estado != "Cerrado"


class Requisito(db.Model):
    __tablename__ = "sq_requisito"
    __table_args__ = (db.UniqueConstraint("proyecto_id", "codigo", name="uq_sq_requisito_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("sq_proyecto.id", ondelete="CASCADE"), nullable=False)
    codigo = db.Column(db.String(20), nullable=False)               # RF-01 / RNF-01
    tipo = db.Column(db.String(20), default="funcional", nullable=False)
    titulo = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text, default="")
    criterio_aceptacion = db.Column(db.Text, default="")
    prioridad = db.Column(db.String(10), default="Media")
    estado = db.Column(db.String(20), default="Propuesto", nullable=False)
    origen = db.Column(db.String(160), default="")                  # quién lo pidió
    orden = db.Column(db.Integer, default=0)
    actualizado_en = db.Column(db.DateTime, default=ahora, onupdate=ahora)

    proyecto = db.relationship("Proyecto", back_populates="requisitos")
    tareas = db.relationship("Tarea", back_populates="requisito", order_by="Tarea.codigo")
    casos = db.relationship("CasoPrueba", back_populates="requisito", order_by="CasoPrueba.codigo")
    defectos = db.relationship("Defecto", back_populates="requisito", order_by="Defecto.codigo")


class Tarea(db.Model):
    __tablename__ = "sq_tarea"
    __table_args__ = (db.UniqueConstraint("proyecto_id", "codigo", name="uq_sq_tarea_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("sq_proyecto.id", ondelete="CASCADE"), nullable=False)
    requisito_id = db.Column(db.Integer, db.ForeignKey("sq_requisito.id", ondelete="SET NULL"))
    codigo = db.Column(db.String(20), nullable=False)               # T-001
    titulo = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text, default="")
    actividad = db.Column(db.String(10), default="")                # GP.1 … IS.6 del Perfil Básico
    responsable = db.Column(db.String(120), default="")
    estado = db.Column(db.String(20), default="Pendiente", nullable=False)
    fecha_inicio = db.Column(db.Date)
    fecha_limite = db.Column(db.Date)
    fecha_fin = db.Column(db.Date)
    horas_estimadas = db.Column(db.Float, default=0)
    horas_reales = db.Column(db.Float, default=0)

    proyecto = db.relationship("Proyecto", back_populates="tareas")
    requisito = db.relationship("Requisito", back_populates="tareas")

    @property
    def atrasada(self) -> bool:
        return (self.estado != "Completada" and self.fecha_limite is not None
                and self.fecha_limite < date.today())


class CasoPrueba(db.Model):
    __tablename__ = "sq_caso_prueba"
    __table_args__ = (db.UniqueConstraint("proyecto_id", "codigo", name="uq_sq_caso_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("sq_proyecto.id", ondelete="CASCADE"), nullable=False)
    requisito_id = db.Column(db.Integer, db.ForeignKey("sq_requisito.id", ondelete="SET NULL"))
    codigo = db.Column(db.String(20), nullable=False)               # CP-001
    titulo = db.Column(db.String(255), nullable=False)
    tipo = db.Column(db.String(20), default="Funcional")
    prioridad = db.Column(db.String(10), default="Media")
    precondiciones = db.Column(db.Text, default="")
    pasos = db.Column(db.Text, default="")
    resultado_esperado = db.Column(db.Text, default="")

    proyecto = db.relationship("Proyecto", back_populates="casos")
    requisito = db.relationship("Requisito", back_populates="casos")
    ejecuciones = db.relationship("EjecucionPrueba", back_populates="caso", cascade="all, delete-orphan",
                                  order_by="[EjecucionPrueba.fecha, EjecucionPrueba.id]")
    defectos = db.relationship("Defecto", back_populates="caso", order_by="Defecto.codigo")

    @property
    def ultima_ejecucion(self):
        return self.ejecuciones[-1] if self.ejecuciones else None

    @property
    def ultimo_resultado(self) -> str:
        ultima = self.ultima_ejecucion
        return ultima.resultado if ultima else "Sin ejecutar"


class EjecucionPrueba(db.Model):
    __tablename__ = "sq_ejecucion_prueba"
    id = db.Column(db.Integer, primary_key=True)
    caso_id = db.Column(db.Integer, db.ForeignKey("sq_caso_prueba.id", ondelete="CASCADE"), nullable=False)
    fecha = db.Column(db.Date, nullable=False, default=date.today)
    resultado = db.Column(db.String(12), nullable=False)            # Aprobado | Fallido | Bloqueado
    resultado_obtenido = db.Column(db.Text, default="")
    ejecutor = db.Column(db.String(120), default="")
    version = db.Column(db.String(40), default="")                  # versión o build probado
    creado_en = db.Column(db.DateTime, default=ahora)

    caso = db.relationship("CasoPrueba", back_populates="ejecuciones")


class Defecto(db.Model):
    __tablename__ = "sq_defecto"
    __table_args__ = (db.UniqueConstraint("proyecto_id", "codigo", name="uq_sq_defecto_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("sq_proyecto.id", ondelete="CASCADE"), nullable=False)
    caso_id = db.Column(db.Integer, db.ForeignKey("sq_caso_prueba.id", ondelete="SET NULL"))
    requisito_id = db.Column(db.Integer, db.ForeignKey("sq_requisito.id", ondelete="SET NULL"))
    codigo = db.Column(db.String(20), nullable=False)               # DEF-001
    titulo = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text, default="")
    severidad = db.Column(db.String(10), default="Media", nullable=False)
    estado = db.Column(db.String(20), default="Abierto", nullable=False)
    responsable = db.Column(db.String(120), default="")
    fecha_reporte = db.Column(db.Date, default=date.today)
    fecha_cierre = db.Column(db.Date)
    solucion = db.Column(db.Text, default="")

    proyecto = db.relationship("Proyecto", back_populates="defectos")
    caso = db.relationship("CasoPrueba", back_populates="defectos")
    requisito = db.relationship("Requisito", back_populates="defectos")

    @property
    def abierto(self) -> bool:
        return self.estado in DEFECTO_ABIERTO


class EvidenciaCalidad(db.Model):
    """Evidencia de un producto del proyecto, opcionalmente ligada a un ítem 29110."""
    __tablename__ = "sq_evidencia"
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("sq_proyecto.id", ondelete="CASCADE"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("item_verificacion.id", ondelete="SET NULL"))
    tipo = db.Column(db.String(10), nullable=False)                 # archivo | enlace
    ruta = db.Column(db.String(500), nullable=False)
    nombre_original = db.Column(db.String(255), default="")
    descripcion = db.Column(db.String(500), default="")
    producto = db.Column(db.String(160), default="")                # p. ej. «Plan del proyecto»
    enviada_en = db.Column(db.DateTime)                             # cuándo se envió a la lista 29110
    subido_por_id = db.Column(db.Integer, db.ForeignKey("usuario.id", ondelete="SET NULL"))
    creado_en = db.Column(db.DateTime, default=ahora)

    proyecto = db.relationship("Proyecto", back_populates="evidencias")
    item = db.relationship("ItemVerificacion")
    subido_por = db.relationship("Usuario")
