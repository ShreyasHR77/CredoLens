"""Discover scholarly source candidates for claims without deciding their truth.

Crossref and OpenAlex results are discovery leads, not proof. This module
never assigns a verdict or credibility score.
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

CROSSREF_URL = "https://api.crossref.org/works"
OPENALEX_URL = "https://api.openalex.org/works"
REQUEST_TIMEOUT = (4, 10)
MAX_CLAIMS = 5
MAX_RESULTS_PER_PROVIDER = 3
USER_AGENT = "CredoLens/1.0 (scholarly evidence discovery)"


def extract_claims(text, limit=MAX_CLAIMS):
    """Split submitted text into short, reviewable sentence-level candidates."""
    if not isinstance(text, str):
        return []
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []

    # Split on sentence-ending punctuation followed by whitespace and a
    # likely sentence start. This intentionally favors precision over recall.
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", cleaned)
    claims = []
    seen = set()
    for part in parts:
        candidate = part.strip(" \t\r\n•-")
        if len(candidate) < 35:
            continue
        normalized = candidate.casefold()
        if normalized in seen:
            continue
        seen.add(normalized)
        claims.append(candidate[:1000])
        if len(claims) >= limit:
            break
    return claims


def _year_from_crossref(item):
    for field in ("published-print", "published-online", "issued", "created"):
        date_parts = item.get(field, {}).get("date-parts", [])
        if date_parts and date_parts[0]:
            return date_parts[0][0]
    return None


def _search_crossref(claim):
    response = requests.get(
        CROSSREF_URL,
        params={"query.bibliographic": claim, "rows": MAX_RESULTS_PER_PROVIDER},
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    items = response.json().get("message", {}).get("items", [])
    results = []
    for item in items:
        title = (item.get("title") or [""])[0]
        doi = item.get("DOI")
        if not title or not doi:
            continue
        results.append({
            "provider": "Crossref",
            "title": title,
            "year": _year_from_crossref(item),
            "doi": doi,
            "url": item.get("URL") or f"https://doi.org/{doi}",
            "publication": (item.get("container-title") or [""])[0] or None,
            "publisher": item.get("publisher"),
            "source_type": "scholarly_record",
        })
    return results


def _search_openalex(claim):
    response = requests.get(
        OPENALEX_URL,
        params={"search": claim, "per-page": MAX_RESULTS_PER_PROVIDER},
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    items = response.json().get("results", [])
    results = []
    for item in items:
        title = item.get("title")
        if not title:
            continue
        doi = item.get("doi")
        primary = item.get("primary_location") or {}
        source = primary.get("source") or {}
        results.append({
            "provider": "OpenAlex",
            "title": title,
            "year": item.get("publication_year"),
            "doi": doi,
            "url": doi or item.get("id"),
            "publication": source.get("display_name"),
            "publisher": None,
            "source_type": "scholarly_record",
        })
    return results


def discover_for_claim(claim):
    """Return deduplicated scholarly discovery leads for one claim."""
    results = []
    errors = []
    searches = (_search_crossref, _search_openalex)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {executor.submit(search, claim): search.__name__ for search in searches}
        for future in as_completed(futures):
            try:
                results.extend(future.result())
            except (requests.RequestException, ValueError, KeyError) as exc:
                errors.append(futures[future])

    unique = {}
    for result in results:
        key = (result.get("doi") or result.get("url") or result["title"]).casefold()
        unique.setdefault(key, result)
    return list(unique.values()), errors


def discover_evidence(text):
    """Search scholarly indexes for extracted claims; never infer a verdict."""
    claims = extract_claims(text)
    if not claims:
        return {
            "claims": [],
            "sources_found": 0,
            "discovery_status": "insufficient_claims",
            "message": "We could not identify clear sentence-level claims to search.",
        }

    output = []
    total_sources = 0
    providers_failed = set()
    for claim in claims:
        sources, errors = discover_for_claim(claim)
        total_sources += len(sources)
        providers_failed.update(errors)
        output.append({
            "claim": claim,
            "sources": sources,
            "source_count": len(sources),
        })

    if total_sources:
        status = "candidates_found"
        message = "Scholarly source candidates were found. They still need relevance and evidence-quality review."
    elif len(providers_failed) == 2:
        status = "providers_unavailable"
        message = "Scholarly search providers could not be reached. No conclusion can be drawn."
    else:
        status = "no_candidates_found"
        message = "No scholarly candidates were returned. This does not mean the claims are false."

    return {
        "claims": output,
        "sources_found": total_sources,
        "discovery_status": status,
        "providers_unavailable": sorted(providers_failed),
        "message": message,
    }
