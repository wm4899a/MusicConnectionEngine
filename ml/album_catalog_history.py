"""Album-specific historical features from chronological evidence."""

from collections import defaultdict

from data_pipeline.historical.evidence import (
    CONTEXTUAL_EVIDENCE_WEIGHTS,
)

from ml.historical_features import (
    build_historical_feature_matrix,
    apply_historical_specificity_weights,
)


def build_album_catalog_features(
    album_ids,
    catalog_records,
    specificity_strength=1.0,
    *,
    contextual_records=(),
    release_market_records=(),
):
    """Construct album-context features without artist inheritance."""

    album_ids = sorted(set(album_ids))
    known_albums = set(album_ids)

    grouped = defaultdict(list)
    seen = set()

    for record in [
        *catalog_records,
        *contextual_records,
        *release_market_records,
    ]:

        evidence_type = record.get("evidence_type")

        if evidence_type not in {
            "catalog_country_release_overlap",
            "artist_context_release_overlap",
            "release_market_overlap",
        }:
            continue

        if (
            evidence_type == "artist_context_release_overlap"
            and record.get("evidence_level")
                not in CONTEXTUAL_EVIDENCE_WEIGHTS
        ):
            continue

        album_id = record["album_id"]

        if album_id not in known_albums:
            continue

        context_id = record["context_entity_id"]

        identity = (
            album_id,
            record.get("artist_id"),
            record.get("release_id"),
            context_id,
            record["context_type"],
            record["scope_id"],
            record["release_year"],
            evidence_type,
            record.get("evidence_level"),
            repr(record.get("historical_evidence")),
        )

        if identity in seen:
            continue

        seen.add(identity)

        grouped[(album_id, context_id)].append(
            dict(record)
        )

    connections = []

    for (album_id, context_id), records in sorted(
        grouped.items()
    ):

        contextual_levels = [
            record["evidence_level"]
            for record in records
            if record["evidence_type"]
                == "artist_context_release_overlap"
        ]

        strongest = max(
            contextual_levels,
            key=CONTEXTUAL_EVIDENCE_WEIGHTS.get,
            default=None,
        )

        connections.append({
            # Adapt album IDs to the existing generic
            # sparse feature construction interface.
            "artist_id": album_id,
            "context_entity_id": context_id,
            "context_label": records[0]["context_label"],
            "catalog_evidence": [
                record for record in records
                if record["evidence_type"]
                    == "catalog_country_release_overlap"
            ],
            "release_market_evidence": [
                record for record in records
                if record["evidence_type"]
                    == "release_market_overlap"
            ],
            "strongest_contextual_level": strongest,
        })

    features = build_historical_feature_matrix(
        album_ids,
        connections,
    )

    features = apply_historical_specificity_weights(
        features,
        strength=specificity_strength,
    )

    return {
        "features": features,
        "album_ids": album_ids,
        "evidence_index": dict(grouped),
        "entity_type": "album",
    }
