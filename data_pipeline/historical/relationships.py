from data_pipeline.historical.extraction import (
    extract_valid_claims,
    extract_statement_metadata,
)


ENTITY_RELATIONSHIP_PROPERTIES = {
    # Classification
    "instance_of": "P31",
    "subclass_of": "P279",

    # Historical and structural context
    "part_of": "P361",
    "has_part": "P527",
    "participant": "P710",

    # Geography and cultural origins
    "country": "P17",
    "country_of_origin": "P495",
    "administrative_location": "P131",
    "location": "P276",
    "continent": "P30",

    # Musical and cultural transmission
    "influenced_by": "P737",
    "movement": "P135",
    "student_of": "P1066",
    "student": "P802",

    # Institutional relationships
    "founded_by": "P112",
    "member_of": "P463",
    "educated_at": "P69",
    "record_label": "P264",

    # Historical succession
    "follows": "P155",
    "followed_by": "P156",
    "replaces": "P1365",
    "replaced_by": "P1366",
}


def extract_entity_relationships(entity):
    """Extract explicit directed relationships between entities."""

    source_qid = entity["id"]
    relationships = []
    statement_ids = set()

    for name, pid in ENTITY_RELATIONSHIP_PROPERTIES.items():

        for claim, value in extract_valid_claims(
            entity,
            pid,
            "wikibase-item",
        ):

            target_qid = value.get("id")

            if not target_qid:
                continue

            if target_qid == source_qid:
                continue

            metadata = extract_statement_metadata(
                claim,
                source_qid,
                pid,
                name,
            )

            sid = metadata["wikidata_statement_id"]

            if sid in statement_ids:
                raise ValueError(
                    f"Duplicate entity relationship: {sid}"
                )

            statement_ids.add(sid)

            relationships.append({
                **metadata,
                "source_wikidata_id": source_qid,
                "target_wikidata_id": target_qid,
                "relationship_type": name,
            })

    return relationships