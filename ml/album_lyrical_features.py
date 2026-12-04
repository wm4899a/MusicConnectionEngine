"""Album-level aggregation of observed lyrical topic evidence."""

import numpy as np


class AlbumLyricalModel:

    def __init__(
        self,
        recording_model,
        album_recordings,
        *,
        min_recordings=3,
        min_coverage=0.5,
    ):

        if min_recordings < 1:
            raise ValueError("Invalid recording minimum")

        if not 0 <= min_coverage <= 1:
            raise ValueError("Invalid coverage threshold")

        self.recording_model = recording_model
        self.topic_ids = recording_model.topic_ids
        self.profiles = {}
        self.eligible_albums = set()

        for album_id, recordings in album_recordings.items():

            recordings = set(recordings)

            if not recordings:
                continue

            supported = sorted(
                recordings.intersection(
                    recording_model.recording_index
                )
            )

            if not supported:
                continue

            indices = [
                recording_model.recording_index[rid]
                for rid in supported
            ]

            vectors = recording_model.matrix[
                indices
            ].astype(np.float64)

            # Give every supported recording equal total mass.
            distributions = (
                vectors
                / vectors.sum(axis=1, keepdims=True)
            )

            mean = distributions.mean(axis=0)
            maximum = distributions.max(axis=0)

            centroid = mean / np.linalg.norm(mean)

            # Normalized Shannon entropy.
            nonzero = mean[mean > 0]

            entropy = (
                -np.sum(nonzero * np.log(nonzero))
            )

            if len(mean) > 1:
                entropy /= np.log(len(mean))
            else:
                entropy = 0.0

            count = len(supported)

            # Mean pairwise cosine similarity without
            # constructing a quadratic similarity matrix.
            cohesion = None

            if count > 1:

                summed = vectors.sum(axis=0)

                numerator = (
                    np.dot(summed, summed)
                    - np.sum(vectors * vectors)
                )

                cohesion = float(np.clip(
                    numerator / (count * (count - 1)),
                    0,
                    1,
                ))

            coverage = count / len(recordings)

            self.profiles[album_id] = {
                "recording_ids": supported,
                "total_recordings": len(recordings),
                "annotated_recordings": count,
                "coverage": coverage,
                "mean_topics": mean,
                "maximum_topics": maximum,
                "centroid": centroid,
                "topic_entropy": float(entropy),
                "cohesion": cohesion,
            }

            if (
                count >= min_recordings
                and coverage >= min_coverage
            ):
                self.eligible_albums.add(album_id)

    def compare(self, left, right):
        """Compare sufficiently supported album profiles."""

        if (
            left not in self.eligible_albums
            or right not in self.eligible_albums
        ):
            return None

        a = self.profiles[left]["centroid"]
        b = self.profiles[right]["centroid"]

        return float(np.clip(np.dot(a, b), 0, 1))

    def recommend(self, album_id, limit=10):

        if limit < 1:
            raise ValueError("Invalid recommendation limit")

        if album_id not in self.eligible_albums:
            return []

        results = []

        for candidate in self.eligible_albums:

            if candidate == album_id:
                continue

            score = self.compare(album_id, candidate)

            if score > 0:
                results.append({
                    "album_id": candidate,
                    "similarity": score,
                    "coverage": self.profiles[
                        candidate
                    ]["coverage"],
                })

        results.sort(
            key=lambda row: (
                -row["similarity"],
                row["album_id"],
            )
        )

        return results[:limit]

    def explain(self, left, right, limit=5):

        if limit < 1:
            raise ValueError("Invalid explanation limit")

        score = self.compare(left, right)

        if score is None:
            return None

        a = self.profiles[left]
        b = self.profiles[right]

        contributions = a["centroid"] * b["centroid"]

        ranked = sorted(
            range(len(self.topic_ids)),
            key=lambda index: (
                -contributions[index],
                self.topic_ids[index],
            ),
        )

        return {
            "similarity": score,
            "left_coverage": a["coverage"],
            "right_coverage": b["coverage"],
            "shared_topics": [
                {
                    "topic_id": self.topic_ids[index],
                    "contribution": float(
                        contributions[index]
                    ),
                }
                for index in ranked
                if contributions[index] > 0
            ][:limit],
            "left_recordings": a["recording_ids"],
            "right_recordings": b["recording_ids"],
            "source": "WASABI",
            "method": "album_topic_centroid_similarity",
        }
