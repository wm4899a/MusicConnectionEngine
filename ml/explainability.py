def explain_album_similarity(
    album_a_id,
    album_b_id,
    baseline_matrix,
    hierarchical_matrix,
    relationships=None
):
    """Explain shared genre features between two albums."""

    if album_a_id not in hierarchical_matrix.index:
        raise ValueError(f"Album {album_a_id} not found.")

    if album_b_id not in hierarchical_matrix.index:
        raise ValueError(f"Album {album_b_id} not found.")

    explanations = []

    def get_genre_sources(album_id, genre):
        """Identify direct or inferred sources of an album's genre."""

        if (
            genre in baseline_matrix.columns
            and baseline_matrix.loc[album_id, genre] > 0
        ):
            return {
                "source_type": "direct",
                "source_genres": [genre]
            }

        source_genres = []

        if relationships is not None:
            for _, relationship in relationships.iterrows():
                if relationship["parent_genre"] != genre:
                    continue

                subgenre = relationship["subgenre"]

                if (
                    subgenre in baseline_matrix.columns
                    and baseline_matrix.loc[album_id, subgenre] > 0
                ):
                    source_genres.append(subgenre)

        return {
            "source_type": "inferred",
            "source_genres": sorted(set(source_genres))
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

        if direct_a and direct_b:
            connection_type = "direct"
        else:
            connection_type = "hierarchical"

        explanations.append({
            "genre": genre,
            "connection_type": connection_type,
            "album_a_source": get_genre_sources(album_a_id, genre),
            "album_b_source": get_genre_sources(album_b_id, genre),
            "weight_a": float(weight_a),
            "weight_b": float(weight_b),
            "contribution": float(weight_a * weight_b)
        })

    explanations.sort(
        key=lambda item: item["contribution"],
        reverse=True
    )

    return explanations