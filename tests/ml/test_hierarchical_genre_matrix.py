import pandas as pd

from ml.feature_engineering import (
    build_hierarchical_genre_matrix
)


def test_inferred_parent_creates_connection():
    baseline = pd.DataFrame(
        {
            "progressive rock": [1, 0],
            "rock": [0, 1]
        },
        index=[21, 98]
    )

    relationships = pd.DataFrame(
        {
            "subgenre": ["progressive rock"],
            "parent_genre": ["rock"]
        }
    )

    hierarchical = build_hierarchical_genre_matrix(
        baseline,
        relationships
    )

    assert hierarchical.loc[21, "rock"] == 0.5
    assert hierarchical.loc[98, "rock"] == 1.0

def test_multiple_subgenres_do_not_accumulate_parent_weight():
    baseline = pd.DataFrame(
        {
            "progressive rock": [1, 0],
            "psychedelic rock": [1, 0],
            "rock": [0, 1]
        },
        index=[279, 98]
    )

    relationships = pd.DataFrame(
        {
            "subgenre": [
                "progressive rock",
                "psychedelic rock"
            ],
            "parent_genre": [
                "rock",
                "rock"
            ]
        }
    )

    hierarchical = build_hierarchical_genre_matrix(
        baseline,
        relationships
    )

    assert hierarchical.loc[279, "rock"] == 0.5
    assert hierarchical.loc[98, "rock"] == 1.0

def test_multilevel_hierarchy_uses_decaying_weights():
    baseline = pd.DataFrame(
        {"hard bop": [1]},
        index=[21]
    )

    relationships = pd.DataFrame({
        "subgenre": ["hard bop", "bebop"],
        "parent_genre": ["bebop", "jazz"],
    })

    result = build_hierarchical_genre_matrix(
        baseline,
        relationships
    )

    assert result.loc[21, "hard bop"] == 1.0
    assert result.loc[21, "bebop"] == 0.5
    assert result.loc[21, "jazz"] == 0.25


def test_hierarchy_is_independent_of_relationship_order():
    baseline = pd.DataFrame(
        {"hard bop": [1]},
        index=[21]
    )

    relationships = pd.DataFrame({
        "subgenre": ["hard bop", "bebop"],
        "parent_genre": ["bebop", "jazz"],
    })

    forward = build_hierarchical_genre_matrix(
        baseline,
        relationships
    )

    reverse = build_hierarchical_genre_matrix(
        baseline,
        relationships.iloc[::-1]
    )

    pd.testing.assert_frame_equal(
        forward.sort_index(axis=1),
        reverse.sort_index(axis=1)
    )

def test_direct_influence_adds_weighted_feature():
    from ml.feature_engineering import build_influenced_genre_matrix

    baseline = pd.DataFrame({
        "acid jazz": [1, 0],
        "funk": [0, 1],
    })

    influences = pd.DataFrame({
        "source_genre": ["acid jazz"],
        "influenced_by": ["funk"],
    })

    result = build_influenced_genre_matrix(
        baseline,
        influences,
        influence_weight=0.25,
    )

    assert result.loc[0, "acid jazz"] == 1.0
    assert result.loc[0, "funk"] == 0.25
    assert result.loc[1, "funk"] == 1.0
    assert result.loc[1, "acid jazz"] == 0.0


def test_influence_does_not_propagate_recursively():
    from ml.feature_engineering import build_influenced_genre_matrix

    baseline = pd.DataFrame({
        "heavy metal": [1],
        "hard rock": [0],
        "blues rock": [0],
    })

    influences = pd.DataFrame({
        "source_genre": ["heavy metal", "hard rock"],
        "influenced_by": ["hard rock", "blues rock"],
    })

    result = build_influenced_genre_matrix(
        baseline,
        influences,
    )

    assert result.loc[0, "hard rock"] == 0.25
    assert result.loc[0, "blues rock"] == 0.0

def test_combined_model_preserves_strongest_weight():
    from ml.feature_engineering import build_combined_genre_matrix

    baseline = pd.DataFrame({"acid jazz": [1]})

    relationships = pd.DataFrame({
        "subgenre": ["acid jazz"],
        "parent_genre": ["jazz"],
    })

    influences = pd.DataFrame({
        "source_genre": ["acid jazz", "acid jazz"],
        "influenced_by": ["jazz", "funk"],
    })

    result = build_combined_genre_matrix(
        baseline,
        relationships,
        influences,
    )

    assert result.loc[0, "acid jazz"] == 1.0
    assert result.loc[0, "jazz"] == 0.5
    assert result.loc[0, "funk"] == 0.25
    assert not result.isna().any().any()


def test_combined_model_keeps_propagation_independent():
    from ml.feature_engineering import build_combined_genre_matrix

    baseline = pd.DataFrame({"hard bop": [1]})

    relationships = pd.DataFrame({
        "subgenre": ["hard bop", "blues rock"],
        "parent_genre": ["jazz", "rock"],
    })

    influences = pd.DataFrame({
        "source_genre": ["jazz", "hard bop"],
        "influenced_by": ["blues", "blues rock"],
    })

    result = build_combined_genre_matrix(
        baseline,
        relationships,
        influences,
    )

    assert result.loc[0, "hard bop"] == 1.0
    assert result.loc[0, "jazz"] == 0.5
    assert result.loc[0, "blues rock"] == 0.25

    assert "blues" not in result.columns
    assert "rock" not in result.columns

def test_specificity_weights_favor_rare_genres():
    from ml.feature_engineering import (
        apply_genre_specificity_weights,
    )

    baseline = pd.DataFrame({
        "rock": [1, 1, 1, 1],
        "progressive rock": [1, 0, 0, 0],
    })

    weighted = apply_genre_specificity_weights(baseline)

    assert weighted.loc[0, "progressive rock"] > weighted.loc[0, "rock"]
    assert weighted.loc[1, "progressive rock"] == 0.0


def test_zero_specificity_strength_preserves_features():
    from ml.feature_engineering import (
        apply_genre_specificity_weights,
    )

    baseline = pd.DataFrame({
        "jazz": [1.0, 0.5],
        "bebop": [0.0, 1.0],
    })

    weighted = apply_genre_specificity_weights(
        baseline,
        strength=0.0,
    )

    pd.testing.assert_frame_equal(weighted, baseline)


def test_specificity_preserves_relative_genre_weights():
    from ml.feature_engineering import (
        apply_genre_specificity_weights,
    )

    baseline = pd.DataFrame({
        "jazz": [1.0, 0.5, 0.25],
    })

    weighted = apply_genre_specificity_weights(baseline)

    assert weighted.loc[0, "jazz"] == 2 * weighted.loc[1, "jazz"]
    assert weighted.loc[1, "jazz"] == 2 * weighted.loc[2, "jazz"]
