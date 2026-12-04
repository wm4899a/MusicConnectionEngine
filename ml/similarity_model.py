from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.preprocessing import normalize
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

def prepare_sparse_features(genre_matrix):
    """Convert genre features into normalized sparse vectors."""

    features = csr_matrix(
        genre_matrix.to_numpy(dtype=np.float32)
    )

    features.eliminate_zeros()

    return normalize(
        features,
        norm="l2",
        axis=1,
        copy=False,
    )

def iter_similarity_batches(features, batch_size=256):
    """Yield cosine similarity scores in memory-efficient batches."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive.")

    total_albums = features.shape[0]
    transposed = features.T

    for start in range(0, total_albums, batch_size):
        end = min(start + batch_size, total_albums)

        scores = (
            features[start:end] @ transposed
        ).toarray()

        yield start, end, scores

def get_sparse_top_k_recommendations(
    features,
    album_ids,
    target_album_id,
    k=5,
):
    """Retrieve ranked recommendations without an all-pairs matrix."""

    album_ids = np.asarray(album_ids)

    if features.shape[0] != len(album_ids):
        raise ValueError("Features and album IDs must align.")

    if k < 1:
        raise ValueError("k must be positive.")

    positions = np.flatnonzero(
        album_ids == target_album_id
    )

    if len(positions) == 0:
        return None

    position = positions[0]

    scores = (
        features[position] @ features.T
    ).toarray().ravel()

    # Exclude the requested album.
    scores[position] = -1

    # Sort by descending similarity, then album ID.
    ranked = np.lexsort((album_ids, -scores))

    top = [
        i for i in ranked
        if scores[i] > 1e-6
    ][:k]

    return [
        {
            "album_id": int(album_ids[i]),
            "similarity": float(scores[i]),
        }
        for i in top
    ]
