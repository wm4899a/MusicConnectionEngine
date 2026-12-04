"""Explainable recording similarity using WASABI lyrical topics."""

import math
from numbers import Real

import numpy as np


def build_topic_vector(payload, topic_ids):
    """Represent observed topic weights in a consistent feature space."""

    if not isinstance(payload, dict) or not payload:
        raise ValueError("Missing topic distribution")

    topic_index = {
        str(topic_id): index
        for index, topic_id in enumerate(topic_ids)
    }

    vector = np.zeros(len(topic_ids), dtype=np.float64)

    for key, value in payload.items():

        if key not in topic_index:
            raise ValueError(f"Unknown topic: {key}")

        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not math.isfinite(value)
            or not 0 <= value <= 1
        ):
            raise ValueError("Invalid topic weight")

        vector[topic_index[key]] = value

    if np.linalg.norm(vector) == 0:
        raise ValueError("Empty topic vector")

    return vector


class LyricalTopicModel:

    def __init__(self, rows, topic_ids):

        self.topic_ids = sorted(set(topic_ids))

        if not self.topic_ids:
            raise ValueError("Topic definitions required")

        vectors = {}
        invalid = set()
        conflicting = set()

        for recording_id, payload in rows:

            try:
                vector = build_topic_vector(
                    payload,
                    self.topic_ids,
                )

            except ValueError:
                invalid.add(recording_id)
                continue

            if recording_id in vectors:

                if not np.array_equal(
                    vectors[recording_id],
                    vector,
                ):
                    conflicting.add(recording_id)

            else:
                vectors[recording_id] = vector

        excluded = invalid | conflicting

        self.recording_ids = sorted(
            set(vectors) - excluded
        )

        self.invalid_recordings = invalid
        self.conflicting_recordings = conflicting

        self.recording_index = {
            rid: index
            for index, rid in enumerate(self.recording_ids)
        }

        self.matrix = np.zeros(
            (len(self.recording_ids), len(self.topic_ids)),
            dtype=np.float32,
        )

        for index, rid in enumerate(self.recording_ids):

            vector = vectors[rid]

            self.matrix[index] = (
                vector / np.linalg.norm(vector)
            )

    def compare(self, left, right):
        """Return cosine similarity or None for missing evidence."""

        if (
            left not in self.recording_index
            or right not in self.recording_index
        ):
            return None

        a = self.matrix[self.recording_index[left]]
        b = self.matrix[self.recording_index[right]]

        return float(np.clip(np.dot(a, b), 0, 1))

    def explain(self, left, right, limit=5):
        """Identify topic contributions to the similarity score."""

        if limit < 1:
            raise ValueError("Limit must be positive")

        score = self.compare(left, right)

        if score is None:
            return None

        a = self.matrix[self.recording_index[left]]
        b = self.matrix[self.recording_index[right]]

        shared = a * b

        indices = sorted(
            range(len(self.topic_ids)),
            key=lambda index: (
                -float(shared[index]),
                self.topic_ids[index],
            ),
        )

        contributions = [
            {
                "topic_id": self.topic_ids[index],
                "contribution": float(shared[index]),
            }
            for index in indices
            if shared[index] > 0
        ]

        return {
            "similarity": score,
            "shared_topics": contributions[:limit],
            "source": "WASABI",
            "method": "lyrical_topic_cosine_similarity",
        }

    def recommend(self, recording_id, limit=10):
        """Rank recordings by lyrical topic similarity."""

        if limit < 1:
            raise ValueError("Limit must be positive")

        if recording_id not in self.recording_index:
            return []

        index = self.recording_index[recording_id]

        scores = np.clip(
            self.matrix @ self.matrix[index],
            0,
            1,
        )

        candidates = [
            candidate
            for candidate in range(len(scores))
            if candidate != index and scores[candidate] > 0
        ]

        candidates.sort(
            key=lambda candidate: (
                -float(scores[candidate]),
                self.recording_ids[candidate],
            )
        )

        return [
            {
                "recording_id": self.recording_ids[candidate],
                "similarity": float(scores[candidate]),
            }
            for candidate in candidates[:limit]
        ]
