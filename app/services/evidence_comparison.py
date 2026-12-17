"""Prepare a transparent claim-to-source comparison dossier.

Term overlap is only a navigation aid. It cannot establish whether a source
supports or contradicts a claim, and this module deliberately emits no verdict.
"""
import re
from datetime import datetime

from app.services.publication_checks import normalize_doi
from app.services.source_assessment import assess_source_record

STOP_WORDS = {
    "about", "after", "also", "among", "because", "been", "being", "between",
    "could", "does", "from", "have", "into", "more", "most", "over", "should",
    "that", "their", "there", "these", "they", "this", "those", "through",
    "under", "very", "what", "when", "where", "which", "while", "with",
    "would", "your", "claim", "claims", "evidence", "scientific",
}


def _terms(value):
    return {
        token for token in re.findall(r"[a-z0-9]{3,}", (value or "").casefold())
        if token not in STOP_WORDS
    }


def _publication_context(source, registry_check=None, current_year=None):
    """Describe publication age and registry status without rating quality."""
    if current_year is None:
        current_year = datetime.now().year
    year = source.get("year")
    try:
        age = current_year - int(year)
        if age < 0:
            year_context = "future_or_invalid_year"
        elif age <= 5:
            year_context = "published_within_5_years"
        elif age <= 10:
            year_context = "published_6_to_10_years_ago"
        else:
            year_context = "published_more_than_10_years_ago"
    except (TypeError, ValueError):
        age = None
        year_context = "publication_year_unknown"

    return {
        "publication_year": year,
        "age_in_years": age,
        "year_context": year_context,
        "retraction_status": (
            registry_check.get("retraction_status", "unknown")
            if registry_check else "not_checked"
        ),
        "registry_record_status": (
            registry_check.get("record_status", "unknown")
            if registry_check else "not_checked"
        ),
        "registry_message": registry_check.get("message") if registry_check else
            "No DOI registry check was attached to this source.",
        "interpretation": (
            "Publication age is context, not a quality rating. Older work may "
            "remain important; newer work is not automatically reliable. "
            "Retraction registry checks can be incomplete."
        ),
    }


def _compare_source(claim, source, registry_check=None, current_year=None):
    """Describe textual overlap without assigning support or contradiction."""
    claim_terms = _terms(claim)
    source_text = " ".join((
        source.get("title") or "",
        source.get("abstract_excerpt") or "",
    ))
    source_terms = _terms(source_text)
    matched = sorted(claim_terms & source_terms)
    missing = sorted(claim_terms - source_terms)
    coverage = round(len(matched) / len(claim_terms), 3) if claim_terms else 0.0
    if coverage >= 0.6:
        overlap = "higher_text_overlap"
    elif coverage >= 0.25:
        overlap = "partial_text_overlap"
    else:
        overlap = "low_text_overlap"
    return {
        "source": source,
        "source_record_assessment": assess_source_record(source),
        "publication_context": _publication_context(
            source, registry_check=registry_check, current_year=current_year
        ),
        "text_overlap": overlap,
        "term_coverage": coverage,
        "matched_terms": matched,
        "claim_terms_not_seen": missing,
        "interpretation": (
            "Text overlap helps locate passages for review. It does not show "
            "whether the source supports, disputes, or is relevant to the claim."
        ),
    }


def build_comparison_dossier(discovery, publication_checks=None, current_year=None):
    """Build per-claim comparison records; never infer truth or a credibility score."""
    claim_results = []
    for item in discovery.get("claims", []):
        claim = item.get("claim", "")
        comparisons = []
        for source in item.get("relevant_sources", item.get("sources", [])):
            doi = normalize_doi(source.get("doi"))
            registry_check = (publication_checks or {}).get(doi)
            comparisons.append(_compare_source(
                claim, source, registry_check=registry_check,
                current_year=current_year,
            ))
        claim_results.append({
            "claim": claim,
            "comparisons": comparisons,
            "review_status": "human_evidence_review_required",
            "support_status": "not_determined",
            "conflict_status": "not_determined",
        })

    return {
        "claims": claim_results,
        "analysis_ready": False,
        "verdict": None,
        "score": None,
        "message": (
            "This is a preliminary comparison dossier based on textual overlap "
            "and descriptive publication context. It does not determine whether "
            "any source supports or contradicts a claim. Read the linked sources "
            "and review their methods, context, and findings."
        ),
    }
