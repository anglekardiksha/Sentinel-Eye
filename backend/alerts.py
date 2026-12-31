"""
alerts.py - drop-in alert feature for Sentinel Eye (Flask).

Adds: alert store (Postgres if DATABASE_URL is set, else SQLite), snapshot saving, REST endpoints, live SSE stream.
Keeps your existing CSV logging untouched.
"""
import csv
import io
import json
import os
import queue
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import cv2
from flask import Blueprint, Response, jsonify, request, send_from_directory

DATABASE_URL = os.environ.get("DATABASE_URL")
DB_PATH = os.environ.get("DB_PATH", "/tmp/alerts.db")
TZ = ZoneInfo(os.environ.get("APP_TZ", "Asia/Kolkata"))
MEDIA_DIR = os.path.join("/tmp", "alerts_media")
COOLDOWN_SEC = 2           # ignore repeat alerts from same source+label within this window
CRITICAL_CONF = 0.90       # confidence at/above this = "critical"

os.makedirs(MEDIA_DIR, exist_ok=True)
alerts_bp = Blueprint("alerts", __name__)

_subscribers = []
_sub_lock = threading.Lock()
_last_fired = {}


@contextmanager
def _db():
    """Yield run(sql, args). Commits on success and always closes the connection."""
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(
            DATABASE_URL, row_factory=dict_row, connect_timeout=10, prepare_threshold=None
        )
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

    def run(sql, args=()):
        # Queries are written with "?"; Postgres expects "%s"
        return conn.execute(sql.replace("?", "%s") if DATABASE_URL else sql, args)

    try:
        yield run
        conn.commit()
    finally:
        conn.close()


def init_db():
    id_type = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    blob_type = "BYTEA" if DATABASE_URL else "BLOB"
    with _db() as run:
        run(
            f"""CREATE TABLE IF NOT EXISTS alerts (
                id {id_type},
                created_at TEXT NOT NULL,
                camera TEXT NOT NULL,
                label TEXT NOT NULL,
                confidence REAL NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'new',
                snapshot TEXT
            )"""
        )
        run(
            f"""CREATE TABLE IF NOT EXISTS analyses (
                id {id_type}, created_at TEXT NOT NULL, source TEXT NOT NULL,
                label TEXT NOT NULL, confidence REAL NOT NULL
            )"""
        )
        run(f"CREATE TABLE IF NOT EXISTS snapshots (name TEXT PRIMARY KEY, data {blob_type} NOT NULL)")


def log_analysis(source, label, confidence):
    """Record every analysed video, violent or not."""
    with _db() as run:
        run(
            "INSERT INTO analyses (created_at, source, label, confidence) VALUES (?, ?, ?, ?)",
            (datetime.now(TZ).isoformat(timespec="seconds"), source, label, float(confidence)),
        )


@alerts_bp.get("/analyses/stats")
def analysis_stats():
    with _db() as run:
        days = run(
            "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS total, "
            "SUM(CASE WHEN label = 'violence' THEN 1 ELSE 0 END) AS violence "
            "FROM analyses GROUP BY substr(created_at, 1, 10) ORDER BY day DESC"
        ).fetchall()
        recent = run("SELECT * FROM analyses ORDER BY id DESC LIMIT 8").fetchall()
    days = [dict(d) for d in days]
    total = sum(d["total"] for d in days)
    violence = sum(d["violence"] for d in days)
    return jsonify({
        "total": total, "violence": violence, "normal": total - violence,
        "days": days[:14][::-1], "recent": [dict(r) for r in recent],
    })


@alerts_bp.get("/alerts/export.csv")
def export_alerts():
    cols = ["id", "created_at", "camera", "label", "confidence", "severity", "status"]
    with _db() as run:
        rows = run("SELECT * FROM alerts ORDER BY id").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(cols)
    writer.writerows([r[c] for c in cols] for r in rows)
    return Response(
        out.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sentinel_alerts.csv"},
    )


def _publish(alert):
    payload = json.dumps(alert)
    with _sub_lock:
        for q in list(_subscribers):
            q.put(payload)


def log_alert(camera, label, confidence, frame=None):
    """Call this from detector.py wherever you currently fire an alert / write the CSV row."""
    key = (camera, label)
    now = time.time()
    if now - _last_fired.get(key, 0) < COOLDOWN_SEC:
        return None
    _last_fired[key] = now

    created = datetime.now(TZ).isoformat(timespec="seconds")
    severity = "critical" if confidence >= CRITICAL_CONF else "warning"
    snapshot, image = None, None
    if frame is not None:
        ok, buf = cv2.imencode(".jpg", frame)
        if ok:
            snapshot, image = f"{int(now * 1000)}.jpg", buf.tobytes()

    with _db() as run:
        if image is not None:
            run("INSERT INTO snapshots (name, data) VALUES (?, ?)", (snapshot, image))
        row = run(
            "INSERT INTO alerts (created_at, camera, label, confidence, severity, snapshot) "
            "VALUES (?, ?, ?, ?, ?, ?) RETURNING *",
            (created, camera, label, float(confidence), severity, snapshot),
        ).fetchall()[0]
    alert = dict(row)
    _publish(alert)
    return alert


@alerts_bp.get("/alerts")
def list_alerts():
    sql, args = "SELECT * FROM alerts WHERE 1=1", []
    status = request.args.get("status")
    label = request.args.get("label")
    if status:
        sql += " AND status = ?"
        args.append(status)
    if label == "violence":
        sql += " AND label = 'violence'"
    elif label == "other":
        sql += " AND label != 'violence'"
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(request.args.get("limit", 50, type=int), 500)))
    with _db() as run:
        return jsonify([dict(r) for r in run(sql, args).fetchall()])


@alerts_bp.get("/alerts/stats")
def alert_stats():
    with _db() as run:
        def count(where, args=()):
            return run(f"SELECT COUNT(*) AS n FROM alerts WHERE {where}", args).fetchone()["n"]

        today = count("substr(created_at, 1, 10) = ?", (datetime.now(TZ).date().isoformat(),))
        unreviewed = count("status = 'new'")
        critical = count("severity = 'critical' AND status = 'new'")
    return jsonify({"today": today, "unreviewed": unreviewed, "critical": critical})


@alerts_bp.patch("/alerts/<int:alert_id>")
def update_alert(alert_id):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("acknowledged", "confirmed", "false_alarm"):
        return jsonify({"error": "status must be acknowledged, confirmed or false_alarm"}), 400
    with _db() as run:
        run("UPDATE alerts SET status = ? WHERE id = ?", (status, alert_id))
        row = run("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    if row is None:
        return jsonify({"error": "alert not found"}), 404
    return jsonify(dict(row))


@alerts_bp.get("/alerts/stream")
def alert_stream():
    q = queue.Queue()
    with _sub_lock:
        _subscribers.append(q)

    def gen():
        try:
            while True:
                try:
                    yield f"data: {q.get(timeout=15)}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            with _sub_lock:
                if q in _subscribers:
                    _subscribers.remove(q)

    return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache"})


@alerts_bp.get("/alerts/media/<path:name>")
def alert_media(name):
    with _db() as run:
        row = run("SELECT data FROM snapshots WHERE name = ?", (name,)).fetchone()
    if row is not None:
        return Response(bytes(row["data"]), mimetype="image/jpeg")
    # Older snapshots saved as files before this change
    return send_from_directory(os.path.abspath(MEDIA_DIR), name)


def database_status():
    try:
        with _db() as run:
            run("SELECT 1")
        ok = True
    except Exception:
        ok = False
    return {"type": "postgres" if DATABASE_URL else "sqlite", "ok": ok}

