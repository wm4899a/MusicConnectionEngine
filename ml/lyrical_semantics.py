"""Section-preserving multilingual lyrical representations."""

import re

import numpy as np


MODEL_ID = "intfloat/multilingual-e5-small"

MODEL_REVISION = (
    "ada7b62be30f82b0bc5da131b0477721c8fc14e9"
)


class LyricalSemanticProcessor:

    def __init__(self, model, *, max_tokens=256):

        if not 16 <= max_tokens <= model.max_seq_length:
            raise ValueError("Invalid token budget")

        self.model = model
        self.tokenizer = model.tokenizer
        self.max_tokens = max_tokens

    def token_count(self, text, prefix="passage: "):

        return len(self.tokenizer.encode(
            prefix + text,
            add_special_tokens=True,
            truncation=False,
        ))

    def split_sections(self, text):
        """Preserve stanza boundaries and prevent truncation."""

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Nonempty lyrical text required")

        text = text.replace("\r\n", "\n").replace("\r", "\n")

        sections = []

        def append_section(section):

            section = section.strip()

            if not section:
                return

            if self.token_count(section) <= self.max_tokens:
                sections.append(section)
                return

            # Split oversized sections near their midpoint,
            # preferring line and word boundaries.

            midpoint = len(section) // 2

            boundaries = [
                match.start()
                for match in re.finditer(r"\s+", section)
                if 0 < match.start() < len(section) - 1
            ]

            split_at = min(
                boundaries,
                key=lambda pos: abs(pos - midpoint),
                default=midpoint,
            )

            if not 0 < split_at < len(section):
                raise ValueError("Unable to split section")

            append_section(section[:split_at])
            append_section(section[split_at:])

        for stanza in re.split(r"\n\s*\n", text):

            append_section(stanza)

        return sections

    def _encode(self, texts):

        matrix = np.asarray(
            self.model.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            ),
            dtype=np.float32,
        )

        if (
            matrix.ndim != 2
            or matrix.shape[0] != len(texts)
            or not np.isfinite(matrix).all()
        ):
            raise ValueError("Invalid embedding matrix")

        norms = np.linalg.norm(
            matrix, axis=1, keepdims=True
        )

        if np.any(norms == 0):
            raise ValueError("Zero-length embedding")

        return matrix / norms

    def analyze(self, text):
        """Produce complete song and section representations."""

        sections = self.split_sections(text)

        vectors = self._encode([
            "passage: " + section
            for section in sections
        ])

        weights = np.array([
            len(self.tokenizer.encode(
                section,
                add_special_tokens=False,
                truncation=False,
            ))
            for section in sections
        ], dtype=np.float64)

        if weights.sum() == 0:
            raise ValueError("No usable text tokens")

        centroid = np.average(
            vectors,
            axis=0,
            weights=weights,
        )

        norm = np.linalg.norm(centroid)

        if norm == 0:
            raise ValueError("Zero-length centroid")

        centroid = (
            centroid / norm
        ).astype(np.float32)

        return {
            "section_embeddings": vectors,
            "song_embedding": centroid,
            "section_token_counts": weights.astype(int),
            "section_count": len(sections),
            "embedding_dimensions": vectors.shape[1],
            "max_tokens": self.max_tokens,
        }

    def search(self, query, profile):
        """Compare a natural-language query with a song."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Nonempty query required")

        if (
            self.token_count(query, prefix="query: ")
            > self.model.max_seq_length
        ):
            raise ValueError("Query exceeds model token limit")

        query_vector = self._encode([
            "query: " + query
        ])[0]

        scores = (
            profile["section_embeddings"] @ query_vector
        )

        best = int(np.argmax(scores))

        return {
            "song_similarity": float(np.clip(
                np.dot(
                    profile["song_embedding"],
                    query_vector,
                ),
                -1, 1,
            )),
            "best_section_similarity": float(np.clip(
                scores[best], -1, 1,
            )),
            "best_section_index": best,
        }
