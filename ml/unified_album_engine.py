"""Unified evidence-aware album connection engine."""

import numpy as np

from ml.connection_labels import (
    add_connection_labels,
    load_connection_labels,
)

from ml.connection_scoring import (
    DIMENSIONS,
    calculate_connection_scores,
)
from ml.album_sonic_similarity import (
    SonicAlbumEngine,
    calculate_audio_evidence,
    load_audio_profiles,
)
from ml.album_hybrid_similarity import load_engine
from ml.musical_evidence import load_musical_evidence
from ml.geographical_features import (
    load_geographical_evidence,
)
from ml.album_historical_features import (
    AlbumHistoricalEvidence,
)


class UnifiedAlbumEngine:
    """Combine independently verified connection dimensions."""

    def __init__(
        self,
        baseline,
        sonic,
        musical,
        geography,
        history,
        labels=None,
    ):
        self.baseline = baseline
        self.sonic = sonic
        self.musical = musical
        self.geography = geography
        self.history = history
        self.labels = labels or {}

        self.album_ids = list(baseline.album_ids)

        self.indices = {
            album_id: index
            for index, album_id in enumerate(self.album_ids)
        }

        if sonic.baseline is not baseline:
            raise ValueError(
                "Sonic engine must share the baseline model"
            )

        for engine in (musical, geography, history):
            if list(engine.album_ids) != self.album_ids:
                raise ValueError(
                    "Connection dimensions must share album ordering"
                )

        self.has_genres = (
            baseline.genre_matrix.getnnz(axis=1) > 0
        )

        self.has_instruments = (
            baseline.instrument_matrix.getnnz(axis=1) > 0
        )

    @staticmethod
    def cosine_scores(matrix, available, index):
        """Return cosine similarity with explicit missingness."""

        scores = (
            matrix @ matrix[index].T
        ).toarray().ravel().astype(np.float64)

        # Correct floating-point rounding at cosine boundaries.
        scores = np.clip(scores, 0.0, 1.0)

        comparable = available & available[index]

        return np.where(comparable, scores, np.nan)

    def score_catalog(self, album_id, weights=None):
        """Score a reference album against the entire catalog."""

        if album_id not in self.indices:
            raise ValueError("Unknown album")

        index = self.indices[album_id]

        genre = self.cosine_scores(
            self.baseline.genre_matrix,
            self.has_genres,
            index,
        )

        instrument = self.cosine_scores(
            self.baseline.instrument_matrix,
            self.has_instruments,
            index,
        )

        audio = calculate_audio_evidence(
            self.sonic.audio_matrix,
            index,
            self.sonic.scales,
        )

        similarities = np.column_stack([
            genre,
            instrument,
            audio["similarity"],
            self.musical.personnel.scores(album_id),
            self.musical.works.scores(album_id),
            self.geography.scores(album_id),
            self.history.scores(album_id),
        ])

        evidence = np.isfinite(
            similarities
        ).astype(np.float64)

        # Audio supports fractional evidence coverage.
        evidence[:, DIMENSIONS.index("audio")] = (
            audio["coverage"]
        )

        result = calculate_connection_scores(
            similarities,
            evidence,
            weights=weights,
        )

        return {
            **result,
            "similarities": similarities,
            "evidence": evidence,
            "audio_evidence": audio,
        }



    def explain_instruments(self, left_id, right_id):
        """Explain the existing hierarchical instrument cosine."""

        from ml.album_hybrid_similarity import expand_features

        base = self.baseline

        left_direct = base.instruments.get(left_id, set())
        right_direct = base.instruments.get(right_id, set())

        left = expand_features(
            left_direct, base.instrument_parents
        )

        right = expand_features(
            right_direct, base.instrument_parents
        )

        denominator = (
            sum(value ** 2 for value in left.values()) ** 0.5
            * sum(value ** 2 for value in right.values()) ** 0.5
        )

        contributions = []

        for instrument_id in sorted(left.keys() & right.keys()):
            contributions.append({
                "instrument_id": instrument_id,
                "connection_type": (
                    "direct"
                    if instrument_id in left_direct
                    and instrument_id in right_direct
                    else "hierarchical"
                ),
                "left_weight": float(left[instrument_id]),
                "right_weight": float(right[instrument_id]),
                "similarity_contribution": float(
                    left[instrument_id]
                    * right[instrument_id]
                    / denominator
                ),
            })

        contributions.sort(
            key=lambda item: (
                -item["similarity_contribution"],
                item["instrument_id"],
            )
        )

        return contributions

    def explain_candidate(self, album_id, candidate_id, result):
        """Reconstruct a comparison from its calculated evidence."""

        from ml.album_sonic_similarity import FEATURES

        left = self.indices[album_id]
        right = self.indices[candidate_id]

        dimensions = {}

        for column, name in enumerate(DIMENSIONS):
            similarity = result["similarities"][right, column]
            coverage = result["evidence"][right, column]

            dimensions[name] = {
                "similarity": (
                    float(similarity)
                    if np.isfinite(similarity)
                    else None
                ),
                "evidence_coverage": float(coverage),
                "available": bool(coverage > 0),
                "weight": float(
                    result["normalized_weights"][column]
                ),
                "ranking_contribution": float(
                    result["dimension_contributions"][right, column]
                ),
            }

        audio = result["audio_evidence"]
        audio_contributions = []

        shared_count = int(audio["shared_count"][right])

        for column, feature in enumerate(FEATURES):
            score = audio["feature_similarity"][right, column]

            if not np.isfinite(score):
                continue

            reference_value = float(
                self.sonic.audio_matrix[left, column]
            )

            candidate_value = float(
                self.sonic.audio_matrix[right, column]
            )

            scale = float(self.sonic.scales[column])

            audio_contributions.append({
                "feature": feature,
                "reference_value": reference_value,
                "candidate_value": candidate_value,
                "normalization_scale": scale,
                "normalized_distance": (
                    abs(reference_value - candidate_value) / scale
                ),
                "similarity": float(score),
                "similarity_contribution": float(
                    score / shared_count
                ),
                "ranking_contribution": float(
                    score * dimensions["audio"]["weight"]
                    / len(FEATURES)
                ),
            })

        musical = self.musical.compare(
            album_id, candidate_id
        )

        dimensions["genre"]["details"] = (
            self.baseline.explain_genres(
                album_id, candidate_id
            )
        )

        dimensions["instrument"]["details"] = {
            "instrument_contributions": (
                self.explain_instruments(
                    album_id, candidate_id
                )
            ),
        }

        dimensions["audio"]["details"] = {
            "compared_features": shared_count,
            "total_features": len(FEATURES),
            "feature_contributions": audio_contributions,
        }

        dimensions["personnel"]["details"] = musical["personnel"]
        dimensions["works"]["details"] = musical["works"]

        dimensions["geography"]["details"] = (
            self.geography.compare(album_id, candidate_id)
        )

        dimensions["history"]["details"] = (
            self.history.compare(album_id, candidate_id)
        )

        observed = result["observed_strength"][right]

        row = {
            "reference_album_id": album_id,
            "album_id": candidate_id,
            "title": self.baseline.albums[candidate_id],
            "artist_ids": sorted(
                self.baseline.artists.get(candidate_id, set())
            ),
            "observed_strength": (
                float(observed)
                if np.isfinite(observed)
                else None
            ),
            "evidence_coverage": float(
                result["evidence_coverage"][right]
            ),
            "ranking_score": float(
                result["ranking_score"][right]
            ),
            "dimensions": dimensions,
        }

        return add_connection_labels(
            row,
            self.labels,
            self.baseline.artists.get(album_id, set()),
        )

    def compare(self, album_id, candidate_id, weights=None):
        """Explain a specific pair, including zero-score pairs."""

        if candidate_id not in self.indices:
            raise ValueError("Unknown candidate album")

        result = self.score_catalog(album_id, weights)

        return self.explain_candidate(
            album_id, candidate_id, result
        )

    def recommend(
        self,
        album_id,
        limit=10,
        weights=None,
        different_artist=False,
        max_per_artist=None,
    ):
        """Return positive-score recommendations and explanations."""

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
        ):
            raise ValueError("Limit must be a positive integer")

        if max_per_artist is not None and (
            isinstance(max_per_artist, bool)
            or not isinstance(max_per_artist, int)
            or max_per_artist < 1
        ):
            raise ValueError(
                "Maximum per artist must be a positive integer"
            )

        result = self.score_catalog(album_id, weights)
        scores = result["ranking_score"]

        ranked = np.argsort(-scores, kind="stable")

        reference_artists = self.baseline.artists.get(
            album_id, set()
        )

        recommendations = []
        artist_counts = {}

        for position in ranked:
            if scores[position] <= 0:
                break

            candidate_id = self.album_ids[position]

            if candidate_id == album_id:
                continue

            if different_artist and (
                reference_artists
                & self.baseline.artists.get(candidate_id, set())
            ):
                continue

            candidate_artists = self.baseline.artists.get(
                candidate_id, set()
            )

            if max_per_artist is not None and any(
                artist_counts.get(artist_id, 0) >= max_per_artist
                for artist_id in candidate_artists
            ):
                continue

            for artist_id in candidate_artists:
                artist_counts[artist_id] = (
                    artist_counts.get(artist_id, 0) + 1
                )

            recommendations.append(
                self.explain_candidate(
                    album_id, candidate_id, result
                )
            )

            if len(recommendations) >= limit:
                break

        return recommendations


def load_unified_engine():
    """Load all connection dimensions from the existing catalog."""

    from app.historical_recommendations import (
        load_historical_model,
    )

    baseline, genres, instruments, artists = load_engine()

    sonic = SonicAlbumEngine(
        baseline,
        load_audio_profiles(),
    )

    musical = load_musical_evidence()

    geography = load_geographical_evidence(
        baseline.album_ids,
        baseline.artists,
    )

    history = AlbumHistoricalEvidence(
        baseline.album_ids,
        baseline.artists,
        load_historical_model(),
    )

    engine = UnifiedAlbumEngine(
        baseline,
        sonic,
        musical,
        geography,
        history,
    )

    engine.labels = load_connection_labels(
        genres, instruments, artists
    )

    return engine, genres, instruments, artists
