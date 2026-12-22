from flask import Flask, jsonify, render_template
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import Config
from app.extensions import cors, csrf, db, limiter, migrate


def create_app(config_object=Config):
    # The frontend folders live at the repository root, alongside the app package.
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(config_object)
    app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_REQUEST_BYTES"]

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)

    origins = app.config["ALLOWED_ORIGINS"] + [r"chrome-extension://[a-p]{32}"]
    if origins:
        cors.init_app(
            app,
            resources={r"/api/*": {"origins": origins}},
            supports_credentials=True,
            allow_headers=["Content-Type", "X-CSRFToken"],
            methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        )

    from app.models import AuthToken, User  # noqa: F401
    from app.blueprints.auth.routes import auth_bp
    from app.blueprints.analysis.routes import analysis_bp

    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(analysis_bp, url_prefix="/api/v1/analysis")

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": "connected"}), 200
        except SQLAlchemyError:
            app.logger.exception("Health check database failure")
            return jsonify({"status": "unavailable"}), 503

    @app.get("/api/v1/csrf")
    def csrf_token():
        from flask_wtf.csrf import generate_csrf

        return jsonify({"csrf_token": generate_csrf()})

    @app.errorhandler(413)
    def request_too_large(_error):
        return jsonify({"error": "Request is too large."}), 413

    @app.errorhandler(429)
    def rate_limited(_error):
        return jsonify({"error": "Too many requests. Please try again later."}), 429

    @app.cli.command("sync-users-excel")
    def sync_users_excel_command():
        """Create or refresh the local registered-users Excel workbook."""
        from app.services.user_excel_sync import sync_registered_users_to_excel
        path = sync_registered_users_to_excel()
        print(f"Registered users exported to: {path}")

    return app
