from database.connection import get_connection


def get_shared_historical_facts(artist_id_1, artist_id_2):
    """
    Retrieve Wikidata entities shared by two artists.

    Preserve each artist's relationship type so shared
    attributes are not mistaken for direct influence.
    """
    query = """
        SELECT
            f1.property_name,
            f2.property_name,
            f1.value_wikidata_id,
            f1.value_label
        FROM artist_wikidata_facts f1
        JOIN artist_wikidata_facts f2
            ON f1.value_wikidata_id = f2.value_wikidata_id
        WHERE f1.artist_id = %s
          AND f2.artist_id = %s
        ORDER BY
            f1.property_name,
            f2.property_name,
            f1.value_label
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (artist_id_1, artist_id_2),
            )
            rows = cur.fetchall()

    return [
        {
            "source_property": source_property,
            "target_property": target_property,
            "wikidata_id": entity_id,
            "label": label,
        }
        for source_property, target_property, entity_id, label in rows
    ]

# Historical connection categories
GEOGRAPHICAL_PROPERTIES = {
    "birthplace",
    "deathplace",
    "residence",
    "citizenship",
}

MUSICAL_PROPERTIES = {
    "genre",
    "instrument",
    "influenced_by",
}

SOCIAL_HISTORY_ENTITIES = {
    "Q1021386",  # Civil rights advocate
}


def classify_historical_connection(fact):
    """
    Classify a shared Wikidata entity by relationship type.
    """
    source = fact["source_property"]
    target = fact["target_property"]
    entity_id = fact["wikidata_id"]

    if entity_id in SOCIAL_HISTORY_ENTITIES:
        return "historical_social"

    if source in GEOGRAPHICAL_PROPERTIES or target in GEOGRAPHICAL_PROPERTIES:
        return "geographical"

    if source in MUSICAL_PROPERTIES or target in MUSICAL_PROPERTIES:
        return "musical"

    return "professional"


def group_historical_connections(facts):
    """
    Group shared facts into categories without losing their details.
    """
    groups = {
        "historical_social": [],
        "musical": [],
        "geographical": [],
        "professional": [],
    }

    for fact in facts:
        category = classify_historical_connection(fact)
        groups[category].append(fact)

    return groups

def get_historical_connections(artist_id_1, artist_id_2):
    """
    Retrieve and organize shared historical relationships
    between two artists.
    """
    facts = get_shared_historical_facts(artist_id_1, artist_id_2)

    return {
        "source_artist_id": artist_id_1,
        "target_artist_id": artist_id_2,
        "total_shared_facts": len(facts),
        "connections": group_historical_connections(facts),
    }

def get_artist_id(artist_name):
    """Look up an artist ID by name, ignoring case."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT artist_id
                FROM artists
                WHERE LOWER(name) = LOWER(%s)
                ORDER BY artist_id
                LIMIT 1
            """, (artist_name,))

            row = cur.fetchone()

    return row[0] if row else None

def get_artists_by_historical_entity(wikidata_id, limit=50):
    """
    Find artists associated with a Wikidata entity.

    Return the documented property for each association.
    """
    query = """
        SELECT DISTINCT
            a.artist_id,
            a.name,
            f.property_name
        FROM artist_wikidata_facts f
        JOIN artists a
            ON a.artist_id = f.artist_id
        WHERE f.value_wikidata_id = %s
        ORDER BY a.name, a.artist_id, f.property_name
        LIMIT %s
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (wikidata_id, limit))
            rows = cur.fetchall()

    return [
        {
            "artist_id": artist_id,
            "name": name,
            "relationship_type": property_name,
        }
        for artist_id, name, property_name in rows
    ]
