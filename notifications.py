"""Push alerts through Firebase Cloud Messaging."""
import hmac
import json
import logging
import os
import threading
import time

from flask import Blueprint, jsonify, request

from alerts import DATABASE_URL, _db

THRESHOLD = float(os.environ.get("ALERT_THRESHOLD", "0.80"))  # 0-1
WINDOW = int(os.environ.get("ALERT_COOLDOWN_SEC", "60"))
ACCESS_CODE = os.environ.get("ALERT_ACCESS_CODE", "")

notify_bp = Blueprint("notifications", __name__)
log = logging.getLogger(__name__)
_lock = threading.Lock()


def init_notifications():
    id_type = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with _db() as run:
        run("CREATE TABLE IF NOT EXISTS devices (token TEXT PRIMARY KEY)")
        run(f"""CREATE TABLE IF NOT EXISTS notifications (
            id {id_type}, alert_id INTEGER NOT NULL, source TEXT NOT NULL,
            sent_at DOUBLE PRECISION NOT NULL, status TEXT NOT NULL,
            delivered INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0)""")


def _allowed():
    given = request.headers.get("X-Access-Code", "")
    return bool(ACCESS_CODE) and hmac.compare_digest(given.encode(), ACCESS_CODE.encode())


@notify_bp.post("/devices")
def register_device():
    if not _allowed():
        return jsonify({"error": "Wrong access code"}), 401
    token = (request.get_json(silent=True) or {}).get("token")
    if not isinstance(token, str) or not 20 <= len(token) <= 4096:
        return jsonify({"error": "Invalid token"}), 400
    with _db() as run:
        run("INSERT INTO devices (token) VALUES (?) ON CONFLICT (token) DO NOTHING", (token,))
    return jsonify({"ok": True}), 201


@notify_bp.get("/notifications")
def history():
    if not _allowed():
        return jsonify({"error": "Wrong access code"}), 401
    with _db() as run:
        rows = run("SELECT * FROM notifications ORDER BY id DESC LIMIT 50").fetchall()
    return jsonify([dict(r) for r in rows])


def notify(alert):
    """Queue a push for a qualifying alert. Never raises and never blocks on Firebase."""
    try:
        if alert["confidence"] < THRESHOLD:
            return
        now = time.time()
        with _lock, _db() as run:
            recent = run(
                "SELECT 1 FROM notifications WHERE source = ? AND sent_at > ? AND status != 'failed'",
                (alert["camera"], now - WINDOW),
            ).fetchone()
            if recent:
                return
            row_id = run(
                "INSERT INTO notifications (alert_id, source, sent_at, status) "
                "VALUES (?, ?, ?, 'pending') RETURNING id",
                (alert["id"], alert["camera"], now),
            ).fetchall()[0]["id"]
        threading.Thread(target=_send, args=(row_id, alert), daemon=True).start()
    except Exception:
        log.exception("Could not queue notification")


def _send(row_id, alert):
    status, delivered, failed = "failed", 0, 0
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging

        with _lock:
            if not firebase_admin._apps:
                key = json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"])
                firebase_admin.initialize_app(credentials.Certificate(key))
        with _db() as run:
            tokens = [r["token"] for r in run("SELECT token FROM devices").fetchall()]
        if not tokens:
            status = "no_devices"
        dead = []
        for i in range(0, len(tokens), 500):
            batch = tokens[i:i + 500]
            result = messaging.send_each_for_multicast(messaging.MulticastMessage(
                tokens=batch,
                data={
                    "title": "Sentinel Eye – Potential Incident Detected",
                    "body": f"Incident #{alert['id']} needs human review.",
                    "incident_id": str(alert["id"]),
                    "timestamp": alert["created_at"],
                    "source": alert["camera"],
                    "status": "needs_review",
                },
                webpush=messaging.WebpushConfig(headers={"Urgency": "high", "TTL": "3600"}),
            ))
            delivered += result.success_count
            failed += result.failure_count
            gone = (messaging.UnregisteredError, messaging.SenderIdMismatchError)
            dead += [t for t, r in zip(batch, result.responses) if isinstance(r.exception, gone)]
        with _db() as run:
            for token in dead:
                run("DELETE FROM devices WHERE token = ?", (token,))
        if delivered:
            status = "sent"
    except Exception:
        log.exception("Firebase send failed")
    with _db() as run:
        run("UPDATE notifications SET status = ?, delivered = ?, failed = ? WHERE id = ?",
            (status, delivered, failed, row_id))
