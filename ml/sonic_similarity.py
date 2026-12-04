import numpy as np
from sklearn.metrics.pairwise import euclidean_distances
from sklearn.preprocessing import StandardScaler

from ml.audio_features import extract_audio_features


def build_audio_vector(features):
    """Convert extracted audio features into a numerical vector."""
    return np.concatenate([
        [
            features["rms_mean"],
            features["spectral_centroid_mean"],
            features["onset_rate"],
            features["onset_strength_mean"],
        ],
        features["mfcc_mean"],
        features["mfcc_std"],
    ]).astype(float)

def fit_reference_scaler(recordings):
    """Fit a feature scaler on a fixed reference collection."""
    if len(recordings) < 2:
        raise ValueError("At least two reference recordings are required.")

    vectors = np.array([
        build_audio_vector(
            extract_audio_features(path)
        )
        for path in recordings.values()
    ])

    return StandardScaler().fit(vectors)

def calculate_sonic_similarity(recordings, scaler=None):
    """
    Compare audio recordings using standardized sonic features.

    recordings: dictionary mapping recording names to audio paths.
    Returns recording names and a similarity matrix.
    """
    if len(recordings) < 2:
        raise ValueError("At least two recordings are required.")

    names = list(recordings)

    vectors = np.array([
        build_audio_vector(
            extract_audio_features(recordings[name])
        )
        for name in names
    ])

    if scaler is None:
        standardized = StandardScaler().fit_transform(vectors)
    else:
        standardized = scaler.transform(vectors)

    distances = euclidean_distances(standardized)

    similarities = 1 / (
        1 + distances / np.sqrt(vectors.shape[1])
    )

    np.fill_diagonal(similarities, 1.0)

    return names, similarities
