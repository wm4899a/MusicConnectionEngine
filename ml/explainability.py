from collections import defaultdict, deque
import numpy as np


def explain_album_similarity(
    album_a_id,
    album_b_id,
    baseline_matrix,
    hierarchical_matrix,
    relationships=None,
    influences=None,
    parent_weight=0.5,
    influence_weight=0.25,
    unweighted_matrix=None,
):
    """Explain shared genre features between two albums."""

    if album_a_id not in hierarchical_matrix.index:
        raise ValueError(f"Album {album_a_id} not found.")

    if album_b_id not in hierarchical_matrix.index:
        raise ValueError(f"Album {album_b_id} not found.")

    vector_a = hierarchical_matrix.loc[album_a_id].to_numpy(
        dtype=float
    )
    vector_b = hierarchical_matrix.loc[album_b_id].to_numpy(
        dtype=float
    )

    normalization = (
        np.linalg.norm(vector_a) * np.linalg.norm(vector_b)
    )

    explanations = []

    parents = defaultdict(set)

    if relationships is not None:
        for row in relationships.itertuples(index=False):
            parents[row.subgenre].add(row.parent_genre)

    influence_sources = defaultdict(set)

    if influences is not None:
        for row in influences.itertuples(index=False):
            influence_sources[row.influenced_by].add(
                row.source_genre
            )

    def find_ancestor_distance(source, target):
        visited = {source}
        queue = deque([(source, 0)])

        while queue:
            current, distance = queue.popleft()

            if current == target:
                return distance

            for parent in sorted(parents[current]):
                if parent not in visited:
                    visited.add(parent)
                    queue.append((parent, distance + 1))

        return None

    def get_genre_sources(album_id, genre):
        direct_genres = set(
            baseline_matrix.columns[
                baseline_matrix.loc[album_id] > 0
                ]
        )

        if genre in direct_genres:
            return {
                "source_type": "direct",
                "source_genres": [genre],
            }

        source_distances = {}

        for source in direct_genres:
            distance = find_ancestor_distance(source, genre)

            if distance is not None:
                source_distances[source] = distance

        hierarchy_weight = 0.0
        hierarchy_sources = []

        if source_distances:
            shortest = min(source_distances.values())
            hierarchy_weight = parent_weight ** shortest

            hierarchy_sources = sorted(
                source
                for source, distance in source_distances.items()
                if distance == shortest
            )

        matched_influences = sorted(
            direct_genres.intersection(
                influence_sources.get(genre, set())
            )
        )

        musical_weight = (
            influence_weight if matched_influences else 0.0
        )

        if musical_weight > hierarchy_weight:
            return {
                "source_type": "influence",
                "source_genres": matched_influences,
            }

        return {
            "source_type": "inferred",
            "source_genres": hierarchy_sources,
        }

    for genre in hierarchical_matrix.columns:
        weight_a = hierarchical_matrix.loc[album_a_id, genre]
        weight_b = hierarchical_matrix.loc[album_b_id, genre]

        if weight_a <= 0 or weight_b <= 0:
            continue

        direct_a = (
            genre in baseline_matrix.columns
            and baseline_matrix.loc[album_a_id, genre] > 0
        )

        direct_b = (
            genre in baseline_matrix.columns
            and baseline_matrix.loc[album_b_id, genre] > 0
        )

        source_a = get_genre_sources(album_a_id, genre)
        source_b = get_genre_sources(album_b_id, genre)

        if direct_a and direct_b:
            connection_type = "direct"
        elif (
                source_a["source_type"] == "influence"
                or source_b["source_type"] == "influence"
        ):
            connection_type = "influence"
        else:
            connection_type = "hierarchical"

        original_weight_a = (
            float(unweighted_matrix.loc[album_a_id, genre])
            if unweighted_matrix is not None
            else float(weight_a)
        )

        original_weight_b = (
            float(unweighted_matrix.loc[album_b_id, genre])
            if unweighted_matrix is not None
            else float(weight_b)
        )

        specificity_multiplier = (
            float(weight_a / original_weight_a)
            if original_weight_a > 0
            else 1.0
        )

        explanations.append({
            "genre": genre,
            "connection_type": connection_type,
            "album_a_source": source_a,
            "album_b_source": source_b,
            "weight_a": float(weight_a),
            "weight_b": float(weight_b),
            "original_weight_a": original_weight_a,
            "original_weight_b": original_weight_b,
            "specificity_multiplier": specificity_multiplier,
            "contribution": float(weight_a * weight_b),
            "cosine_contribution": (
                float(weight_a * weight_b / normalization)
                if normalization > 0 else 0.0
            )
        })

    explanations.sort(
        key=lambda item: item["contribution"],
        reverse=True
    )

    return explanations