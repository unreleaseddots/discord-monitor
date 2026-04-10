import os
import io
import csv
import json
import pymysql
import pymysql.cursors
from datetime import datetime
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, jsonify,
    Response, abort
)
from dotenv import load_dotenv
from functools import wraps

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("WEB_SECRET_KEY", "dev-secret-change-me")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,  # True em produção com HTTPS
    PERMANENT_SESSION_LIFETIME=3600,
)

PANEL_PASSWORD = os.getenv("WEB_PASSWORD", "changeme")

EVENT_TYPES = [
    "message_delete", "message_edit", "bulk_delete",
    "reaction_add", "reaction_remove", "reaction_clear",
    "member_join", "member_remove", "member_update", "member_timeout",
    "voice_join", "voice_leave", "voice_move", "voice_mute", "voice_deafen",
    "member_ban", "member_unban",
    "role_create", "role_delete", "role_update",
    "channel_create", "channel_delete", "channel_update",
    "thread_create", "thread_delete", "thread_update",
    "thread_member_join", "thread_member_remove",
    "emoji_create", "emoji_delete",
    "sticker_create", "sticker_delete",
    "guild_update", "invite_create", "invite_delete",
    "stage_start", "stage_end",
    "scheduled_event_create", "scheduled_event_delete",
    "webhooks_update", "integration_create", "integration_delete",
    "audit_action",
]

# ── Security headers ────────────────────────────────────────────────

@app.after_request
def set_security_headers(response):
    response.headers["X-Frame-Options"]        = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"]       = "1; mode=block"
    response.headers["Referrer-Policy"]        = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; "
        "script-src 'self' 'unsafe-inline';"
    )
    return response

# ── DB ──────────────────────────────────────────────────────────────

def get_db():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )

# ── Auth ────────────────────────────────────────────────────────────

MAX_ATTEMPTS = 5
_attempts: dict = {}

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

@app.route("/login", methods=["GET", "POST"])
def login():
    ip    = request.remote_addr
    error = None

    if request.method == "POST":
        attempts = _attempts.get(ip, 0)
        if attempts >= MAX_ATTEMPTS:
            abort(429)

        if request.form.get("password") == PANEL_PASSWORD:
            _attempts.pop(ip, None)
            session.permanent = True
            session["logged_in"] = True
            return redirect(url_for("index"))

        _attempts[ip] = attempts + 1
        error = f"Senha incorreta. ({MAX_ATTEMPTS - _attempts[ip]} tentativas restantes)"

    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ── Pages ───────────────────────────────────────────────────────────

@app.route("/")
@login_required
def index():
    return render_template("logs.html", event_types=EVENT_TYPES)

# ── API: stats para o dashboard ─────────────────────────────────────

@app.route("/api/stats")
@login_required
def api_stats():
    try:
        db = get_db()
        with db.cursor() as cur:
            cur.execute("SELECT COUNT(*) as total FROM logs")
            total = cur.fetchone()["total"]

            cur.execute("""
                SELECT event_type, COUNT(*) as cnt
                FROM logs
                GROUP BY event_type
                ORDER BY cnt DESC
                LIMIT 10
            """)
            top_events = cur.fetchall()

            cur.execute("""
                SELECT DATE(created_at) as day, COUNT(*) as cnt
                FROM logs
                WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                GROUP BY day
                ORDER BY day
            """)
            last_7_days = cur.fetchall()
            for row in last_7_days:
                if hasattr(row["day"], "strftime"):
                    row["day"] = row["day"].strftime("%d/%m")

            cur.execute("""
                SELECT COUNT(*) as cnt FROM logs
                WHERE created_at >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
            """)
            last_24h = cur.fetchone()["cnt"]

        db.close()
        return jsonify({
            "total":      total,
            "last_24h":   last_24h,
            "top_events": top_events,
            "last_7_days": last_7_days,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ── API: busca logs ─────────────────────────────────────────────────

def _build_query(args):
    conditions, params = [], []

    date_from = args.get("date_from")
    date_to   = args.get("date_to")
    time_from = args.get("time_from")
    time_to   = args.get("time_to")

    if date_from:
        dt = f"{date_from} {time_from}:00" if time_from else f"{date_from} 00:00:00"
        conditions.append("created_at >= %s"); params.append(dt)
    if date_to:
        dt = f"{date_to} {time_to}:59" if time_to else f"{date_to} 23:59:59"
        conditions.append("created_at <= %s"); params.append(dt)

    if args.get("event_type"):
        conditions.append("event_type = %s"); params.append(args["event_type"])
    if args.get("user_id"):
        conditions.append("(user_id = %s OR target_id = %s)"); params.extend([args["user_id"], args["user_id"]])
    if args.get("user_tag"):
        conditions.append("(user_tag LIKE %s OR target_tag LIKE %s)"); params.extend([f"%{args['user_tag']}%"] * 2)
    if args.get("channel"):
        conditions.append("channel_name LIKE %s"); params.append(f"%{args['channel']}%")
    if args.get("keyword"):
        conditions.append("(content_before LIKE %s OR content_after LIKE %s)"); params.extend([f"%{args['keyword']}%"] * 2)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return where, params

@app.route("/api/logs")
@login_required
def api_logs():
    page     = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 50)), 200)  # max 200
    offset   = (page - 1) * per_page

    where, params = _build_query(request.args)

    try:
        db = get_db()
        with db.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) as total FROM logs {where}", params)
            total = cur.fetchone()["total"]

            cur.execute(
                f"""
                SELECT id, event_type, user_id, user_tag, target_id, target_tag,
                       channel_id, channel_name, content_before, content_after,
                       extra, created_at
                FROM logs {where}
                ORDER BY created_at DESC
                LIMIT %s OFFSET %s
                """,
                params + [per_page, offset],
            )
            rows = cur.fetchall()
        db.close()

        for row in rows:
            if isinstance(row["created_at"], datetime):
                row["created_at"] = row["created_at"].strftime("%d/%m/%Y %H:%M:%S")
            if row["extra"] and isinstance(row["extra"], str):
                try: row["extra"] = json.loads(row["extra"])
                except Exception: pass

        return jsonify({
            "total": total,
            "page":  page,
            "pages": max(1, -(-total // per_page)),
            "rows":  rows,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ── API: export CSV ─────────────────────────────────────────────────

@app.route("/api/export/csv")
@login_required
def api_export_csv():
    where, params = _build_query(request.args)

    try:
        db = get_db()
        with db.cursor() as cur:
            cur.execute(
                f"""
                SELECT id, event_type, user_id, user_tag, target_id, target_tag,
                       channel_id, channel_name, content_before, content_after,
                       extra, created_at
                FROM logs {where}
                ORDER BY created_at DESC
                LIMIT 10000
                """,
                params,
            )
            rows = cur.fetchall()
        db.close()

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            "id", "event_type", "user_id", "user_tag", "target_id", "target_tag",
            "channel_id", "channel_name", "content_before", "content_after",
            "extra", "created_at",
        ])
        writer.writeheader()
        for row in rows:
            if isinstance(row["created_at"], datetime):
                row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            if row["extra"] and not isinstance(row["extra"], str):
                row["extra"] = json.dumps(row["extra"], ensure_ascii=False)
            writer.writerow(row)

        filename = f"logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            "\ufeff" + output.getvalue(),  # BOM pra Excel abrir UTF-8 correto
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(
        host=os.getenv("WEB_HOST", "0.0.0.0"),
        port=int(os.getenv("WEB_PORT", 5050)),
        debug=False,
    )
