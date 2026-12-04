"""Hybrid album recommendations with audio characteristics."""

import argparse

import numpy as np

from database.connection import get_connection
from ml.album_hybrid_similarity import load_engine


MIN_AUDIO_COVERAGE = 0.50

WEIGHTS = {
    "genre": 0.50,
    "instrument": 0.20,
    "audio": 0.30,
}

FEATURES = (
    "median_bpm",
    "mean_danceability",
    "mean_onset_rate",
    "mean_loudness",
    "mean_dynamic_complexity",
    "major_scale_fraction",
)


def load_audio_profiles():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    album_id,
                    total_recordings,
                    bpm_recordings,
                    bpm_coverage,
                    median_bpm,
                    mean_danceability,
                    mean_onset_rate,
                    mean_loudness,
                    mean_dynamic_complexity,
                    major_scale_fraction
                FROM album_audio_profiles
            """)

            return {
                row[0]: {
                    "total_recordings": row[1],
                    "bpm_recordings": row[2],
                    "coverage": float(row[3]),
                    "features": tuple(row[4:]),
                }
                for row in cur.fetchall()
            }


def build_audio_matrix(album_ids, profiles):
    matrix = np.full(
        (len(album_ids), len(FEATURES)),
        np.nan,
        dtype=np.float64,
    )

    for index, album_id in enumerate(album_ids):
        profile = profiles.get(album_id)

        if not profile:
            continue

        if profile["coverage"] < MIN_AUDIO_COVERAGE:
            continue

        matrix[index] = [
            float(value) if value is not None else np.nan
            for value in profile["features"]
        ]

    return matrix


def calculate_scales(matrix):
    """Use feature IQRs to normalize musical distances."""

    scales = np.ones(matrix.shape[1])

    for index in range(matrix.shape[1]):
        values = matrix[:, index]
        values = values[np.isfinite(values)]

        if len(values) < 2:
            continue

        q25, q75 = np.percentile(values, [25, 75])
        spread = q75 - q25

        if spread > 1e-8:
            scales[index] = spread

    return scales


def calculate_audio_similarity(matrix, index, scales):
    query = matrix[index]
    available = np.isfinite(query)

    if not available.any():
        return np.zeros(len(matrix))

    candidates = matrix[:, available]
    query = query[available]

    distances = (
        np.abs(candidates - query)
        / scales[available]
    )

    similarities = np.exp(-distances)

    similarities = np.nan_to_num(
        similarities,
        nan=0.0,
        posinf=0.0,
        neginf=0.0,
    )

    return similarities.mean(axis=1)


def calculate_audio_evidence(matrix, index, scales):
    """Calculate symmetric sonic similarity and evidence coverage."""

    matrix = np.asarray(matrix, dtype=float)
    scales = np.asarray(scales, dtype=float)

    if matrix.ndim != 2 or matrix.shape[1] == 0:
        raise ValueError("Expected a nonempty feature dimension")

    if scales.shape != (matrix.shape[1],):
        raise ValueError("Feature scales must match matrix columns")

    if not np.isfinite(scales).all() or (scales <= 0).any():
        raise ValueError("Feature scales must be finite and positive")

    query = matrix[index]

    shared = (
        np.isfinite(matrix)
        & np.isfinite(query)
    )

    differences = np.zeros_like(matrix)

    np.subtract(
        matrix,
        query,
        out=differences,
        where=shared,
    )

    distances = np.abs(differences) / scales

    feature_similarity = np.where(
        shared,
        np.exp(-distances),
        np.nan,
    )

    shared_count = shared.sum(axis=1)

    totals = np.nansum(
        feature_similarity,
        axis=1,
    )

    similarity = np.divide(
        totals,
        shared_count,
        out=np.full(len(matrix), np.nan),
        where=shared_count > 0,
    )

    coverage = shared_count / matrix.shape[1]

    adjusted_score = (
        np.nan_to_num(similarity, nan=0.0)
        * coverage
    )

    return {
        "similarity": similarity,
        "coverage": coverage,
        "adjusted_score": adjusted_score,
        "shared_count": shared_count,
        "feature_similarity": feature_similarity,
    }


class SonicAlbumEngine:

    def __init__(self, baseline, profiles):
        self.baseline = baseline
        self.profiles = profiles

        self.audio_matrix = build_audio_matrix(
            baseline.album_ids,
            profiles,
        )

        self.scales = calculate_scales(
            self.audio_matrix
        )

    def recommend(
        self,
        album_id,
        limit=10,
        different_artist=False,
    ):
        base = self.baseline

        if album_id not in base.indices:
            raise ValueError("Unknown album")

        if limit < 1:
            raise ValueError("Limit must be positive")

        index = base.indices[album_id]

        genre_scores = (
            base.genre_matrix
            @ base.genre_matrix[index].T
        ).toarray().ravel()

        instrument_scores = (
            base.instrument_matrix
            @ base.instrument_matrix[index].T
        ).toarray().ravel()

        audio_evidence = calculate_audio_evidence(
            self.audio_matrix,
            index,
            self.scales,
        )

        audio_scores = audio_evidence["adjusted_score"]

        available = {
            "genre": bool(base.genres.get(album_id)),
            "instrument": bool(
                base.instruments.get(album_id)
            ),
            "audio": np.isfinite(
                self.audio_matrix[index]
            ).any(),
        }

        weights = {
            kind: weight if available[kind] else 0.0
            for kind, weight in WEIGHTS.items()
        }

        total_weight = sum(weights.values())

        if not total_weight:
            return []

        scores = (
            weights["genre"] * genre_scores
            + weights["instrument"] * instrument_scores
            + weights["audio"] * audio_scores
        ) / total_weight

        scores = np.clip(scores, 0, 1)

        results = []

        for candidate_index in np.argsort(
            -scores, kind="stable"
        ):
            candidate = base.album_ids[candidate_index]

            if candidate == album_id:
                continue

            if scores[candidate_index] <= 0:
                break

            shared_artists = (
                base.artists.get(album_id, set())
                & base.artists.get(candidate, set())
            )

            if different_artist and shared_artists:
                continue

            profile = self.profiles.get(candidate)

            shared_audio = (
                np.isfinite(self.audio_matrix[index])
                & np.isfinite(
                    self.audio_matrix[candidate_index]
                )
            )

            observed = audio_evidence["similarity"][
                candidate_index
            ]

            audio_contributions = []

            for column in np.flatnonzero(shared_audio):
                left_value = float(
                    self.audio_matrix[index, column]
                )
                right_value = float(
                    self.audio_matrix[candidate_index, column]
                )

                scale = float(self.scales[column])

                feature_score = float(
                    audio_evidence["feature_similarity"][
                        candidate_index, column
                    ]
                )

                audio_contributions.append({
                    "feature": FEATURES[column],
                    "reference_value": left_value,
                    "candidate_value": right_value,
                    "normalization_scale": scale,
                    "normalized_distance": (
                        abs(left_value - right_value) / scale
                    ),
                    "similarity": feature_score,
                    "similarity_contribution": (
                        feature_score / int(shared_audio.sum())
                    ),
                    "adjusted_contribution": (
                        feature_score / len(FEATURES)
                    ),
                })

            results.append({
                "album_id": candidate,
                "title": base.albums[candidate],
                "similarity": float(
                    scores[candidate_index]
                ),
                "genre_similarity": float(
                    genre_scores[candidate_index]
                ),
                "instrument_similarity": float(
                    instrument_scores[candidate_index]
                ),
                "audio_similarity": float(
                    audio_scores[candidate_index]
                ),
                "audio_observed_similarity": (
                    float(observed)
                    if np.isfinite(observed)
                    else None
                ),
                "audio_feature_coverage": float(
                    audio_evidence["coverage"][candidate_index]
                ),
                "audio_adjusted_score": float(
                    audio_scores[candidate_index]
                ),
                "audio_feature_contributions": audio_contributions,
                **base.explain_genres(album_id, candidate),
                "shared_genres": sorted(
                    base.genres.get(album_id, set())
                    & base.genres.get(candidate, set())
                ),
                "shared_instruments": sorted(
                    base.instruments.get(album_id, set())
                    & base.instruments.get(candidate, set())
                ),
                "audio_features_compared": [
                    field
                    for field, present in zip(
                        FEATURES, shared_audio
                    )
                    if present
                ],
                "median_bpm": (
                    profile["features"][0]
                    if profile else None
                ),
                "audio_coverage": (
                    profile["coverage"]
                    if profile else 0
                ),
                "audio_eligible": bool(
                    np.isfinite(
                        self.audio_matrix[candidate_index]
                    ).any()
                ),
            })

            if len(results) >= limit:
                break

        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--album-id",
        type=int,
        default=10516,
    )

    parser.add_argument("--limit", type=int, default=10)

    parser.add_argument(
        "--different-artist",
        action="store_true",
    )

    args = parser.parse_args()

    baseline, genres, instruments, artists = load_engine()

    profiles = load_audio_profiles()

    engine = SonicAlbumEngine(
        baseline,
        profiles,
    )

    album_id = args.album_id

    eligible = {
        aid
        for index, aid in enumerate(baseline.album_ids)
        if np.isfinite(engine.audio_matrix[index]).any()
    }

    usable = (
        set(baseline.genres)
        | set(baseline.instruments)
        | eligible
    )

    print("HYBRID SONIC ALBUM RECOMMENDATIONS")
    print("=" * 75)

    print(f"Total albums: {len(baseline.albums):,}")
    print(f"Albums with audio profiles: {len(profiles):,}")
    print(f"Albums eligible for audio ML: {len(eligible):,}")
    print(f"Albums with usable features: {len(usable):,}")

    print(
        f"Overall feature coverage: "
        f"{100 * len(usable) / len(baseline.albums):.2f}%"
    )

    print("\nSELECTED ALBUM")
    print(baseline.albums[album_id])
    print(profiles.get(album_id))

    original = baseline.recommend(
        album_id,
        args.limit,
        args.different_artist,
    )

    updated = engine.recommend(
        album_id,
        args.limit,
        args.different_artist,
    )

    print("\nORIGINAL MODEL")
    print("=" * 75)

    for index, row in enumerate(original, start=1):
        print(
            f"{index:2}. {row['title']:40s} "
            f"{row['similarity']:.4f}"
        )

    print("\nNEW SONIC MODEL")
    print("=" * 75)

    for index, row in enumerate(updated, start=1):
        print(
            f"\n{index}. {row['title']} "
            f"({row['album_id']})"
        )

        print(
            "Artists:",
            ", ".join(
                artists[aid]
                for aid in sorted(
                    baseline.artists.get(
                        row["album_id"], set()
                    )
                )
            ),
        )

        print(f"Similarity: {row['similarity']:.4f}")

        print(
            f"Genre: {row['genre_similarity']:.4f} | "
            f"Instrument: {row['instrument_similarity']:.4f} | "
            f"Audio: {row['audio_similarity']:.4f}"
        )

        print("Median BPM:", row["median_bpm"])

        print(
            f"Audio coverage: "
            f"{100 * row['audio_coverage']:.1f}%"
        )

        print(
            "Audio features compared:",
            ", ".join(row["audio_features_compared"])
            or "None",
        )

        print(
            "Shared genres:",
            ", ".join(
                genres[key]
                for key in row["shared_genres"]
            ) or "None",
        )

        print(
            "Shared instruments:",
            ", ".join(
                instruments[key]
                for key in row["shared_instruments"]
            ) or "None",
        )

    overlap = (
        {row["album_id"] for row in original}
        & {row["album_id"] for row in updated}
    )

    print("\nMODEL COMPARISON")
    print(f"Shared recommendations: {len(overlap)}")
    print(f"New recommendations: {len(updated)-len(overlap)}")

    print("\nDATABASE MODIFICATIONS: 0")
    print("SONIC SIMILARITY EVALUATION COMPLETE")


if __name__ == "__main__":
    main()