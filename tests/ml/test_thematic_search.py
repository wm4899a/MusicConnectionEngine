import numpy as np
import pytest

from types import SimpleNamespace

from ml.thematic_search import ThematicSearchIndex


@pytest.fixture
def index():

    return ThematicSearchIndex({
        10: {
            "song_embedding": [1, 0],
            "section_embeddings": [
                [1, 0], [0, 1],
            ],
        },
        20: {
            "song_embedding": [0.6, 0.8],
            "section_embeddings": [
                [0, 1], [1, 0],
            ],
        },
        30: {
            "song_embedding": [-1, 0],
            "section_embeddings": [
                [-1, 0],
            ],
        },
    })


def test_relevant_song_ranked_first(index):

    results = index.search_vector([1, 0])

    assert results[0]["recording_id"] == 10


def test_weighted_score_reconstruction(index):

    results = index.search_vector([1, 0])

    for row in results:
        assert row["ranking_score"] == pytest.approx(
            0.6 * row["song_similarity"]
            + 0.4 * row["best_section_similarity"]
        )


def test_best_section_index(index):

    results = index.search_vector([1, 0])

    row = next(
        row for row in results
        if row["recording_id"] == 20
    )

    assert row["best_section_index"] == 1
    assert row["best_section_similarity"] == pytest.approx(1)


def test_section_only_search(index):

    results = index.search_vector(
        [0, 1], song_weight=0
    )

    assert results[0]["recording_id"] == 10
    assert results[0]["ranking_score"] == pytest.approx(1)


def test_song_only_search(index):

    results = index.search_vector(
        [0, 1], song_weight=1
    )

    assert results[0]["recording_id"] == 20


def test_negative_similarity_preserved(index):

    results = index.search_vector([1, 0])

    assert results[-1]["recording_id"] == 30
    assert results[-1]["ranking_score"] == pytest.approx(-1)


def test_result_limit(index):

    assert len(index.search_vector(
        [1, 0], limit=1
    )) == 1


def test_recording_section_boundaries(index):

    assert index.offsets.tolist() == [0, 2, 4, 5]

    assert index.section_matrix.shape == (5, 2)


@pytest.mark.parametrize("weight", [
    -1, 1.1, np.nan, np.inf
])
def test_invalid_weight(index, weight):

    with pytest.raises(ValueError):
        index.search_vector(
            [1, 0], song_weight=weight
        )


@pytest.mark.parametrize("query", [
    [0, 0],
    [1, 1],
    [np.nan, 0],
    [np.inf, 0],
    [1, 0, 0],
])
def test_invalid_query_vector(index, query):

    with pytest.raises(ValueError):
        index.search_vector(query)


@pytest.mark.parametrize("limit", [
    0, -1, 1.5, True
])
def test_invalid_limit(index, limit):

    with pytest.raises(ValueError):
        index.search_vector(
            [1, 0], limit=limit
        )


def test_empty_corpus():

    with pytest.raises(ValueError):
        ThematicSearchIndex({})


def test_invalid_profile():

    with pytest.raises(ValueError):
        ThematicSearchIndex({
            10: {
                "song_embedding": [1, 0],
                "section_embeddings": [[0, 0]],
            },
        })


def test_query_encoded_once(index):

    calls = []

    def encode(texts):
        calls.append(texts)
        return np.array([[1, 0]])

    processor = SimpleNamespace(
        model=SimpleNamespace(max_seq_length=512),
        token_count=lambda *args, **kwargs: 10,
        _encode=encode,
    )

    results = index.search(
        "Songs about belonging",
        processor,
    )

    assert calls == [
        ["query: Songs about belonging"]
    ]

    assert len(results) == 3


def test_oversized_query_rejected(index):

    processor = SimpleNamespace(
        model=SimpleNamespace(max_seq_length=512),
        token_count=lambda *args, **kwargs: 600,
    )

    with pytest.raises(ValueError):
        index.search(
            "Oversized query", processor
        )
