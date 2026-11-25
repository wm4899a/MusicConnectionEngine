import numpy as np
import pytest
import soundfile as sf

from ml.audio_features import extract_audio_features


def test_extract_audio_features(tmp_path):
    sr = 22050
    time = np.arange(sr) / sr

    # Generate a one-second, 440 Hz sine wave.
    audio = 0.5 * np.sin(2 * np.pi * 440 * time)

    audio_path = tmp_path / "test_audio.wav"
    sf.write(audio_path, audio, sr)

    features = extract_audio_features(audio_path)

    assert features["sample_rate"] == sr
    assert features["duration"] == pytest.approx(1.0)

    assert features["rms_mean"] > 0
    assert features["spectral_centroid_mean"] > 0

    assert features["mfcc_mean"].shape == (13,)
    assert features["mfcc_std"].shape == (13,)

    assert np.all(np.isfinite(features["mfcc_mean"]))
    assert np.all(np.isfinite(features["mfcc_std"]))

    assert np.isfinite(features["onset_rate"])
    assert np.isfinite(features["onset_strength_mean"])

    assert features["onset_rate"] >= 0
    assert features["onset_strength_mean"] >= 0
