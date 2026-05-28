"""
Agent 2 — Vision & Content Analysis Agent
Uses Groq's vision model to:
  - Detect deepfake artifacts in images/video frames
  - Extract claims, context, and searchable keywords from content
  - Generate a structured analysis JSON
"""

import json
import re
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from groq import Groq
from config import GROQ_API_KEY, GROQ_VISION_MODEL, GROQ_TEXT_MODEL

client = Groq(api_key=GROQ_API_KEY)


def _vision_prompt_for_type(input_type: str) -> str:
    if input_type == "image":
        return """You are an expert forensic analyst and fact-checker. Analyze this image carefully for:

1. DEEPFAKE / MANIPULATION INDICATORS:
   - Unnatural facial features, blending artifacts, inconsistent lighting/shadows
   - Metadata anomalies, visual compression artifacts around faces
   - Inconsistent backgrounds, copy-paste regions, AI-generation patterns
   - Unrealistic textures, blurry regions where sharpness is expected

2. CONTENT ANALYSIS:
   - What does the image depict? Be specific.
   - Are there any text overlays, headlines, or captions?
   - What event, person, or location is shown?
   - What claims does this image make (implicitly or explicitly)?

3. SEARCHABLE CLAIMS: Extract 3-5 specific factual claims that can be verified via web search.

Respond ONLY with valid JSON (no markdown, no preamble):
{
  "content_description": "...",
  "depicted_event_or_subject": "...",
  "text_overlays": ["..."],
  "claims_to_verify": ["claim 1", "claim 2", ...],
  "search_queries": ["query 1", "query 2", ...],
  "manipulation_indicators": ["indicator 1", ...],
  "manipulation_confidence": 0.0,
  "manipulation_reason": "..."
}
manipulation_confidence: 0.0 = definitely real, 1.0 = definitely fake"""

    elif input_type == "video":
        return """You are a deepfake detection expert analyzing multiple frames from a video. Look for:

1. TEMPORAL INCONSISTENCIES across frames: flickering faces, impossible movements, identity shifts
2. DEEPFAKE ARTIFACTS: face boundaries, hair artifacts, blinking patterns, tooth/eye inconsistencies
3. CONTENT: What event/person is shown? What claims does the video make?
4. CONTEXT CLUES: Watermarks, logos, settings that help verify authenticity

Respond ONLY with valid JSON:
{
  "content_description": "...",
  "depicted_event_or_subject": "...",
  "claims_to_verify": ["..."],
  "search_queries": ["..."],
  "manipulation_indicators": ["..."],
  "temporal_inconsistencies": ["..."],
  "manipulation_confidence": 0.0,
  "manipulation_reason": "..."
}"""
    return ""


def analyze_visual_content(payload: dict) -> dict:
    """Run vision analysis on image/video frames."""
    input_type = payload.get("input_type")
    frames = payload.get("image_b64_list", [])

    if not frames:
        return {"error": "No visual frames to analyze", "manipulation_confidence": 0.5}

    system_prompt = _vision_prompt_for_type(input_type)

    # Build multimodal message — send up to 4 frames
    content = [{"type": "text", "text": system_prompt}]
    for b64 in frames[:4]:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
        })

    try:
        response = client.chat.completions.create(
            model=GROQ_VISION_MODEL,
            messages=[{"role": "user", "content": content}],
            max_tokens=1200,
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        # Strip any markdown fences
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
        result = json.loads(raw)
        result["model_used"] = GROQ_VISION_MODEL
        return result
    except json.JSONDecodeError as e:
        return {
            "error": f"JSON parse error: {e}",
            "raw_response": raw[:500],
            "manipulation_confidence": 0.5,
        }
    except Exception as e:
        return {"error": str(e), "manipulation_confidence": 0.5}


def analyze_article_content(payload: dict) -> dict:
    """Run text analysis on article/URL content."""
    meta = payload.get("metadata", {})
    text = payload.get("text_content", "")
    title = meta.get("title", "")

    if not text and not title:
        return {"error": "No text content to analyze", "manipulation_confidence": 0.5}

    prompt = f"""You are an expert fact-checker and misinformation analyst.

Analyze the following article:
TITLE: {title}
URL: {meta.get('url', 'N/A')}
AUTHORS: {', '.join(meta.get('authors', [])) or 'Unknown'}
DATE: {meta.get('publish_date', 'Unknown')}

CONTENT (first 4000 chars):
{text[:4000]}

Tasks:
1. Identify the main claims being made
2. Flag any sensationalist language, logical fallacies, or emotional manipulation
3. Generate specific search queries to fact-check the key claims
4. Assess whether the headline matches the content
5. Look for missing context or misleading framing

Respond ONLY with valid JSON:
{{
  "article_summary": "...",
  "main_claims": ["claim 1", "claim 2", ...],
  "sensationalism_indicators": ["..."],
  "logical_fallacies": ["..."],
  "headline_matches_content": true/false,
  "missing_context_flags": ["..."],
  "claims_to_verify": ["..."],
  "search_queries": ["query 1", "query 2", ...],
  "manipulation_confidence": 0.0,
  "manipulation_reason": "..."
}}
manipulation_confidence: 0.0 = credible article, 1.0 = clear misinformation"""

    try:
        response = client.chat.completions.create(
            model=GROQ_TEXT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1200,
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
        result = json.loads(raw)
        result["model_used"] = GROQ_TEXT_MODEL
        return result
    except Exception as e:
        return {"error": str(e), "manipulation_confidence": 0.5}


def run(payload: dict) -> dict:
    """Dispatch to the right analyzer based on input type."""
    input_type = payload.get("input_type")
    if input_type in ("image", "video"):
        return analyze_visual_content(payload)
    elif input_type == "article":
        return analyze_article_content(payload)
    else:
        return {"error": f"Unknown input type: {input_type}", "manipulation_confidence": 0.5}