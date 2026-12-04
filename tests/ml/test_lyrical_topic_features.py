import numpy as np
import pytest

from ml.lyrical_topic_features import (
    build_topic_vector,
    LyricalTopicModel,
)


def test_topic_vector_alignment():

    vector = build_topic_vector(
        {"2": 0.5, "0": 0.3},
        [0, 1, 2],
    )

    np.testing.assert_allclose(
        vector,
        [0.3, 0.0, 0.5],
    )


def test_cosine_similarity():

    model = LyricalTopicModel([
        (1, {"0": 0.5}),
        (2, {"0": 0.2}),
        (3, {"1": 0.8}),
    ], [0, 1])

    assert model.compare(1, 2) == pytest.approx(1)
    assert model.compare(1, 3) == pytest.approx(0)


def test_duplicate_annotations_collapsed():

    model = LyricalTopicModel([
        (1, {"0": 0.5}),
        (1, {"0": 0.5}),
    ], [0, 1])

    assert model.recording_ids == [1]


def test_conflicting_annotations_excluded():

    model = LyricalTopicModel([
        (1, {"0": 0.5}),
        (1, {"1": 0.5}),
        (2, {"0": 0.5}),
    ], [0, 1])

    assert model.recording_ids == [2]
    assert model.conflicting_recordings == {1}


@pytest.mark.parametrize("payload", [
    {},
    {"0": -0.1},
    {"0": float("nan")},
    {"0": 0},
    {"99": 0.5},
])
def test_invalid_topic_payload(payload):

    model = LyricalTopicModel([
        (1, payload),
    ], [0, 1])

    assert model.recording_ids == []
    assert model.invalid_recordings == {1}


def test_missing_evidence():

    model = LyricalTopicModel([
        (1, {"0": 0.5}),
    ], [0, 1])

    assert model.compare(1, 99) is None
    assert model.recommend(99) == []
    assert model.explain(1, 99) is None


def test_explanation_contributions():

    model = LyricalTopicModel([
        (1, {"0": 0.4, "1": 0.3}),
        (2, {"0": 0.3, "1": 0.4}),
    ], [0, 1])

    explanation = model.explain(1, 2)

    total = sum(
        row["contribution"]
        for row in explanation["shared_topics"]
    )

    assert total == pytest.approx(
        explanation["similarity"]
    )


def test_recommendations_exclude_source_and_break_ties():

    model = LyricalTopicModel([
        (3, {"0": 0.5}),
        (1, {"0": 0.5}),
        (2, {"0": 0.5}),
        (4, {"1": 0.5}),
    ], [0, 1])

    results = model.recommend(1)

    assert [
        row["recording_id"]
        for row in results
    ] == [2, 3]
