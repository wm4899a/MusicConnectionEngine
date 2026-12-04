"""Recording-level lyrical similarity using normalized embeddings."""

import numpy as np


class LyricalSimilarityIndex:

    def __init__(self, recording_ids, embeddings):

        self.recording_ids = tuple(recording_ids)

        self.matrix = np.asarray(
            embeddings,
            dtype=np.float32,
        )

        if (
            self.matrix.ndim != 2
            or not self.matrix.shape[0]
            or not self.matrix.shape[1]
            or self.matrix.shape[0] != len(self.recording_ids)
        ):
            raise ValueError("Invalid embedding matrix")

        if len(set(self.recording_ids)) != len(self.recording_ids):
            raise ValueError("Duplicate recording identities")

        if not np.isfinite(self.matrix).all():
            raise ValueError("Nonfinite embeddings")

        norms = np.linalg.norm(self.matrix, axis=1)

        if not np.allclose(norms, 1.0, atol=1e-4):
            raise ValueError("Embeddings must be normalized")

        self.positions = {
            rid: index
            for index, rid in enumerate(self.recording_ids)
        }

    def compare(self, first_id, second_id):

        first = self.positions[first_id]
        second = self.positions[second_id]

        score = np.dot(
            self.matrix[first],
            self.matrix[second],
        )

        return float(np.clip(score, -1, 1))

    def recommend(self, recording_id, *, top_n=10):

        if top_n < 1:
            raise ValueError("top_n must be positive")

        position = self.positions[recording_id]

        scores = np.clip(
            self.matrix @ self.matrix[position],
            -1,
            1,
        )

        candidates = [
            {
                "recording_id": rid,
                "similarity": float(scores[index]),
            }
            for index, rid in enumerate(self.recording_ids)
            if rid != recording_id
        ]

        candidates.sort(
            key=lambda row: (
                -row["similarity"],
                row["recording_id"],
            )
        )

        return candidates[:top_n]
