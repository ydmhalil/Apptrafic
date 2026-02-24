import os
import time
from flask import Flask, Response, jsonify, render_template, request
from werkzeug.utils import secure_filename
from detector import TrafficSignDetector

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB max upload
app.config["UPLOAD_FOLDER"] = "models"

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

detector = TrafficSignDetector()

# ---------------------------------------------------------------------------
# Video stream
# ---------------------------------------------------------------------------

def generate_frames():
    """MJPEG stream üreteci."""
    while True:
        jpeg = detector.get_frame_jpeg()
        if jpeg is None:
            # Kamera aktif değilse boş ekran gönder
            time.sleep(0.05)
            continue
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
        )
        time.sleep(0.01)


@app.route("/video_feed")
def video_feed():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


# ---------------------------------------------------------------------------
# Ana sayfa
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# API: Model
# ---------------------------------------------------------------------------

@app.route("/api/model/upload", methods=["POST"])
def upload_model():
    if "model" not in request.files:
        return jsonify({"success": False, "error": "Dosya bulunamadı"}), 400

    file = request.files["model"]
    if file.filename == "":
        return jsonify({"success": False, "error": "Dosya seçilmedi"}), 400

    if not file.filename.endswith(".pt"):
        return jsonify({"success": False, "error": "Sadece .pt dosyaları kabul edilir"}), 400

    filename = secure_filename(file.filename)
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(save_path)

    success = detector.load_model(save_path)
    if success:
        return jsonify({"success": True, "message": f"Model yüklendi: {filename}",
                        "class_names": detector.get_class_names()})
    else:
        os.remove(save_path)
        return jsonify({"success": False, "error": "Model dosyası geçersiz veya bozuk"}), 400


@app.route("/api/model/list", methods=["GET"])
def list_models():
    models = []
    folder = app.config["UPLOAD_FOLDER"]
    if os.path.exists(folder):
        models = [f for f in os.listdir(folder) if f.endswith(".pt")]
    return jsonify({"models": models})


@app.route("/api/model/load", methods=["POST"])
def load_model():
    data = request.get_json(silent=True) or {}
    filename = data.get("filename", "")
    if not filename:
        return jsonify({"success": False, "error": "Dosya adı belirtilmedi"}), 400

    safe_name = secure_filename(filename)
    path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
    if not os.path.exists(path):
        return jsonify({"success": False, "error": "Dosya bulunamadı"}), 404

    success = detector.load_model(path)
    if success:
        return jsonify({"success": True, "message": f"Model yüklendi: {safe_name}",
                        "class_names": detector.get_class_names()})
    return jsonify({"success": False, "error": "Model yüklenemedi"}), 400


# ---------------------------------------------------------------------------
# API: Kamera
# ---------------------------------------------------------------------------

@app.route("/api/camera/start", methods=["POST"])
def start_camera():
    data = request.get_json(silent=True) or {}
    cam_index = int(data.get("camera_index", 0))
    if detector.start_camera(cam_index):
        return jsonify({"success": True, "message": "Kamera başlatıldı"})
    return jsonify({"success": False, "error": "Kamera açılamadı. İndeks doğru mu?"}), 400


@app.route("/api/camera/stop", methods=["POST"])
def stop_camera():
    detector.stop_camera()
    return jsonify({"success": True, "message": "Kamera durduruldu"})


# ---------------------------------------------------------------------------
# API: Ayarlar & Durum
# ---------------------------------------------------------------------------

@app.route("/api/settings/confidence", methods=["POST"])
def set_confidence():
    data = request.get_json(silent=True) or {}
    try:
        conf = float(data.get("confidence", 0.5))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Geçersiz güven değeri"}), 400
    detector.set_confidence(conf)
    return jsonify({"success": True, "confidence": detector.confidence})


@app.route("/api/status", methods=["GET"])
def status():
    return jsonify(detector.get_status())


@app.route("/api/detections", methods=["GET"])
def detections():
    return jsonify({"detections": detector.get_detections()})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
