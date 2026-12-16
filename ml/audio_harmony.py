"""Full-recording harmonic and tonal feature extraction."""

import librosa
import numpy as np


PITCH_CLASSES = (
    "C", "C#", "D", "D#", "E", "F",
    "F#", "G", "G#", "A", "A#", "B",
)

MAJOR_PROFILE = np.array([
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
    2.52, 5.19, 2.39, 3.66, 2.29, 2.88,
])

MINOR_PROFILE = np.array([
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
    2.54, 4.75, 3.98, 2.69, 3.34, 3.17,
])


def estimate_key(chroma):
    """Estimate key using pitch-class profile correlation."""

    chroma = np.asarray(chroma, dtype=float)

    if chroma.shape != (12,):
        raise ValueError("Expected 12 pitch classes.")

    if not np.isfinite(chroma).all() or (chroma < 0).any():
        raise ValueError("Invalid chroma distribution.")

    if np.std(chroma) < 1e-8:
        return None, None, None, None

    candidates = []

    for mode, profile in (
        ("major", MAJOR_PROFILE),
        ("minor", MINOR_PROFILE),
    ):
        for index, pitch in enumerate(PITCH_CLASSES):
            score = float(np.corrcoef(
                chroma,
                np.roll(profile, index),
            )[0, 1])

            candidates.append((score, pitch, mode))

    candidates.sort(reverse=True)

    score, key, mode = candidates[0]
    margin = score - candidates[1][0]

    return key, mode, score, margin


def extract_harmony_features(audio_path, sr=22050):
    """Extract harmonic characteristics from an entire recording."""

    y, sr = librosa.load(
        audio_path,
        sr=sr,
        mono=True,
        duration=None,
    )

    if y.size == 0:
        raise ValueError("Audio recording is empty.")

    harmonic, percussive = librosa.effects.hpss(y)

    harmonic_energy = float(np.sum(harmonic ** 2))
    percussive_energy = float(np.sum(percussive ** 2))

    total_energy = harmonic_energy + percussive_energy

    if harmonic_energy > 1e-8:
        chroma = librosa.feature.chroma_stft(
            y=harmonic,
            sr=sr,
        )
    else:
        chroma = np.zeros((12, 1))

    chroma_mean = np.mean(chroma, axis=1)
    chroma_std = np.std(chroma, axis=1)

    total = chroma_mean.sum()

    distribution = (
        chroma_mean / total
        if total > 0
        else np.zeros(12)
    )

    key, mode, score, margin = estimate_key(distribution)

    positive = distribution[distribution > 0]

    entropy = (
        float(-np.sum(positive * np.log2(positive)) / np.log2(12))
        if positive.size
        else None
    )

    return {
        "duration": len(y) / sr,
        "sample_rate": sr,
        "key": key,
        "mode": mode,
        "key_profile_correlation": score,
        "key_score_margin": margin,
        "chroma_mean": chroma_mean,
        "chroma_std": chroma_std,
        "pitch_class_distribution": distribution,
        "harmonic_entropy": entropy,
        "harmonic_energy_fraction": (
            harmonic_energy / total_energy
            if total_energy > 0 else None
        ),
        "percussive_energy_fraction": (
            percussive_energy / total_energy
            if total_energy > 0 else None
        ),
    }
