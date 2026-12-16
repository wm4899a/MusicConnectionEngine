import numpy as np
import pytest
import soundfile as sf

from ml.audio_harmony import (
    MAJOR_PROFILE,
    MINOR_PROFILE,
    estimate_key,
    extract_harmony_features,
)


@pytest.mark.parametrize(
    "profile,shift,expected_key,expected_mode",
    [
        (MAJOR_PROFILE, 0, "C", "major"),
        (MAJOR_PROFILE, 7, "G", "major"),
        (MINOR_PROFILE, 9, "A", "minor"),
        (MINOR_PROFILE, 2, "D", "minor"),
    ],
)
def test_known_key_profile(
    profile, shift, expected_key, expected_mode
):
    key, mode, score, margin = estimate_key(
        np.roll(profile, shift)
    )

    assert key == expected_key
    assert mode == expected_mode
    assert score == pytest.approx(1.0)
    assert margin > 0


def test_unknown_key():
    assert estimate_key(np.zeros(12)) == (
        None, None, None, None
    )


def test_harmonic_audio(tmp_path):
    sr = 22050
    t = np.arange(sr * 10) / sr

    audio = sum(
        0.2 * np.sin(2 * np.pi * frequency * t)
        for frequency in (261.63, 329.63, 392.00)
    )

    path = tmp_path / "chord.wav"
    sf.write(path, audio, sr)

    result = extract_harmony_features(path)

    assert result["duration"] == pytest.approx(10)
    assert result["chroma_mean"].shape == (12,)
    assert result["chroma_std"].shape == (12,)

    assert np.isfinite(result["chroma_mean"]).all()

    assert result["pitch_class_distribution"].sum() == (
        pytest.approx(1.0)
    )

    assert result["harmonic_energy_fraction"] > 0.8

    assert (
        result["harmonic_energy_fraction"]
        + result["percussive_energy_fraction"]
    ) == pytest.approx(1.0)


def test_silent_audio(tmp_path):
    sr = 22050

    path = tmp_path / "silence.wav"
    sf.write(path, np.zeros(sr * 5), sr)

    result = extract_harmony_features(path)

    assert result["key"] is None
    assert result["mode"] is None
    assert result["harmonic_entropy"] is None
    assert result["harmonic_energy_fraction"] is None
