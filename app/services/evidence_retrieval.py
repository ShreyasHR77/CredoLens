"""Discover and screen scholarly and web source candidates.

Crossref, OpenAlex and Tavily records are discovery leads, not proof.
Relevance screening is a transparent lexical heuristic and must not be
treated as semantic verification or a verdict.
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from app.services.web_evidence_retrieval import WebEvidenceError, search_web_for_claim
from app.services.source_assessment import assess_source_record

CROSSREF_URL = "https://api.crossref.org/works"
OPENALEX_URL = "https://api.openalex.org/works"
REQUEST_TIMEOUT = (4, 10)
MAX_CLAIMS = 5
MAX_RESULTS_PER_PROVIDER = 3
MIN_RELEVANCE_SCORE = 0.18
USER_AGENT = "CredoLens/1.0 (evidence discovery)"
STOP_WORDS = {
    "about", "after", "also", "among", "because", "been", "being", "between",
    "could", "does", "from", "have", "into", "more", "most", "over", "should",
    "that", "their", "there", "these", "they", "this", "those", "through",
    "under", "very", "what", "when", "where", "which", "while", "with",
    "would", "your", "claim", "claims", "evidence", "scientific",
}


def _tokens(value):
    return {
        token for token in re.findall(r"[a-z0-9]{3,}", (value or "").casefold())
        if token not in STOP_WORDS
    }


def _abstract_from_openalex(inverted_index):
    """Rebuild OpenAlex's position-indexed abstract, when it is available."""
    if not isinstance(inverted_index, dict):
        return None
    positioned = []
    for word, positions in inverted_index.items():
        if isinstance(positions, list):
            positioned.extend((position, word) for position in positions)
    if not positioned:
        return None
    positioned.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positioned)[:12000]


def _relevance(claim, title, abstract=None):
    """Return a conservative lexical overlap score, not a truth assessment."""
    claim_terms = _tokens(claim)
    if not claim_terms:
        return 0.0
    title_terms = _tokens(title)
    abstract_terms = _tokens(abstract or "")
    title_overlap = len(claim_terms & title_terms) / len(claim_terms)
    abstract_overlap = len(claim_terms & abstract_terms) / len(claim_terms)
    return round(min(1.0, title_overlap * 0.7 + abstract_overlap * 0.3), 3)


def _screen_source(claim, source):
    abstract = source.get("abstract") or source.get("content")
    score = _relevance(claim, source.get("title", ""), abstract)
    source["relevance_score"] = score
    source["relevance_status"] = (
        "potentially_relevant" if score >= MIN_RELEVANCE_SCORE else "low_relevance"
    )
    if abstract:
        source["abstract_excerpt"] = re.sub(r"\s+", " ", abstract).strip()[:1200]
    source.pop("abstract", None)
    source.pop("content", None)
    return source


def extract_claims(text, limit=MAX_CLAIMS):
    """Split submitted text into sentence-level factual claim candidates."""
    if not isinstance(text, str):
        return []
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []

    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", cleaned)
    claims = []
    seen = set()
    for part in parts:
        candidate = part.strip(" \t\r\n•-")
        if len(candidate) < 35:
            continue
        # Publisher chrome and subscription UI are not factual article claims.
        if re.search(
            r"\b(?:log\s*in|log\s*out|sign\s*in|sign\s*out|subscribe|subscription|"
            r"newsletter|cookie preferences|manage cookies|read later|bookmarks|"
            r"customer support|help with your subscription|advertisement|"
            r"active subscription|account settings|manage subscriptions)\b",
            candidate,
            flags=re.IGNORECASE,
        ):
            continue
        if re.match(
            r"^(this|that) (is|was) (a |an )?(scientific |factual )?(claim|statement|opinion)\b",
            candidate,
            flags=re.IGNORECASE,
        ):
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
        abstract = item.get("abstract")
        if abstract:
            abstract = re.sub(r"<[^>]+>", " ", abstract)
        results.append({
            "provider": "Crossref",
            "title": title,
            "year": _year_from_crossref(item),
            "doi": doi,
            "url": item.get("URL") or f"https://doi.org/{doi}",
            "publication": (item.get("container-title") or [""])[0] or None,
            "publisher": item.get("publisher"),
            "source_type": "scholarly_record",
            "abstract": abstract,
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
            "abstract": _abstract_from_openalex(item.get("abstract_inverted_index")),
        })
    return results


def _search_tavily(claim):
    """Return validated Tavily leads and preserve provider status."""
    results, status = search_web_for_claim(claim)
    if status == "not_configured":
        return [], status
    for result in results:
        result["source_type"] = "web_page"
        result["year"] = None
        result["doi"] = None
        result["publication"] = None
        result["publisher"] = None
        result["abstract"] = result.pop("excerpt", "")
    return results, status


def discover_for_claim(claim):
    """Return deduplicated and relevance-screened scholarly and web leads."""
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

    # Tavily reads Flask configuration, so call it in the request's app context
    # rather than in a worker thread where current_app would be unavailable.
    try:
        tavily_results, tavily_status = _search_tavily(claim)
        results.extend(tavily_results)
        if tavily_status == "not_configured":
            errors.append("_search_tavily_not_configured")
    except (WebEvidenceError, requests.RequestException, ValueError, KeyError):
        errors.append("_search_tavily")

    unique = {}
    for result in results:
        url = result.get("url") or ""
        key = (result.get("doi") or url or result["title"]).casefold()
        unique.setdefault(key, result)
    screened = [_screen_source(claim, source) for source in unique.values()]
    for source in screened:
        source["source_assessment"] = assess_source_record(source)
    screened.sort(key=lambda source: source["relevance_score"], reverse=True)
    return screened, errors


def discover_evidence(text):
    """Search scholarly indexes and the general web; never infer a verdict."""
    claims = extract_claims(text)
    if not claims:
        return {
            "claims": [],
            "sources_found": 0,
            "relevant_sources_found": 0,
            "discovery_status": "insufficient_claims",
            "message": "We could not identify clear sentence-level factual claims to search.",
        }

    output = []
    total_sources = 0
    total_relevant = 0
    providers_failed = set()
    providers_not_configured = set()
    for claim in claims:
        sources, errors = discover_for_claim(claim)
        relevant = [source for source in sources if source["relevance_status"] == "potentially_relevant"]
        total_sources += len(sources)
        total_relevant += len(relevant)
        providers_failed.update(e for e in errors if not e.endswith("_not_configured"))
        providers_not_configured.update(e.removesuffix("_not_configured") for e in errors if e.endswith("_not_configured"))
        output.append({
            "claim": claim,
            "sources": sources,
            "relevant_sources": relevant,
            "source_count": len(sources),
            "relevant_source_count": len(relevant),
        })

    if total_relevant:
        status = "relevant_candidates_found"
        message = (
            "Potentially relevant scholarly and web sources were found using title and excerpt keyword overlap. "
            "These are discovery candidates, not proof; source quality and claim support still require review."
        )
    elif total_sources:
        status = "low_relevance_candidates"
        message = (
            "Search returned records, but none passed the preliminary relevance screen. "
            "No conclusion can be drawn about the claims."
        )
    elif providers_failed:
        status = "providers_unavailable"
        message = "One or more evidence search providers could not be reached. No conclusion can be drawn."
    elif providers_not_configured:
        status = "web_search_not_configured"
        message = "General web search is not configured on this server. Scholarly search returned no candidates."
    else:
        status = "no_candidates_found"
        message = "No evidence candidates were returned. This does not mean the claims are false."

    return {
        "claims": output,
        "sources_found": total_sources,
        "relevant_sources_found": total_relevant,
        "discovery_status": status,
        "providers_unavailable": sorted(providers_failed),
        "providers_not_configured": sorted(providers_not_configured),
        "message": message,
    }
