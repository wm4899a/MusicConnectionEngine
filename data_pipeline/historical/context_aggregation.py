"""Aggregate historical context matches without inflating evidence."""

from collections import defaultdict


EVIDENCE_PRIORITY = {
    "strong": 3,
    "moderate": 2,
    "contextual": 1,
}


def aggregate_context_matches(matches):
    """Group supporting evidence by artist and historical context."""

    grouped = defaultdict(list)

    for match in matches:
        key = (
            match["artist_id"],
            match["context_entity_id"],
            match["context_type"],
        )

        grouped[key].append(match)

    aggregated = []

    for key, evidence in grouped.items():
        artist_id, context_id, context_type = key

        strongest = max(
            evidence,
            key=lambda match: EVIDENCE_PRIORITY[
                match["evidence_level"]
            ],
        )

        matched_years = set()
        scope_ids = set()
        statement_ids = set()

        for match in evidence:
            scope_ids.add(match["scope_id"])

            year = match.get("matched_year")

            if year is not None:
                matched_years.add(year)

            matched_years.update(
                match.get("overlapping_release_years", [])
            )

            overlap = match.get("temporal_overlap")

            if overlap and overlap["status"] == "overlap":
                matched_years.update(
                    range(
                        overlap["overlap_start"],
                        overlap["overlap_end"] + 1,
                    )
                )

            statement_id = match.get(
                "location_evidence", {}
            ).get("wikidata_statement_id")

            if statement_id:
                statement_ids.add(statement_id)

        aggregated.append({
            "artist_id": artist_id,
            "context_entity_id": context_id,
            "context_type": context_type,
            "context_label": strongest["context_label"],
            "evidence_level": strongest["evidence_level"],
            "matched_years": sorted(matched_years),
            "scope_ids": sorted(scope_ids),
            "statement_ids": sorted(statement_ids),
            "evidence_count": len(evidence),
            "unique_statement_count": len(statement_ids),
            "evidence": evidence,
            "relationship_type": "shared_historical_context",
            "causal_influence_established": False,
        })

    return sorted(
        aggregated,
        key=lambda record: (
            record["artist_id"],
            -EVIDENCE_PRIORITY[record["evidence_level"]],
            record["context_entity_id"],
            record["context_type"],
        ),
    )