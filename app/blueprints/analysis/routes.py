from flask import Blueprint, current_app, jsonify, request

from app.extensions import csrf, limiter
from app.services.evidence_retrieval import discover_evidence, extract_claims
from app.services.web_evidence_retrieval import discover_web_evidence
from app.services.evidence_comparison import build_comparison_dossier
from app.services.evidence_evaluation import EvaluationError, evaluate_discovery
from app.services.publication_checks import check_publications, normalize_doi
from app.services.content_extraction import (
    ContentExtractionError,
    extract_article,
    extract_pdf,
    prepare_pasted_text,
)

analysis_bp = Blueprint("analysis", __name__)


@analysis_bp.post("/prepare")
@limiter.limit("5 per minute")
def prepare_content():
    """Extract submitted content for a later evidence-checking stage."""
    try:
        content_type = request.form.get("type") if request.mimetype == "multipart/form-data" else None
        if content_type == "pdf":
            result = extract_pdf(request.files.get("file"))
        else:
            data = request.get_json(silent=True) or {}
            source_type = data.get("type")
            if source_type == "text":
                result = prepare_pasted_text(data.get("text"))
            elif source_type == "url":
                result = extract_article(data.get("url"))
                result["source_type"] = "article_url"
            else:
                return jsonify({"error": "Choose pasted text, an article URL, or a research PDF."}), 400

        return jsonify({
            "message": "Content extracted. Evidence checking is the next stage; no verdict has been generated.",
            "prepared": True,
            "analysis_ready": False,
            "source": {
                "type": result.get("source_type", "research_pdf"),
                "title": result.get("title", ""),
                "source_url": result.get("source_url"),
                "doi": result.get("doi"),
                "page_count": result.get("page_count"),
                "character_count": len(result["text"]),
                "text": result["text"],
            },
        }), 200
    except ContentExtractionError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        current_app.logger.exception("Unexpected content preparation error")
        return jsonify({"error": "We could not prepare this content. Please try again."}), 500



@analysis_bp.post("/discover")
@limiter.limit("3 per minute")
def discover_sources():
    """Find scholarly and general-web source candidates for claims in prepared text."""
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    if not isinstance(text, str) or len(text.strip()) < 20:
        return jsonify({"error": "Provide at least 20 characters of prepared text."}), 400
    if len(text) > 50_000:
        return jsonify({"error": "Text must be 50,000 characters or fewer."}), 400

    try:
        result = discover_evidence(text)
        return jsonify({
            "analysis_ready": False,
            "verdict": None,
            "score": None,
            **result,
        }), 200
    except Exception:
        current_app.logger.exception("Unexpected scholarly and web evidence discovery error")
        return jsonify({"error": "Evidence discovery could not be completed. Please try again."}), 500



@analysis_bp.post("/web-discover")
@limiter.limit("3 per minute")
def discover_web_sources():
    """Find general web search leads for extracted claims; do not assess truth."""
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    if not isinstance(text, str) or len(text.strip()) < 20:
        return jsonify({"error": "Provide at least 20 characters of prepared text."}), 400
    if len(text) > 50_000:
        return jsonify({"error": "Text must be 50,000 characters or fewer."}), 400

    try:
        result = discover_web_evidence(text, extract_claims)
        return jsonify({
            "analysis_ready": False,
            "verdict": None,
            "score": None,
            **result,
        }), 200
    except Exception:
        current_app.logger.exception("Unexpected web evidence discovery error")
        return jsonify({"error": "Web evidence discovery could not be completed. Please try again."}), 500


@analysis_bp.post("/compare")
@limiter.limit("3 per minute")
def compare_claim_evidence():
    """Create a preliminary text-overlap dossier; do not generate verdicts."""
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    if not isinstance(text, str) or len(text.strip()) < 20:
        return jsonify({"error": "Provide at least 20 characters of prepared text."}), 400
    if len(text) > 50_000:
        return jsonify({"error": "Text must be 50,000 characters or fewer."}), 400

    try:
        discovery = discover_evidence(text)
        doi_values = []
        seen_dois = set()
        for claim_item in discovery.get("claims", []):
            for source in claim_item.get("relevant_sources", claim_item.get("sources", [])):
                doi = normalize_doi(source.get("doi"))
                if doi and doi not in seen_dois and len(doi_values) < 10:
                    seen_dois.add(doi)
                    doi_values.append(doi)
        registry_results = check_publications(doi_values) if doi_values else []
        registry_by_doi = {
            item.get("doi"): item for item in registry_results if item.get("doi")
        }
        dossier = build_comparison_dossier(
            discovery, publication_checks=registry_by_doi
        )
        return jsonify({
            "publication_registry_checks_performed": len(registry_results),
            "publication_registry_check_limit": 10,
            "publication_registry_checks_message": (
                "At most 10 unique DOI records are checked per dossier. "
                "Sources without a DOI or beyond this limit remain unchecked."
            ),
            "discovery_status": discovery.get("discovery_status"),
            "sources_found": discovery.get("sources_found", 0),
            "relevant_sources_found": discovery.get("relevant_sources_found", 0),
            **dossier,
        }), 200
    except Exception:
        current_app.logger.exception("Unexpected claim evidence comparison error")
        return jsonify({"error": "The comparison dossier could not be prepared. Please try again."}), 500




@analysis_bp.post("/evaluate")
@csrf.exempt  # Public, unauthenticated endpoint used by the browser extension.
@limiter.limit("2 per minute")
def evaluate_claim_evidence():
    """Run an AI-assisted assessment over retrieved scholarly and general-web evidence candidates."""
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    if not isinstance(text, str) or len(text.strip()) < 20:
        return jsonify({"error": "Provide at least 20 characters of prepared text."}), 400
    if len(text) > 50_000:
        return jsonify({"error": "Text must be 50,000 characters or fewer."}), 400

    try:
        discovery = discover_evidence(text)
        result = evaluate_discovery(discovery)
        return jsonify({
            "discovery_status": discovery.get("discovery_status"),
            "sources_found": discovery.get("sources_found", 0),
            "relevant_sources_found": discovery.get("relevant_sources_found", 0),
            **result,
        }), 200
    except EvaluationError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        current_app.logger.exception("Unexpected evidence evaluation error")
        return jsonify({"error": "Evidence evaluation could not be completed. Please try again."}), 500


@analysis_bp.post("/publication-check")
@limiter.limit("5 per minute")
def publication_check():
    """Validate DOI registry records and check explicit retraction indicators."""
    data = request.get_json(silent=True) or {}
    dois = data.get("dois")
    if not isinstance(dois, list) or not dois:
        return jsonify({"error": "Provide a non-empty list of DOI values."}), 400
    if len(dois) > 20:
        return jsonify({"error": "Check no more than 20 DOI values at a time."}), 400
    try:
        results = check_publications(dois)
        return jsonify({
            "checks": results,
            "count": len(results),
            "message": "Registry metadata checks only. A DOI record or absence of a retraction flag does not establish the paper's conclusions.",
        }), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        current_app.logger.exception("Unexpected DOI publication check error")
        return jsonify({"error": "Publication checks could not be completed. Please try again."}), 500
