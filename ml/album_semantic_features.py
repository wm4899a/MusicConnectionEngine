"""Corpus-centered album representations from lyrical embeddings."""

import numpy as np


class AlbumSemanticModel:

    def __init__(
        self,
        recording_index,
        album_ids,
        album_recordings,
        *,
        min_recordings=3,
        min_coverage=0.5,
    ):
        if min_recordings < 1:
            raise ValueError("Invalid recording minimum")

        if not 0 <= min_coverage <= 1:
            raise ValueError("Invalid coverage threshold")

        self.album_ids = tuple(album_ids)

        if len(set(self.album_ids)) != len(self.album_ids):
            raise ValueError("Duplicate album identities")

        self.positions = {
            aid: index
            for index, aid in enumerate(self.album_ids)
        }

        matrix = recording_index.matrix.astype(np.float64)

        self.center = matrix.mean(axis=0)

        centered = matrix - self.center
        norms = np.linalg.norm(centered, axis=1)

        usable = norms > 1e-10

        centered[usable] /= norms[usable, None]
        centered[~usable] = 0

        self.profiles = {}
        self.eligible_albums = set()

        eligible_ids = []
        vectors = []

        for aid in self.album_ids:
            recordings = set(
                album_recordings.get(aid, ())
            )

            if not recordings:
                continue

            supported = sorted(
                recordings.intersection(
                    recording_index.positions
                )
            )

            valid = [
                rid for rid in supported
                if usable[recording_index.positions[rid]]
            ]

            coverage = len(valid) / len(recordings)

            profile = {
                "total_recordings": len(recordings),
                "annotated_recordings": len(supported),
                "usable_recordings": len(valid),
                "coverage": coverage,
                "recording_ids": valid,
            }

            self.profiles[aid] = profile

            if (
                len(valid) < min_recordings
                or coverage < min_coverage
            ):
                continue

            indices = [
                recording_index.positions[rid]
                for rid in valid
            ]

            centroid = centered[indices].mean(axis=0)
            norm = np.linalg.norm(centroid)

            if norm <= 1e-10:
                continue

            centroid /= norm

            self.eligible_albums.add(aid)

            eligible_ids.append(aid)
            vectors.append(centroid)

        self.eligible_ids = tuple(eligible_ids)

        self.eligible_positions = {
            aid: index
            for index, aid in enumerate(eligible_ids)
        }

        self.matrix = (
            np.asarray(vectors, dtype=np.float64)
            if vectors
            else np.empty((0, matrix.shape[1]))
        )

        self.catalog_positions = np.array([
            self.positions[aid]
            for aid in eligible_ids
        ], dtype=int)

        self.coverage = np.array([
            self.profiles[aid]["coverage"]
            for aid in eligible_ids
        ], dtype=np.float64)

    def scores(self, album_id):
        """Return aligned similarity and evidence arrays."""

        if album_id not in self.positions:
            raise ValueError("Unknown album")

        similarities = np.full(
            len(self.album_ids), np.nan
        )

        evidence = np.zeros(
            len(self.album_ids), dtype=np.float64
        )

        if album_id not in self.eligible_albums:
            return {
                "similarity": similarities,
                "coverage": evidence,
            }

        index = self.eligible_positions[album_id]

        scores = self.matrix @ self.matrix[index]

        similarities[self.catalog_positions] = np.clip(
            scores, 0, 1
        )

        evidence[self.catalog_positions] = np.minimum(
            self.coverage,
            self.coverage[index],
        )

        return {
            "similarity": similarities,
            "coverage": evidence,
        }

    def compare(self, left, right):
        """Compare two sufficiently supported albums."""

        if left not in self.positions:
            raise ValueError("Unknown reference album")

        if right not in self.positions:
            raise ValueError("Unknown candidate album")

        if (
            left not in self.eligible_albums
            or right not in self.eligible_albums
        ):
            return None

        i = self.eligible_positions[left]
        j = self.eligible_positions[right]

        cosine = float(np.clip(
            np.dot(self.matrix[i], self.matrix[j]),
            -1, 1,
        ))

        return {
            "similarity": max(0.0, cosine),
            "centered_cosine": cosine,
            "evidence_coverage": min(
                self.profiles[left]["coverage"],
                self.profiles[right]["coverage"],
            ),
            "left_profile": self.profiles[left],
            "right_profile": self.profiles[right],
            "method": "centered_semantic_centroid",
        }
