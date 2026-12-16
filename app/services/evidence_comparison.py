from app.services.source_assessment import assess_source_record

"""Prepare a transparent claim-to-source comparison dossier.

Term overlap is only a navigation aid. It cannot establish whether a source
supports or contradicts a claim, and this module deliberately emits no verdict.
"""
import re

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


def _compare_source(claim, source):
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
        "text_overlap": overlap,
        "term_coverage": coverage,
        "matched_terms": matched,
        "claim_terms_not_seen": missing,
        "interpretation": (
            "Text overlap helps locate passages for review. It does not show "
            "whether the source supports, disputes, or is relevant to the claim."
        ),
    }


def build_comparison_dossier(discovery):
    """Build per-claim comparison records; never infer truth or a credibility score."""
    claim_results = []
    for item in discovery.get("claims", []):
        claim = item.get("claim", "")
        comparisons = [
            _compare_source(claim, source)
            for source in item.get("relevant_sources", item.get("sources", []))
        ]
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
            "This is a preliminary comparison dossier based on textual overlap. "
            "It does not determine whether any source supports or contradicts a claim. "
            "Read the linked sources and review their methods, context, and findings."
        ),
    }
