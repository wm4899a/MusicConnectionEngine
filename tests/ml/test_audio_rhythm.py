import librosa
import numpy as np
import pytest
import soundfile as sf

from ml.audio_rhythm import extract_rhythm_features


def test_known_tempo(tmp_path):
    sr = 22050
    duration = 20

    audio = librosa.clicks(
        times=np.arange(0.5, duration, 0.5),
        sr=sr,
        length=sr * duration,
    )

    path = tmp_path / "120_bpm.wav"
    sf.write(path, audio, sr)

    result = extract_rhythm_features(path)

    assert result["duration"] == pytest.approx(20)
    assert result["bpm"] == pytest.approx(120, abs=5)
    assert result["beat_count"] >= 30
    assert result["beat_consistency"] > 0.90
    assert result["onset_rate"] > 0


def test_silent_recording(tmp_path):
    sr = 22050

    path = tmp_path / "silence.wav"
    sf.write(path, np.zeros(sr * 5), sr)

    result = extract_rhythm_features(path)

    assert result["bpm"] is None
    assert result["beat_count"] == 0
    assert result["beat_consistency"] is None
    assert result["onset_rate"] == 0


def test_full_recording_duration(tmp_path):
    sr = 22050
    duration = 30

    audio = librosa.clicks(
        times=np.arange(0.5, duration, 0.5),
        sr=sr,
        length=sr * duration,
    )

    path = tmp_path / "full_recording.wav"
    sf.write(path, audio, sr)

    result = extract_rhythm_features(path)

    assert result["duration"] == pytest.approx(30)
