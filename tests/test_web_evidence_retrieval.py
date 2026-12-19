import requests

from app.services import web_evidence_retrieval as web


def test_search_web_for_claim_sends_tavily_request_and_filters_results(app, monkeypatch):
    app.config["TAVILY_API_KEY"] = "test-key"
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [
                    {
                        "title": "First source",
                        "url": "https://example.org/article",
                        "content": "A useful source excerpt.",
                        "score": 0.91,
                        "published_date": "2025-01-01",
                    },
                    {
                        "title": "Duplicate URL",
                        "url": "https://example.org/article/",
                        "content": "Duplicate result.",
                    },
                    {
                        "title": "Unsafe URL",
                        "url": "javascript:alert(1)",
                        "content": "Must be discarded.",
                    },
                    {
                        "title": "Missing title",
                        "url": "https://example.org/no-title",
                    },
                ]
            }

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return FakeResponse()

    monkeypatch.setattr(web.requests, "post", fake_post)
    with app.app_context():
        sources, status = web.search_web_for_claim("A test claim about science.")

    assert status == "completed"
    assert captured["url"] == web.TAVILY_SEARCH_URL
    assert captured["kwargs"]["json"]["api_key"] == "test-key"
    assert captured["kwargs"]["json"]["include_answer"] is False
    assert len(sources) == 1
    assert sources[0]["url"] == "https://example.org/article"
    assert sources[0]["evidence_status"] == "unreviewed_search_lead"


def test_search_web_for_claim_fails_closed_when_key_is_missing(app):
    app.config["TAVILY_API_KEY"] = ""
    with app.app_context():
        sources, status = web.search_web_for_claim("A test claim.")
    assert sources == []
    assert status == "not_configured"


def test_search_web_for_claim_handles_provider_failure(app, monkeypatch):
    app.config["TAVILY_API_KEY"] = "test-key"

    def fail_request(*args, **kwargs):
        raise requests.Timeout("provider timeout")

    monkeypatch.setattr(web.requests, "post", fail_request)
    with app.app_context():
        try:
            web.search_web_for_claim("A test claim.")
        except web.WebEvidenceError as exc:
            assert "temporarily unavailable" in str(exc)
        else:
            raise AssertionError("Expected WebEvidenceError")


def test_discover_web_evidence_reports_leads_without_verdict(app, monkeypatch):
    app.config["TAVILY_API_KEY"] = "test-key"

    def fake_search(claim):
        return ([{
            "provider": "Tavily",
            "title": "Example source",
            "url": "https://example.org/source",
            "excerpt": "A source excerpt.",
            "source_type": "web_search_result",
            "evidence_status": "unreviewed_search_lead",
        }], "completed")

    monkeypatch.setattr(web, "search_web_for_claim", fake_search)
    with app.app_context():
        result = web.discover_web_evidence(
            "The Earth revolves around the Sun and completes one orbit each year.",
            lambda text: ["The Earth revolves around the Sun and completes one orbit each year."],
        )

    assert result["discovery_status"] == "search_leads_found"
    assert result["sources_found"] == 1
    assert result["claims"][0]["sources"][0]["provider"] == "Tavily"
    assert "verdict" not in result
    assert "score" not in result


def test_web_discover_endpoint_returns_leads_without_verdict(client, monkeypatch):
    def fake_discover(_text, _extractor):
        return {
            "claims": [{
                "claim": "A sufficiently long factual claim for web search.",
                "sources": [],
                "source_count": 0,
            }],
            "sources_found": 0,
            "discovery_status": "provider_not_configured",
            "provider_status": "not_configured",
            "message": "Web search is not configured on this server. No conclusion can be drawn.",
        }

    monkeypatch.setattr(
        "app.blueprints.analysis.routes.discover_web_evidence", fake_discover
    )
    response = client.post(
        "/api/v1/analysis/web-discover",
        json={"text": "A sufficiently long factual claim for web search."},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["analysis_ready"] is False
    assert payload["verdict"] is None
    assert payload["score"] is None
    assert payload["discovery_status"] == "provider_not_configured"


def test_web_discover_endpoint_rejects_short_text(client):
    response = client.post(
        "/api/v1/analysis/web-discover",
        json={"text": "Too short"},
    )
    assert response.status_code == 400



def test_invalid_duplicate_does_not_hide_later_usable_result(app, monkeypatch):
    app.config["TAVILY_API_KEY"] = "test-key"

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [
                {
                    "title": "Missing excerpt",
                    "url": "https://example.org/shared",
                    "content": "",
                },
                {
                    "title": "Usable source",
                    "url": "https://example.org/shared/",
                    "content": "A valid excerpt for review.",
                },
            ]}

    monkeypatch.setattr(web.requests, "post", lambda *args, **kwargs: FakeResponse())
    with app.app_context():
        sources, status = web.search_web_for_claim("A test claim.")

    assert status == "completed"
    assert len(sources) == 1
    assert sources[0]["title"] == "Usable source"


def test_discover_web_evidence_reports_no_leads_without_false_verdict(app, monkeypatch):
    app.config["TAVILY_API_KEY"] = "test-key"
    monkeypatch.setattr(web, "search_web_for_claim", lambda claim: ([], "completed"))

    with app.app_context():
        result = web.discover_web_evidence(
            "A sufficiently long factual claim for search.",
            lambda text: ["A sufficiently long factual claim for search."],
        )

    assert result["discovery_status"] == "no_search_leads"
    assert result["sources_found"] == 0
    assert "does not mean the claims are false" in result["message"]
    assert "verdict" not in result
