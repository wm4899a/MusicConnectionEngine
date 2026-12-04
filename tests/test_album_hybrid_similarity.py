import pytest

from ml.album_hybrid_similarity import (
    AlbumSimilarityEngine,
    expand_features,
)


@pytest.fixture
def engine():
    return AlbumSimilarityEngine(
        albums={
            1: "Reference Album",
            2: "Identical Features",
            3: "Related Genre",
            4: "Unrelated Album",
            5: "Missing Metadata",
            6: "Genre Only",
        },
        genres={
            1: {10},
            2: {10},
            3: {11},
            4: {99},
            6: {10},
        },
        instruments={
            1: {20},
            2: {20},
            3: {21},
            4: {99},
        },
        genre_parents={
            10: {100},
            11: {100},
        },
        instrument_parents={
            20: {200},
            21: {200},
        },
        artists={
            1: {1},
            2: {1},
            3: {2},
            4: {3},
            6: {4},
        },
    )


def test_parent_expansion():
    assert expand_features(
        {10}, {10: {100}}
    ) == {
        10: 1.0,
        100: 0.35,
    }


def test_direct_feature_priority():
    result = expand_features(
        {10, 100}, {10: {100}}
    )

    assert result[100] == 1.0


def test_identical_album_features(engine):
    results = engine.recommend(1)

    assert results[0]["album_id"] == 2
    assert results[0]["similarity"] == pytest.approx(1)


def test_self_exclusion(engine):
    assert all(
        row["album_id"] != 1
        for row in engine.recommend(1)
    )


def test_hierarchical_similarity(engine):
    result = next(
        row
        for row in engine.recommend(1)
        if row["album_id"] == 3
    )

    assert result["similarity"] > 0
    assert result["hierarchical_genre_overlap"] == [100]
    assert result["hierarchical_instrument_overlap"] == [200]


def test_unrelated_albums_excluded(engine):
    ids = {
        row["album_id"]
        for row in engine.recommend(1)
    }

    assert 4 not in ids
    assert 5 not in ids


def test_different_artist(engine):
    ids = {
        row["album_id"]
        for row in engine.recommend(
            1, different_artist=True
        )
    }

    assert 2 not in ids
    assert 3 in ids


def test_missing_query_metadata(engine):
    assert engine.recommend(5) == []


def test_missing_candidate_instrument_metadata(engine):
    result = next(
        row
        for row in engine.recommend(1)
        if row["album_id"] == 6
    )

    assert result["similarity"] == pytest.approx(0.70)
    assert not result["candidate_has_instruments"]


def test_single_modality_query(engine):
    result = engine.recommend(6)[0]

    assert result["similarity"] == pytest.approx(1)


def test_explanations(engine):
    result = engine.recommend(1)[0]

    assert result["shared_genres"] == [10]
    assert result["shared_instruments"] == [20]


def test_result_limit(engine):
    assert len(engine.recommend(1, limit=1)) == 1


def test_unknown_album(engine):
    with pytest.raises(ValueError):
        engine.recommend(999)


def test_invalid_limit(engine):
    with pytest.raises(ValueError):
        engine.recommend(1, limit=0)