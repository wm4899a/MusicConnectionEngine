import pytest

from ml.historical_features import (
    build_historical_feature_matrix,
)
from ml.historical_similarity import (
    calculate_historical_similarity,
)


def make_features(records, artist_ids=(1, 2)):
    connections = []

    for artist_id, context_id, level in records:

        connections.append({
            "artist_id": artist_id,
            "context_entity_id": context_id,
            "context_label": f"Context {context_id}",
            "strongest_contextual_level": level,
            "direct_evidence": [],
        })

    return build_historical_feature_matrix(
        artist_ids, connections
    )


@pytest.mark.parametrize(
    "level_a,level_b,expected",
    [
        ("strong", "strong", 0.75),
        ("strong", "moderate", 0.45),
        ("strong", "contextual", 0.15),
        ("moderate", "moderate", 0.45),
        ("moderate", "contextual", 0.15),
        ("contextual", "contextual", 0.15),
    ],
)
def test_single_shared_context(level_a, level_b, expected):
    features = make_features([
        (1, 10, level_a),
        (2, 10, level_b),
    ])

    assert calculate_historical_similarity(
        features, 1, 2
    ) == pytest.approx(expected)


def test_disjoint_contexts():
    features = make_features([
        (1, 10, "strong"),
        (2, 20, "strong"),
    ])

    assert calculate_historical_similarity(
        features, 1, 2
    ) == 0.0


def test_missing_evidence():
    features = make_features([
        (1, 10, "strong"),
    ])

    assert calculate_historical_similarity(
        features, 1, 2
    ) is None


def test_both_artists_missing_evidence():
    features = make_features([])

    assert calculate_historical_similarity(
        features, 1, 2
    ) is None


def test_unknown_artist():
    features = make_features([
        (1, 10, "strong"),
    ])

    assert calculate_historical_similarity(
        features, 1, 99
    ) is None


def test_similarity_symmetry():
    features = make_features([
        (1, 10, "strong"),
        (1, 20, "moderate"),
        (2, 10, "contextual"),
    ])

    forward = calculate_historical_similarity(
        features, 1, 2
    )

    reverse = calculate_historical_similarity(
        features, 2, 1
    )

    assert forward == pytest.approx(reverse)


def test_multiple_shared_contexts():
    features = make_features([
        (1, 10, "strong"),
        (1, 20, "moderate"),
        (2, 10, "moderate"),
        (2, 20, "contextual"),
    ])

    expected = (
        (0.75 * 0.45) + (0.45 * 0.15)
    ) / (0.75 + 0.45)

    assert calculate_historical_similarity(
        features, 1, 2
    ) == pytest.approx(expected)


def test_unshared_context_reduces_similarity():
    shared = make_features([
        (1, 10, "strong"),
        (2, 10, "strong"),
    ])

    expanded = make_features([
        (1, 10, "strong"),
        (2, 10, "strong"),
        (2, 20, "moderate"),
    ])

    assert calculate_historical_similarity(
        expanded, 1, 2
    ) < calculate_historical_similarity(
        shared, 1, 2
    )


def test_duplicate_evidence_does_not_inflate_similarity():
    records = [
        (1, 10, "strong"),
        (2, 10, "moderate"),
    ]

    original = make_features(records)
    repeated = make_features(records * 100)

    assert calculate_historical_similarity(
        original, 1, 2
    ) == pytest.approx(
        calculate_historical_similarity(repeated, 1, 2)
    )


def test_self_similarity_preserves_evidence_strength():
    features = make_features([
        (1, 10, "contextual"),
    ])

    assert calculate_historical_similarity(
        features, 1, 1
    ) == pytest.approx(0.15)


def test_verified_evidence_reaches_upper_bound():
    connections = [
        {
            "artist_id": artist_id,
            "context_entity_id": 10,
            "context_label": "Context 10",
            "strongest_contextual_level": None,
            "direct_evidence": [
                {"independently_verified": True}
            ],
        }
        for artist_id in (1, 2)
    ]

    features = build_historical_feature_matrix(
        [1, 2], connections
    )

    assert calculate_historical_similarity(
        features, 1, 2
    ) == pytest.approx(1.0)


from ml.historical_similarity import (
    get_historical_recommendations,
)


@pytest.fixture
def recommendation_features():
    return make_features(
        [
            (1, 10, "strong"),
            (2, 10, "moderate"),
            (3, 10, "contextual"),
            (4, 20, "strong"),
            (5, 10, "strong"),
        ],
        artist_ids=(1, 2, 3, 4, 5, 6),
    )


def test_recommendation_ranking(recommendation_features):
    result = get_historical_recommendations(
        recommendation_features, 1
    )

    assert [r["artist_id"] for r in result] == [
        5, 2, 3
    ]

    assert [
        r["historical_similarity"] for r in result
    ] == pytest.approx([0.75, 0.45, 0.15])


def test_recommendation_limit(recommendation_features):
    result = get_historical_recommendations(
        recommendation_features, 1, top_n=2
    )

    assert len(result) == 2
    assert [r["artist_id"] for r in result] == [5, 2]


def test_recommendation_excludes_self(recommendation_features):
    result = get_historical_recommendations(
        recommendation_features, 1
    )

    assert all(r["artist_id"] != 1 for r in result)


def test_disjoint_artist_excluded(recommendation_features):
    result = get_historical_recommendations(
        recommendation_features, 1
    )

    assert all(r["artist_id"] != 4 for r in result)


def test_missing_evidence_artist_excluded(
    recommendation_features,
):
    result = get_historical_recommendations(
        recommendation_features, 1
    )

    assert all(r["artist_id"] != 6 for r in result)


def test_minimum_score(recommendation_features):
    result = get_historical_recommendations(
        recommendation_features,
        1,
        min_score=0.40,
    )

    assert [r["artist_id"] for r in result] == [5, 2]


def test_high_threshold_returns_empty(
    recommendation_features,
):
    assert get_historical_recommendations(
        recommendation_features,
        1,
        min_score=0.90,
    ) == []


def test_unknown_source_artist(recommendation_features):
    assert get_historical_recommendations(
        recommendation_features, 99
    ) == []


def test_source_missing_evidence(recommendation_features):
    assert get_historical_recommendations(
        recommendation_features, 6
    ) == []


def test_no_shared_contexts(recommendation_features):
    assert get_historical_recommendations(
        recommendation_features, 4
    ) == []


def test_deterministic_tie_order():
    features = make_features(
        [
            (1, 10, "strong"),
            (3, 10, "moderate"),
            (2, 10, "moderate"),
        ],
        artist_ids=(3, 2, 1),
    )

    result = get_historical_recommendations(
        features, 1
    )

    assert [r["artist_id"] for r in result] == [2, 3]


def test_pairwise_score_consistency(
    recommendation_features,
):
    result = get_historical_recommendations(
        recommendation_features, 1
    )

    for record in result:

        expected = calculate_historical_similarity(
            recommendation_features,
            1,
            record["artist_id"],
        )

        assert record["historical_similarity"] == (
            pytest.approx(expected)
        )


@pytest.mark.parametrize("top_n", [0, -1])
def test_invalid_top_n(recommendation_features, top_n):
    with pytest.raises(ValueError):
        get_historical_recommendations(
            recommendation_features,
            1,
            top_n=top_n,
        )


@pytest.mark.parametrize("min_score", [-0.1, 1.1])
def test_invalid_threshold(
    recommendation_features, min_score
):
    with pytest.raises(ValueError):
        get_historical_recommendations(
            recommendation_features,
            1,
            min_score=min_score,
        )


def test_empty_feature_matrix():
    features = make_features([])

    assert get_historical_recommendations(
        features, 1
    ) == []


from ml.historical_similarity import (
    explain_historical_similarity,
)


def test_explanation_single_context():
    features = make_features([
        (1, 10, "strong"),
        (2, 10, "moderate"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert result["available"] is True
    assert result["shared_context_count"] == 1
    assert result["historical_similarity"] == (
        pytest.approx(0.45)
    )

    context = result["shared_contexts"][0]

    assert context["context_entity_id"] == 10
    assert context["artist_a_weight"] == (
        pytest.approx(0.75)
    )
    assert context["artist_b_weight"] == (
        pytest.approx(0.45)
    )
    assert context["similarity_contribution"] == (
        pytest.approx(0.45)
    )


def test_explanation_contributions_reconcile():
    features = make_features([
        (1, 10, "strong"),
        (1, 20, "moderate"),
        (2, 10, "moderate"),
        (2, 20, "contextual"),
        (2, 30, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    total = sum(
        context["similarity_contribution"]
        for context in result["shared_contexts"]
    )

    assert total == pytest.approx(
        result["historical_similarity"]
    )


def test_explanation_missing_evidence():
    features = make_features([
        (1, 10, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert result["available"] is False
    assert result["historical_similarity"] is None
    assert result["shared_contexts"] == []


def test_explanation_disjoint_contexts():
    features = make_features([
        (1, 10, "strong"),
        (2, 20, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert result["available"] is True
    assert result["historical_similarity"] == 0.0
    assert result["shared_contexts"] == []
    assert result["shared_context_count"] == 0


def test_explanation_context_label():
    features = make_features([
        (1, 10, "strong"),
        (2, 10, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert result["shared_contexts"][0][
        "context_label"
    ] == "Context 10"


def test_explanation_contribution_order():
    features = make_features([
        (1, 10, "contextual"),
        (2, 10, "contextual"),
        (1, 20, "strong"),
        (2, 20, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert [
        context["context_entity_id"]
        for context in result["shared_contexts"]
    ] == [20, 10]


def test_explanation_no_causal_inference():
    features = make_features([
        (1, 10, "strong"),
        (2, 10, "strong"),
    ])

    result = explain_historical_similarity(
        features, 1, 2
    )

    assert result["causal_influence_established"] is False
