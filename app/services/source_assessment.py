"""Describe source-record completeness and visible provenance indicators.

These checks are descriptive only. A domain suffix or metadata field does
not establish accuracy, independence, peer review, methodological strength,
or whether a source supports a claim.
"""
import re
from urllib.parse import urlparse


def _domain_indicator(url):
    """Return a cautious domain-category indicator, not a trust judgment."""
    try:
        hostname = (urlparse(url or "").hostname or "").casefold().rstrip(".")
    except (TypeError, ValueError):
        hostname = ""

    if not hostname:
        return {"domain": None, "domain_indicator": "domain_unavailable"}

    if hostname.endswith(".gov") or re.search(r"\.gov\.[a-z]{2}$", hostname):
        indicator = "government_domain_suffix"
    elif hostname.endswith(".edu") or re.search(r"\.edu\.[a-z]{2}$", hostname):
        indicator = "education_domain_suffix"
    elif hostname.endswith(".ac.uk") or hostname.endswith(".edu.au"):
        indicator = "academic_domain_suffix"
    else:
        indicator = "other_or_unclassified_domain"

    return {"domain": hostname, "domain_indicator": indicator}


def assess_source_record(source):
    """Return visible metadata and provenance checks for a source candidate."""
    source_type = source.get("source_type") or "unknown"
    is_scholarly = source_type == "scholarly_record" or source.get("provider") in {
        "Crossref", "OpenAlex"
    }

    fields = {
        "title": bool(source.get("title")),
        "doi": bool(source.get("doi")),
        "publication": bool(source.get("publication")),
        "publisher": bool(source.get("publisher")),
        "publication_year": bool(source.get("year")),
        "publication_date": bool(source.get("published_date")),
        "author": bool(source.get("author") or source.get("authors")),
        "abstract_or_excerpt": bool(
            source.get("abstract_excerpt") or source.get("abstract")
            or source.get("excerpt") or source.get("content")
        ),
        "provider": bool(source.get("provider")),
        "source_url": bool(source.get("url")),
    }
    present = [name for name, available in fields.items() if available]
    missing = [name for name, available in fields.items() if not available]

    warnings = []
    if not fields["title"]:
        warnings.append("source_title_not_available")
    if not fields["provider"]:
        warnings.append("search_provider_not_identified")
    if not fields["author"]:
        warnings.append("author_not_identified_in_search_record")
    if not (fields["publication_year"] or fields["publication_date"]):
        warnings.append("publication_date_not_available_in_search_record")
    if not fields["abstract_or_excerpt"]:
        warnings.append("source_excerpt_not_available")
    if not fields["source_url"]:
        warnings.append("source_url_not_available")
    if is_scholarly and not fields["doi"]:
        warnings.append("doi_not_available_in_search_record")
    if is_scholarly and not (fields["publication"] or fields["publisher"]):
        warnings.append("publication_venue_not_available_in_search_record")

    domain = _domain_indicator(source.get("url"))
    if domain["domain_indicator"] == "domain_unavailable":
        warnings.append("domain_not_available_for_review")
    elif (source.get("url") or "").casefold().startswith("http://"):
        warnings.append("source_url_uses_unencrypted_http")
    return {
        "source_type": source_type,
        "record_category": (
            "scholarly_index_record" if is_scholarly else
            "general_web_search_result" if source_type in {"web_page", "web_search_result"} else
            "unclassified_record"
        ),
        "metadata_fields": fields,
        "metadata_fields_present": present,
        "metadata_fields_missing": missing,
        "metadata_completeness": (
            "more_record_details_available" if len(present) >= 7 else
            "limited_record_details" if len(present) >= 4 else
            "sparse_record_details"
        ),
        **domain,
        "review_warnings": warnings,
        "limitations": (
            "These are visible metadata and domain indicators only. They do not "
            "verify author identity, editorial standards, peer review, study "
            "methods, conflicts of interest, independence, or claim accuracy. "
            "A government or education domain suffix is not a guarantee of quality. "
            "No credibility score is calculated from these metadata indicators."
        ),
    }
