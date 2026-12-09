import os
from datetime import date, datetime
from functools import wraps
from urllib.parse import unquote, urlparse

import pg8000.dbapi
from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("account_api", __name__)
TOKEN_SALT = "bujura-native-api-v1"
TOKEN_MAX_AGE = 2592000


def db_connect():
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        raise RuntimeError("DATABASE_URL is not configured")
    parsed = urlparse(raw)
    return pg8000.dbapi.connect(
        host=parsed.hostname, port=parsed.port or 5432,
        database=unquote(parsed.path.lstrip("/")),
        user=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
        ssl_context=True, timeout=8,
    )


def token_serializer():
    secret = os.environ.get("TML_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("TML_SECRET is not configured")
    return URLSafeTimedSerializer(secret, salt=TOKEN_SALT)


def api_error(message, status):
    return jsonify(success=False, message=message), status


def public_user(row):
    return {"id": row[0], "username": row[1], "email": row[2], "role": row[3]}


def login_user(admin_only=False):
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return api_error("Username and password are required", 400)

    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        sql = "SELECT id, username, email, password_hash, role FROM users WHERE username=%s"
        if admin_only:
            sql += " AND role='admin'"
        cur.execute(sql, (username,))
        row = cur.fetchone()
    except Exception:
        current_app.logger.exception("Login database operation failed")
        return api_error("Authentication service temporarily unavailable", 503)
    finally:
        if conn is not None:
            conn.close()

    if not row or (not admin_only and row[4] == "admin") or not check_password_hash(row[3], password):
        return api_error("Username or password is incorrect", 401)

    user = public_user((row[0], row[1], row[2], row[4]))
    try:
        token = token_serializer().dumps({"user_id": row[0]})
    except RuntimeError:
        current_app.logger.exception("Token signing configuration missing")
        return api_error("Authentication service is not configured", 503)
    return jsonify(success=True, token=token, user=user), 200


def require_user(admin=False):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return api_error("Login required", 401)
            try:
                payload = token_serializer().loads(header[7:].strip(), max_age=TOKEN_MAX_AGE)
                user_id = payload.get("user_id")
            except (BadSignature, SignatureExpired):
                return api_error("Invalid or expired token", 401)
            except RuntimeError:
                current_app.logger.exception("Token verification configuration missing")
                return api_error("Authentication service is not configured", 503)
            if not user_id:
                return api_error("Invalid token", 401)

            conn = None
            try:
                conn = db_connect()
                cur = conn.cursor()
                cur.execute("SELECT id, username, email, role FROM users WHERE id=%s", (user_id,))
                row = cur.fetchone()
            except Exception:
                current_app.logger.exception("Token user lookup failed")
                return api_error("Authentication service temporarily unavailable", 503)
            finally:
                if conn is not None:
                    conn.close()

            if not row:
                return api_error("Account not found", 401)
            g.current_user = public_user(row)
            if admin and g.current_user["role"] != "admin":
                return api_error("Admin only", 403)
            return fn(*args, **kwargs)
        return wrapped
    return decorate


@auth_bp.post("/api/v1/register")
@auth_bp.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    email = str(data.get("email", "")).strip() or None
    password = str(data.get("password", ""))
    if not 3 <= len(username) <= 80:
        return api_error("Username must contain 3 to 80 characters", 400)
    if not 6 <= len(password) <= 256:
        return api_error("Password must contain 6 to 256 characters", 400)
    if email and len(email) > 254:
        return api_error("Email is too long", 400)

    try:
        signer = token_serializer()
    except RuntimeError:
        current_app.logger.exception("Token signing configuration missing")
        return api_error("Authentication service is not configured", 503)

    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO users (username, email, password_hash, role)
               VALUES (%s, %s, %s, 'user')
               RETURNING id, username, email, role""",
            (username, email, generate_password_hash(password)),
        )
        row = cur.fetchone()
        token = signer.dumps({"user_id": row[0]})
        user = public_user(row)
        conn.commit()
        return jsonify(success=True, token=token, user=user), 201
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        if getattr(exc, "sqlstate", None) == "23505":
            return api_error("Username already exists. Please choose another username.", 409)
        current_app.logger.exception("Registration failed")
        return api_error("Registration service temporarily unavailable", 503)
    finally:
        if conn is not None:
            conn.close()


@auth_bp.post("/api/v1/login")
@auth_bp.post("/api/login")
def login():
    return login_user(False)


@auth_bp.post("/api/v1/admin/login")
@auth_bp.post("/api/admin/login")
def admin_login():
    return login_user(True)


@auth_bp.get("/api/v1/me")
@auth_bp.get("/api/me")
@require_user()
def me():
    return jsonify(success=True, user=g.current_user)


@auth_bp.get("/api/v1/admin/me")
@require_user(admin=True)
def admin_me():
    return jsonify(success=True, user=g.current_user, admin=True)
