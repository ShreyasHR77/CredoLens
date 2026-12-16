from app.services.source_assessment import assess_source_record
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


def test_compare_endpoint_returns_dossier_without_verdict(client, monkeypatch):
    def fake_discover(_text):
        return {
            "claims": [{
                "claim": "A sufficiently long factual claim for comparison.",
                "sources": [],
                "relevant_sources": [],
                "source_count": 0,
                "relevant_source_count": 0,
            }],
            "sources_found": 0,
            "relevant_sources_found": 0,
            "discovery_status": "no_candidates_found",
        }

    monkeypatch.setattr(
        "app.blueprints.analysis.routes.discover_evidence", fake_discover
    )
    response = client.post(
        "/api/v1/analysis/compare",
        json={"text": "A sufficiently long factual claim for comparison."},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["analysis_ready"] is False
    assert payload["verdict"] is None
    assert payload["score"] is None
    assert payload["claims"][0]["support_status"] == "not_determined"



def test_source_record_assessment_reports_missing_metadata_without_credibility_score():
    result = assess_source_record({
        "title": "A research paper",
        "doi": "10.1234/example",
        "provider": "Crossref",
        "url": "https://doi.org/10.1234/example",
    })
    assert result["metadata_completeness"] == "limited_record_details"
    assert "publication" in result["metadata_fields_missing"]
    assert "publisher" in result["metadata_fields_missing"]
    assert "credibility score" in result["limitations"]
    assert "score" not in result
