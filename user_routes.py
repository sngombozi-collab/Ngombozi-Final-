import json

from flask import Blueprint, current_app, g, jsonify, request

from auth_routes import db_connect, require_user

user_bp = Blueprint("user_services", __name__)


def fail(message, status):
    return jsonify(success=False, message=message), status


def positive_int(value, field):
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


@user_bp.get("/api/v1/notifications")
@require_user()
def notifications():
    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """SELECT id, title, message, category, is_read, created_at
               FROM notifications
               WHERE recipient_type='user' AND recipient_id=%s
               ORDER BY created_at DESC LIMIT 100""",
            (g.current_user["id"],),
        )
        rows = cur.fetchall()
        items = [
            {"id": r[0], "title": r[1], "message": r[2], "category": r[3],
             "is_read": bool(r[4]), "created_at": r[5].isoformat() if r[5] else None}
            for r in rows
        ]
        return jsonify(success=True, notifications=items)
    except Exception:
        current_app.logger.exception("Notification list failed")
        return fail("Notifications temporarily unavailable", 503)
    finally:
        if conn is not None:
            conn.close()


@user_bp.post("/api/v1/notifications/<int:notification_id>/read")
@require_user()
def mark_notification_read(notification_id):
    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """UPDATE notifications SET is_read=1
               WHERE id=%s AND recipient_type='user' AND recipient_id=%s""",
            (notification_id, g.current_user["id"]),
        )
        changed = cur.rowcount
        conn.commit()
        if not changed:
            return fail("Notification not found", 404)
        return jsonify(success=True, read=True)
    except Exception:
        if conn is not None:
            conn.rollback()
        current_app.logger.exception("Notification update failed")
        return fail("Could not update notification", 503)
    finally:
        if conn is not None:
            conn.close()


@user_bp.get("/api/v1/watch-history")
@require_user()
def get_watch_history():
    limit = min(100, max(1, positive_int(request.args.get("limit", 30), "limit") or 30))
    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """SELECT h.movie_id, m.title, m.poster, h.watched_seconds,
                      h.duration_seconds, h.progress_percent, h.last_watched_at
               FROM user_watch_history h
               LEFT JOIN movies m ON m.id=h.movie_id
               WHERE h.user_id=%s
               ORDER BY h.last_watched_at DESC LIMIT %s""",
            (g.current_user["id"], limit),
        )
        rows = cur.fetchall()
        items = [
            {"movie_id": r[0], "title": r[1], "poster": r[2],
             "watched_seconds": r[3], "duration_seconds": r[4],
             "progress_percent": float(r[5] or 0),
             "last_watched_at": r[6].isoformat() if r[6] else None}
            for r in rows
        ]
        return jsonify(success=True, history=items)
    except Exception:
        current_app.logger.exception("Watch history read failed")
        return fail("Watch history temporarily unavailable", 503)
    finally:
        if conn is not None:
            conn.close()


@user_bp.post("/api/v1/watch-history")
@require_user()
def save_watch_history():
    data = request.get_json(silent=True) or {}
    movie_id = positive_int(data.get("movie_id"), "movie_id")
    watched = positive_int(data.get("watched_seconds", 0), "watched_seconds")
    duration = positive_int(data.get("duration_seconds", 0), "duration_seconds")
    watched = watched or 0
    duration = duration or 0
    if not movie_id or watched > 7 * 24 * 3600 or duration > 7 * 24 * 3600:
        return fail("Invalid movie or playback position", 400)
    progress = min(100.0, round((watched / duration) * 100, 2)) if duration else 0.0

    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute("SELECT id FROM movies WHERE id=%s", (movie_id,))
        if not cur.fetchone():
            return fail("Movie not found", 404)
        cur.execute(
            """INSERT INTO user_watch_history
               (user_id, movie_id, watched_seconds, duration_seconds, progress_percent, last_watched_at)
               VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
               ON CONFLICT (user_id, movie_id) DO UPDATE SET
                 watched_seconds=EXCLUDED.watched_seconds,
                 duration_seconds=EXCLUDED.duration_seconds,
                 progress_percent=EXCLUDED.progress_percent,
                 last_watched_at=CURRENT_TIMESTAMP""",
            (g.current_user["id"], movie_id, watched, duration, progress),
        )
        conn.commit()
        return jsonify(success=True, progress_percent=progress)
    except Exception:
        if conn is not None:
            conn.rollback()
        current_app.logger.exception("Watch history save failed")
        return fail("Could not save watch history", 503)
    finally:
        if conn is not None:
            conn.close()


@user_bp.post("/api/v1/activity")
@require_user()
def record_activity():
    data = request.get_json(silent=True) or {}
    allowed = {"app_open", "movie_open", "movie_play", "movie_complete",
               "download_start", "download_complete", "live_open"}
    activity_type = str(data.get("activity_type", "")).strip()
    if activity_type not in allowed:
        return fail("Unsupported activity type", 400)
    entity_type = str(data.get("entity_type", "")).strip()[:40] or None
    entity_id = positive_int(data.get("entity_id"), "entity_id") if data.get("entity_id") else None
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    metadata_json = json.dumps(metadata, separators=(",", ":"))[:2000]

    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO user_activity
               (user_id, activity_type, entity_type, entity_id, metadata)
               VALUES (%s, %s, %s, %s, %s::jsonb) RETURNING id""",
            (g.current_user["id"], activity_type, entity_type, entity_id, metadata_json),
        )
        activity_id = cur.fetchone()[0]
        conn.commit()
        return jsonify(success=True, activity_id=activity_id), 201
    except Exception:
        if conn is not None:
            conn.rollback()
        current_app.logger.exception("Activity record failed")
        return fail("Could not record activity", 503)
    finally:
        if conn is not None:
            conn.close()


@user_bp.get("/api/v1/activity")
@require_user()
def list_activity():
    limit = min(100, max(1, positive_int(request.args.get("limit", 30), "limit") or 30))
    conn = None
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            """SELECT id, activity_type, entity_type, entity_id, metadata, created_at
               FROM user_activity WHERE user_id=%s
               ORDER BY created_at DESC LIMIT %s""",
            (g.current_user["id"], limit),
        )
        rows = cur.fetchall()
        result = []
        for row in rows:
            metadata = row[4]
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except ValueError:
                    metadata = {}
            result.append({"id": row[0], "activity_type": row[1],
                           "entity_type": row[2], "entity_id": row[3],
                           "metadata": metadata or {},
                           "created_at": row[5].isoformat() if row[5] else None})
        return jsonify(success=True, activity=result)
    except Exception:
        current_app.logger.exception("Activity history read failed")
        return fail("Activity history temporarily unavailable", 503)
    finally:
        if conn is not None:
            conn.close()
