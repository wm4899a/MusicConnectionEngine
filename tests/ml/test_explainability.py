import pandas as pd

from ml.explainability import explain_album_similarity


def test_explain_album_similarity():
    baseline = pd.DataFrame(
        {
            "psychedelic": [1, 1],
            "progressive rock": [1, 0],
            "rock": [0, 1]
        },
        index=[21, 175]
    )

    hierarchical = baseline.astype(float).copy()
    hierarchical.loc[21, "rock"] = 0.5

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=hierarchical
    )

    assert len(explanations) == 2

    assert explanations[0]["genre"] == "psychedelic"
    assert explanations[0]["connection_type"] == "direct"
    assert explanations[0]["contribution"] == 1.0

    assert explanations[1]["genre"] == "rock"
    assert explanations[1]["connection_type"] == "hierarchical"
    assert explanations[1]["contribution"] == 0.5

def test_explain_hierarchical_genre_source():
    baseline = pd.DataFrame(
        {
            "progressive rock": [1, 0],
            "rock": [0, 1]
        },
        index=[21, 175]
    )

    relationships = pd.DataFrame({
        "subgenre": ["progressive rock"],
        "parent_genre": ["rock"]
    })

    hierarchical = baseline.astype(float).copy()
    hierarchical.loc[21, "rock"] = 0.5

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=hierarchical,
        relationships=relationships
    )

    assert len(explanations) == 1

    rock = explanations[0]

    assert rock["genre"] == "rock"
    assert rock["connection_type"] == "hierarchical"

    assert rock["album_a_source"] == {
        "source_type": "inferred",
        "source_genres": ["progressive rock"]
    }

    assert rock["album_b_source"] == {
        "source_type": "direct",
        "source_genres": ["rock"]
    }

    assert rock["contribution"] == 0.5

def test_explain_multilevel_genre_source():
    from ml.feature_engineering import (
        build_hierarchical_genre_matrix,
    )

    baseline = pd.DataFrame({
        "hard bop": [1, 0],
        "jazz": [0, 1],
    }, index=[21, 175])

    relationships = pd.DataFrame({
        "subgenre": ["hard bop", "bebop"],
        "parent_genre": ["bebop", "jazz"],
    })

    hierarchical = build_hierarchical_genre_matrix(
        baseline,
        relationships,
    )

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=hierarchical,
        relationships=relationships,
    )

    assert len(explanations) == 1

    jazz = explanations[0]

    assert jazz["genre"] == "jazz"
    assert jazz["connection_type"] == "hierarchical"

    assert jazz["album_a_source"] == {
        "source_type": "inferred",
        "source_genres": ["hard bop"],
    }

    assert jazz["weight_a"] == 0.25
    assert jazz["contribution"] == 0.25

def test_cosine_contributions_equal_similarity():
    import pytest
    from sklearn.metrics.pairwise import cosine_similarity

    baseline = pd.DataFrame({
        "progressive rock": [1, 0],
        "psychedelic": [1, 1],
        "rock": [0, 1],
    }, index=[21, 175])

    hierarchical = baseline.astype(float).copy()
    hierarchical.loc[21, "rock"] = 0.5

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=hierarchical,
    )

    expected = cosine_similarity(hierarchical)[0, 1]

    actual = sum(
        item["cosine_contribution"]
        for item in explanations
    )

    assert actual == pytest.approx(expected)

def test_explain_musical_influence():
    from ml.feature_engineering import (
        build_influenced_genre_matrix,
    )

    baseline = pd.DataFrame({
        "acid jazz": [1, 0],
        "funk": [0, 1],
    }, index=[21, 175])

    influences = pd.DataFrame({
        "source_genre": ["acid jazz"],
        "influenced_by": ["funk"],
    })

    enriched = build_influenced_genre_matrix(
        baseline,
        influences,
    )

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=enriched,
        influences=influences,
    )

    assert len(explanations) == 1

    funk = explanations[0]

    assert funk["genre"] == "funk"
    assert funk["connection_type"] == "influence"

    assert funk["album_a_source"] == {
        "source_type": "influence",
        "source_genres": ["acid jazz"],
    }

    assert funk["album_b_source"] == {
        "source_type": "direct",
        "source_genres": ["funk"],
    }

    assert funk["weight_a"] == 0.25
    assert funk["contribution"] == 0.25

def test_explanation_prefers_stronger_relationship():
    from ml.feature_engineering import (
        build_combined_genre_matrix,
    )

    baseline = pd.DataFrame({
        "acid jazz": [1, 0],
        "jazz": [0, 1],
    }, index=[21, 175])

    relationships = pd.DataFrame({
        "subgenre": ["acid jazz"],
        "parent_genre": ["jazz"],
    })

    influences = pd.DataFrame({
        "source_genre": ["acid jazz"],
        "influenced_by": ["jazz"],
    })

    combined = build_combined_genre_matrix(
        baseline,
        relationships,
        influences,
    )

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=combined,
        relationships=relationships,
        influences=influences,
    )

    assert len(explanations) == 1

    jazz = explanations[0]

    assert jazz["weight_a"] == 0.5
    assert jazz["connection_type"] == "hierarchical"
    assert jazz["album_a_source"] == {
        "source_type": "inferred",
        "source_genres": ["acid jazz"],
    }

def test_explain_specificity_weighted_similarity():
    import pytest
    from sklearn.metrics.pairwise import cosine_similarity

    from ml.feature_engineering import (
        build_hierarchical_genre_matrix,
        apply_genre_specificity_weights,
    )

    baseline = pd.DataFrame({
        "hard bop": [1, 0, 0],
        "jazz": [0, 1, 1],
        "instrumental": [1, 1, 0],
    }, index=[21, 175, 300])

    relationships = pd.DataFrame({
        "subgenre": ["hard bop"],
        "parent_genre": ["jazz"],
    })

    hierarchical = build_hierarchical_genre_matrix(
        baseline,
        relationships,
    )

    weighted = apply_genre_specificity_weights(
        hierarchical,
        strength=0.5,
    )

    explanations = explain_album_similarity(
        album_a_id=21,
        album_b_id=175,
        baseline_matrix=baseline,
        hierarchical_matrix=weighted,
        relationships=relationships,
        unweighted_matrix=hierarchical,
    )

    expected = cosine_similarity(weighted)[0, 1]

    actual = sum(
        item["cosine_contribution"]
        for item in explanations
    )

    assert actual == pytest.approx(expected)

    jazz = next(
        item for item in explanations
        if item["genre"] == "jazz"
    )

    assert jazz["connection_type"] == "hierarchical"

    assert jazz["album_a_source"] == {
        "source_type": "inferred",
        "source_genres": ["hard bop"],
    }

    assert jazz["original_weight_a"] == pytest.approx(0.5)
    assert jazz["original_weight_b"] == pytest.approx(1.0)

    instrumental = next(
        item for item in explanations
        if item["genre"] == "instrumental"
    )

    assert instrumental["specificity_multiplier"] > 1.0

    for item in explanations:
        multiplier = item["specificity_multiplier"]

        assert item["weight_a"] == pytest.approx(
            item["original_weight_a"] * multiplier
        )

        assert item["weight_b"] == pytest.approx(
            item["original_weight_b"] * multiplier
        )
