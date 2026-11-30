import pytest

from data_pipeline.historical.direct_evidence import (
    DIRECT_HISTORICAL_PROPERTIES,
    build_direct_historical_match,
    index_direct_historical_matches,
)


@pytest.fixture
def statement():
    return {
        "artist_id": 1,
        "statement_id": 100,
        "context_entity_id": 10,
        "context_wikidata_id": "Q100",
        "context_label": "Historical Movement",
        "context_type": "cultural_movement",
        "review_status": "approved",
        "property_name": "movement",
        "statement_rank": "normal",
        "wikidata_statement_id": "Q1$example",
        "source_references": [
            {"reference_id": "example"}
        ],
    }


@pytest.mark.parametrize(
    "property_name,expected",
    list(DIRECT_HISTORICAL_PROPERTIES.items()),
)
def test_supported_relationship_types(
    statement, property_name, expected
):
    statement["property_name"] = property_name

    match = build_direct_historical_match(statement)

    assert match["relationship_type"] == expected
    assert match["evidence_type"] == "direct_statement"


@pytest.mark.parametrize(
    "property_name",
    ["member_of", "affiliation", "influenced_by"],
)
def test_unsupported_properties(statement, property_name):
    statement["property_name"] = property_name

    assert build_direct_historical_match(statement) is None


@pytest.mark.parametrize(
    "status",
    ["pending", "rejected"],
)
def test_unapproved_contexts(statement, status):
    statement["review_status"] = status

    assert build_direct_historical_match(statement) is None


@pytest.mark.parametrize("rank", ["normal", "preferred"])
def test_supported_statement_ranks(statement, rank):
    statement["statement_rank"] = rank

    assert build_direct_historical_match(statement) is not None


def test_deprecated_statement_excluded(statement):
    statement["statement_rank"] = "deprecated"

    assert build_direct_historical_match(statement) is None


def test_referenced_evidence(statement):
    match = build_direct_historical_match(statement)

    assert match["reference_status"] == "referenced"
    assert match["has_source_references"] is True


@pytest.mark.parametrize("references", [None, [], {}])
def test_unreferenced_evidence(statement, references):
    statement["source_references"] = references

    match = build_direct_historical_match(statement)

    assert match["reference_status"] == "unreferenced"
    assert match["has_source_references"] is False


def test_reference_does_not_establish_verification(statement):
    match = build_direct_historical_match(statement)

    assert match["independently_verified"] is False
    assert match["causal_influence_established"] is False


def test_original_provenance_preserved(statement):
    match = build_direct_historical_match(statement)

    assert match["statement_evidence"] == statement
    assert match["context_entity_id"] == 10
    assert match["context_wikidata_id"] == "Q100"
    assert match["artist_id"] == 1


def test_index_multiple_artists_and_statements(statement):
    second = dict(statement, statement_id=101)
    third = dict(statement, artist_id=2, statement_id=102)
    rejected = dict(statement, review_status="rejected")

    index = index_direct_historical_matches(
        [statement, second, third, rejected]
    )

    assert set(index) == {1, 2}
    assert len(index[1]) == 2
    assert len(index[2]) == 1


def test_empty_index():
    assert index_direct_historical_matches([]) == {}


from data_pipeline.historical.direct_evidence import (
    classify_direct_reference_quality,
)


def make_reference(*properties):
    return {
        "snaks": {
            property_id: [
                {
                    "snaktype": "value",
                    "datavalue": {"value": "example"},
                }
            ]
            for property_id in properties
        }
    }


@pytest.mark.parametrize(
    "references,expected",
    [
        ([], "unreferenced"),
        (None, "unreferenced"),
        ([make_reference("P248")], "source_identified"),
        ([make_reference("P854")], "source_identified"),
        ([make_reference("P143")], "import_only"),
        ([make_reference("P813")], "other_reference"),
        (
            [make_reference("P143", "P248")],
            "source_identified",
        ),
        (
            [
                make_reference("P143"),
                make_reference("P854"),
            ],
            "source_identified",
        ),
        (
            [{"snaks": {"P248": [
                {"snaktype": "novalue"}
            ]}}],
            "unreferenced",
        ),
        (
            [{"snaks": {"P248": [
                {"snaktype": "value"}
            ]}}],
            "unreferenced",
        ),
    ],
)
def test_reference_quality(references, expected):
    assert (
        classify_direct_reference_quality(references)
        == expected
    )


def test_reference_quality_preserves_uncertainty(statement):
    statement["source_references"] = [
        make_reference("P248", "P854")
    ]

    match = build_direct_historical_match(statement)

    assert match["reference_quality"] == "source_identified"
    assert match["independently_verified"] is False
    assert match["causal_influence_established"] is False


from data_pipeline.historical.direct_evidence import (
    load_statement_reviews,
)


def make_review(status="verified"):
    return {
        "wikidata_statement_id": "Q1$example",
        "context_wikidata_id": "Q100",
        "review_status": status,
        "source_name": "Historical archive",
        "source_url": "https://example.org/archive",
        "rationale": "Independent historical review.",
    }


def test_verified_statement_review(statement):
    review = make_review()

    statement["independent_review"] = review

    match = build_direct_historical_match(statement)

    assert match["independently_verified"] is True
    assert match["review_status"] == "verified"
    assert match["independent_review"] == review


@pytest.mark.parametrize(
    "status",
    ["questionable", "rejected"],
)
def test_nonverified_review(statement, status):
    statement["independent_review"] = make_review(status)

    match = build_direct_historical_match(statement)

    assert match["review_status"] == status
    assert match["independently_verified"] is False


def test_unreviewed_statement_status(statement):
    match = build_direct_historical_match(statement)

    assert match["review_status"] == "unreviewed"
    assert match["independent_review"] is None


def test_review_preserves_original_references(statement):
    original = statement["source_references"]

    statement["independent_review"] = make_review()

    match = build_direct_historical_match(statement)

    assert match["statement_evidence"][
        "source_references"
    ] == original

    assert match["causal_influence_established"] is False


def write_review_manifest(tmp_path, records):
    import csv

    path = tmp_path / "statement_reviews.csv"

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(make_review()),
        )

        writer.writeheader()
        writer.writerows(records)

    return path


def test_load_valid_review_manifest(tmp_path):
    review = make_review()

    path = write_review_manifest(tmp_path, [review])

    assert load_statement_reviews(path) == {
        "Q1$example": review
    }


def test_duplicate_review_rejected(tmp_path):
    review = make_review()

    path = write_review_manifest(
        tmp_path, [review, review]
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_statement_reviews(path)


def test_invalid_review_status(tmp_path):
    path = write_review_manifest(
        tmp_path, [make_review("invalid")]
    )

    with pytest.raises(ValueError, match="Invalid"):
        load_statement_reviews(path)


@pytest.mark.parametrize(
    "field",
    [
        "context_wikidata_id",
        "source_name",
        "source_url",
        "rationale",
    ],
)
def test_incomplete_review_rejected(tmp_path, field):
    review = make_review()
    review[field] = ""

    path = write_review_manifest(tmp_path, [review])

    with pytest.raises(ValueError, match="Incomplete"):
        load_statement_reviews(path)


def test_missing_review_manifest(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_statement_reviews(
            tmp_path / "missing.csv"
        )
