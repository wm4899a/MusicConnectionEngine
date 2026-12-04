import numpy as np
import pytest

from ml import sonic_similarity


def test_sonic_similarity_properties(monkeypatch):
    """Verify symmetry, bounds, and identical audio features."""

    def fake_features(path):
        value = {
            "first.wav": 1.0,
            "duplicate.wav": 1.0,
            "different.wav": 3.0,
        }[path]

        return {
            "rms_mean": value,
            "spectral_centroid_mean": value * 1000,
            "mfcc_mean": np.full(13, value),
            "mfcc_std": np.full(13, value / 2),
            "onset_rate": value,
            "onset_strength_mean": value / 2,
        }

    monkeypatch.setattr(
        sonic_similarity,
        "extract_audio_features",
        fake_features,
    )

    recordings = {
        "first": "first.wav",
        "duplicate": "duplicate.wav",
        "different": "different.wav",
    }

    names, scores = sonic_similarity.calculate_sonic_similarity(
        recordings
    )

    assert names == ["first", "duplicate", "different"]
    assert scores.shape == (3, 3)

    # Similarity must be symmetric and bounded.
    assert np.allclose(scores, scores.T)
    assert np.all((scores >= 0) & (scores <= 1))

    # Identical features should produce perfect similarity.
    assert np.allclose(np.diag(scores), 1.0)
    assert scores[0, 1] == pytest.approx(1.0)

    # Different features should produce a lower score.
    assert scores[0, 2] < 1.0


def test_sonic_similarity_requires_two_recordings():
    with pytest.raises(ValueError):
        sonic_similarity.calculate_sonic_similarity({
            "only_one": "recording.wav"
        })


def test_fixed_scaler_produces_stable_similarity(monkeypatch):
    """Adding recordings must not change an existing pair's score."""

    def fake_features(path):
        value = {
            "a.wav": 1.0,
            "b.wav": 2.0,
            "c.wav": 4.0,
            "d.wav": 8.0,
        }[path]

        return {
            "rms_mean": value,
            "spectral_centroid_mean": value * 1000,
            "mfcc_mean": np.full(13, value),
            "mfcc_std": np.full(13, value / 2),
            "onset_rate": value,
            "onset_strength_mean": value / 2,
        }

    monkeypatch.setattr(
        sonic_similarity,
        "extract_audio_features",
        fake_features,
    )

    reference = {
        "a": "a.wav",
        "b": "b.wav",
        "c": "c.wav",
        "d": "d.wav",
    }

    scaler = sonic_similarity.fit_reference_scaler(reference)

    _, scores_two = sonic_similarity.calculate_sonic_similarity(
        {"a": "a.wav", "b": "b.wav"},
        scaler=scaler,
    )

    _, scores_three = sonic_similarity.calculate_sonic_similarity(
        {"a": "a.wav", "b": "b.wav", "c": "c.wav"},
        scaler=scaler,
    )

    assert scores_two[0, 1] == pytest.approx(scores_three[0, 1])
    assert scores_two[0, 1] < 1.0
