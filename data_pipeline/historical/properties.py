from data_pipeline.clients.wikidata_client import (
    HISTORICAL_PROPERTIES as EXISTING_PROPERTIES,
)


ARTIST_ENTITY_PROPERTIES = {
    **EXISTING_PROPERTIES,
    "movement": "P135",
    "participant_in": "P1344",
    "significant_event": "P793",
    "work_location": "P937",
    "formation_location": "P740",
    "country_of_origin": "P495",
    "student_of": "P1066",
    "student": "P802",
    "member_of": "P463",
    "languages": "P1412",
    "educated_at": "P69",
    "record_label": "P264",
    "conflict": "P607",
    "instance_of": "P31",
}


ARTIST_TEMPORAL_PROPERTIES = {
    "birth_date": "P569",
    "death_date": "P570",
    "work_period_start": "P2031",
    "work_period_end": "P2032",
    "inception": "P571",
    "dissolution": "P576",
}


PROPERTY_CATEGORIES = {
    "historical_social": frozenset({
        "movement",
        "participant_in",
        "significant_event",
        "conflict",
    }),

    "geographical": frozenset({
        "birthplace",
        "deathplace",
        "residence",
        "citizenship",
        "work_location",
        "formation_location",
        "country_of_origin",
    }),

    "musical_lineage": frozenset({
        "student_of",
        "student",
        "influenced_by",
    }),

    "institutional_professional": frozenset({
        "educated_at",
        "member_of",
        "record_label",
        "occupation",
    }),

    "musical_linguistic": frozenset({
        "genre",
        "instrument",
        "languages",
    }),

    "structural": frozenset({
        "instance_of",
    }),
}


def get_property_category(property_name):
    """Return the functional category of a historical property."""

    for category, properties in PROPERTY_CATEGORIES.items():
        if property_name in properties:
            return category

    return None

# --------------------------------------------------
# EXPANDED HISTORICAL AND CULTURAL PROPERTIES
# --------------------------------------------------

ADDITIONAL_ARTIST_ENTITY_PROPERTIES = {
    "field_of_work": "P101",
    "has_part": "P527",
    "employer": "P108",
    "native_language": "P103",
    "writing_language": "P6886",
    "country": "P17",
    "position_held": "P39",
    "works_in_collection": "P6379",
    "founded_by": "P112",
    "headquarters_location": "P159",
    "military_branch": "P241",
    "location": "P276",
    "part_of": "P361",
    "time_period": "P2348",
    "affiliation": "P1416",
}

ARTIST_ENTITY_PROPERTIES.update(
    ADDITIONAL_ARTIST_ENTITY_PROPERTIES
)

# Categorize newly supported historical properties.

ADDITIONAL_PROPERTY_CATEGORIES = {
    "field_of_work": "institutional_professional",
    "has_part": "structural",
    "employer": "institutional_professional",
    "native_language": "musical_linguistic",
    "writing_language": "musical_linguistic",
    "country": "geographical",
    "position_held": "institutional_professional",
    "works_in_collection": "institutional_professional",
    "founded_by": "institutional_professional",
    "headquarters_location": "geographical",
    "military_branch": "historical_social",
    "location": "geographical",
    "part_of": "structural",
    "time_period": "historical_social",
    "affiliation": "institutional_professional",
}

for property_name, category in ADDITIONAL_PROPERTY_CATEGORIES.items():
    PROPERTY_CATEGORIES[category] = (
        PROPERTY_CATEGORIES[category]
        | frozenset({property_name})
    )

ENTITY_TEMPORAL_PROPERTIES = {
    "start_time": "P580",
    "end_time": "P582",
    "point_in_time": "P585",
    "inception": "P571",
    "dissolution": "P576",
}