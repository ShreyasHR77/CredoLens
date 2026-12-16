from app.services.evidence_comparison import (
    build_comparison_dossier,
    _compare_source,
)


def test_comparison_reports_overlap_without_claiming_support():
    result = _compare_source(
        "Climate change increases global temperatures over time.",
        {
            "title": "Global climate change and rising temperatures",
            "abstract_excerpt": "Observed global temperatures have increased.",
            "doi": "10.1234/example",
        },
    )
    assert result["text_overlap"] in {
        "higher_text_overlap", "partial_text_overlap", "low_text_overlap"
    }
    assert "climate" in result["matched_terms"]
    assert "supports" in result["interpretation"]
    assert "support_status" not in result


def test_dossier_never_generates_verdict_or_score():
    discovery = {
        "claims": [{
            "claim": "Climate change increases global temperatures over time.",
            "sources": [],
            "relevant_sources": [{
                "title": "Global climate change and rising temperatures",
                "url": "https://doi.org/10.1234/example",
                "provider": "Crossref",
            }],
        }]
    }
    result = build_comparison_dossier(discovery)
    assert result["analysis_ready"] is False
    assert result["verdict"] is None
    assert result["score"] is None
    assert result["claims"][0]["support_status"] == "not_determined"
    assert result["claims"][0]["conflict_status"] == "not_determined"
    assert result["claims"][0]["review_status"] == "human_evidence_review_required"


def test_dossier_handles_no_sources():
    result = build_comparison_dossier({"claims": [{
        "claim": "A sufficiently long factual claim.",
        "relevant_sources": [],
    }]})
    assert result["claims"][0]["comparisons"] == []
