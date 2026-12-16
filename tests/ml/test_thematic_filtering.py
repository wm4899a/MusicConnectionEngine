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


def test_filtering_before_pagination():
    results = build_index().search_vector(
        [1, 0],
        limit=1,
        allowed_recording_ids={3, 4},
    )

    assert results[0]["recording_id"] == 3


def test_filtered_second_page():
    results = build_index().search_vector(
        [1, 0],
        limit=1,
        offset=1,
        allowed_recording_ids={3, 4},
    )

    assert results[0]["recording_id"] == 4


def test_empty_filter():
    assert build_index().search_vector(
        [1, 0],
        allowed_recording_ids=set(),
    ) == []


def test_unknown_recording_filter():
    assert build_index().search_vector(
        [1, 0],
        allowed_recording_ids={999},
    ) == []


def test_unfiltered_search_preserved():
    index = build_index()

    assert index.search_vector(
        [1, 0]
    ) == index.search_vector(
        [1, 0],
        allowed_recording_ids=None,
    )
