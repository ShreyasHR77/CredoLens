from flask import Blueprint, current_app, jsonify, request

from app.extensions import limiter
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
