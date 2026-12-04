import numpy as np
import pytest

from data_pipeline.runners.generate_lyrical_semantics import (
    validate_profile,
)


@pytest.fixture
def profile():

    song = np.zeros(384, dtype=np.float32)
    song[0] = 1

    return {
        "song_embedding": song,
        "section_embeddings": np.stack([song, song]),
        "section_token_counts": np.array([20, 30]),
        "section_count": 2,
    }


def test_valid_profile(profile):

    song, sections, counts = validate_profile(profile)

    assert len(song) == 384
    assert len(sections) == 2
    assert counts == [20, 30]


def test_invalid_dimensions(profile):

    profile["song_embedding"] = np.ones(10)

    with pytest.raises(ValueError):
        validate_profile(profile)


def test_nonfinite_embedding(profile):

    profile["song_embedding"][0] = np.nan

    with pytest.raises(ValueError):
        validate_profile(profile)


def test_unnormalized_embedding(profile):

    profile["song_embedding"] *= 2

    with pytest.raises(ValueError):
        validate_profile(profile)


def test_invalid_section_shape(profile):

    profile["section_count"] = 3

    with pytest.raises(ValueError):
        validate_profile(profile)


@pytest.mark.parametrize("counts", [
    [0, 30],
    [-1, 30],
    [257, 30],
    [20],
    [20.5, 30],
])
def test_invalid_token_counts(profile, counts):

    profile["section_token_counts"] = np.array(counts)

    with pytest.raises(ValueError):
        validate_profile(profile)
