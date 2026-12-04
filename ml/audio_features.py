import librosa
import numpy as np


def extract_audio_features(audio_path, duration=15, sr=22050):
    """Extract reproducible sonic features from an audio recording."""

    y, sr = librosa.load(audio_path, sr=sr, duration=duration)

    if y.size == 0:
        raise ValueError("Audio recording is empty.")

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    rms = librosa.feature.rms(y=y)
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)
    onset_envelope = librosa.onset.onset_strength(y=y, sr=sr)

    onset_frames = librosa.onset.onset_detect(
        onset_envelope=onset_envelope,
        sr=sr,
        units="frames",
    )

    duration_seconds = librosa.get_duration(y=y, sr=sr)

    return {
        "duration": librosa.get_duration(y=y, sr=sr),
        "sample_rate": sr,
        "rms_mean": float(np.mean(rms)),
        "spectral_centroid_mean": float(np.mean(centroid)),
        "mfcc_mean": np.mean(mfcc, axis=1),
        "mfcc_std": np.std(mfcc, axis=1),
        "onset_rate": float(len(onset_frames) / duration_seconds),
        "onset_strength_mean": float(np.mean(onset_envelope)),
    }
