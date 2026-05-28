import json
import hashlib
import os
import time
from config import CACHE_DIR, CACHE_FILE


def _ensure_cache():
    os.makedirs(CACHE_DIR, exist_ok=True)
    if not os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "w") as f:
            json.dump({}, f)


def _compute_hash(content: bytes | str) -> str:
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def get_cached_result(key: str) -> dict | None:
    """Return cached result if it exists (only real/true results are cached)."""
    _ensure_cache()
    try:
        with open(CACHE_FILE, "r") as f:
            cache = json.load(f)
        entry = cache.get(key)
        if entry:
            return entry["result"]
        return None
    except Exception:
        return None


def cache_result(key: str, result: dict):
    """Cache a result ONLY if verdict is real/true."""
    if result.get("verdict", "").lower() not in ("real", "true", "likely real"):
        return  # Never cache fake/uncertain results
    _ensure_cache()
    try:
        with open(CACHE_FILE, "r") as f:
            cache = json.load(f)
        cache[key] = {
            "result": result,
            "cached_at": time.time(),
        }
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        print(f"Cache write error: {e}")


def hash_file(filepath: str) -> str:
    with open(filepath, "rb") as f:
        return _compute_hash(f.read())


def hash_url(url: str) -> str:
    return _compute_hash(url.strip().lower())


def get_cache_stats() -> dict:
    _ensure_cache()
    try:
        with open(CACHE_FILE, "r") as f:
            cache = json.load(f)
        return {"total_cached": len(cache), "entries": list(cache.keys())[:10]}
    except Exception:
        return {"total_cached": 0, "entries": []}