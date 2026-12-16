import numpy as np
import pytest

from ml.thematic_search import ThematicSearchIndex


def build_index():
    vectors = {
        1: [1.0, 0.0],
        2: [0.8, 0.6],
        3: [0.6, 0.8],
        4: [0.0, 1.0],
    }

    return ThematicSearchIndex({
        rid: {
            "song_embedding": vector,
            "section_embeddings": [vector],
        }
        for rid, vector in vectors.items()
    })


def test_pagination_preserves_ranking():
    index = build_index()
    query = np.array([1.0, 0.0])

    complete = index.search_vector(query, limit=4)

    first = index.search_vector(
        query, limit=2, offset=0
    )

    second = index.search_vector(
        query, limit=2, offset=2
    )

    assert first + second == complete


def test_no_overlapping_pages():
    index = build_index()

    first = index.search_vector(
        [1, 0], limit=2, offset=0
    )

    second = index.search_vector(
        [1, 0], limit=2, offset=2
    )

    assert not (
        {r["recording_id"] for r in first}
        & {r["recording_id"] for r in second}
    )


def test_offset_beyond_corpus():
    index = build_index()

    assert index.search_vector(
        [1, 0], offset=100
    ) == []


@pytest.mark.parametrize("offset", [-1, True, 1.5])
def test_invalid_offset(offset):
    with pytest.raises(ValueError):
        build_index().search_vector(
            [1, 0], offset=offset
        )
