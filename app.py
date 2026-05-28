"""
Flask Web App — TruthLens
Serves the UI and exposes the pipeline via REST API.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import json
import uuid
from flask import Flask, request, jsonify, render_template_string, send_from_directory
from werkzeug.utils import secure_filename

from config import UPLOAD_DIR, ALLOWED_IMAGE_EXTENSIONS, ALLOWED_VIDEO_EXTENSIONS, MAX_FILE_SIZE_MB
from pipeline import run_pipeline
from cache_manager import get_cache_stats

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ── Load HTML template ─────────────────────────────────────────────────────────
TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "templates", "index.html")


def get_template():
    with open(TEMPLATE_PATH, "r") as f:
        return f.read()


@app.route("/")
def index():
    return render_template_string(get_template())


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """Main analysis endpoint. Accepts file upload or URL."""
    try:
        # ── URL input ──────────────────────────────────────────────────
        if request.is_json:
            data = request.get_json()
            url = data.get("url", "").strip()
            if not url:
                return jsonify({"error": "No URL provided"}), 400
            result = run_pipeline(url)
            return jsonify(result)

        # ── File upload ────────────────────────────────────────────────
        if "file" in request.files:
            file = request.files["file"]
            if file.filename == "":
                return jsonify({"error": "No file selected"}), 400
            if not allowed_file(file.filename):
                return jsonify({"error": f"Unsupported file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

            filename = secure_filename(file.filename)
            # Use UUID to avoid collisions
            unique_name = f"{uuid.uuid4().hex}_{filename}"
            filepath = os.path.join(UPLOAD_DIR, unique_name)
            file.save(filepath)

            try:
                result = run_pipeline(filepath, filename)
            finally:
                # Clean up uploaded file after processing
                if os.path.exists(filepath):
                    os.remove(filepath)

            return jsonify(result)

        # ── Form URL field ─────────────────────────────────────────────
        url = request.form.get("url", "").strip()
        if url:
            result = run_pipeline(url)
            return jsonify(result)

        return jsonify({"error": "No input provided. Send a file or URL."}), 400

    except Exception as e:
        return jsonify({"error": str(e), "verdict": "ERROR"}), 500


@app.route("/api/cache/stats")
def cache_stats():
    return jsonify(get_cache_stats())


@app.route("/api/health")
def health():
    from config import GROQ_API_KEY, SERP_API_KEY
    return jsonify({
        "status": "ok",
        "groq_configured": bool(GROQ_API_KEY),
        "serp_configured": bool(SERP_API_KEY),
    })


if __name__ == "__main__":
    print("🔍 TruthLens starting on http://localhost:5000")
    app.run(debug=True, port=5000)