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