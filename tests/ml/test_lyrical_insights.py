import numpy as np
import pytest

from ml.lyrical_insights import rank_concepts


def test_concept_ranking():

    results = rank_concepts(
        song=[1, 0],
        sections=[[1, 0], [0, 1]],
        queries=[
            [1, 0],
            [0, 1],
        ],
        concept_ids=["friendship", "resistance"],
    )

    assert results[0]["concept_id"] == "friendship"
    assert results[0]["section_index"] == 0
    assert results[1]["section_index"] == 1


def test_section_specific_concept():

    results = rank_concepts(
        song=[1, 0],
        sections=[[1, 0], [0, 1]],
        queries=[[0, 1]],
        concept_ids=["resistance"],
    )

    assert results[0]["song_similarity"] == 0
    assert results[0]["section_similarity"] == 1


def test_suggestions_not_verified_interpretations():

    results = rank_concepts(
        song=[1, 0],
        sections=[[1, 0]],
        queries=[[1, 0]],
        concept_ids=["friendship"],
    )

    assert results[0]["status"] == "suggestion"


@pytest.mark.parametrize("song", [
    [2, 0],
    [float("nan"), 0],
    [0, 0],
])
def test_invalid_song_vector(song):

    with pytest.raises(ValueError):
        rank_concepts(
            song=song,
            sections=[[1, 0]],
            queries=[[1, 0]],
            concept_ids=["friendship"],
        )


def test_dimension_mismatch():

    with pytest.raises(ValueError):
        rank_concepts(
            song=[1, 0],
            sections=[[1, 0, 0]],
            queries=[[1, 0]],
            concept_ids=["friendship"],
        )


def test_duplicate_concepts():

    with pytest.raises(ValueError):
        rank_concepts(
            song=[1, 0],
            sections=[[1, 0]],
            queries=[[1, 0], [0, 1]],
            concept_ids=["friendship", "friendship"],
        )
