"""Capa de presentación: blueprints de Flask por módulo (M1–M8)."""


def registrar_blueprints(app):
    from app.presentacion.admin import bp as admin_bp
    from app.presentacion.auth import bp as auth_bp
    from app.presentacion.biblioteca import bp as biblioteca_bp
    from app.presentacion.evaluacion import bp as evaluacion_bp
    from app.presentacion.principal import bp as principal_bp
    from app.presentacion.reportes import bp as reportes_bp
    from app.presentacion.softquality import bp as softquality_bp
    from app.presentacion.tablero import bp as tablero_bp

    modulos = [principal_bp, auth_bp, biblioteca_bp, evaluacion_bp, tablero_bp, reportes_bp, admin_bp]
    if app.config.get("SOFTQUALITY_ACTIVO", True):
        modulos.append(softquality_bp)
    for bp in modulos:
        app.register_blueprint(bp)
