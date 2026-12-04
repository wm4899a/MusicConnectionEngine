
"""
Import Wikidata historical and musical facts
into the Music Connection Engine database.
"""

import argparse

from database.connection import get_connection
from data_pipeline.clients.wikidata_client import get_artist_historical_data


def import_artist_wikidata_facts(artist_id):
    """
    Retrieve an artist's Wikidata facts and
    store them in PostgreSQL.
    """

    # Step 1: Retrieve the artist's Wikidata ID.
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT name, wikidata_id
                FROM artists
                WHERE artist_id = %s;
                """,
                (artist_id,)
            )

            artist = cur.fetchone()

    if artist is None:
        raise ValueError(f"Artist {artist_id} not found.")

    artist_name, wikidata_id = artist

    if not wikidata_id:
        raise ValueError(
            f"{artist_name} has no Wikidata identifier."
        )

    print(f"Retrieving Wikidata facts for {artist_name}...")

    # Step 2: Fetch historical data.
    data = get_artist_historical_data(wikidata_id)

    # Step 3: Convert properties into database rows.
    facts = []

    for property_name, values in data["properties"].items():
        for value in values:
            facts.append((
                artist_id,
                property_name,
                value["wikidata_id"],
                value["name"]
            ))

    # Step 4: Insert new facts.
    # ON CONFLICT prevents duplicate relationships.
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO artist_wikidata_facts (
                    artist_id,
                    property_name,
                    value_wikidata_id,
                    value_label
                )
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (
                    artist_id,
                    property_name,
                    value_wikidata_id
                )
                DO NOTHING;
                """,
                facts
            )

        conn.commit()

    print(f"Facts retrieved: {len(facts)}")
    print("Import completed successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import an artist's Wikidata facts."
    )

    parser.add_argument(
        "artist_id",
        type=int,
        help="Database artist identifier"
    )

    args = parser.parse_args()

    import_artist_wikidata_facts(args.artist_id)
