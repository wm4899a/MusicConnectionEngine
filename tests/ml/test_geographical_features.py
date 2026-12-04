import numpy as np
import pytest

from ml.geographical_features import (
    AlbumGeographicalEvidence,
)


@pytest.fixture
def engine():
    return AlbumGeographicalEvidence(
        album_ids=[1, 2, 3, 4, 5],
        album_artists={
            1: {10, 20, 30},
            2: {40, 50},
            3: {60},
            4: {70},
        },
        countries={
            10: "NG",
            20: " ng ",
            30: "GB",
            40: "GB",
            50: "US",
            60: "BR",
            70: "",
        },
    )


def test_country_normalization(engine):
    assert engine.index.features[1] == {"NG", "GB"}


def test_duplicate_country_not_inflated(engine):
    assert engine.index.counts[0] == 2


def test_geographical_similarity(engine):
    result = engine.compare(1, 2)

    assert result["similarity"] == pytest.approx(1 / 3)
    assert result["shared"] == ["GB"]
    assert result["union_count"] == 3


def test_disjoint_geography(engine):
    result = engine.compare(1, 3)

    assert result["available"]
    assert result["similarity"] == 0


@pytest.mark.parametrize("album_id", [4, 5])
def test_missing_geography(engine, album_id):
    result = engine.compare(1, album_id)

    assert result["similarity"] is None
    assert not result["available"]


def test_geographical_provenance(engine):
    result = engine.compare(1, 2)

    assert result["shared_countries"] == [{
        "country_code": "GB",
        "left_artist_ids": [30],
        "right_artist_ids": [40],
        "similarity_contribution": pytest.approx(1 / 3),
    }]


def test_explanation_reconstructs_similarity(engine):
    result = engine.compare(1, 2)

    assert sum(
        row["similarity_contribution"]
        for row in result["shared_countries"]
    ) == pytest.approx(result["similarity"])


def test_no_unsupported_inference(engine):
    result = engine.compare(1, 2)

    assert result["recording_location_established"] is False
    assert result["cultural_similarity_established"] is False


def test_symmetric_vectorized_scores(engine):
    scores = np.stack([
        engine.scores(album_id)
        for album_id in engine.album_ids
    ])

    np.testing.assert_allclose(
        scores,
        scores.T,
        equal_nan=True,
    )

    finite = scores[np.isfinite(scores)]

    assert (finite >= 0).all()
    assert (finite <= 1).all()


def test_vectorized_pairwise_equivalence(engine):
    for left_id in engine.album_ids:
        scores = engine.scores(left_id)

        for position, right_id in enumerate(
            engine.album_ids
        ):
            expected = engine.compare(
                left_id, right_id
            )["similarity"]

            if expected is None:
                assert np.isnan(scores[position])
            else:
                assert scores[position] == pytest.approx(
                    expected
                )


def test_empty_geographical_evidence():
    engine = AlbumGeographicalEvidence(
        [1, 2], {}, {}
    )

    assert np.isnan(engine.scores(1)).all()
