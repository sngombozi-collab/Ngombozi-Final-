import os
from flask import Flask, jsonify
from auth_routes import auth_bp\nfrom user_routes import user_bp

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False
app.register_blueprint(auth_bp)\napp.register_blueprint(user_bp)


@app.get("/health")
def health():
    """Liveness probe: confirms the process is running without exposing secrets."""
    return jsonify({"ok": True, "service": "bujura-user-server"}), 200


@app.get("/ready")
def ready():
    """Read-only readiness check. Does not create or migrate database objects."""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        return jsonify({
            "ok": False,
            "service": "bujura-user-server",
            "reason": "DATABASE_URL is not configured",
        }), 503

    try:
        import pg8000.dbapi
        from urllib.parse import urlparse, unquote

        parsed = urlparse(database_url)
        connection = pg8000.dbapi.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            database=unquote(parsed.path.lstrip("/")),
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            ssl_context=True,
            timeout=5,
        )
        try:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
        finally:
            connection.close()
    except Exception:
        app.logger.exception("Database readiness check failed")
        return jsonify({
            "ok": False,
            "service": "bujura-user-server",
            "reason": "database unavailable",
        }), 503

    return jsonify({"ok": True, "service": "bujura-user-server"}), 200


@app.get("/api/v1/status")
def api_status():
    return jsonify({
        "service": "bujura-user-server",
        "api_version": "v1",
        "status": "foundation",
    }), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
