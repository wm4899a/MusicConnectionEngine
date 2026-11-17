from sklearn.metrics.pairwise import cosine_similarity

from ml.feature_engineering import (
    load_album_genres,
    build_genre_matrix,
    load_genre_relationships,
    build_hierarchical_genre_matrix
)

from ml.evaluation import get_top_k_recommendations
from ml.explainability import explain_album_similarity

def load_recommendation_model():
    """Load album data and prepare similarity matrices."""

    # Load album genre data
    album_data = load_album_genres()
    baseline_matrix = build_genre_matrix(album_data)

    # Load hierarchical genre relationships
    relationships = load_genre_relationships()

    hierarchical_matrix = build_hierarchical_genre_matrix(
        baseline_matrix,
        relationships
    )

    # Calculate album similarities
    similarity_scores = cosine_similarity(hierarchical_matrix)

    # Create album ID-to-title mapping
    album_titles = (
        album_data.drop_duplicates("album_id")
        .set_index("album_id")["title"]
        .to_dict()
    )

    return {
        "album_ids": hierarchical_matrix.index.tolist(),
        "album_titles": album_titles,
        "baseline_matrix": baseline_matrix,
        "hierarchical_matrix": hierarchical_matrix,
        "relationships": relationships,
        "similarity_scores": similarity_scores
    }

def get_album_recommendations(album_id, k=5):
    """Return ranked album recommendations with explanations."""

    model = load_recommendation_model()

    if album_id not in model["album_ids"]:
        return None

    recommendations = get_top_k_recommendations(
        model["similarity_scores"],
        model["album_ids"],
        target_album_id=album_id,
        k=k
    )

    results = []

    for recommendation in recommendations:
        recommended_id = recommendation["album_id"]

        explanations = explain_album_similarity(
            album_a_id=album_id,
            album_b_id=recommended_id,
            baseline_matrix=model["baseline_matrix"],
            hierarchical_matrix=model["hierarchical_matrix"],
            relationships=model["relationships"]
        )

        results.append({
            "album_id": int(recommended_id),
            "title": model["album_titles"][recommended_id],
            "similarity": recommendation["similarity"],
            "explanations": explanations
        })

    return {
        "album_id": int(album_id),
        "title": model["album_titles"][album_id],
        "recommendations": results
    }