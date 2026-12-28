import json
import logging
import os
import urllib.request

from flask import Blueprint, jsonify

from alerts import _db
from incident_text import REVIEW_NOTE, facts_from, problems, template

summary_bp = Blueprint("summaries", __name__)
TABLE = "CREATE TABLE IF NOT EXISTS descriptions (alert_id INTEGER PRIMARY KEY, text TEXT)"

def save_description(alert_id, text):
    with _db() as run:
        run(TABLE)
        run("DELETE FROM descriptions WHERE alert_id = ?", (alert_id,))
        run("INSERT INTO descriptions (alert_id, text) VALUES (?, ?)", (alert_id, text))

def get_description(alert_id):
    with _db() as run:
        run(TABLE)
        row = run("SELECT text FROM descriptions WHERE alert_id = ?", (alert_id,)).fetchone()
    return row["text"] if row else ""


@summary_bp.post("/alerts/<int:alert_id>/summary")
def summarise(alert_id):
    with _db() as run:
        row = run("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    if row is None:
        return jsonify({"error": "alert not found"}), 404
    facts = facts_from(dict(row))
    text, generator = template(facts), "template"
    url = os.environ.get("LLM_URL")
    if url:
        try:
            req = urllib.request.Request(
                url.rstrip("/") + "/generate", data=json.dumps(facts).encode(),
                headers={"Content-Type": "application/json",
                         "X-Service-Key": os.environ.get("LLM_SERVICE_KEY", "")})
            with urllib.request.urlopen(req, timeout=int(os.environ.get("LLM_TIMEOUT", "25"))) as res:
                reply = json.load(res)
            if not problems(reply["text"], facts):
                text, generator = reply["text"], reply["model"]
        except Exception:
            logging.getLogger(__name__).exception("LLM service failed, using template")
            description = get_description(alert_id)
            if description:
                text += f" Visual description (unverified): {description}"
            
    return jsonify({"summary": text, "generator": generator, "note": REVIEW_NOTE})
