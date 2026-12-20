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



def test_extract_pdf_rejects_non_pdf_filename():
    from io import BytesIO
    from werkzeug.datastructures import FileStorage
    from app.services.content_extraction import extract_pdf

    upload = FileStorage(
        stream=BytesIO(b"%PDF-1.4"),
        filename="research.txt",
        content_type="application/pdf",
    )
    try:
        extract_pdf(upload)
    except ContentExtractionError as exc:
        assert "Only PDF files" in str(exc)
    else:
        raise AssertionError("Non-PDF filename should be rejected")


def test_extract_pdf_rejects_invalid_pdf_signature():
    from io import BytesIO
    from werkzeug.datastructures import FileStorage
    from app.services.content_extraction import extract_pdf

    upload = FileStorage(
        stream=BytesIO(b"not a pdf document"),
        filename="research.pdf",
        content_type="application/pdf",
    )
    try:
        extract_pdf(upload)
    except ContentExtractionError as exc:
        assert "not a valid PDF" in str(exc)
    else:
        raise AssertionError("Invalid PDF content should be rejected")


def test_article_url_rejects_non_http_scheme():
    try:
        _validate_public_url("file:///etc/passwd")
    except ContentExtractionError as exc:
        assert "Only public http://" in str(exc)
    else:
        raise AssertionError("Non-HTTP URL schemes must be rejected")


def test_extract_article_uses_article_container_and_ignores_related_content(monkeypatch):
    from app.services import content_extraction as extraction

    html = """
    <html><head><meta property="og:title" content="Correct article headline"></head>
    <body><header><h1>Site headline</h1></header>
    <main><article><h1>Correct article headline</h1>
    <p>This is the actual article body with enough meaningful text to be extracted safely.</p>
    <p>The article continues with another substantial paragraph about the same reported event.</p>
    </article><aside><h2>Unrelated recommended story</h2>
    <p>This unrelated recommendation must never be included in the extracted article text.</p></aside></main>
    </body></html>
    """

    class FakeResponse:
        is_redirect = False
        encoding = "utf-8"
        headers = {"Content-Type": "text/html; charset=utf-8"}
        def raise_for_status(self):
            return None
        def iter_content(self, _size):
            yield html.encode()
        def close(self):
            return None

    monkeypatch.setattr(extraction, "_validate_public_url", lambda url: None)
    monkeypatch.setattr(extraction.requests, "get", lambda *args, **kwargs: FakeResponse())

    result = extraction.extract_article("https://example.com/story")
    assert result["title"] == "Correct article headline"
    assert "actual article body" in result["text"]
    assert "unrelated recommendation" not in result["text"]


def test_extract_article_refuses_generic_page_fallback(monkeypatch):
    from app.services import content_extraction as extraction

    html = """
    <html><head><title>News site</title></head>
    <body><main><h2>Recommended story</h2>
    <p>This is a long recommendation block but it is not the requested article content.</p>
    <p>Another long recommendation block should not be treated as article text.</p>
    </main></body></html>
    """

    class FakeResponse:
        is_redirect = False
        encoding = "utf-8"
        headers = {"Content-Type": "text/html"}
        def raise_for_status(self):
            return None
        def iter_content(self, _size):
            yield html.encode()
        def close(self):
            return None

    monkeypatch.setattr(extraction, "_validate_public_url", lambda url: None)
    monkeypatch.setattr(extraction.requests, "get", lambda *args, **kwargs: FakeResponse())

    try:
        extraction.extract_article("https://example.com/story")
    except ContentExtractionError as exc:
        assert "isolate the article body" in str(exc)
    else:
        raise AssertionError("Generic page content must not be analysed as an article")
