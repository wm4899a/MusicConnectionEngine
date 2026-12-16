import numpy as np

from ml.lyrical_similarity import LyricalSimilarityIndex


def build_index():
    matrix = np.array([
        [1.0, 0.0],
        [1.0, 0.0],
        [0.8, 0.6],
        [0.8, 0.6],
        [0.6, 0.8],
        [0.0, 1.0],
    ])

    return LyricalSimilarityIndex(
        [1, 2, 3, 4, 5, 6],
        matrix,
    )


def test_original_behavior_preserved():
    index = build_index()

    results = index.recommend(1, top_n=3)

    assert [
        row["recording_id"] for row in results
    ] == [2, 3, 4]


def test_distinct_lyrical_recommendations():
    index = build_index()

    groups = {
        1: "reference",
        2: "reference",
        3: "shared",
        4: "shared",
        5: "different",
    }

    results = index.recommend(
        1,
        top_n=3,
        lyric_groups=groups,
    )

    assert [
        row["recording_id"] for row in results
    ] == [3, 5, 6]


def test_missing_groups_remain_independent():
    index = build_index()

    results = index.recommend(
        1,
        top_n=5,
        lyric_groups={},
    )

    assert len(results) == 5


def test_insufficient_distinct_groups():
    index = build_index()

    results = index.recommend(
        1,
        top_n=10,
        lyric_groups={
            rid: "identical"
            for rid in range(1, 7)
        },
    )

    assert results == []
