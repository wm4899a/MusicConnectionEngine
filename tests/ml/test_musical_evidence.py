import numpy as np
import pytest

from ml.musical_evidence import AlbumMusicalEvidence


@pytest.fixture
def engine():
    return AlbumMusicalEvidence(
        album_ids=[1, 2, 3, 4],
        credits=[
            (1, 10, "producer"),
            (1, 10, "producer"),
            (1, 20, "instrument"),
            (1, 40, "primary recording artist"),
            (1, 50, "photography"),
            (2, 10, "arranger"),
            (2, 30, "vocal"),
            (2, 40, "primary recording artist"),
            (2, 50, "photography"),
            (3, 60, "instrument"),
        ],
        works=[
            (1, 100),
            (1, 100),
            (1, 200),
            (2, 100),
            (2, 300),
            (3, 400),
        ],
    )


def test_personnel_similarity(engine):
    result = engine.compare(1, 2)["personnel"]

    assert result["similarity"] == pytest.approx(1 / 3)
    assert result["shared"] == [10]
    assert result["union_count"] == 3


def test_roles_preserved(engine):
    shared = engine.compare(
        1, 2
    )["personnel"]["shared_personnel"]

    assert shared == [{
        "artist_id": 10,
        "left_roles": ["producer"],
        "right_roles": ["arranger"],
    }]


def test_duplicate_credits_do_not_inflate_similarity(engine):
    assert engine.personnel.counts[0] == 2


def test_non_scoring_roles_excluded(engine):
    assert 40 not in engine.personnel.vocabulary
    assert 50 not in engine.personnel.vocabulary


def test_shared_work_similarity(engine):
    result = engine.compare(1, 2)["works"]

    assert result["similarity"] == pytest.approx(1 / 3)
    assert result["shared"] == [100]
    assert result["left_count"] == 2


def test_disjoint_evidence(engine):
    result = engine.compare(1, 3)

    assert result["personnel"]["available"]
    assert result["personnel"]["similarity"] == 0
    assert result["works"]["similarity"] == 0


def test_missing_evidence(engine):
    result = engine.compare(1, 4)

    assert result["personnel"]["similarity"] is None
    assert result["works"]["similarity"] is None

    assert np.isnan(engine.personnel.scores(1)[3])
    assert np.isnan(engine.works.scores(1)[3])


@pytest.mark.parametrize(
    "dimension",
    ["personnel", "works"],
)
def test_vectorized_scores_match_pairwise(engine, dimension):
    index = getattr(engine, dimension)

    for left_id in engine.album_ids:
        scores = index.scores(left_id)

        for position, right_id in enumerate(engine.album_ids):
            expected = index.compare(
                left_id, right_id
            )["similarity"]

            if expected is None:
                assert np.isnan(scores[position])
            else:
                assert scores[position] == pytest.approx(
                    expected
                )


@pytest.mark.parametrize(
    "dimension",
    ["personnel", "works"],
)
def test_symmetric_scores(engine, dimension):
    index = getattr(engine, dimension)

    scores = np.stack([
        index.scores(album_id)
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


def test_empty_evidence():
    engine = AlbumMusicalEvidence(
        [1, 2], [], []
    )

    assert np.isnan(engine.personnel.scores(1)).all()
    assert np.isnan(engine.works.scores(1)).all()
