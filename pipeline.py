"""
Main Pipeline Orchestrator
Runs all 4 agents in sequence with caching.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import time
from cache_manager import get_cached_result, cache_result, hash_file, hash_url
from agents.input_agent import process_input
from agents.analysis_agent import run as run_analysis
from agents.verification_agent import run as run_verification
from agents.verdict_agent import run as run_verdict


def run_pipeline(source: str | bytes, filename: str = "") -> dict:
    """
    Full end-to-end pipeline.
    Returns final result dict with verdict, sources, explanation, timing.
    """
    start_time = time.time()

    # ── Step 0: Compute cache key ──────────────────────────────────────
    if isinstance(source, bytes):
        import hashlib
        cache_key = hashlib.sha256(source).hexdigest()
    elif source.startswith("http://") or source.startswith("https://"):
        cache_key = hash_url(source)
    elif os.path.isfile(source):
        cache_key = hash_file(source)
    else:
        cache_key = hash_url(source)

    # ── Step 1: Check cache (only real results are cached) ─────────────
    cached = get_cached_result(cache_key)
    if cached:
        cached["from_cache"] = True
        cached["elapsed_seconds"] = round(time.time() - start_time, 2)
        return cached

    # ── Step 2: Input processing ───────────────────────────────────────
    print("[1/4] Processing input...")
    payload = process_input(source, filename)
    if payload.get("error") and not payload.get("input_type"):
        return {
            "verdict": "ERROR",
            "error": payload["error"],
            "elapsed_seconds": round(time.time() - start_time, 2),
        }

    # ── Step 3: Vision / content analysis ─────────────────────────────
    print(f"[2/4] Analyzing {payload['input_type']} content with AI...")
    analysis = run_analysis(payload)

    # ── Step 4: Web verification ───────────────────────────────────────
    print("[3/4] Verifying claims via web search...")
    verification = run_verification(analysis, payload["input_type"])

    # ── Step 5: Verdict synthesis ──────────────────────────────────────
    print("[4/4] Synthesizing verdict...")
    verdict_data = run_verdict(analysis, verification, payload["input_type"])

    # ── Step 6: Assemble final result ──────────────────────────────────
    result = {
        "verdict": verdict_data.get("verdict", "UNVERIFIED"),
        "confidence": verdict_data.get("confidence", 0.5),
        "explanation": verdict_data.get("explanation", ""),
        "key_evidence": verdict_data.get("key_evidence", []),
        "red_flags": verdict_data.get("red_flags", []),
        "recommendation": verdict_data.get("recommendation", ""),
        "input_type": payload["input_type"],
        "source": payload["source"],
        "filename": filename,
        # Analysis details
        "content_description": (
            analysis.get("content_description")
            or analysis.get("article_summary", "")
        ),
        "claims_checked": analysis.get("claims_to_verify", []),
        "manipulation_confidence": analysis.get("manipulation_confidence", 0.0),
        "manipulation_indicators": analysis.get("manipulation_indicators", []),
        # Verification details
        "supporting_sources": verification.get("supporting_sources", []),
        "fact_check_hits": verification.get("fact_check_hits", []),
        "web_verdict": verification.get("overall_web_verdict", "unverified"),
        "evidence_score": verification.get("evidence_score", 0.5),
        # Meta
        "from_cache": False,
        "elapsed_seconds": round(time.time() - start_time, 2),
        "models_used": {
            "analysis": analysis.get("model_used", ""),
            "verdict": "llama-3.3-70b-versatile",
        },
    }

    # ── Step 7: Cache only if real ─────────────────────────────────────
    verdict_upper = result["verdict"].upper()
    if "REAL" in verdict_upper and "FAKE" not in verdict_upper:
        cache_result(cache_key, result)
        print(f"✓ Result cached (key: {cache_key[:16]}...)")

    return result


if __name__ == "__main__":
    # Quick CLI test
    import json
    if len(sys.argv) < 2:
        print("Usage: python pipeline.py <image_path|video_path|url>")
        sys.exit(1)
    result = run_pipeline(sys.argv[1])
    print(json.dumps(result, indent=2))