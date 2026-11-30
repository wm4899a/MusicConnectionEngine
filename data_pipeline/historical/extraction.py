from data_pipeline.historical.properties import (
    ARTIST_ENTITY_PROPERTIES,
    ARTIST_TEMPORAL_PROPERTIES,
    ENTITY_TEMPORAL_PROPERTIES,
)


def extract_valid_claims(entity, property_id, datatype):
    """Yield supported, non-deprecated Wikidata claims."""

    claims = entity.get("claims", {}).get(property_id, [])

    for claim in claims:

        if claim.get("rank", "normal") not in {
            "normal", "preferred"
        }:
            continue

        snak = claim.get("mainsnak", {})

        if snak.get("snaktype") != "value":
            continue

        if snak.get("datatype") != datatype:
            continue

        value = snak.get("datavalue", {}).get("value")

        if not isinstance(value, dict):
            continue

        yield claim, value


def extract_statement_metadata(
    claim,
    subject_qid,
    property_id,
    property_name,
):
    """Preserve statement identity and supporting evidence."""

    statement_id = claim.get("id")

    if not statement_id:
        raise ValueError("Missing Wikidata statement identity.")

    return {
        "wikidata_statement_id": statement_id,
        "property_id": property_id,
        "property_name": property_name,
        "statement_rank": claim.get("rank", "normal"),
        "qualifiers": claim.get("qualifiers") or {},
        "source_references": claim.get("references") or [],
        "source_name": "Wikidata",
        "source_url": (
            f"https://www.wikidata.org/wiki/{subject_qid}"
        ),
    }


def extract_artist_statements(artist_id, entity):
    """Extract explicit artist-to-entity relationships."""

    subject_qid = entity["id"]
    statements = []

    for name, pid in ARTIST_ENTITY_PROPERTIES.items():

        for claim, value in extract_valid_claims(
            entity,
            pid,
            "wikibase-item",
        ):

            target_qid = value.get("id")

            if not target_qid:
                continue

            statement = extract_statement_metadata(
                claim,
                subject_qid,
                pid,
                name,
            )

            statements.append({
                **statement,
                "artist_id": artist_id,
                "subject_wikidata_id": subject_qid,
                "target_wikidata_id": target_qid,
            })

    return statements

def extract_temporal_facts(entity, properties):
    """Extract temporal claims while preserving date precision."""

    subject_qid = entity["id"]
    temporal_facts = []

    for name, pid in properties.items():

        for claim, value in extract_valid_claims(
            entity,
            pid,
            "time",
        ):

            time_value = value.get("time")
            precision = value.get("precision")

            if not time_value:
                continue

            if type(precision) is not int:
                raise ValueError("Missing or invalid time precision.")

            if not 0 <= precision <= 14:
                raise ValueError("Time precision outside valid range.")

            statement = extract_statement_metadata(
                claim,
                subject_qid,
                pid,
                name,
            )

            temporal_facts.append({
                **statement,
                "subject_wikidata_id": subject_qid,
                "time_value": time_value,
                "time_precision": precision,
                "calendar_model": value.get("calendarmodel"),
                "raw_time": value,
            })

    return temporal_facts


def extract_artist_temporal_facts(artist_id, entity):
    """Extract temporal facts associated with an artist."""

    return [
        {
            **fact,
            "artist_id": artist_id,
        }
        for fact in extract_temporal_facts(
            entity,
            ARTIST_TEMPORAL_PROPERTIES,
        )
    ]


def extract_entity_temporal_facts(entity_id, entity):
    """Extract temporal facts associated with a historical entity."""

    return [
        {
            **fact,
            "entity_id": entity_id,
        }
        for fact in extract_temporal_facts(
            entity,
            ENTITY_TEMPORAL_PROPERTIES,
        )
    ]