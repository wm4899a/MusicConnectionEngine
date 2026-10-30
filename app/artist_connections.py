import argparse

from database.connection import get_connection


MUSICAL_RELATIONSHIP_TYPES = {
    "member of band",
    "founder",
    "collaboration",
    "supporting musician",
    "instrumental supporting musician",
    "vocal supporting musician",
}

def find_artist_connections(artist_name):
    """Retrieve documented musical relationships from stored data."""

    query = """
        WITH latest_sources AS (
            SELECT DISTINCT ON (artist_id)
                artist_id,
                raw_data
            FROM artist_source_records
            WHERE source_name = 'MusicBrainz'
            ORDER BY artist_id, retrieved_at DESC, source_record_id DESC
        )
        SELECT DISTINCT
            a.name AS source_artist,
            relation.value ->> 'type' AS relationship_type,
            relation.value ->> 'direction' AS direction,
            relation.value -> 'artist' ->> 'name' AS connected_artist,
            relation.value -> 'artist' ->> 'id' AS connected_mbid,
            connected.artist_id IS NOT NULL AS already_imported

        FROM artists AS a
        JOIN latest_sources AS src
            ON src.artist_id = a.artist_id

        CROSS JOIN LATERAL jsonb_array_elements(
            CASE
                WHEN jsonb_typeof(src.raw_data -> 'relations') = 'array'
                THEN src.raw_data -> 'relations'
                ELSE '[]'::jsonb
            END
        ) AS relation(value)

        LEFT JOIN artists AS connected
            ON connected.musicbrainz_id::text =
               relation.value -> 'artist' ->> 'id'

        WHERE LOWER(a.name) = LOWER(%s)
          AND relation.value ->> 'type' = ANY(%s)
          AND relation.value -> 'artist' ->> 'id' IS NOT NULL

        ORDER BY relationship_type, connected_artist;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (artist_name, sorted(MUSICAL_RELATIONSHIP_TYPES))
            )
            return cur.fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("artist_name")
    args = parser.parse_args()

    connections = find_artist_connections(args.artist_name)

    if not connections:
        print("No documented musical relationships found.")
    else:
        print(f"\nMusical connections for {args.artist_name}")
        print("-" * 55)

        for source, relation, direction, target, mbid, imported in connections:
            status = "in database" if imported else "external reference"

            print(f"{source} — {relation} ({direction}) — {target}")
            print(f"  MusicBrainz ID: {mbid}")
            print(f"  Status: {status}\n")