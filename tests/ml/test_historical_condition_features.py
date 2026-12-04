from graphlib import CycleError

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from ml.historical_condition_features import (
    get_condition_distances,
    build_context_projections,
    build_historical_condition_features,
)


def ontology():
    return {
        "labels": {
            "segregation": "Racial segregation",
            "discrimination": "Discrimination",
            "inequality": "Inequality",
            "conflict": "Armed conflict",
        },
        "parents": {
            "segregation": {"discrimination"},
            "discrimination": {"inequality"},
        },
        "assignments": {
            10: {"segregation"},
            20: {"segregation"},
            30: {"conflict"},
        },
    }


def features():
    return {
        "artist_ids": [1, 2, 3, 4, 5],
        "context_ids": [10, 20, 30],
        "matrix": csr_matrix([
            [0.8, 0.0, 0.0],
            [0.0, 0.6, 0.0],
            [0.0, 0.0, 0.9],
            [0.0, 0.0, 0.0],
            [0.8, 0.6, 0.0],
        ]),
    }


def test_shortest_distances():
    distances = get_condition_distances(
        "segregation",
        ontology()["parents"],
    )

    assert distances == {
        "segregation": 0,
        "discrimination": 1,
        "inequality": 2,
    }


def test_hierarchical_decay():
    result = build_context_projections(
        ontology(), decay=0.5
    )

    assert result[10] == {
        "segregation": 1.0,
        "discrimination": 0.5,
        "inequality": 0.25,
    }


def test_distinct_contexts_share_conditions():
    result = build_context_projections(ontology())

    assert result[10] == result[20]


def test_zero_decay():
    result = build_context_projections(
        ontology(), decay=0
    )

    assert result[10] == {"segregation": 1.0}


def test_full_decay():
    result = build_context_projections(
        ontology(), decay=1
    )

    assert all(
        weight == 1
        for weight in result[10].values()
    )


@pytest.mark.parametrize("decay", [-0.1, 1.1, np.nan])
def test_invalid_decay(decay):
    with pytest.raises(ValueError):
        build_context_projections(ontology(), decay)


def test_reject_cycle():
    data = ontology()

    data["parents"]["inequality"] = {"segregation"}

    with pytest.raises(CycleError):
        build_context_projections(data)


def test_unknown_condition():
    data = ontology()
    data["assignments"][10] = {"missing"}

    with pytest.raises(ValueError, match="Unknown assigned"):
        build_context_projections(data)


def test_shortest_path_not_multiple_paths():
    data = ontology()

    data["parents"]["segregation"].add("inequality")

    result = build_context_projections(data)

    assert result[10]["inequality"] == 0.5


def test_matrix_dimensions():
    result = build_historical_condition_features(
        features(), ontology()
    )

    assert result["matrix"].shape == (5, 4)


def test_evidence_weight_preserved():
    result = build_historical_condition_features(
        features(), ontology()
    )

    column = result["condition_index"]["segregation"]

    assert result["matrix"][0, column] == pytest.approx(0.8)
    assert result["matrix"][1, column] == pytest.approx(0.6)


def test_inherited_evidence_weight():
    result = build_historical_condition_features(
        features(), ontology()
    )

    column = result["condition_index"]["inequality"]

    assert result["matrix"][0, column] == pytest.approx(0.2)


def test_no_duplicate_evidence_inflation():
    result = build_historical_condition_features(
        features(), ontology()
    )

    column = result["condition_index"]["segregation"]

    assert result["matrix"][4, column] == pytest.approx(0.8)


def test_missing_evidence_remains_unavailable():
    result = build_historical_condition_features(
        features(), ontology()
    )

    assert result["available"].tolist() == [
        True, True, True, False, True
    ]


def test_unrelated_conditions_remain_separate():
    result = build_historical_condition_features(
        features(), ontology()
    )

    column = result["condition_index"]["conflict"]

    assert result["matrix"][0, column] == 0
    assert result["matrix"][2, column] == pytest.approx(0.9)


def test_original_features_unchanged():
    original = features()
    before = original["matrix"].copy()

    build_historical_condition_features(
        original, ontology()
    )

    assert (original["matrix"] != before).nnz == 0
