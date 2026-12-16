"""Check scholarly DOI records and explicit retraction metadata.

A missing registry record is not proof that a work is invalid. A retraction
status is only reported when a registry supplies an explicit indicator.
"""
import re
from urllib.parse import quote

import requests

CROSSREF_WORKS = "https://api.crossref.org/works"
OPENALEX_WORKS = "https://api.openalex.org/works"
TIMEOUT = (4, 10)
HEADERS = {"User-Agent": "CredoLens/1.0 (publication metadata checks)"}
DOI_PATTERN = re.compile(r"10\\.\\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)


def normalize_doi(value):
    """Extract and normalize a DOI from a DOI string or DOI URL."""
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    candidate = re.sub(r"^https?://(dx\\.)?doi\\.org/", "", candidate, flags=re.I)
    match = DOI_PATTERN.search(candidate)
    if not match:
        return None
    return match.group(0).rstrip(".,;:)]}").lower()


def _crossref_record(doi):
    response = requests.get(
        f"{CROSSREF_WORKS}/{quote(doi, safe='/')}",
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    message = response.json().get("message", {})
    updates = message.get("update-to") or []
    retracted = any(
        str(item.get("update-type", "")).casefold() == "retraction"
        for item in updates if isinstance(item, dict)
    )
    return {
        "title": (message.get("title") or [None])[0],
        "publication": (message.get("container-title") or [None])[0],
        "publisher": message.get("publisher"),
        "year": _publication_year(message),
        "url": message.get("URL") or f"https://doi.org/{doi}",
        "is_retracted": retracted,
        "retraction_evidence": "Crossref update-to relation" if retracted else None,
    }


def _publication_year(message):
    for field in ("published-print", "published-online", "issued", "created"):
        parts = (message.get(field) or {}).get("date-parts") or []
        if parts and parts[0]:
            return parts[0][0]
    return None


def _openalex_record(doi):
    response = requests.get(
        f"{OPENALEX_WORKS}/https://doi.org/{quote(doi, safe='/')}",
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    item = response.json()
    primary = item.get("primary_location") or {}
    source = primary.get("source") or {}
    return {
        "title": item.get("title"),
        "publication": source.get("display_name"),
        "publisher": None,
        "year": item.get("publication_year"),
        "url": item.get("doi") or item.get("id"),
        "is_retracted": item.get("is_retracted") is True,
        "retraction_evidence": "OpenAlex is_retracted flag" if item.get("is_retracted") is True else None,
    }


def check_publication(doi_value):
    doi = normalize_doi(doi_value)
    if not doi:
        return {
            "input": doi_value,
            "doi": None,
            "record_status": "invalid_doi",
            "retraction_status": "unknown",
            "message": "This value does not contain a recognizable DOI.",
        }

    records = {}
    errors = []
    for provider, lookup in (("Crossref", _crossref_record), ("OpenAlex", _openalex_record)):
        try:
            record = lookup(doi)
            if record:
                records[provider] = record
        except (requests.RequestException, ValueError, KeyError):
            errors.append(provider)

    if any(record["is_retracted"] for record in records.values()):
        retraction_status = "retracted"
    elif records and errors:
        retraction_status = "not_confirmed"
    elif records:
        retraction_status = "no_retraction_indicator_found"
    else:
        retraction_status = "unknown"

    if records:
        record_status = "record_found"
    elif errors:
        record_status = "lookup_unavailable"
    else:
        record_status = "not_found"

    preferred = records.get("Crossref") or records.get("OpenAlex") or {}
    return {
        "input": doi_value,
        "doi": doi,
        "record_status": record_status,
        "retraction_status": retraction_status,
        "title": preferred.get("title"),
        "publication": preferred.get("publication"),
        "publisher": preferred.get("publisher"),
        "year": preferred.get("year"),
        "url": preferred.get("url") or f"https://doi.org/{doi}",
        "providers_checked": ["Crossref", "OpenAlex"],
        "providers_unavailable": errors,
        "registry_records": {
            provider: {
                "title": record.get("title"),
                "is_retracted": record["is_retracted"],
                "retraction_evidence": record["retraction_evidence"],
            }
            for provider, record in records.items()
        },
        "message": (
            "An explicit retraction indicator was found."
            if retraction_status == "retracted"
            else "No retraction indicator was found in the registries checked; this is not a guarantee that none exists."
            if retraction_status == "no_retraction_indicator_found"
            else "The registry checks were incomplete. Retraction status remains uncertain."
        ),
    }


def check_publications(doi_values):
    """Check a bounded list of DOI values without inferring validity from absence."""
    if not isinstance(doi_values, list):
        raise ValueError("Provide a list of DOI values.")
    if len(doi_values) > 20:
        raise ValueError("Check no more than 20 DOI values at a time.")
    results = []
    seen = set()
    for value in doi_values:
        doi = normalize_doi(value)
        key = doi or str(value).strip().casefold()
        if key in seen:
            continue
        seen.add(key)
        results.append(check_publication(value))
    return results
