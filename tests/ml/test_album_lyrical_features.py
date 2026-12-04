import numpy as np
import pytest

from ml.lyrical_topic_features import LyricalTopicModel
from ml.album_lyrical_features import AlbumLyricalModel


@pytest.fixture
def recording_model():

    return LyricalTopicModel([
        (1, {"0": 1.0}),
        (2, {"0": 1.0}),
        (3, {"1": 1.0}),
        (4, {"1": 1.0}),
    ], [0, 1])


def test_coverage_and_duplicate_recordings(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {10: [1, 1, 2, 99]},
        min_recordings=2,
    )

    profile = model.profiles[10]

    assert profile["total_recordings"] == 3
    assert profile["annotated_recordings"] == 2
    assert profile["coverage"] == pytest.approx(2 / 3)


def test_insufficient_evidence(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {10: [1, 99, 100]},
    )

    assert 10 in model.profiles
    assert 10 not in model.eligible_albums
    assert model.compare(10, 10) is None
    assert model.recommend(10) == []


def test_album_without_evidence(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {10: [99, 100]},
    )

    assert 10 not in model.profiles


def test_topic_aggregation(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {10: [1, 3]},
        min_recordings=2,
    )

    profile = model.profiles[10]

    np.testing.assert_allclose(
        profile["mean_topics"],
        [0.5, 0.5],
    )

    np.testing.assert_allclose(
        profile["maximum_topics"],
        [1.0, 1.0],
    )


def test_entropy_and_cohesion(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {
            10: [1, 2],
            20: [1, 3],
            30: [1],
        },
        min_recordings=1,
    )

    assert model.profiles[10][
        "topic_entropy"
    ] == pytest.approx(0)

    assert model.profiles[10][
        "cohesion"
    ] == pytest.approx(1)

    assert model.profiles[20][
        "topic_entropy"
    ] == pytest.approx(1)

    assert model.profiles[20][
        "cohesion"
    ] == pytest.approx(0)

    assert model.profiles[30]["cohesion"] is None


def test_album_comparison(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {
            10: [1, 2],
            20: [3, 4],
            30: [1, 3],
        },
        min_recordings=2,
    )

    assert model.compare(10, 20) == pytest.approx(0)

    assert model.compare(
        10, 30
    ) == pytest.approx(1 / np.sqrt(2))

    assert model.recommend(10)[0]["album_id"] == 30


def test_explanation(recording_model):

    model = AlbumLyricalModel(
        recording_model,
        {
            10: [1, 3],
            20: [2, 4],
        },
        min_recordings=2,
    )

    explanation = model.explain(10, 20)

    assert sum(
        row["contribution"]
        for row in explanation["shared_topics"]
    ) == pytest.approx(explanation["similarity"])

    assert explanation["left_coverage"] == 1
    assert explanation["left_recordings"] == [1, 3]


@pytest.mark.parametrize("options", [
    {"min_recordings": 0},
    {"min_coverage": -0.1},
    {"min_coverage": 1.1},
])
def test_invalid_configuration(recording_model, options):

    with pytest.raises(ValueError):
        AlbumLyricalModel(
            recording_model,
            {},
            **options,
        )
