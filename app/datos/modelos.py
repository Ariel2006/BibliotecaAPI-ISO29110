"""Capa de datos: modelo relacional del sistema (Tabla 5 de la guía, ampliada).

Ampliaciones justificadas en el informe técnico:
- GrupoDocumento: agrupa las partes por tipo de documento dentro de cada
  familia (visión general, perfiles, evaluación y certificación, guías). Se
  define desde el contenido, de modo que otra familia (p. ej. ISO 9001) pueda
  tener sus propios grupos sin tocar el código.
- norma_relacion: normas vinculadas (alimenta la ficha y el mapa).
- Evaluacion.estado_registro: abierta/cerrada, para guardar el historial
  (RF-14) sin perder evaluaciones anteriores.
- Respuesta.accion_mejora: acción de mejora de cada brecha (RF-12).
"""
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensiones import db


def ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


norma_relacion = db.Table(
    "norma_relacion",
    db.Column("norma_id", db.Integer, db.ForeignKey("norma.id", ondelete="CASCADE"), primary_key=True),
    db.Column("relacionada_id", db.Integer, db.ForeignKey("norma.id", ondelete="CASCADE"), primary_key=True),
)


class Familia(db.Model):
    __tablename__ = "familia"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(60), unique=True, nullable=False)  # p. ej. ISO/IEC 29110
    nombre = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text, default="")
    fuentes = db.Column(db.Text, default="")
    activa = db.Column(db.Boolean, default=True, nullable=False)
    orden = db.Column(db.Integer, default=0)

    grupos = db.relationship(
        "GrupoDocumento", back_populates="familia", order_by="GrupoDocumento.orden",
        cascade="all, delete-orphan",
    )
    normas = db.relationship(
        "Norma", back_populates="familia", order_by="Norma.orden",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Familia {self.codigo}>"


class GrupoDocumento(db.Model):
    __tablename__ = "grupo_documento"
    __table_args__ = (db.UniqueConstraint("familia_id", "codigo", name="uq_grupo_familia_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    familia_id = db.Column(db.Integer, db.ForeignKey("familia.id", ondelete="CASCADE"), nullable=False)
    codigo = db.Column(db.String(60), nullable=False)
    nombre = db.Column(db.String(120), nullable=False)
    descripcion = db.Column(db.Text, default="")
    audiencia = db.Column(db.Text, default="")
    orden = db.Column(db.Integer, default=0)

    familia = db.relationship("Familia", back_populates="grupos")
    normas = db.relationship("Norma", back_populates="grupo", order_by="Norma.orden")


class Norma(db.Model):
    """Una parte de la familia (ficha de la norma, módulo M2)."""
    __tablename__ = "norma"
    __table_args__ = (db.UniqueConstraint("familia_id", "codigo", name="uq_norma_familia_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    familia_id = db.Column(db.Integer, db.ForeignKey("familia.id", ondelete="CASCADE"), nullable=False)
    grupo_id = db.Column(db.Integer, db.ForeignKey("grupo_documento.id", ondelete="SET NULL"))
    codigo = db.Column(db.String(60), nullable=False)            # 29110-5-1-2
    designacion = db.Column(db.String(120), nullable=False)      # ISO/IEC 29110-5-1-2:2025
    titulo = db.Column(db.String(255), nullable=False)           # título resumido en español
    titulo_oficial = db.Column(db.String(400), default="")       # título oficial (inglés)
    edicion = db.Column(db.String(60), default="")               # edición vigente
    edicion_referencia = db.Column(db.String(200), default="")   # edición citada en la guía, si difiere
    tipo_documento = db.Column(db.String(80), default="")        # IS, TR, enmienda
    tipo = db.Column(db.String(80), default="")                  # tipo según la Tabla 6
    audiencia = db.Column(db.Text, default="")
    proposito = db.Column(db.Text, default="")
    introduccion = db.Column(db.Text, default="")
    contenido_principal = db.Column(db.Text, default="")
    perfiles_relacionados = db.Column(db.Text, default="")
    palabras_clave = db.Column(db.Text, default="")
    enlace_oficial = db.Column(db.String(500), default="")
    enlace_descarga = db.Column(db.String(500), default="")      # solo si ISO lo ofrece sin costo
    tipo_acceso = db.Column(db.String(20), default="pago")       # gratuito | pago | institucional
    nota_acceso = db.Column(db.Text, default="")
    enlace_verificado = db.Column(db.Date)
    fuentes = db.Column(db.Text, default="")
    orden = db.Column(db.Integer, default=0)

    familia = db.relationship("Familia", back_populates="normas")
    grupo = db.relationship("GrupoDocumento", back_populates="normas")
    apartados = db.relationship(
        "Apartado", back_populates="norma", order_by="Apartado.orden",
        cascade="all, delete-orphan",
    )
    relacionadas = db.relationship(
        "Norma", secondary=norma_relacion,
        primaryjoin=id == norma_relacion.c.norma_id,
        secondaryjoin=id == norma_relacion.c.relacionada_id,
        order_by="Norma.orden",
    )
    evaluaciones = db.relationship("Evaluacion", back_populates="norma")

    @property
    def items(self):
        return [item for apartado in self.apartados for item in apartado.items]

    @property
    def total_items(self) -> int:
        return sum(len(a.items) for a in self.apartados)

    def vinculadas(self):
        """Normas vinculadas en ambos sentidos, sin duplicados, en orden."""
        entrantes = Norma.query.filter(Norma.relacionadas.any(Norma.id == self.id)).all()
        vistas = {n.id: n for n in list(self.relacionadas) + entrantes if n.id != self.id}
        return sorted(vistas.values(), key=lambda n: (n.orden, n.codigo))

    def __repr__(self):
        return f"<Norma {self.codigo}>"


class Apartado(db.Model):
    """Apartado de la lista de verificación (proceso/actividad, p. ej. GP.1)."""
    __tablename__ = "apartado"
    __table_args__ = (db.UniqueConstraint("norma_id", "codigo", name="uq_apartado_norma_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    norma_id = db.Column(db.Integer, db.ForeignKey("norma.id", ondelete="CASCADE"), nullable=False)
    codigo = db.Column(db.String(40), nullable=False)
    nombre = db.Column(db.String(255), nullable=False)
    proceso = db.Column(db.String(120), default="")
    descripcion = db.Column(db.Text, default="")
    orden = db.Column(db.Integer, default=0)

    norma = db.relationship("Norma", back_populates="apartados")
    items = db.relationship(
        "ItemVerificacion", back_populates="apartado", order_by="ItemVerificacion.orden",
        cascade="all, delete-orphan",
    )


class ItemVerificacion(db.Model):
    __tablename__ = "item_verificacion"
    __table_args__ = (db.UniqueConstraint("apartado_id", "codigo", name="uq_item_apartado_codigo"),)
    id = db.Column(db.Integer, primary_key=True)
    apartado_id = db.Column(db.Integer, db.ForeignKey("apartado.id", ondelete="CASCADE"), nullable=False)
    codigo = db.Column(db.String(40), nullable=False)
    enunciado = db.Column(db.Text, nullable=False)
    producto_esperado = db.Column(db.Text, default="")
    rol_responsable = db.Column(db.String(120), default="")
    orden = db.Column(db.Integer, default=0)

    apartado = db.relationship("Apartado", back_populates="items")
    respuestas = db.relationship("Respuesta", back_populates="item", cascade="all, delete-orphan")


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuario"
    ROLES = ("administrador", "evaluador", "consultor")

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    correo = db.Column(db.String(160), unique=True, nullable=False, index=True)
    rol = db.Column(db.String(20), nullable=False, default="consultor")
    password_hash = db.Column(db.String(255), nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    creado_en = db.Column(db.DateTime, default=ahora)
    ultimo_acceso = db.Column(db.DateTime)

    def establecer_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def verificar_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # Flask-Login
        return bool(self.activo)

    @property
    def es_admin(self) -> bool:
        return self.rol == "administrador"

    @property
    def es_evaluador(self) -> bool:
        return self.rol == "evaluador"

    @property
    def es_consultor(self) -> bool:
        return self.rol == "consultor"

    @property
    def puede_evaluar(self) -> bool:
        """Solo el evaluador marca ítems, adjunta evidencias y registra datos de calidad.

        El administrador define el contenido contra el que se evalúa, por eso no
        evalúa (separación de funciones); el consultor solo consulta.
        """
        return self.rol == "evaluador"

    @property
    def ve_softquality(self) -> bool:
        """M8: el evaluador lo gestiona y el consultor ve el estado de calidad."""
        return self.rol in ("evaluador", "consultor")


class Organizacion(db.Model):
    """Organización o proyecto a evaluar (RF-05)."""
    __tablename__ = "organizacion"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(200), nullable=False)
    numero_personas = db.Column(db.Integer, nullable=False, default=1)
    perfil_objetivo = db.Column(db.String(60), default="Básico")
    sector = db.Column(db.String(120), default="")
    descripcion = db.Column(db.Text, default="")
    creada_en = db.Column(db.DateTime, default=ahora)
    creada_por_id = db.Column(db.Integer, db.ForeignKey("usuario.id", ondelete="SET NULL"))

    creada_por = db.relationship("Usuario")
    evaluaciones = db.relationship(
        "Evaluacion", back_populates="organizacion", cascade="all, delete-orphan",
        order_by="Evaluacion.fecha",
    )

    @property
    def es_vse(self) -> bool:
        return 1 <= (self.numero_personas or 0) <= 25


class Evaluacion(db.Model):
    """Une una organización con una norma; guarda el resultado (Tabla 5)."""
    __tablename__ = "evaluacion"
    id = db.Column(db.Integer, primary_key=True)
    organizacion_id = db.Column(db.Integer, db.ForeignKey("organizacion.id", ondelete="CASCADE"), nullable=False)
    norma_id = db.Column(db.Integer, db.ForeignKey("norma.id", ondelete="CASCADE"), nullable=False)
    evaluador_id = db.Column(db.Integer, db.ForeignKey("usuario.id", ondelete="SET NULL"))
    fecha = db.Column(db.DateTime, default=ahora, nullable=False)
    fecha_cierre = db.Column(db.DateTime)
    estado_registro = db.Column(db.String(10), default="abierta", nullable=False)  # abierta | cerrada
    porcentaje = db.Column(db.Float)          # instantánea del último cálculo
    estado = db.Column(db.String(30), default="No iniciado")
    observaciones = db.Column(db.Text, default="")

    organizacion = db.relationship("Organizacion", back_populates="evaluaciones")
    norma = db.relationship("Norma", back_populates="evaluaciones")
    evaluador = db.relationship("Usuario")
    respuestas = db.relationship("Respuesta", back_populates="evaluacion", cascade="all, delete-orphan")

    @property
    def abierta(self) -> bool:
        return self.estado_registro == "abierta"


class Respuesta(db.Model):
    __tablename__ = "respuesta"
    __table_args__ = (db.UniqueConstraint("evaluacion_id", "item_id", name="uq_respuesta_eval_item"),)
    VALORES = ("C", "P", "NC", "NA")

    id = db.Column(db.Integer, primary_key=True)
    evaluacion_id = db.Column(db.Integer, db.ForeignKey("evaluacion.id", ondelete="CASCADE"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("item_verificacion.id", ondelete="CASCADE"), nullable=False)
    valor = db.Column(db.String(2))          # C | P | NC | NA | None (sin evaluar)
    observacion = db.Column(db.Text, default="")
    responsable = db.Column(db.String(120), default="")
    fecha = db.Column(db.Date)
    accion_mejora = db.Column(db.Text, default="")
    actualizado_en = db.Column(db.DateTime, default=ahora, onupdate=ahora)

    evaluacion = db.relationship("Evaluacion", back_populates="respuestas")
    item = db.relationship("ItemVerificacion", back_populates="respuestas")
    evidencias = db.relationship(
        "Evidencia", back_populates="respuesta", cascade="all, delete-orphan",
        order_by="Evidencia.creado_en",
    )


class Evidencia(db.Model):
    __tablename__ = "evidencia"
    id = db.Column(db.Integer, primary_key=True)
    respuesta_id = db.Column(db.Integer, db.ForeignKey("respuesta.id", ondelete="CASCADE"), nullable=False)
    tipo = db.Column(db.String(10), nullable=False)      # archivo | enlace
    ruta = db.Column(db.String(500), nullable=False)     # nombre interno del archivo o URL
    nombre_original = db.Column(db.String(255), default="")
    descripcion = db.Column(db.String(500), default="")
    subido_por_id = db.Column(db.Integer, db.ForeignKey("usuario.id", ondelete="SET NULL"))
    creado_en = db.Column(db.DateTime, default=ahora)

    respuesta = db.relationship("Respuesta", back_populates="evidencias")
    subido_por = db.relationship("Usuario")
