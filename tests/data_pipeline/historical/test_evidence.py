import pytest

from data_pipeline.historical.evidence import (
    merge_historical_evidence,
)


@pytest.fixture
def contextual():
    return {
        "artist_id": 1,
        "context_entity_id": 10,
        "context_label": "Historical Movement",
        "context_type": "cultural_movement",
        "evidence_level": "moderate",
        "matched_years": [1925, 1926],
        "statement_ids": ["Q1$contextual"],
    }


@pytest.fixture
def direct():
    return {
        "artist_id": 1,
        "context_entity_id": 10,
        "context_wikidata_id": "Q100",
        "context_label": "Historical Movement",
        "context_type": "cultural_movement",
        "relationship_type": "documented_movement_association",
        "reference_quality": "source_identified",
        "independently_verified": False,
        "statement_evidence": {
            "wikidata_statement_id": "Q1$direct",
        },
    }


def test_empty_evidence():
    assert merge_historical_evidence([], []) == []


def test_contextual_only(contextual):
    result = merge_historical_evidence([contextual], [])

    assert len(result) == 1

    record = result[0]

    assert record["has_contextual_evidence"] is True
    assert record["has_direct_evidence"] is False
    assert record["strongest_contextual_level"] == "moderate"
    assert record["matched_years"] == [1925, 1926]


def test_direct_only(direct):
    result = merge_historical_evidence([], [direct])

    assert len(result) == 1

    record = result[0]

    assert record["has_direct_evidence"] is True
    assert record["has_contextual_evidence"] is False
    assert record["strongest_contextual_level"] is None
    assert record["context_wikidata_id"] == "Q100"


def test_combined_evidence(contextual, direct):
    result = merge_historical_evidence(
        [contextual], [direct]
    )

    assert len(result) == 1

    record = result[0]

    assert record["has_direct_evidence"] is True
    assert record["has_contextual_evidence"] is True
    assert record["unique_statement_count"] == 2


def test_original_provenance_preserved(contextual, direct):
    record = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert record["contextual_evidence"] == [contextual]
    assert record["direct_evidence"] == [direct]


def test_strongest_contextual_level(contextual):
    stronger = dict(contextual, evidence_level="strong")
    weaker = dict(contextual, evidence_level="contextual")

    record = merge_historical_evidence(
        [contextual, stronger, weaker], []
    )[0]

    assert record["strongest_contextual_level"] == "strong"


def test_duplicate_statements_consolidated(contextual, direct):
    record = merge_historical_evidence(
        [contextual, contextual],
        [direct, direct],
    )[0]

    assert record["unique_statement_count"] == 2
    assert len(record["statement_ids"]) == 2
    assert len(record["direct_relationship_types"]) == 1
    assert len(record["reference_qualities"]) == 1


def test_duplicate_years_consolidated(contextual):
    second = dict(
        contextual,
        matched_years=[1926, 1927],
    )

    record = merge_historical_evidence(
        [contextual, second], []
    )[0]

    assert record["matched_years"] == [1925, 1926, 1927]


def test_distinct_artists_remain_separate(direct):
    second = dict(direct, artist_id=2)

    result = merge_historical_evidence(
        [], [direct, second]
    )

    assert len(result) == 2
    assert [r["artist_id"] for r in result] == [1, 2]


def test_distinct_contexts_remain_separate(direct):
    second = dict(direct, context_entity_id=20)

    result = merge_historical_evidence(
        [], [direct, second]
    )

    assert len(result) == 2


def test_distinct_context_types_remain_separate(direct):
    second = dict(direct, context_type="historical_period")

    result = merge_historical_evidence(
        [], [direct, second]
    )

    assert len(result) == 2


def test_reference_qualities_preserved(direct):
    second = dict(direct, reference_quality="import_only")

    record = merge_historical_evidence(
        [], [direct, second]
    )[0]

    assert record["reference_qualities"] == [
        "import_only",
        "source_identified",
    ]


def test_no_unsupported_causal_inference(contextual, direct):
    record = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert record["causal_influence_established"] is False
    assert record["direct_evidence"][0][
        "independently_verified"
    ] is False


def test_shared_statement_across_evidence_types(
    contextual, direct
):
    contextual["statement_ids"] = ["Q1$direct"]

    record = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert record["unique_statement_count"] == 1


def test_input_order_independence(contextual):
    stronger = dict(contextual, evidence_level="strong")

    first = merge_historical_evidence(
        [contextual, stronger], []
    )[0]

    second = merge_historical_evidence(
        [stronger, contextual], []
    )[0]

    for field in (
        "strongest_contextual_level",
        "matched_years",
        "statement_ids",
        "unique_statement_count",
    ):
        assert first[field] == second[field]

from data_pipeline.historical.evidence import (
    calculate_historical_evidence_weight,
)


@pytest.mark.parametrize(
    "level,expected",
    [
        ("strong", 0.75),
        ("moderate", 0.45),
        ("contextual", 0.15),
        (None, 0.0),
        ("unknown", 0.0),
    ],
)
def test_contextual_evidence_weight(contextual, level, expected):
    connection = {
        "strongest_contextual_level": level,
        "direct_evidence": [],
    }

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    "quality,expected",
    [
        ("source_identified", 0.60),
        ("import_only", 0.25),
        ("other_reference", 0.10),
        ("unreferenced", 0.10),
        ("unknown", 0.0),
    ],
)
def test_direct_evidence_weight(direct, quality, expected):
    direct["reference_quality"] = quality

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(expected)


def test_verified_evidence_weight(direct):
    direct["independently_verified"] = True

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == 1.0


def test_repeated_evidence_does_not_inflate_weight(direct):
    single = merge_historical_evidence(
        [], [direct]
    )[0]

    repeated = merge_historical_evidence(
        [], [direct] * 100
    )[0]

    assert calculate_historical_evidence_weight(
        single
    ) == calculate_historical_evidence_weight(repeated)


def test_combined_evidence_uses_maximum(contextual, direct):
    connection = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(0.60)


def test_stronger_contextual_evidence(contextual, direct):
    contextual["evidence_level"] = "strong"

    connection = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(0.75)


def test_rejected_direct_evidence(direct):
    direct["review_status"] = "rejected"

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == 0.0


def test_rejected_verified_evidence(direct):
    direct["review_status"] = "rejected"
    direct["independently_verified"] = True

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == 0.0


def test_rejected_direct_preserves_contextual(contextual, direct):
    direct["review_status"] = "rejected"

    connection = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(0.45)


def test_empty_connection_weight():
    assert calculate_historical_evidence_weight({}) == 0.0


def test_questionable_evidence_excluded(direct):
    direct["review_status"] = "questionable"

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == 0.0


def test_questionable_preserves_contextual(contextual, direct):
    direct["review_status"] = "questionable"

    connection = merge_historical_evidence(
        [contextual], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == pytest.approx(0.45)


def test_questionable_overrides_verified_flag(direct):
    direct["review_status"] = "questionable"
    direct["independently_verified"] = True

    connection = merge_historical_evidence(
        [], [direct]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == 0.0
