from sklearn.metrics.pairwise import cosine_similarity

from ml.feature_engineering import (
    load_album_genres,
    build_genre_matrix,
    load_genre_relationships,
    build_hierarchical_genre_matrix
)

def calculate_album_similarity():
    df = load_album_genres()
    genre_matrix = build_genre_matrix(df)

    similarity_scores = cosine_similarity(genre_matrix)

    return genre_matrix, similarity_scores

def calculate_hierarchical_similarity():
    df = load_album_genres()

    genre_matrix = build_genre_matrix(df)
    relationships = load_genre_relationships()

    hierarchical_matrix = build_hierarchical_genre_matrix(
        genre_matrix,
        relationships,
        parent_weight=0.5
    )

    similarity_scores = cosine_similarity(hierarchical_matrix)

    return hierarchical_matrix, similarity_scores

def get_similar_albums(album_id, top_n=5):
    genre_matrix, scores = calculate_album_similarity()

    album_ids = genre_matrix.index.tolist()

    if album_id not in album_ids:
        raise ValueError(f"Album ID {album_id} has no genre features.")

    target_index = album_ids.index(album_id)

    ranked_albums = []

    for index, other_album_id in enumerate(album_ids):
        if other_album_id == album_id:
            continue

        similarity = float(scores[target_index, index])

        if similarity <= 0:
            continue

        shared_genres = genre_matrix.columns[
            (genre_matrix.loc[album_id] == 1) &
            (genre_matrix.loc[other_album_id] == 1)
        ].tolist()

        ranked_albums.append({
            "album_id": other_album_id,
            "similarity": round(similarity, 4),
            "shared_genres": shared_genres
        })

    ranked_albums.sort(
        key=lambda album: (-album["similarity"], album["album_id"])
    )

    return ranked_albums[:top_n]