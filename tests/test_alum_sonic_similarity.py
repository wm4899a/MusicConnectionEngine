import numpy as np
import pytest

from collections import Counter

from ml.album_hybrid_similarity import (
    AlbumSimilarityEngine,
)

from ml.album_sonic_similarity import (
    SonicAlbumEngine,
    build_audio_matrix,
    calculate_scales,
    calculate_audio_similarity,
)

from data_pipeline.runners.import_recording_audio_features import (
    parse_numeric,
    parse_record,
    FIELDS,
)


def profile(bpm, coverage=1.0):
    return {
        "total_recordings": 10,
        "bpm_recordings": int(10 * coverage),
        "coverage": coverage,
        "features": (
            bpm, 1.0, 3.0, 0.5, 4.0, 0.6
        ),
    }


@pytest.fixture
def engine():
    baseline = AlbumSimilarityEngine(
        albums={
            1: "Reference",
            2: "Identical",
            3: "Different tempo",
            4: "Insufficient coverage",
            5: "No metadata",
        },
        genres={
            1: {10},
            2: {10},
            3: {10},
        },
        instruments={},
        genre_parents={},
        instrument_parents={},
        artists={
            1: {1},
            2: {1},
            3: {2},
        },
    )

    return SonicAlbumEngine(
        baseline,
        {
            1: profile(120),
            2: profile(120),
            3: profile(180),
            4: profile(120, 0.2),
        },
    )


def test_identical_audio():
    matrix = np.array([
        [120.0, 1.0],
        [120.0, 1.0],
        [180.0, 2.0],
    ])

    scales = calculate_scales(matrix)

    scores = calculate_audio_similarity(
        matrix, 0, scales
    )

    assert scores[1] == pytest.approx(1)
    assert scores[2] < scores[1]


def test_missing_audio():
    matrix = np.array([
        [120.0],
        [np.nan],
    ])

    scores = calculate_audio_similarity(
        matrix, 0, np.ones(1)
    )

    assert scores[1] == 0


def test_missing_query_audio():
    matrix = np.array([
        [np.nan],
        [120.0],
    ])

    assert not calculate_audio_similarity(
        matrix, 0, np.ones(1)
    ).any()


def test_partial_features():
    matrix = np.array([
        [120.0, 1.0],
        [120.0, np.nan],
    ])

    scores = calculate_audio_similarity(
        matrix, 0, np.ones(2)
    )

    assert scores[1] == pytest.approx(0.5)


def test_constant_features():
    scales = calculate_scales(
        np.array([[120.0], [120.0]])
    )

    assert scales[0] > 0


def test_low_coverage_excluded():
    matrix = build_audio_matrix(
        [1], {1: profile(120, 0.2)}
    )

    assert np.isnan(matrix).all()


def test_coverage_boundary():
    matrix = build_audio_matrix(
        [1], {1: profile(120, 0.5)}
    )

    assert matrix[0, 0] == 120


def test_hybrid_ranking(engine):
    results = engine.recommend(1)

    assert results[0]["album_id"] == 2
    assert results[0]["similarity"] == pytest.approx(1)

    assert results[1]["album_id"] == 3
    assert results[1]["similarity"] < 1


def test_different_artist(engine):
    result = engine.recommend(
        1, different_artist=True
    )

    assert result[0]["album_id"] == 3


def test_unknown_album(engine):
    with pytest.raises(ValueError):
        engine.recommend(999)


def test_no_metadata(engine):
    assert engine.recommend(5) == []


def test_explanation(engine):
    result = engine.recommend(1)[0]

    assert "median_bpm" in result["audio_features_compared"]
    assert result["median_bpm"] == 120


@pytest.mark.parametrize(
    "value",
    ["", "nan", "inf", "-inf", "invalid", None],
)
def test_invalid_numeric(value):
    assert parse_numeric(value) is None


def test_valid_numeric():
    assert parse_numeric("12.5") == 12.5


def test_record_parsing():
    row = {field: "" for field in FIELDS}

    row.update({
        "recording_id": "1",
        "musicbrainz_id":
            "12345678-1234-1234-1234-123456789012",
        "bpm": "120.5",
        "key_key": "C",
        "key_scale": "Major",
    })

    result = parse_record(row, Counter())

    assert result[0] == 1
    assert result[1 + FIELDS.index("bpm")] == 120.5
    assert result[1 + FIELDS.index("key_scale")] == "major"