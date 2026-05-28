"""
Agent 1 — Input Processor
Handles: image files, video files, article URLs
Outputs: structured dict with media type, extracted content, base64 for vision
"""

import base64
import os
import re
import tempfile
import urllib.request
from io import BytesIO

import cv2
import requests
from PIL import Image

from config import ALLOWED_IMAGE_EXTENSIONS, ALLOWED_VIDEO_EXTENSIONS

try:
    from newspaper import Article
    NEWSPAPER_AVAILABLE = True
except ImportError:
    NEWSPAPER_AVAILABLE = False


def _b64_image(path_or_bytes, max_dim=1024) -> str:
    """Resize and base64-encode an image."""
    if isinstance(path_or_bytes, (str, os.PathLike)):
        img = Image.open(path_or_bytes).convert("RGB")
    else:
        img = Image.open(BytesIO(path_or_bytes)).convert("RGB")
    # Downscale to save tokens
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def _extract_video_frames(filepath: str, n_frames: int = 4) -> list[str]:
    """Extract n evenly-spaced frames from a video, return as base64 JPEG list."""
    cap = cv2.VideoCapture(filepath)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:
        cap.release()
        return []
    indices = [int(i * total / n_frames) for i in range(n_frames)]
    frames_b64 = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        if not ret:
            continue
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(frame_rgb)
        frames_b64.append(_b64_image(pil_img))
    cap.release()
    return frames_b64


def _fetch_article(url: str) -> dict:
    """Scrape article text and metadata from a URL."""
    result = {"url": url, "title": "", "text": "", "authors": [], "publish_date": None}
    try:
        if NEWSPAPER_AVAILABLE:
            article = Article(url)
            article.download()
            article.parse()
            result["title"] = article.title or ""
            result["text"] = (article.text or "")[:6000]  # trim for token budget
            result["authors"] = article.authors or []
            result["publish_date"] = str(article.publish_date) if article.publish_date else None
        else:
            # Fallback: raw requests
            headers = {"User-Agent": "Mozilla/5.0"}
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            # Strip HTML tags roughly
            text = re.sub(r"<[^>]+>", " ", resp.text)
            text = re.sub(r"\s+", " ", text).strip()
            result["text"] = text[:6000]
    except Exception as e:
        result["error"] = str(e)
    return result


def _is_url(s: str) -> bool:
    return s.startswith("http://") or s.startswith("https://")


def _ext(path: str) -> str:
    return os.path.splitext(path)[-1].lstrip(".").lower()


def process_input(source: str | bytes, filename: str = "") -> dict:
    """
    Main entry point.
    source: file path (str), URL (str), or raw bytes
    filename: original filename (for extension detection)
    Returns structured payload for downstream agents.
    """
    payload = {
        "input_type": None,   # "image" | "video" | "article"
        "source": source if isinstance(source, str) else "<bytes>",
        "filename": filename,
        "text_content": "",
        "image_b64_list": [],  # one for image, multiple for video frames
        "metadata": {},
        "error": None,
    }

    try:
        # ── URL input ──────────────────────────────────────────────────
        if isinstance(source, str) and _is_url(source):
            ext = _ext(source.split("?")[0])
            if ext in ALLOWED_IMAGE_EXTENSIONS:
                # Image URL
                payload["input_type"] = "image"
                resp = requests.get(source, timeout=20)
                resp.raise_for_status()
                payload["image_b64_list"] = [_b64_image(resp.content)]
                payload["metadata"]["url"] = source
            elif ext in ALLOWED_VIDEO_EXTENSIONS:
                # Video URL — download to temp file
                payload["input_type"] = "video"
                with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
                    tmp_path = tmp.name
                urllib.request.urlretrieve(source, tmp_path)
                payload["image_b64_list"] = _extract_video_frames(tmp_path)
                os.unlink(tmp_path)
                payload["metadata"]["url"] = source
            else:
                # Article / webpage URL
                payload["input_type"] = "article"
                article_data = _fetch_article(source)
                payload["text_content"] = article_data.get("text", "")
                payload["metadata"] = article_data
                if article_data.get("error"):
                    payload["error"] = article_data["error"]

        # ── File path input ────────────────────────────────────────────
        elif isinstance(source, str) and os.path.isfile(source):
            ext = _ext(filename or source)
            if ext in ALLOWED_IMAGE_EXTENSIONS:
                payload["input_type"] = "image"
                payload["image_b64_list"] = [_b64_image(source)]
            elif ext in ALLOWED_VIDEO_EXTENSIONS:
                payload["input_type"] = "video"
                payload["image_b64_list"] = _extract_video_frames(source)
            else:
                payload["error"] = f"Unsupported file type: .{ext}"

        # ── Raw bytes input ────────────────────────────────────────────
        elif isinstance(source, bytes):
            ext = _ext(filename)
            if ext in ALLOWED_IMAGE_EXTENSIONS:
                payload["input_type"] = "image"
                payload["image_b64_list"] = [_b64_image(source)]
            else:
                payload["error"] = "Bytes input requires a known image filename"

        else:
            payload["error"] = f"Cannot process input: {str(source)[:80]}"

    except Exception as e:
        payload["error"] = str(e)

    return payload