"""General web evidence discovery through Tavily.

Search results are leads for human/evidence review, never proof of a claim.
This module deliberately does not produce verdicts or credibility scores.
"""
from urllib.parse import urlparse

import requests
from flask import current_app

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
REQUEST_TIMEOUT = (4, 12)
MAX_RESULTS_PER_CLAIM = 3
MAX_EXCERPT_LENGTH = 1200


class WebEvidenceError(Exception):
    """Raised when the web evidence provider cannot complete a search."""


def _valid_http_url(value):
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def search_web_for_claim(claim):
    """Return bounded, deduplicated web search leads for one claim."""
    api_key = current_app.config.get("TAVILY_API_KEY", "")
    if not api_key:
        return [], "not_configured"

    try:
        response = requests.post(
            TAVILY_SEARCH_URL,
            json={
                "api_key": api_key,
                "query": claim,
                "search_depth": "basic",
                "max_results": MAX_RESULTS_PER_CLAIM,
                "include_answer": False,
                "include_raw_content": False,
            },
            headers={"Accept": "application/json"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise WebEvidenceError("Tavily web search is temporarily unavailable.") from exc

    results = payload.get("results", []) if isinstance(payload, dict) else []
    sources = []
    seen_urls = set()
    for item in results:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        if not _valid_http_url(url):
            continue
        normalized_url = url.strip().rstrip("/")
        if normalized_url in seen_urls:
            continue
        title = item.get("title")
        content = item.get("content")
        if not isinstance(title, str) or not title.strip():
            continue
        if not isinstance(content, str) or not content.strip():
            continue
        seen_urls.add(normalized_url)
        excerpt = content.strip()[:MAX_EXCERPT_LENGTH]
        sources.append({
            "provider": "Tavily",
            "title": title.strip()[:500],
            "url": normalized_url,
            "excerpt": excerpt,
            "published_date": item.get("published_date"),
            "source_type": "web_search_result",
            "search_score": item.get("score") if isinstance(item.get("score"), (int, float)) else None,
            "evidence_status": "unreviewed_search_lead",
        })
        if len(sources) >= MAX_RESULTS_PER_CLAIM:
            break
    return sources, "completed"


def discover_web_evidence(text, claim_extractor):
    """Search each extracted claim; preserve provider failures without a verdict."""
    claims = claim_extractor(text)
    if not claims:
        return {
            "claims": [],
            "sources_found": 0,
            "discovery_status": "insufficient_claims",
            "provider_status": "not_run",
            "message": "We could not identify clear sentence-level factual claims to search.",
        }

    output = []
    total_sources = 0
    provider_statuses = set()
    for claim in claims:
        try:
            sources, status = search_web_for_claim(claim)
        except WebEvidenceError:
            sources, status = [], "unavailable"
        provider_statuses.add(status)
        total_sources += len(sources)
        output.append({
            "claim": claim,
            "sources": sources,
            "source_count": len(sources),
        })

    if provider_statuses == {"not_configured"}:
        discovery_status = "provider_not_configured"
        message = "Web search is not configured on this server. No conclusion can be drawn."
    elif "completed" in provider_statuses and total_sources:
        discovery_status = "search_leads_found"
        message = (
            "Web search returned source leads. Search ranking and snippets do not verify "
            "the claims; each source requires review."
        )
    elif "unavailable" in provider_statuses and "completed" not in provider_statuses:
        discovery_status = "provider_unavailable"
        message = "Web search could not be completed. No conclusion can be drawn."
    else:
        discovery_status = "no_search_leads"
        message = "No web search leads were returned. This does not mean the claims are false."

    provider_status = (
        "completed" if "completed" in provider_statuses
        else sorted(provider_statuses)[0]
    )
    return {
        "claims": output,
        "sources_found": total_sources,
        "discovery_status": discovery_status,
        "provider_status": provider_status,
        "message": message,
    }
