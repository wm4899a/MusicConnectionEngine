"""Application service for explainable historical recommendations."""

from collections import defaultdict

from database.connection import get_connection

from data_pipeline.historical.profile_repository import (
    load_artist_profiles,
)
from data_pipeline.historical.context_repository import (
    load_approved_context_scopes,
    index_context_scopes,
)
from data_pipeline.historical.geographical_matching import (
    load_geographical_matching_index,
)
from data_pipeline.historical.context_matching import (
    match_artist_contexts_hierarchical,
)
from data_pipeline.historical.context_aggregation import (
    aggregate_context_matches,
)
from data_pipeline.historical.direct_evidence import (
    load_direct_historical_evidence,
    index_direct_historical_matches,
)
from data_pipeline.historical.evidence import (
    merge_historical_evidence,
)
from data_pipeline.historical.catalog_context import (
    index_country_scopes,
    match_catalog_album_contexts,
)
from ml.historical_features import (
    build_historical_feature_matrix,
    apply_historical_specificity_weights,
)
from ml.historical_similarity import (
    get_historical_recommendations,
    explain_historical_similarity,
)
from functools import lru_cache


def build_historical_model(
    specificity_strength=1.0,
    *,
    include_catalog_evidence=False,
):
    """Build historical features and preserve supporting evidence."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT artist_id, name
                FROM artists
                ORDER BY artist_id
            """)

            artists = dict(cur.fetchall())

            artist_countries = {}

            if include_catalog_evidence:
                cur.execute("""
                    SELECT artist_id, country
                    FROM artists
                    ORDER BY artist_id
                """)

                artist_countries = dict(cur.fetchall())

            profiles = load_artist_profiles(
                cur, list(artists)
            )

            scopes = load_approved_context_scopes(cur)
            scope_index = index_context_scopes(scopes)

            geography = load_geographical_matching_index(cur)

            statements = load_direct_historical_evidence(cur)

    raw_matches = [
        match
        for profile in profiles.values()
        for match in match_artist_contexts_hierarchical(
            profile,
            scope_index,
            geography,
            max_depth=5,
            include_career_intervals=True,
        )
    ]

    contextual = aggregate_context_matches(raw_matches)

    direct = [
        match
        for matches in index_direct_historical_matches(
            statements
        ).values()
        for match in matches
    ]

    if include_catalog_evidence:

        country_scopes = index_country_scopes(scopes)

        catalog_matches = [
            match
            for artist_id, profile in profiles.items()
            for match in match_catalog_album_contexts(
                profile,
                artist_countries.get(artist_id),
                country_scopes,
            )
        ]

        connections = merge_historical_evidence(
            contextual,
            direct,
            catalog_matches,
        )

    else:

        connections = merge_historical_evidence(
            contextual,
            direct,
        )

    features = build_historical_feature_matrix(
        artists.keys(),
        connections,
    )

    features = apply_historical_specificity_weights(
        features,
        strength=specificity_strength,
    )

    evidence_index = defaultdict(list)

    for connection in connections:

        key = (
            connection["artist_id"],
            connection["context_entity_id"],
        )

        evidence_index[key].append(connection)

    return {
        "artists": artists,
        "features": features,
        "evidence_index": dict(evidence_index),
    }


def recommend_historical_artists(
    model,
    artist_id,
    top_n=10,
    min_score=0.0,
):
    """Return historical recommendations with source evidence."""

    artists = model["artists"]
    features = model["features"]
    evidence_index = model["evidence_index"]

    if artist_id not in artists:
        return None

    source_index = features["artist_index"][artist_id]

    recommendations = get_historical_recommendations(
        features,
        artist_id,
        top_n=top_n,
        min_score=min_score,
    )

    results = []

    for recommendation in recommendations:

        target_id = recommendation["artist_id"]

        explanation = explain_historical_similarity(
            features,
            artist_id,
            target_id,
        )

        for context in explanation["shared_contexts"]:

            context_id = context["context_entity_id"]

            context["specificity_weight"] = (
                features["context_specificity"][context_id]
            )

            context["source_evidence"] = evidence_index.get(
                (artist_id, context_id),
                [],
            )

            context["target_evidence"] = evidence_index.get(
                (target_id, context_id),
                [],
            )

        results.append({
            "artist_id": target_id,
            "name": artists[target_id],
            "historical_similarity": (
                recommendation["historical_similarity"]
            ),
            "explanation": explanation,
        })

    return {
        "artist_id": artist_id,
        "name": artists[artist_id],
        "historical_features_available": bool(
            features["available"][source_index]
        ),
        "specificity_strength": features[
            "specificity_strength"
        ],
        "recommendation_count": len(results),
        "recommendations": results,
        "causal_influence_established": False,
    }

@lru_cache(maxsize=1)
def load_historical_model():
    """Load and reuse the historical recommendation model."""

    return build_historical_model(
        specificity_strength=1.0
    )


def clear_historical_model_cache():
    """Invalidate historical features after evidence updates."""

    load_historical_model.cache_clear()

def browse_historical_contexts(model):
    """Group existing historical evidence by context."""

    contexts = {}

    for (artist_id, context_id), records in model["evidence_index"].items():

        if not records:
            continue

        context = contexts.setdefault(context_id, {
            "context_entity_id": context_id,
            "context_label": records[0]["context_label"],
            "artists": [],
        })

        direct = any(
            record.get("direct_evidence")
            for record in records
        )

        contextual_levels = sorted({
            record["strongest_contextual_level"]
            for record in records
            if record.get("strongest_contextual_level")
        })

        context["artists"].append({
            "artist_id": artist_id,
            "name": model["artists"][artist_id],
            "has_direct_evidence": direct,
            "contextual_levels": contextual_levels,
            "evidence_records": records,
        })

    for context in contexts.values():

        context["artists"].sort(
            key=lambda artist: (
                artist["name"].casefold(),
                artist["artist_id"],
            )
        )

        context["artist_count"] = len(context["artists"])

    return sorted(
        contexts.values(),
        key=lambda context: (
            context["context_label"].casefold(),
            context["context_entity_id"],
        )
    )
