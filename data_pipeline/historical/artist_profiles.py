from data_pipeline.historical.temporal import (
    interpret_year_interval,
)


LOCATION_EVIDENCE_TYPES = {
    "work_location": "professional_activity",
    "residence": "documented_presence",
    "formation_location": "group_formation",
    "birthplace": "biographical_origin",
    "country_of_origin": "geographical_origin",
    "citizenship": "national_affiliation",
    "deathplace": "biographical_endpoint",
    "location": "unspecified_location",
}


ACTIVITY_TEMPORAL_PROPERTIES = {
    "work_period_start",
    "work_period_end",
    "inception",
    "dissolution",
}


LIFESPAN_TEMPORAL_PROPERTIES = {
    "birth_date",
    "death_date",
}


SUPPORTED_CALENDAR = (
    "http://www.wikidata.org/entity/Q1985727"
)


def classify_location_evidence(property_name):
    """Classify the meaning of a geographical statement."""

    return LOCATION_EVIDENCE_TYPES.get(property_name)


def classify_temporal_evidence(property_name):
    """Distinguish activity evidence from lifespan evidence."""

    if property_name in ACTIVITY_TEMPORAL_PROPERTIES:
        return "activity_boundary"

    if property_name in LIFESPAN_TEMPORAL_PROPERTIES:
        return "lifespan_boundary"

    return None


def extract_supported_interval(raw_time):
    """Interpret supported Gregorian temporal evidence."""

    if not isinstance(raw_time, dict):
        return None

    if raw_time.get("calendarmodel") != SUPPORTED_CALENDAR:
        return None

    try:
        return interpret_year_interval(raw_time)

    except (TypeError, ValueError, OverflowError):
        return None


def build_location_evidence(statement):
    """Preserve the meaning and provenance of a location fact."""

    property_name = statement["property_name"]

    evidence_type = classify_location_evidence(
        property_name
    )

    if evidence_type is None:
        return None

    if statement.get("statement_rank") not in {
        "normal",
        "preferred",
    }:
        return None

    return {
        "entity_id": statement["entity_id"],
        "property_name": property_name,
        "evidence_type": evidence_type,
        "qualifiers": statement.get("qualifiers") or {},
        "wikidata_statement_id": statement[
            "wikidata_statement_id"
        ],
        "statement_rank": statement["statement_rank"],
        "source_name": statement.get("source_name"),
        "source_url": statement.get("source_url"),
        "source_references": (
            statement.get("source_references") or []
        ),
    }


def build_temporal_evidence(statement):
    """Preserve an interpreted temporal statement."""

    property_name = statement["property_name"]

    evidence_type = classify_temporal_evidence(
        property_name
    )

    if evidence_type is None:
        return None

    if statement.get("statement_rank") not in {
        "normal",
        "preferred",
    }:
        return None

    interval = extract_supported_interval(
        statement.get("raw_time")
    )

    if interval is None:
        return None

    return {
        "property_name": property_name,
        "evidence_type": evidence_type,
        "start_year": interval.start_year,
        "end_year": interval.end_year,
        "precision": interval.precision,
        "wikidata_statement_id": statement[
            "wikidata_statement_id"
        ],
        "statement_rank": statement["statement_rank"],
        "source_name": statement.get("source_name"),
        "source_url": statement.get("source_url"),
        "source_references": (
            statement.get("source_references") or []
        ),
        "qualifiers": statement.get("qualifiers") or {},
    }


def build_artist_profile(
    artist_id,
    location_statements,
    temporal_statements,
):
    """Construct an evidence-preserving historical profile."""

    profile = {
        "artist_id": artist_id,
        "locations": [],
        "activity_boundaries": [],
        "lifespan_boundaries": [],
    }

    for statement in location_statements:

        if statement["artist_id"] != artist_id:
            raise ValueError(
                "Location statement belongs to another artist."
            )

        evidence = build_location_evidence(statement)

        if evidence is not None:
            profile["locations"].append(evidence)

    for statement in temporal_statements:

        if statement["artist_id"] != artist_id:
            raise ValueError(
                "Temporal statement belongs to another artist."
            )

        evidence = build_temporal_evidence(statement)

        if evidence is None:
            continue

        if evidence["evidence_type"] == "activity_boundary":
            profile["activity_boundaries"].append(evidence)

        elif evidence["evidence_type"] == "lifespan_boundary":
            profile["lifespan_boundaries"].append(evidence)

    return profile