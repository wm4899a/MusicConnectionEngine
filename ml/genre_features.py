"""Sparse, ontology-aware genre feature engineering."""

from collections import deque
from functools import lru_cache

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.preprocessing import normalize


def expand_genre_evidence(
    genre,
    parents,
    influences,
    parent_weight=0.5,
    influence_weight=0.25,
):
    """Return feature weights and their evidence types."""

    evidence = {genre: (1.0, "direct")}
    visited = {genre}
    queue = deque([(genre, 0)])

    while queue:
        current, depth = queue.popleft()

        for parent in parents.get(current, ()):
            if parent in visited:
                continue

            visited.add(parent)
            distance = depth + 1

            evidence[parent] = (
                parent_weight ** distance,
                "hierarchical",
            )

            queue.append((parent, distance))

    for influence in influences.get(genre, ()):
        existing = evidence.get(influence, (0.0, None))

        if influence_weight > existing[0]:
            evidence[influence] = (
                influence_weight,
                "influence",
            )

    return evidence


def build_sparse_genre_features(
    album_ids,
    genres,
    parents,
    influences=None,
    parent_weight=0.5,
    influence_weight=0.25,
    idf_strength=0.5,
):
    """Return normalized sparse features and their genre vocabulary."""

    if not 0 < parent_weight <= 1:
        raise ValueError("Invalid parent weight")

    if not 0 < influence_weight <= 1:
        raise ValueError("Invalid influence weight")

    if not 0 <= idf_strength <= 1:
        raise ValueError("Invalid specificity strength")

    album_ids = list(album_ids)
    influences = influences or {}

    @lru_cache(maxsize=None)
    def expand_genre(genre):
        return expand_genre_evidence(
            genre,
            parents,
            influences,
            parent_weight=parent_weight,
            influence_weight=influence_weight,
        )

    direct_genres = {
        genre
        for album_id in album_ids
        for genre in genres.get(album_id, ())
    }

    vocabulary = sorted({
        feature
        for genre in direct_genres
        for feature in expand_genre(genre)
    })

    columns = {
        genre: index
        for index, genre in enumerate(vocabulary)
    }

    row_indices = []
    column_indices = []
    values = []
    tagged_albums = 0

    for index, album_id in enumerate(album_ids):
        direct = genres.get(album_id, ())

        if not direct:
            continue

        tagged_albums += 1
        expanded = {}

        for genre in direct:
            for feature, (weight, _) in expand_genre(genre).items():
                expanded[feature] = max(
                    expanded.get(feature, 0.0),
                    weight,
                )

        for feature, weight in expanded.items():
            row_indices.append(index)
            column_indices.append(columns[feature])
            values.append(weight)

    matrix = csr_matrix(
        (values, (row_indices, column_indices)),
        shape=(len(album_ids), len(vocabulary)),
        dtype=np.float32,
    )

    matrix.eliminate_zeros()

    if vocabulary:
        frequency = np.bincount(
            matrix.indices,
            minlength=len(vocabulary),
        )

        idf = (
            np.log(
                (tagged_albums + 1)
                / (frequency + 1)
            ) + 1
        ) ** idf_strength

        matrix = matrix.multiply(
            idf.astype(np.float32)
        ).tocsr()

        matrix = normalize(
            matrix,
            norm="l2",
            axis=1,
            copy=False,
        )

    return matrix, vocabulary
