from app.services import evidence_retrieval


def test_extract_claims_splits_sentences_and_limits_results():
    text = (
        "The Earth revolves around the Sun and completes one orbit each year. "
        "Water boils at 100 degrees Celsius at standard atmospheric pressure. "
        "This third sentence is deliberately long enough to be considered a claim."
    )
    claims = evidence_retrieval.extract_claims(text)
    assert len(claims) == 3
    assert claims[0].startswith("The Earth")
    assert claims[1].startswith("Water boils")


def test_discover_evidence_does_not_generate_verdict(monkeypatch):
    def fake_discover(claim):
        return ([{
            "provider": "Crossref",
            "title": "Example scholarly record",
            "year": 2024,
            "doi": "10.1234/example",
            "url": "https://doi.org/10.1234/example",
            "publication": "Example Journal",
            "publisher": "Example Publisher",
            "source_type": "scholarly_record",
        }], [])

    monkeypatch.setattr(evidence_retrieval, "discover_for_claim", fake_discover)
    result = evidence_retrieval.discover_evidence(
        "The Earth revolves around the Sun and completes one orbit each year."
    )
    assert result["sources_found"] == 1
    assert result["discovery_status"] == "candidates_found"
    assert result["claims"][0]["sources"][0]["provider"] == "Crossref"
    assert "verdict" not in result
    assert "score" not in result


def test_discover_endpoint_returns_candidates_without_verdict(client, monkeypatch):
    def fake_discover(_text):
        return {
            "claims": [{"claim": "A sufficiently long test claim for evidence discovery.", "sources": [], "source_count": 0}],
            "sources_found": 0,
            "discovery_status": "no_candidates_found",
            "providers_unavailable": [],
            "message": "No scholarly candidates were returned. This does not mean the claims are false.",
        }

    monkeypatch.setattr("app.blueprints.analysis.routes.discover_evidence", fake_discover)
    response = client.post(
        "/api/v1/analysis/discover",
        json={"text": "A sufficiently long test claim for evidence discovery."},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["analysis_ready"] is False
    assert payload["verdict"] is None
    assert payload["score"] is None
    assert payload["discovery_status"] == "no_candidates_found"


def test_discover_endpoint_rejects_short_text(client):
    response = client.post("/api/v1/analysis/discover", json={"text": "Too short"})
    assert response.status_code == 400
