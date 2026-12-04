import pytest

from scipy.sparse import csr_matrix

from ml.historical_condition_similarity import (
    ComparativeHistoricalModel,
)


def build_model(decay=0.5):

    features = {
        "artist_ids": [1, 2, 3, 4, 5, 6],
        "context_ids": [10, 20, 30, 40],

        "context_labels": {
            10: "Context A",
            20: "Context B",
            30: "Context C",
            40: "Context D",
        },

        "matrix": csr_matrix([
            [0.8, 0, 0, 0],
            [0, 0.6, 0, 0],
            [0, 0, 0.9, 0],
            [0, 0, 0, 0],
            [0.7, 0, 0, 0],
            [0, 0, 0, 0.5],
        ]),
    }

    ontology = {
        "labels": {
            "segregation": "Segregation",
            "discrimination": "Discrimination",
            "conflict": "Conflict",
        },

        "parents": {
            "segregation": {"discrimination"},
        },

        "assignments": {
            10: {"segregation"},
            20: {"segregation"},
            30: {"conflict"},
            40: {"discrimination"},
        },

        "provenance": [
            {
                "context_entity_id": context,
                "condition_key": condition,
                "source_name": "Test source",
                "source_url": "https://example.org",
            }
            for context, condition in [
                (10, "segregation"),
                (20, "segregation"),
                (30, "conflict"),
                (40, "discrimination"),
            ]
        ],
    }

    return ComparativeHistoricalModel(
        features, ontology, decay
    )


def test_distinct_contexts_can_match():
    result = build_model().compare(1, 2)

    assert result["status"] == "matched"
    assert result["score"] == pytest.approx(0.6)


def test_semantic_similarity_separate_from_evidence():
    result = build_model().compare(1, 2)
    connection = result["connection"]

    assert connection["semantic_similarity"] == 1
    assert connection["evidence_support"] == pytest.approx(0.6)


def test_strongest_condition_selected():
    result = build_model().compare(1, 2)

    assert result["connection"]["condition_key"] == "segregation"


def test_hierarchical_similarity():
    result = build_model().compare(1, 6)

    assert result["score"] == pytest.approx(0.25)
    assert result["connection"]["semantic_similarity"] == 0.5


def test_zero_decay_prevents_inherited_match():
    result = build_model(decay=0).compare(1, 6)

    assert result["score"] == 0


def test_no_ancestor_double_counting():
    result = build_model(decay=1).compare(1, 2)

    assert result["score"] == pytest.approx(0.6)


def test_exact_context_not_comparative():
    result = build_model().compare(1, 5)

    assert result["score"] == 0
    assert result["connection"] is None


def test_unrelated_conditions():
    result = build_model().compare(1, 3)

    assert result["score"] == 0


def test_missing_evidence_is_not_zero_similarity():
    result = build_model().compare(1, 4)

    assert result["score"] is None
    assert result["status"] == "insufficient_evidence"


def test_score_is_symmetric():
    model = build_model()

    assert model.compare(1, 2)["score"] == (
        model.compare(2, 1)["score"]
    )


def test_source_provenance_preserved():
    result = build_model().compare(1, 2)
    connection = result["connection"]

    assert connection["left_sources"][0]["context_entity_id"] == 10
    assert connection["right_sources"][0]["context_entity_id"] == 20


def test_inherited_source_distance():
    result = build_model().compare(1, 6)
    connection = result["connection"]

    assert connection["left_sources"][0]["hierarchical_distance"] == 1
    assert connection["right_sources"][0]["hierarchical_distance"] == 0


def test_no_unsupported_historical_claims():
    connection = build_model().compare(1, 2)["connection"]

    assert not connection["individual_experience_established"]
    assert not connection["causal_influence_established"]
    assert not connection["historical_equivalence_established"]


def test_sparse_candidate_recommendations():
    results = build_model().recommend(1)

    assert [row["artist_id"] for row in results] == [2, 6]


def test_recommendation_limit():
    results = build_model().recommend(1, limit=1)

    assert len(results) == 1


def test_missing_evidence_recommendations():
    assert build_model().recommend(4) == []


def test_reject_self_comparison():
    with pytest.raises(ValueError):
        build_model().compare(1, 1)


def test_invalid_limit():
    with pytest.raises(ValueError):
        build_model().recommend(1, limit=0)
