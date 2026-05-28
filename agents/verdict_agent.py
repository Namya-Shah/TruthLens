"""
Agent 4 — Verdict Synthesis Agent
Combines vision/content analysis + web verification into a final verdict.
Uses Groq to reason over all evidence and produce a human-readable explanation.
"""

import json
import re
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from groq import Groq
from config import GROQ_API_KEY, GROQ_TEXT_MODEL

client = Groq(api_key=GROQ_API_KEY)


def _build_verdict_prompt(analysis: dict, verification: dict, input_type: str) -> str:
    analysis_summary = {
        "content": analysis.get("content_description") or analysis.get("article_summary", ""),
        "claims": analysis.get("claims_to_verify", []),
        "manipulation_indicators": analysis.get("manipulation_indicators", []),
        "manipulation_confidence": analysis.get("manipulation_confidence", 0.5),
        "manipulation_reason": analysis.get("manipulation_reason", ""),
        "sensationalism": analysis.get("sensationalism_indicators", []),
        "logical_fallacies": analysis.get("logical_fallacies", []),
    }

    verification_summary = {
        "web_verdict": verification.get("overall_web_verdict", "unverified"),
        "evidence_score": verification.get("evidence_score", 0.5),
        "trusted_sources_count": len(verification.get("supporting_sources", [])),
        "fact_check_hits": [
            {"title": r.get("title"), "snippet": r.get("snippet")}
            for r in verification.get("fact_check_hits", [])[:3]
        ],
        "supporting_source_domains": [
            r.get("domain") for r in verification.get("supporting_sources", [])[:5]
        ],
    }

    return f"""You are a senior fact-checker and misinformation expert. Synthesize the following evidence into a final verdict.

INPUT TYPE: {input_type}

CONTENT ANALYSIS:
{json.dumps(analysis_summary, indent=2)}

WEB VERIFICATION:
{json.dumps(verification_summary, indent=2)}

Based on ALL the evidence, provide your final verdict. Consider:
- Visual manipulation signals (for images/videos)
- Web corroboration strength
- Fact-checker findings
- Content quality signals (sensationalism, logical fallacies)

Respond ONLY with valid JSON:
{{
  "verdict": "REAL" or "FAKE" or "LIKELY REAL" or "LIKELY FAKE" or "UNVERIFIED",
  "confidence": 0.0 to 1.0,
  "explanation": "2-3 sentence plain English explanation of why",
  "key_evidence": ["evidence point 1", "evidence point 2", "evidence point 3"],
  "red_flags": ["flag 1", "flag 2"],
  "recommendation": "What the user should know or do"
}}

IMPORTANT RULES:
- If manipulation_confidence > 0.65 → lean FAKE
- If evidence_score > 0.7 AND manipulation_confidence < 0.3 → lean REAL  
- When uncertain, use LIKELY REAL / LIKELY FAKE / UNVERIFIED
- Never be overconfident (avoid 0.0 or 1.0 confidence unless extremely clear)"""


def synthesize(analysis: dict, verification: dict, input_type: str) -> dict:
    prompt = _build_verdict_prompt(analysis, verification, input_type)
    try:
        response = client.chat.completions.create(
            model=GROQ_TEXT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=800,
            temperature=0.05,
        )
        raw = response.choices[0].message.content.strip()
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
        result = json.loads(raw)
        return result
    except Exception as e:
        # Fallback: rule-based verdict
        manip = analysis.get("manipulation_confidence", 0.5)
        evid = verification.get("evidence_score", 0.5)
        combined = (evid * 0.5) + ((1 - manip) * 0.5)
        if combined > 0.65:
            verdict = "LIKELY REAL"
        elif combined < 0.35:
            verdict = "LIKELY FAKE"
        else:
            verdict = "UNVERIFIED"
        return {
            "verdict": verdict,
            "confidence": round(combined, 2),
            "explanation": f"Automated verdict based on evidence score ({evid:.2f}) and manipulation analysis ({manip:.2f}).",
            "key_evidence": [],
            "red_flags": analysis.get("manipulation_indicators", [])[:3],
            "recommendation": "Verify with additional trusted sources.",
            "fallback": True,
            "error": str(e),
        }


def run(analysis: dict, verification: dict, input_type: str) -> dict:
    return synthesize(analysis, verification, input_type)