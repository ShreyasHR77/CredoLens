from app.services import publication_checks


def test_normalize_doi_from_url():
    assert publication_checks.normalize_doi("https://doi.org/10.1000/ABC.123") == "10.1000/abc.123"


def test_invalid_doi_is_unknown():
    result = publication_checks.check_publication("not a DOI")
    assert result["record_status"] == "invalid_doi"
    assert result["retraction_status"] == "unknown"


def test_retraction_is_reported_only_from_explicit_registry_flag(monkeypatch):
    monkeypatch.setattr(
        publication_checks, "_crossref_record",
        lambda _doi: {
            "title": "Retracted work", "publication": "Journal", "publisher": "Publisher",
            "year": 2020, "url": "https://doi.org/10.1000/test",
            "is_retracted": True, "retraction_evidence": "Crossref update-to relation",
        },
    )
    monkeypatch.setattr(publication_checks, "_openalex_record", lambda _doi: None)
    result = publication_checks.check_publication("10.1000/test")
    assert result["record_status"] == "record_found"
    assert result["retraction_status"] == "retracted"


def test_no_record_and_provider_failure_remains_unknown(monkeypatch):
    def unavailable(_doi):
        raise publication_checks.requests.Timeout()

    monkeypatch.setattr(publication_checks, "_crossref_record", unavailable)
    monkeypatch.setattr(publication_checks, "_openalex_record", lambda _doi: None)
    result = publication_checks.check_publication("10.1000/test")
    assert result["record_status"] == "lookup_unavailable"
    assert result["retraction_status"] == "unknown"


def test_check_publications_deduplicates_dois(monkeypatch):
    calls = []
    monkeypatch.setattr(
        publication_checks, "check_publication",
        lambda value: calls.append(value) or {"doi": publication_checks.normalize_doi(value)},
    )
    results = publication_checks.check_publications([
        "10.1000/ABC", "https://doi.org/10.1000/abc"
    ])
    assert len(results) == 1
    assert len(calls) == 1


def test_check_publications_limits_batch_size():
    import pytest
    with pytest.raises(ValueError):
        publication_checks.check_publications(["10.1000/example"] * 21)



def test_partial_registry_failure_does_not_claim_clean_retraction_status(monkeypatch):
    monkeypatch.setattr(
        publication_checks,
        "_crossref_record",
        lambda _doi: {
            "title": "Research work",
            "publication": "Journal",
            "publisher": "Publisher",
            "year": 2024,
            "url": "https://doi.org/10.1000/test",
            "is_retracted": False,
            "retraction_evidence": None,
        },
    )

    def unavailable(_doi):
        raise publication_checks.requests.Timeout()

    monkeypatch.setattr(publication_checks, "_openalex_record", unavailable)
    result = publication_checks.check_publication("10.1000/test")

    assert result["record_status"] == "record_found"
    assert result["retraction_status"] == "not_confirmed"
    assert result["providers_unavailable"] == ["OpenAlex"]
