"""Vectorized natural-language search across lyrical profiles."""

import numpy as np


DEFAULT_SONG_WEIGHT = 0.60


def validate_vectors(values, dimensions=None):

    matrix = np.asarray(values, dtype=np.float32)

    if (
        matrix.ndim != 2
        or not matrix.shape[0]
        or not matrix.shape[1]
    ):
        raise ValueError("Invalid embedding matrix")

    if dimensions is not None and matrix.shape[1] != dimensions:
        raise ValueError("Embedding dimension mismatch")

    if not np.isfinite(matrix).all():
        raise ValueError("Nonfinite embeddings")

    if not np.allclose(
        np.linalg.norm(matrix, axis=1),
        1.0,
        atol=1e-5,
    ):
        raise ValueError("Embeddings must be normalized")

    return matrix


class ThematicSearchIndex:

    def __init__(self, profiles):

        self.recording_ids = tuple(sorted(profiles))

        if not self.recording_ids:
            raise ValueError("Semantic profiles required")

        songs = []
        sections = []
        offsets = [0]

        for rid in self.recording_ids:

            profile = profiles[rid]

            song = validate_vectors(
                np.asarray(profile["song_embedding"])[None, :]
            )

            passages = validate_vectors(
                profile["section_embeddings"],
                dimensions=song.shape[1],
            )

            if songs and song.shape[1] != songs[0].size:
                raise ValueError("Incompatible profile dimensions")

            songs.append(song[0])
            sections.append(passages)

            offsets.append(
                offsets[-1] + len(passages)
            )

        self.song_matrix = np.stack(songs)
        self.section_matrix = np.concatenate(sections)
        self.offsets = np.asarray(offsets, dtype=int)

        self.dimensions = self.song_matrix.shape[1]

    def search_vector(
        self,
        query,
        *,
        limit=10,
        offset=0,
        allowed_recording_ids=None,
        song_weight=DEFAULT_SONG_WEIGHT,
    ):
        """Rank recordings by global and localized relevance."""

        if type(offset) is not int or offset < 0:
            raise ValueError("Offset must be a nonnegative integer")

        if type(limit) is not int or limit < 1:
            raise ValueError("Limit must be a positive integer")

        if (
            not np.isfinite(song_weight)
            or not 0 <= song_weight <= 1
        ):
            raise ValueError("Invalid song weight")

        query = np.asarray(query, dtype=np.float32)

        if query.shape != (self.dimensions,):
            raise ValueError("Invalid query dimensions")

        query = validate_vectors(
            query[None, :],
            dimensions=self.dimensions,
        )[0]

        song_scores = np.clip(
            self.song_matrix @ query, -1, 1
        )

        section_scores = np.clip(
            self.section_matrix @ query, -1, 1
        )

        best_sections = np.maximum.reduceat(
            section_scores,
            self.offsets[:-1],
        )

        ranking = (
            song_weight * song_scores
            + (1 - song_weight) * best_sections
        )

        # Recording IDs are sorted, so stable sorting also
        # provides deterministic tie-breaking.
        order = np.argsort(
            -ranking, kind="stable"
        )

        if allowed_recording_ids is not None:
            allowed = np.fromiter(
                (rid in allowed_recording_ids
                 for rid in self.recording_ids),
                dtype=bool,
                count=len(self.recording_ids),
            )

            order = order[allowed[order]]

        order = order[offset:offset + limit]

        results = []

        for index in order:

            start = self.offsets[index]
            end = self.offsets[index + 1]

            section_index = int(np.argmax(
                section_scores[start:end]
            ))

            results.append({
                "recording_id": self.recording_ids[index],
                "ranking_score": float(ranking[index]),
                "song_similarity": float(song_scores[index]),
                "best_section_similarity": float(
                    best_sections[index]
                ),
                "best_section_index": section_index,
                "section_count": int(end - start),
                "song_weight": float(song_weight),
                "section_weight": float(1 - song_weight),
                "method": "semantic_query_retrieval",
            })

        return results

    def search(
        self,
        query,
        processor,
        *,
        limit=10,
        offset=0,
        allowed_recording_ids=None,
        song_weight=DEFAULT_SONG_WEIGHT,
    ):
        """Encode a natural-language query once per search."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Nonempty query required")

        query = query.strip()

        if (
            processor.token_count(query, prefix="query: ")
            > processor.model.max_seq_length
        ):
            raise ValueError("Query exceeds model token limit")

        vector = processor._encode([
            "query: " + query
        ])[0]

        return self.search_vector(
            vector,
            limit=limit,
            offset=offset,
            allowed_recording_ids=allowed_recording_ids,
            song_weight=song_weight,
        )
