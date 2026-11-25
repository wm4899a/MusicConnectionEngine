from ml.feature_engineering import (
    load_album_genres,
    build_genre_matrix,
    load_genre_relationships,
    load_genre_influences,
    build_combined_genre_matrix,
    apply_genre_specificity_weights,
)
from functools import lru_cache
from ml.similarity_model import (
    prepare_sparse_features,
    get_sparse_top_k_recommendations,
)
from ml.explainability import explain_album_similarity

PARENT_WEIGHT = 0.5
INFLUENCE_WEIGHT = 0.25
IDF_STRENGTH = 0.5


@lru_cache(maxsize=1)
def load_recommendation_model():
    """Load album data and prepare similarity matrices."""

    # Load album genre data
    album_data = load_album_genres()
    baseline_matrix = build_genre_matrix(album_data)

    relationships = load_genre_relationships()
    influences = load_genre_influences()

    combined_matrix = build_combined_genre_matrix(
        baseline_matrix,
        relationships,
        influences,
        parent_weight=PARENT_WEIGHT,
        influence_weight=INFLUENCE_WEIGHT,
    )

    weighted_matrix = apply_genre_specificity_weights(
        combined_matrix,
        strength=IDF_STRENGTH,
    )

    features = prepare_sparse_features(weighted_matrix)

    # Create album ID-to-title mapping
    album_titles = (
        album_data.drop_duplicates("album_id")
        .set_index("album_id")["title"]
        .to_dict()
    )

    album_mbids = (
        album_data.drop_duplicates("album_id")
        .set_index("album_id")["musicbrainz_id"]
        .to_dict()
    )

    return {
        "album_ids": weighted_matrix.index.tolist(),
        "album_titles": album_titles,
        "album_mbids": album_mbids,
        "baseline_matrix": baseline_matrix,
        "combined_matrix": combined_matrix,
        "weighted_matrix": weighted_matrix,
        "relationships": relationships,
        "influences": influences,
        "features": features,
    }

def get_album_recommendations(album_id, k=5):
    """Return ranked album recommendations with explanations."""

    model = load_recommendation_model()

    if album_id not in model["album_ids"]:
        return None

    recommendations = get_sparse_top_k_recommendations(
        model["features"],
        model["album_ids"],
        target_album_id=album_id,
        k=k,
    )

    results = []

    for recommendation in recommendations:
        recommended_id = recommendation["album_id"]

        explanations = explain_album_similarity(
            album_a_id=album_id,
            album_b_id=recommended_id,
            baseline_matrix=model["baseline_matrix"],
            hierarchical_matrix=model["weighted_matrix"],
            relationships=model["relationships"],
            influences=model["influences"],
            parent_weight=PARENT_WEIGHT,
            influence_weight=INFLUENCE_WEIGHT,
            unweighted_matrix=model["combined_matrix"],
        )

        mbid = model["album_mbids"].get(recommended_id)

        results.append({
            "album_id": int(recommended_id),
            "title": model["album_titles"][recommended_id],
            "cover_art_url": (
                f"https://coverartarchive.org/"
                f"release-group/{mbid}/front-250"
                if mbid else None
            ),
            "similarity": recommendation["similarity"],
            "explanations": explanations
        })

    return {
        "album_id": int(album_id),
        "title": model["album_titles"][album_id],
        "recommendations": results
    }

def invalidate_recommendation_model():
    """Invalidate cached features after database updates."""
    load_recommendation_model.cache_clear()
