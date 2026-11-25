from database.connection import get_connection


def get_artist_history(artist_name):
    """
    Retrieve an artist's historical and musical relationships.

    Use stored Wikidata statements to identify preferred
    birthplaces without removing alternative claims.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT artist_id, name, wikidata_id
                FROM artists
                WHERE LOWER(name) = LOWER(%s)
                ORDER BY artist_id
                LIMIT 1
            """, (artist_name,))

            artist = cur.fetchone()

            if artist is None:
                return None

            artist_id, name, wikidata_id = artist

            cur.execute("""
                SELECT
                    property_name,
                    value_wikidata_id,
                    value_label
                FROM artist_wikidata_facts
                WHERE artist_id = %s
                ORDER BY property_name, value_label
            """, (artist_id,))

            rows = cur.fetchall()

            # Read original birthplace statement ranks.
            birthplace_ranks = {}

            if wikidata_id and any(
                row[0] == "birthplace" for row in rows
            ):
                cur.execute("""
                    SELECT raw_data
                    FROM artist_source_records
                    WHERE artist_id = %s
                      AND source_name = 'Wikidata'
                      AND external_id = %s
                    ORDER BY retrieved_at DESC
                    LIMIT 1
                """, (artist_id, wikidata_id))

                source = cur.fetchone()

                if source and isinstance(source[0], dict):
                    entity = (
                        source[0]
                        .get("entities", {})
                        .get(wikidata_id, {})
                    )

                    for claim in entity.get(
                        "claims", {}
                    ).get("P19", []):
                        rank = claim.get("rank", "normal")

                        if rank == "deprecated":
                            continue

                        value = (
                            claim.get("mainsnak", {})
                            .get("datavalue", {})
                            .get("value", {})
                        )

                        if not isinstance(value, dict):
                            continue

                        entity_id = value.get("id")

                        if entity_id:
                            if (
                                entity_id not in birthplace_ranks
                                or rank == "preferred"
                            ):
                                birthplace_ranks[entity_id] = rank

    relationships = {}

    has_preferred_birthplace = (
        "preferred" in birthplace_ranks.values()
    )

    for property_name, entity_id, label in rows:
        fact = {
            "wikidata_id": entity_id,
            "label": label,
        }

        if (
            property_name == "birthplace"
            and entity_id in birthplace_ranks
        ):
            rank = birthplace_ranks[entity_id]

            fact["rank"] = rank
            fact["primary"] = (
                rank == "preferred"
                if has_preferred_birthplace
                else rank == "normal"
            )

        relationships.setdefault(
            property_name, []
        ).append(fact)

    return {
        "artist_id": artist_id,
        "name": name,
        "wikidata_id": wikidata_id,
        "relationships": relationships,
    }
