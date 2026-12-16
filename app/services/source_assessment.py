"""Describe source-record completeness without scoring source credibility.

Registry metadata fields are descriptive signals only. They do not establish
peer-review quality, methodological strength, independence, or truth.
"""


def assess_source_record(source):
    """Return transparent metadata-presence checks for a scholarly candidate."""
    fields = {
        "title": bool(source.get("title")),
        "doi": bool(source.get("doi")),
        "publication": bool(source.get("publication")),
        "publisher": bool(source.get("publisher")),
        "publication_year": bool(source.get("year")),
        "abstract": bool(source.get("abstract_excerpt") or source.get("abstract")),
        "provider": bool(source.get("provider")),
        "source_url": bool(source.get("url")),
    }
    present = [name for name, available in fields.items() if available]
    missing = [name for name, available in fields.items() if not available]
    return {
        "metadata_fields": fields,
        "metadata_fields_present": present,
        "metadata_fields_missing": missing,
        "metadata_completeness": (
            "more_record_details_available" if len(present) >= 6
            else "limited_record_details" if len(present) >= 3
            else "sparse_record_details"
        ),
        "limitations": (
            "Metadata completeness is not a credibility score. It does not "
            "verify peer review, study methods, conflicts of interest, "
            "independence, or whether the source supports the claim."
        ),
    }
