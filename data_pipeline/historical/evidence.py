"""Combine direct and contextual historical evidence."""

from data_pipeline.historical.context_aggregation import (
    EVIDENCE_PRIORITY,
)


def merge_historical_evidence(
    contextual_connections,
    direct_matches,
    catalog_matches=(),
):
    """Consolidate historical evidence by artist and context."""

    connections = {}

    def get_connection(record):

        key = (
            record["artist_id"],
            record["context_entity_id"],
            record["context_type"],
        )

        if key not in connections:

            connections[key] = {
                "artist_id": record["artist_id"],
                "context_entity_id": record["context_entity_id"],
                "context_wikidata_id": None,
                "context_label": record["context_label"],
                "context_type": record["context_type"],
                "contextual_evidence": [],
                "direct_evidence": [],
                "strongest_contextual_level": None,
                "direct_relationship_types": set(),
                "reference_qualities": set(),
                "matched_years": set(),
                "statement_ids": set(),
                "causal_influence_established": False,
            }

        return connections[key]

    for record in contextual_connections:

        connection = get_connection(record)

        connection["contextual_evidence"].append(record)

        level = record["evidence_level"]
        previous = connection["strongest_contextual_level"]

        if (
            previous is None
            or EVIDENCE_PRIORITY[level]
            > EVIDENCE_PRIORITY[previous]
        ):
            connection["strongest_contextual_level"] = level

        connection["matched_years"].update(
            record.get("matched_years", [])
        )

        connection["statement_ids"].update(
            record.get("statement_ids", [])
        )

    for record in direct_matches:

        connection = get_connection(record)

        connection["context_wikidata_id"] = (
            record["context_wikidata_id"]
        )

        connection["direct_evidence"].append(record)

        connection["direct_relationship_types"].add(
            record["relationship_type"]
        )

        connection["reference_qualities"].add(
            record["reference_quality"]
        )

        statement_id = record.get(
            "statement_evidence", {}
        ).get("wikidata_statement_id")

        if statement_id:
            connection["statement_ids"].add(statement_id)

    # Preserve catalog evidence separately from documented
    # historical statements and geographical associations.
    catalog_seen = set()

    for record in catalog_matches:

        if record.get("evidence_type") != "catalog_country_release_overlap":
            continue

        identity = (
            record["artist_id"],
            record["album_id"],
            record["context_entity_id"],
            record["context_type"],
            record["scope_id"],
            record["release_year"],
        )

        if identity in catalog_seen:
            continue

        catalog_seen.add(identity)

        connection = get_connection(record)

        connection.setdefault(
            "catalog_evidence", []
        ).append(dict(record))

        connection["has_catalog_evidence"] = True

    for connection in connections.values():

        connection["has_direct_evidence"] = bool(
            connection["direct_evidence"]
        )

        connection["has_contextual_evidence"] = bool(
            connection["contextual_evidence"]
        )

        for field in (
            "direct_relationship_types",
            "reference_qualities",
            "matched_years",
            "statement_ids",
        ):
            connection[field] = sorted(connection[field])

        connection["unique_statement_count"] = len(
            connection["statement_ids"]
        )

    return [
        connections[key]
        for key in sorted(connections)
    ]

CONTEXTUAL_EVIDENCE_WEIGHTS = {
    "strong": 0.75,
    "moderate": 0.45,
    "contextual": 0.15,
}

DIRECT_REFERENCE_WEIGHTS = {
    "source_identified": 0.60,
    "import_only": 0.25,
    "other_reference": 0.10,
    "unreferenced": 0.10,
}


# Conservative initial heuristic, not a calibrated probability.
CATALOG_EVIDENCE_WEIGHT = 0.075
RELEASE_MARKET_EVIDENCE_WEIGHT = 0.10


def calculate_historical_evidence_weight(connection):
    """Return the strongest eligible historical evidence weight."""

    weights = [0.0]

    contextual_level = connection.get(
        "strongest_contextual_level"
    )

    if contextual_level is not None:
        weights.append(
            CONTEXTUAL_EVIDENCE_WEIGHTS.get(
                contextual_level, 0.0
            )
        )

    for evidence in connection.get("direct_evidence", []):

        if evidence.get("review_status") in {
            "rejected",
            "questionable",
        }:
            continue

        if evidence.get("independently_verified"):

            weights.append(1.0)

        else:

            weights.append(
                DIRECT_REFERENCE_WEIGHTS.get(
                    evidence.get("reference_quality"),
                    0.0,
                )
            )

    if any(
        evidence.get("evidence_type")
        == "catalog_country_release_overlap"
        for evidence in connection.get("catalog_evidence", [])
    ):
        weights.append(CATALOG_EVIDENCE_WEIGHT)

    if any(
        evidence.get("evidence_type") == "release_market_overlap"
        for evidence in connection.get("release_market_evidence", [])
    ):
        weights.append(RELEASE_MARKET_EVIDENCE_WEIGHT)

    return max(weights)
