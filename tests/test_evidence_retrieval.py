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


def test_extract_claims_skips_generic_commentary():
    text = (
        "Climate change is causing global temperatures to rise over time. "
        "This is a scientific claim that requires evidence."
    )
    claims = evidence_retrieval.extract_claims(text)
    assert len(claims) == 1
    assert claims[0].startswith("Climate change")


def test_openalex_abstract_is_reconstructed():
    abstract = evidence_retrieval._abstract_from_openalex({
        "Climate": [0], "change": [1], "raises": [2], "temperatures": [3]
    })
    assert abstract == "Climate change raises temperatures"


def test_relevance_screen_uses_title_and_abstract():
    source = {
        "title": "Global climate change and rising temperatures",
        "abstract": "Observed global temperatures have increased over time.",
    }
    screened = evidence_retrieval._screen_source(
        "Global climate change is causing temperatures to rise over time.", source
    )
    assert screened["relevance_status"] == "potentially_relevant"
    assert screened["relevance_score"] > 0
    assert "abstract_excerpt" in screened
    assert "abstract" not in screened


def test_unrelated_source_is_low_relevance():
    screened = evidence_retrieval._screen_source(
        "Climate change is causing global temperatures to rise over time.",
        {"title": "A study of marine fish populations"},
    )
    assert screened["relevance_status"] == "low_relevance"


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
            "relevance_score": 0.5,
            "relevance_status": "potentially_relevant",
        }], [])

    monkeypatch.setattr(evidence_retrieval, "discover_for_claim", fake_discover)
    result = evidence_retrieval.discover_evidence(
        "The Earth revolves around the Sun and completes one orbit each year."
    )
    assert result["sources_found"] == 1
    assert result["relevant_sources_found"] == 1
    assert result["discovery_status"] == "relevant_candidates_found"
    assert result["claims"][0]["sources"][0]["provider"] == "Crossref"
    assert "verdict" not in result
    assert "score" not in result


def test_discover_endpoint_returns_candidates_without_verdict(client, monkeypatch):
    def fake_discover(_text):
        return {
            "claims": [{"claim": "A sufficiently long test claim for evidence discovery.", "sources": [], "relevant_sources": [], "source_count": 0, "relevant_source_count": 0}],
            "sources_found": 0,
            "relevant_sources_found": 0,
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



def test_tavily_results_are_normalized_as_web_page_candidates(monkeypatch):
    monkeypatch.setattr(
        evidence_retrieval,
        "search_web_for_claim",
        lambda claim: ([{
            "title": "Climate research overview",
            "url": "https://example.org/climate",
            "excerpt": "Research describes global climate change and rising temperatures.",
            "provider": "Tavily",
            "source_type": "web_search_result",
        }], "completed"),
    )

    results = evidence_retrieval._search_tavily(
        "Global climate change is causing temperatures to rise over time."
    )

    assert len(results) == 1
    assert results[0]["provider"] == "Tavily"
    assert results[0]["source_type"] == "web_search_result"
    assert results[0]["url"] == "https://example.org/climate"
    assert "climate change" in results[0]["excerpt"].lower()
    assert "doi" not in results[0]


def test_discover_for_claim_includes_tavily_candidates(app, monkeypatch):
    monkeypatch.setattr(evidence_retrieval, "_search_crossref", lambda claim: [])
    monkeypatch.setattr(evidence_retrieval, "_search_openalex", lambda claim: [])
    monkeypatch.setattr(
        evidence_retrieval,
        "_search_tavily",
        lambda claim: ([{
            "provider": "Tavily",
            "title": "Global climate change and rising temperatures",
            "url": "https://example.org/climate",
            "source_type": "web_search_result",
            "excerpt": "Global climate change is associated with rising temperatures.",
            "published_date": "2024-01-01",
        }], "completed"),
    )

    with app.app_context():
        sources, errors = evidence_retrieval.discover_for_claim(
            "Global climate change is causing temperatures to rise over time."
        )

    assert errors == []
    assert len(sources) == 1
    assert sources[0]["provider"] == "Tavily"
    assert sources[0]["relevance_status"] == "potentially_relevant"
    assert sources[0]["source_type"] == "web_search_result"
    assert "abstract_excerpt" in sources[0]
    assert "excerpt" not in sources[0]
    assert "source_assessment" in sources[0]
    assert sources[0]["source_assessment"]["record_category"] == "general_web_search_result"
    assert "author_not_identified_in_search_record" in sources[0]["source_assessment"]["review_warnings"]

def test_discover_evidence_reports_all_three_providers_unavailable(monkeypatch):
    def failed_discovery(claim):
        return [], ["_search_crossref", "_search_openalex", "_search_tavily"]

    monkeypatch.setattr(evidence_retrieval, "discover_for_claim", failed_discovery)
    result = evidence_retrieval.discover_evidence(
        "The Earth revolves around the Sun and completes one orbit each year."
    )

    assert result["sources_found"] == 0
    assert result["discovery_status"] == "providers_unavailable"
    assert set(result["providers_unavailable"]) == {
        "_search_crossref", "_search_openalex", "_search_tavily"
    }
    assert "No conclusion can be drawn" in result["message"]
