from app.services.content_extraction import (
    ContentExtractionError,
    _validate_public_url,
    prepare_pasted_text,
)


def test_prepare_pasted_text_returns_source_without_verdict():
    result = prepare_pasted_text("This is a sufficiently long statement to prepare.")
    assert result["source_type"] == "pasted_text"
    assert result["text"].startswith("This is")
    assert "verdict" not in result


def test_prepare_pasted_text_rejects_short_input():
    try:
        prepare_pasted_text("Too short")
    except ContentExtractionError as exc:
        assert "20 characters" in str(exc)
    else:
        raise AssertionError("Short text should be rejected")


def test_article_url_rejects_localhost():
    try:
        _validate_public_url("http://localhost/private")
    except ContentExtractionError as exc:
        assert "Private network" in str(exc)
    else:
        raise AssertionError("Localhost must be rejected")


def test_prepare_endpoint_accepts_text(client):
    response = client.post(
        "/api/v1/analysis/prepare",
        json={"type": "text", "text": "This is a sufficiently long statement to prepare."},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["prepared"] is True
    assert payload["analysis_ready"] is False
    assert payload["source"]["text"].startswith("This is")
    assert "verdict" not in payload
