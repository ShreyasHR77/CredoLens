import pytest

from app.services.evidence_evaluation import (
    EvaluationError,
    _prepare_evidence,
    _validate_result,
    evaluate_discovery,
)


def test_prepare_evidence_assigns_stable_ids_and_uses_only_available_excerpts():
    discovery = {
        "claims": [{
            "claim": "A sufficiently long factual claim.",
            "relevant_sources": [
                {
                    "title": "Study title",
                    "abstract_excerpt": "The study found this exact result.",
                    "doi": "10.1234/example",
                    "url": "https://doi.org/10.1234/example",
                },
                {"title": "", "abstract_excerpt": ""},
            ],
        }]
    }
    claims, lookup = _prepare_evidence(discovery)
    assert claims[0]["sources"][0]["source_id"] == "c1s1"
    assert "The study found this exact result." in claims[0]["sources"][0]["excerpt"]
    assert list(lookup) == ["c1s1"]


def test_source_assessment_survives_evidence_preparation_and_validation():
    assessment = {
        "metadata_completeness": "sparse_record_details",
        "review_warnings": ["author_not_identified_in_search_record"],
        "domain_indicator": "other_or_unclassified_domain",
        "limitations": "Metadata does not establish accuracy.",
    }
    discovery = {"claims": [{
        "claim": "A sufficiently long factual claim.",
        "relevant_sources": [{
            "title": "A source",
            "abstract_excerpt": "An exact excerpt from the source.",
            "url": "https://example.org/source",
            "provider": "Tavily",
            "source_assessment": assessment,
        }],
    }]}
    claims, lookup = _prepare_evidence(discovery)
    result = _validate_result({
        "verdict": "Not enough evidence",
        "summary": "More review is needed.",
        "claims": [{
            "claim": claims[0]["claim"],
            "assessment": "not_enough_evidence",
            "explanation": "The excerpt is not conclusive.",
            "evidence": [{
                "source_id": "c1s1",
                "stance": "unclear",
                "quote": "An exact excerpt from the source.",
                "reason": "Context is limited.",
            }],
        }],
        "limitations": [],
    }, lookup, claims)
    source = result["claims"][0]["evidence"][0]["source"]
    assert source["source_assessment"] == assessment


def test_unverified_quote_is_removed_and_verdict_fails_closed():
    discovery = {
        "claims": [{
            "claim": "A sufficiently long factual claim.",
            "relevant_sources": [{
                "title": "Study title",
                "abstract_excerpt": "The study found this exact result.",
                "doi": "10.1234/example",
                "url": "https://doi.org/10.1234/example",
            }],
        }]
    }
    claims, lookup = _prepare_evidence(discovery)
    generated = {
        "verdict": "Supported",
        "summary": "The claim is supported.",
        "claims": [{
            "claim": claims[0]["claim"],
            "assessment": "supported",
            "explanation": "The source supports it.",
            "evidence": [{
                "source_id": "c1s1",
                "stance": "supports",
                "quote": "This fabricated quote is not in the source.",
                "reason": "It supports the claim.",
            }],
        }],
        "limitations": [],
    }
    result = _validate_result(generated, lookup, claims)
    assert result["verdict"] == "Not enough evidence"
    assert result["claims"][0]["evidence"] == []
    assert result["score"] is None


def test_unknown_source_id_is_never_returned_as_evidence():
    claims = [{"claim": "A sufficiently long factual claim.", "sources": []}]
    result = _validate_result({
        "verdict": "Supported",
        "summary": "Summary",
        "claims": [{
            "claim": claims[0]["claim"],
            "assessment": "supported",
            "explanation": "Explanation",
            "evidence": [{
                "source_id": "invented",
                "stance": "supports",
                "quote": "Invented quote",
                "reason": "Reason",
            }],
        }],
        "limitations": [],
    }, {}, claims)
    assert result["verdict"] == "Not enough evidence"
    assert result["sources_verified"] == 0


def test_model_claim_mismatch_is_rejected():
    with pytest.raises(EvaluationError):
        _validate_result({
            "verdict": "Supported",
            "summary": "Summary",
            "claims": [{
                "claim": "A changed claim",
                "assessment": "supported",
                "explanation": "Explanation",
                "evidence": [],
            }],
            "limitations": [],
        }, {}, [{"claim": "Original claim", "sources": []}])


def test_no_sources_returns_not_enough_evidence_without_api_call(app):
    with app.app_context():
        app.config["GEMINI_API_KEY"] = "test-key"
        result = evaluate_discovery({"claims": [{
            "claim": "A sufficiently long factual claim.",
            "relevant_sources": [],
        }]})
    assert result["verdict"] == "Not enough evidence"
    assert result["sources_verified"] == 0
    assert result["score"] is None


def test_missing_api_key_fails_with_clear_message(app):
    with app.app_context():
        app.config["GEMINI_API_KEY"] = ""
        with pytest.raises(EvaluationError, match="GEMINI_API_KEY"):
            evaluate_discovery({"claims": []})


def test_evaluate_endpoint_requires_gemini_configuration(client, app, monkeypatch):
    monkeypatch.setattr(
        "app.blueprints.analysis.routes.discover_evidence",
        lambda _text: {
            "claims": [{
                "claim": "A sufficiently long factual claim for evaluation.",
                "relevant_sources": [],
            }],
            "sources_found": 0,
            "relevant_sources_found": 0,
            "discovery_status": "no_candidates_found",
        },
    )
    app.config["GEMINI_API_KEY"] = ""
    response = client.post(
        "/api/v1/analysis/evaluate",
        json={"text": "A sufficiently long factual claim for evaluation."},
    )
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.get_json()["error"]

def test_claim_without_verified_evidence_is_marked_not_enough_evidence():
    claims = [{"claim": "A sufficiently long factual claim.", "sources": []}]
    result = _validate_result({
        "verdict": "Not enough evidence",
        "summary": "No verified evidence.",
        "claims": [{
            "claim": claims[0]["claim"],
            "assessment": "supported",
            "explanation": "The model says it is supported.",
            "evidence": [{
                "source_id": "missing",
                "stance": "supports",
                "quote": "A quote that cannot be verified.",
                "reason": "Reason",
            }],
        }],
        "limitations": [],
    }, {}, claims)
    assert result["claims"][0]["assessment"] == "not_enough_evidence"
    assert result["claims"][0]["evidence"] == []



def test_directional_claim_requires_two_distinct_supporting_sources():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Source one", "url": "https://one.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence one."},
        "c1s2": {"title": "Source two", "url": "https://two.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence two."},
    }
    generated = {
        "verdict": "Supported",
        "summary": "Claim supported.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "Both sources support the claim.",
            "evidence": [{
                "source_id": "c1s1", "stance": "supports",
                "quote": "Evidence one.", "reason": "Direct support.",
            }],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["claims"][0]["assessment"] == "not_enough_evidence"
    assert result["verdict"] == "Not enough evidence"


def test_directional_claim_is_retained_with_two_distinct_supporting_sources():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Source one", "url": "https://one.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence one."},
        "c1s2": {"title": "Source two", "url": "https://two.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence two."},
    }
    generated = {
        "verdict": "Supported",
        "summary": "Claim supported.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "Both sources support the claim.",
            "evidence": [
                {"source_id": "c1s1", "stance": "supports",
                 "quote": "Evidence one.", "reason": "Direct support."},
                {"source_id": "c1s2", "stance": "supports",
                 "quote": "Evidence two.", "reason": "Independent corroboration."},
            ],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["claims"][0]["assessment"] == "supported"
    assert len(result["claims"][0]["evidence"]) == 2


def test_invalid_evidence_stance_is_discarded():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Source one", "url": "https://one.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence one."},
    }
    generated = {
        "verdict": "Supported",
        "summary": "Claim supported.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "The source supports the claim.",
            "evidence": [{
                "source_id": "c1s1", "stance": "made_up",
                "quote": "Evidence one.", "reason": "Direct support.",
            }],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["claims"][0]["evidence"] == []
    assert result["claims"][0]["assessment"] == "not_enough_evidence"


def test_overall_verdict_is_derived_from_claim_assessments_not_model_label():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Source one", "url": "https://one.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence one."},
        "c1s2": {"title": "Source two", "url": "https://two.example", "doi": None,
                 "provider": "Tavily", "year": None, "excerpt": "Evidence two."},
    }
    generated = {
        "verdict": "False",
        "summary": "The model-level label conflicts with the claim assessment.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "Both sources support the claim.",
            "evidence": [
                {"source_id": "c1s1", "stance": "supports", "quote": "Evidence one.", "reason": "Direct."},
                {"source_id": "c1s2", "stance": "supports", "quote": "Evidence two.", "reason": "Direct."},
            ],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["verdict"] == "Supported"


def test_same_doi_records_do_not_count_as_independent_corroboration():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Index copy one", "url": "https://one.example", "doi": "10.1234/same",
                 "provider": "Crossref", "year": None, "excerpt": "Evidence one."},
        "c1s2": {"title": "Index copy two", "url": "https://two.example", "doi": "10.1234/same",
                 "provider": "OpenAlex", "year": None, "excerpt": "Evidence two."},
    }
    generated = {
        "verdict": "Supported",
        "summary": "The same paper appears in two indexes.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "Both records refer to one paper.",
            "evidence": [
                {"source_id": "c1s1", "stance": "supports", "quote": "Evidence one.", "reason": "Direct."},
                {"source_id": "c1s2", "stance": "supports", "quote": "Evidence two.", "reason": "Same paper."},
            ],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["claims"][0]["assessment"] == "not_enough_evidence"
    assert result["verdict"] == "Not enough evidence"


def test_same_title_syndicated_records_do_not_count_as_independent_corroboration():
    claim = {"claim": "A sufficiently long factual claim.", "sources": []}
    lookup = {
        "c1s1": {"title": "Identical syndicated report", "url": "https://publisher-one.example/story",
                 "doi": None, "provider": "Tavily", "year": None, "excerpt": "Evidence one."},
        "c1s2": {"title": "Identical syndicated report", "url": "https://publisher-two.example/story",
                 "doi": None, "provider": "Tavily", "year": None, "excerpt": "Evidence two."},
    }
    generated = {
        "verdict": "Supported",
        "summary": "The same report appears on two websites.",
        "claims": [{
            "claim": claim["claim"],
            "assessment": "supported",
            "explanation": "Both pages repeat the same report.",
            "evidence": [
                {"source_id": "c1s1", "stance": "supports", "quote": "Evidence one.", "reason": "Direct."},
                {"source_id": "c1s2", "stance": "supports", "quote": "Evidence two.", "reason": "Syndicated copy."},
            ],
        }],
        "limitations": [],
    }

    result = _validate_result(generated, lookup, [claim])

    assert result["claims"][0]["assessment"] == "not_enough_evidence"
    assert result["verdict"] == "Not enough evidence"
    assert any("not proof that publishers" in item for item in result["limitations"])


def test_social_network_posts_are_not_sent_as_evidence():
    discovery = {"claims": [{
        "claim": "A sufficiently long factual claim.",
        "relevant_sources": [
            {"title": "Facebook post", "url": "https://www.facebook.com/example",
             "abstract_excerpt": "The claim is true."},
            {"title": "Independent news report", "url": "https://news.example/report",
             "abstract_excerpt": "The report describes the event."},
        ],
    }]}
    claims, lookup = _prepare_evidence(discovery)
    assert len(claims[0]["sources"]) == 1
    assert list(lookup.values())[0]["title"] == "Independent news report"


def test_social_subdomains_are_excluded_before_source_limit():
    discovery = {"claims": [{
        "claim": "A sufficiently long factual claim.",
        "relevant_sources": [
            {"title": "Facebook mirror", "url": "https://m.facebook.com/example",
             "abstract_excerpt": "A post."},
            {"title": "Independent source", "url": "https://wire.example/story",
             "abstract_excerpt": "A report."},
        ],
    }]}
    claims, lookup = _prepare_evidence(discovery)
    assert len(claims[0]["sources"]) == 1
    assert list(lookup.values())[0]["title"] == "Independent source"
