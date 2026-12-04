import pytest
import numpy as np

from scipy.sparse import isspmatrix_csr

from ml.historical_features import (
    build_historical_feature_matrix,
)


def make_connection(
    artist_id=1,
    context_id=10,
    level="moderate",
):
    return {
        "artist_id": artist_id,
        "context_entity_id": context_id,
        "context_label": f"Context {context_id}",
        "strongest_contextual_level": level,
        "direct_evidence": [],
    }


def test_sparse_matrix_format():
    result = build_historical_feature_matrix(
        [1], [make_connection()]
    )

    assert isspmatrix_csr(result["matrix"])


def test_matrix_dimensions():
    result = build_historical_feature_matrix(
        [1, 2, 3],
        [
            make_connection(1, 10),
            make_connection(2, 20),
        ],
    )

    assert result["matrix"].shape == (3, 2)
    assert result["matrix"].nnz == 2


def test_deterministic_artist_index():
    result = build_historical_feature_matrix(
        [3, 1, 2, 1], []
    )

    assert result["artist_ids"] == [1, 2, 3]
    assert result["artist_index"] == {
        1: 0, 2: 1, 3: 2
    }


def test_deterministic_context_index():
    result = build_historical_feature_matrix(
        [1],
        [
            make_connection(1, 30),
            make_connection(1, 10),
            make_connection(1, 20),
        ],
    )

    assert result["context_ids"] == [10, 20, 30]
    assert result["context_index"] == {
        10: 0, 20: 1, 30: 2
    }


@pytest.mark.parametrize(
    "level,expected",
    [
        ("strong", 0.75),
        ("moderate", 0.45),
        ("contextual", 0.15),
    ],
)
def test_evidence_weights_preserved(level, expected):
    result = build_historical_feature_matrix(
        [1], [make_connection(level=level)]
    )

    assert result["matrix"][0, 0] == pytest.approx(
        expected
    )


def test_duplicate_context_uses_maximum():
    result = build_historical_feature_matrix(
        [1],
        [
            make_connection(level="contextual"),
            make_connection(level="strong"),
            make_connection(level="moderate"),
        ],
    )

    assert result["matrix"].nnz == 1
    assert result["matrix"][0, 0] == pytest.approx(0.75)


def test_repeated_connections_do_not_inflate_weight():
    connection = make_connection()

    result = build_historical_feature_matrix(
        [1], [connection] * 100
    )

    assert result["matrix"].nnz == 1
    assert result["matrix"][0, 0] == pytest.approx(0.45)


def test_missing_evidence_availability():
    result = build_historical_feature_matrix(
        [1, 2, 3],
        [make_connection(2)],
    )

    assert result["available"].tolist() == [
        False, True, False
    ]


def test_unknown_artist_excluded():
    result = build_historical_feature_matrix(
        [1],
        [make_connection(99)],
    )

    assert result["matrix"].shape == (1, 0)
    assert result["matrix"].nnz == 0


def test_zero_weight_excluded():
    result = build_historical_feature_matrix(
        [1],
        [make_connection(level=None)],
    )

    assert result["matrix"].shape == (1, 0)
    assert not result["available"][0]


def test_empty_artist_population():
    result = build_historical_feature_matrix([], [])

    assert result["matrix"].shape == (0, 0)
    assert result["available"].size == 0


def test_empty_connections():
    result = build_historical_feature_matrix(
        [1, 2], []
    )

    assert result["matrix"].shape == (2, 0)
    assert result["available"].tolist() == [
        False, False
    ]


def test_context_labels_preserved():
    result = build_historical_feature_matrix(
        [1], [make_connection()]
    )

    assert result["context_labels"] == {
        10: "Context 10"
    }


def test_direct_evidence_weight():
    connection = make_connection(level=None)

    connection["direct_evidence"] = [
        {
            "reference_quality": "source_identified",
            "independently_verified": False,
        }
    ]

    result = build_historical_feature_matrix(
        [1], [connection]
    )

    assert result["matrix"][0, 0] == pytest.approx(0.60)


def test_input_order_independence():
    connections = [
        make_connection(1, 10, "strong"),
        make_connection(2, 20, "moderate"),
        make_connection(1, 20, "contextual"),
    ]

    first = build_historical_feature_matrix(
        [1, 2], connections
    )

    second = build_historical_feature_matrix(
        [2, 1], list(reversed(connections))
    )

    np.testing.assert_array_equal(
        first["matrix"].toarray(),
        second["matrix"].toarray(),
    )


from ml.historical_features import (
    apply_historical_specificity_weights,
)


@pytest.fixture
def specificity_features():
    return build_historical_feature_matrix(
        [1, 2, 3, 4, 5],
        [
            make_connection(1, 10, "strong"),
            make_connection(2, 10, "strong"),
            make_connection(3, 10, "strong"),
            make_connection(1, 20, "strong"),
        ],
    )


def test_common_context_receives_lower_weight(
    specificity_features,
):
    result = apply_historical_specificity_weights(
        specificity_features
    )

    assert (
        result["context_specificity"][10]
        < result["context_specificity"][20]
    )


def test_rarest_context_retains_weight(
    specificity_features,
):
    result = apply_historical_specificity_weights(
        specificity_features
    )

    assert result["context_specificity"][20] == (
        pytest.approx(1.0)
    )


def test_zero_strength_preserves_features(
    specificity_features,
):
    result = apply_historical_specificity_weights(
        specificity_features, strength=0
    )

    np.testing.assert_allclose(
        result["matrix"].toarray(),
        specificity_features["matrix"].toarray(),
    )


def test_partial_specificity_strength(
    specificity_features,
):
    partial = apply_historical_specificity_weights(
        specificity_features, strength=0.5
    )

    full = apply_historical_specificity_weights(
        specificity_features, strength=1.0
    )

    assert (
        full["context_specificity"][10]
        < partial["context_specificity"][10]
        < 1.0
    )


def test_specificity_preserves_availability(
    specificity_features,
):
    result = apply_historical_specificity_weights(
        specificity_features
    )

    np.testing.assert_array_equal(
        result["available"],
        specificity_features["available"],
    )

    assert result["matrix"].nnz == (
        specificity_features["matrix"].nnz
    )


def test_original_features_not_modified(
    specificity_features,
):
    original = specificity_features["matrix"].copy()

    apply_historical_specificity_weights(
        specificity_features
    )

    np.testing.assert_array_equal(
        original.toarray(),
        specificity_features["matrix"].toarray(),
    )


def test_specificity_preserves_sparse_format(
    specificity_features,
):
    result = apply_historical_specificity_weights(
        specificity_features
    )

    assert isspmatrix_csr(result["matrix"])


def test_empty_specificity_features():
    features = build_historical_feature_matrix(
        [1, 2], []
    )

    result = apply_historical_specificity_weights(
        features
    )

    assert result["matrix"].shape == (2, 0)
    assert result["context_specificity"] == {}


@pytest.mark.parametrize("strength", [-0.1, 1.1])
def test_invalid_specificity_strength(
    specificity_features, strength
):
    with pytest.raises(ValueError):
        apply_historical_specificity_weights(
            specificity_features, strength=strength
        )


def test_missing_artists_do_not_distort_specificity():
    connections = [
        make_connection(1, 10),
        make_connection(2, 10),
        make_connection(1, 20),
    ]

    small = build_historical_feature_matrix(
        [1, 2], connections
    )

    large = build_historical_feature_matrix(
        list(range(1, 1001)), connections
    )

    assert (
        apply_historical_specificity_weights(small)[
            "context_specificity"
        ]
        ==
        apply_historical_specificity_weights(large)[
            "context_specificity"
        ]
    )
