"""
Agent 3 — Fact Verification Agent
Uses SERP API to search Google for claims extracted by the analysis agent.
Returns corroborating/contradicting sources with trust scores.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import re
from serpapi import GoogleSearch
from config import SERP_API_KEY, TRUSTED_SOURCES


def _domain_from_url(url: str) -> str:
    match = re.search(r"https?://(?:www\.)?([^/]+)", url)
    return match.group(1).lower() if match else ""


def _is_trusted(url: str) -> bool:
    domain = _domain_from_url(url)
    return any(trusted in domain for trusted in TRUSTED_SOURCES)


def _search_query(query: str, num: int = 5) -> list[dict]:
    """Run a Google search via SERP API and return structured results."""
    if not SERP_API_KEY:
        return []
    try:
        params = {
            "q": query,
            "api_key": SERP_API_KEY,
            "num": num,
            "hl": "en",
            "gl": "us",
        }
        search = GoogleSearch(params)
        results = search.get_dict()
        organic = results.get("organic_results", [])
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("link", ""),
                "snippet": r.get("snippet", ""),
                "domain": _domain_from_url(r.get("link", "")),
                "is_trusted": _is_trusted(r.get("link", "")),
            }
            for r in organic
        ]
    except Exception as e:
        return [{"error": str(e)}]


def _search_fact_check(query: str) -> list[dict]:
    """Search specifically on fact-checking sites."""
    fc_query = f'site:snopes.com OR site:factcheck.org OR site:politifact.com OR site:fullfact.org "{query}"'
    return _search_query(fc_query, num=3)


def verify_claims(analysis: dict, input_type: str) -> dict:
    """
    Run searches for each claim and aggregate evidence.
    Returns:
      - supporting_sources: list of trusted sources that confirm
      - contradicting_sources: list of sources that contradict
      - fact_check_hits: specific fact-checker results
      - overall_web_verdict: "corroborated" | "contradicted" | "unverified"
      - evidence_score: float 0–1 (1 = fully corroborated)
    """
    search_queries = analysis.get("search_queries", [])
    claims = analysis.get("claims_to_verify", [])

    if not search_queries and not claims:
        return {
            "supporting_sources": [],
            "contradicting_sources": [],
            "fact_check_hits": [],
            "overall_web_verdict": "unverified",
            "evidence_score": 0.5,
            "note": "No claims to verify",
        }

    all_results = []
    fact_check_results = []

    # Search for each query (up to 4 to stay within API budget)
    for query in search_queries[:4]:
        results = _search_query(query, num=5)
        all_results.extend(results)

    # Targeted fact-check search
    if claims:
        primary_claim = claims[0]
        fc_results = _search_fact_check(primary_claim[:100])
        fact_check_results.extend(fc_results)

    # Deduplicate by URL
    seen_urls = set()
    unique_results = []
    for r in all_results:
        url = r.get("url", "")
        if url and url not in seen_urls:
            seen_urls.add(url)
            unique_results.append(r)

    supporting = [r for r in unique_results if r.get("is_trusted")]
    other = [r for r in unique_results if not r.get("is_trusted")]

    # Simple heuristic scoring
    trusted_count = len(supporting)
    fc_count = len([r for r in fact_check_results if not r.get("error")])
    total = len(unique_results)

    if total == 0:
        evidence_score = 0.5
        verdict = "unverified"
    elif trusted_count >= 3:
        evidence_score = 0.8 + min(0.2, trusted_count * 0.05)
        verdict = "corroborated"
    elif trusted_count >= 1:
        evidence_score = 0.55 + trusted_count * 0.1
        verdict = "partially corroborated"
    else:
        evidence_score = 0.3
        verdict = "unverified"

    # Fact-check hits override: if fact-checkers flag it as false, drop score
    for fc in fact_check_results:
        snippet = (fc.get("snippet") or "").lower()
        if any(word in snippet for word in ["false", "fake", "debunked", "misleading", "hoax"]):
            evidence_score = max(0.0, evidence_score - 0.4)
            verdict = "contradicted"
            break

    return {
        "supporting_sources": supporting[:6],
        "other_sources": other[:4],
        "fact_check_hits": fact_check_results[:4],
        "overall_web_verdict": verdict,
        "evidence_score": round(evidence_score, 3),
        "queries_run": search_queries[:4],
    }


def run(analysis: dict, input_type: str) -> dict:
    return verify_claims(analysis, input_type)