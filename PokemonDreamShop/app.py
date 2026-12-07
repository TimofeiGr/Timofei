"""Application factory and infrastructure wiring; run with Flask's CLI."""

import sqlite3
import threading

from flask import Flask, g, render_template
from flask_wtf.csrf import CSRFError

from config import settings
from db import Database
from security import csrf


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(settings(overrides))
    database = Database(app.config["DATABASE_PATH"])
    app.extensions["database"] = database
    app.extensions["database_ready"] = False
    lock = threading.Lock()
    csrf.init_app(app)

    @app.before_request
    def prepare_database():
        if not app.extensions["database_ready"]:
            with lock:
                if not app.extensions["database_ready"]:
                    database.initialize()
                    app.extensions["database_ready"] = True

    @app.teardown_appcontext
    def close_db(exception=None):
        connection = g.pop("db", None)
        if connection:
            connection.close()

    @app.cli.command("init-db")
    def init_db_command():
        database.initialize()
        print("База подготовлена. Существующие данные сохранены.")

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return render_template(
            "error.html", message="Форма устарела. Обновите страницу и повторите действие."
        ), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", message="Товар или страница не найдены."), 404

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.error("Database request failed: %s", type(error).__name__)
        return render_template(
            "error.html", message="База временно недоступна. Попробуйте позже."
        ), 503

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Shop-Environment"] = app.config["SHOP_ENV"]
        if not app.config["TESTING"]:
            response.headers["Cache-Control"] = "no-store"
        return response

    from routes import register_routes

    register_routes(app)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=False)
