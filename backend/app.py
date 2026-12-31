from flask import Flask, request, jsonify
from flask_cors import CORS
import cv2
import os
import uuid
import detector
from detector import predict_video, MODEL_PATH
from alerts import alerts_bp, init_db, log_alert, log_analysis, database_status
from summaries import summary_bp, save_description
from notifications import notify_bp, init_notifications, notify

describe = None
if os.environ.get("ENABLE_VLM") == "1":  # only on Colab
    from describer import describe

app = Flask(__name__)
CORS(app)

# Reject oversized uploads (default 50 MB, override with MAX_UPLOAD_MB)
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

init_db()
app.register_blueprint(alerts_bp)
init_notifications()
app.register_blueprint(notify_bp)
app.register_blueprint(summary_bp)

UPLOAD_FOLDER = os.path.join("/tmp", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"mp4", "avi", "mov", "mkv", "webm"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def grab_frame(path):
    """Grab a frame from the middle of the clip for the alert snapshot."""
    cap = cv2.VideoCapture(path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, frame = False, None
    if total > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, total // 2)
        ok, frame = cap.read()
    if not ok:  # webm from the browser often has no frame count: use first frame
        cap.release()
        cap = cv2.VideoCapture(path)
        ok, frame = cap.read()
    cap.release()
    return frame if ok else None


@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": True, "message": f"Video is larger than {MAX_UPLOAD_MB} MB"}), 413


@app.route("/")
def home():
    return {
        "status": "Backend Running",
        "model_loaded": os.path.exists(MODEL_PATH),
    }


@app.route("/status")
def status():
    database = database_status()
    loaded = getattr(detector, "model", None) is not None
    body = {"backend": "ok", "model_loaded": loaded, "database": database}
    return jsonify(body), 200 if database["ok"] and loaded else 503


@app.route("/upload", methods=["POST"])
def upload():

    if "video" not in request.files:
        return jsonify({"error": True, "message": "No video uploaded"}), 400

    file = request.files["video"]

    if file.filename == "":
        return jsonify({"error": True, "message": "No video selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": True, "message": "Unsupported file type"}), 400

    # Never build a path from the client's filename: keep only the checked extension
    ext = file.filename.rsplit(".", 1)[1].lower()
    path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4().hex}.{ext}")

    try:
        file.save(path)
        result = predict_video(path)

        if result.get("error"):
            return jsonify(result), 500

        source = "Webcam" if request.form.get("source", "").lower() == "webcam" else "Upload"
        violent = result["label"] == "VIOLENCE DETECTED"
        try:
            log_analysis(source, "violence" if violent else "normal", result["confidence"] / 100)
        except Exception:
            app.logger.exception("Could not save analysis")

        if violent:
            try:
                alert = log_alert(
                    source,
                    "violence",
                    result["confidence"] / 100,  # model gives 0-100, alerts.py expects 0-1
                    grab_frame(path),
                )
                if alert:
                    notify(alert)
                    if describe:
                        save_description(alert["id"], describe(path))
            except Exception:
                # A logging failure must not hide the detection result
                app.logger.exception("Could not save alert")

        return jsonify(result)

    finally:
        if os.path.exists(path):
            os.remove(path)


if __name__ == "__main__":
    if not os.path.exists(MODEL_PATH):
        print(f"warning: no model found at {MODEL_PATH} - /upload will return an error until it's added")

    # host 0.0.0.0 lets your phone reach the backend on the same Wi-Fi
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="0.0.0.0", port=5000)

