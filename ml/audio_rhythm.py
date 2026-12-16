"""Full-recording tempo and rhythmic feature extraction."""

import librosa
import numpy as np


def extract_rhythm_features(audio_path, sr=22050):
    """Analyze rhythm across an entire audio recording."""

    y, sr = librosa.load(
        audio_path,
        sr=sr,
        mono=True,
        duration=None,
    )

    if y.size == 0:
        raise ValueError("Audio recording is empty.")

    hop_length = 512
    duration = len(y) / sr

    onset_envelope = librosa.onset.onset_strength(
        y=y,
        sr=sr,
        hop_length=hop_length,
    )

    tempo, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_envelope,
        sr=sr,
        hop_length=hop_length,
    )

    beat_times = librosa.frames_to_time(
        beat_frames,
        sr=sr,
        hop_length=hop_length,
    )

    intervals = np.diff(beat_times)

    bpm = None
    beat_consistency = None
    interval_mean = None
    interval_std = None

    if len(intervals) >= 2:
        estimated_bpm = float(
            np.asarray(tempo).reshape(-1)[0]
        )

        if np.isfinite(estimated_bpm) and estimated_bpm > 0:
            bpm = estimated_bpm

        interval_mean = float(np.mean(intervals))
        interval_std = float(np.std(intervals))

        if interval_mean > 0:
            beat_consistency = 1 / (
                1 + interval_std / interval_mean
            )

    onset_frames = librosa.onset.onset_detect(
        onset_envelope=onset_envelope,
        sr=sr,
        hop_length=hop_length,
    )

    return {
        "duration": duration,
        "sample_rate": sr,
        "bpm": bpm,
        "beat_count": len(beat_frames),
        "beat_consistency": beat_consistency,
        "beat_interval_mean": interval_mean,
        "beat_interval_std": interval_std,
        "onset_rate": len(onset_frames) / duration,
        "onset_strength_mean": float(np.mean(onset_envelope)),
        "onset_strength_std": float(np.std(onset_envelope)),
    }
