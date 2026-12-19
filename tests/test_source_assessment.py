from app.services.source_assessment import assess_source_record


def test_scholarly_record_reports_metadata_completeness_without_credibility_score():
    result = assess_source_record({
        "provider": "Crossref",
        "source_type": "scholarly_record",
        "title": "Example research paper",
        "doi": "10.1234/example",
        "publication": "Example Journal",
        "publisher": "Example Publisher",
        "year": 2024,
        "abstract_excerpt": "A short abstract excerpt.",
        "url": "https://doi.org/10.1234/example",
    })

    assert result["record_category"] == "scholarly_index_record"
    assert result["metadata_completeness"] == "more_record_details_available"
    assert "author_not_identified_in_search_record" in result["review_warnings"]
    assert "credibility_score" not in result
    assert "score" not in result


def test_web_source_reports_missing_author_and_date():
    result = assess_source_record({
        "provider": "Tavily",
        "source_type": "web_search_result",
        "title": "Example web article",
        "excerpt": "A short search excerpt.",
        "url": "https://example.com/article",
    })

    assert result["record_category"] == "general_web_search_result"
    assert result["domain"] == "example.com"
    assert result["domain_indicator"] == "other_or_unclassified_domain"
    assert "author_not_identified_in_search_record" in result["review_warnings"]
    assert "publication_date_not_available_in_search_record" in result["review_warnings"]


def test_government_domain_is_only_a_domain_indicator():
    result = assess_source_record({
        "provider": "Tavily",
        "source_type": "web_page",
        "title": "Public information",
        "url": "https://agency.gov.example/report",
    })

    assert result["domain_indicator"] == "other_or_unclassified_domain"
    assert "not a guarantee of quality" in result["limitations"]


def test_country_code_government_domain_is_identified_cautiously():
    result = assess_source_record({
        "provider": "Tavily",
        "source_type": "web_page",
        "title": "Public information",
        "url": "https://data.gov.in/report",
    })

    assert result["domain_indicator"] == "government_domain_suffix"



def test_sparse_record_reports_missing_title_provider_and_domain():
    result = assess_source_record({
        "source_type": "web_search_result",
        "excerpt": "A short excerpt.",
    })

    assert "source_title_not_available" in result["review_warnings"]
    assert "search_provider_not_identified" in result["review_warnings"]
    assert "domain_not_available_for_review" in result["review_warnings"]


def test_http_source_gets_transport_warning_without_quality_verdict():
    result = assess_source_record({
        "provider": "Tavily",
        "source_type": "web_page",
        "title": "Example article",
        "url": "http://example.com/article",
    })

    assert "source_url_uses_unencrypted_http" in result["review_warnings"]
    assert result["domain_indicator"] == "other_or_unclassified_domain"
    assert "credibility_score" not in result
