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