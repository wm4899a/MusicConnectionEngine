from data_pipeline.clients.musicbrainz_client import get_artist_details
from datetime import date
from data_pipeline.clients.wikidata_client import (
    find_artist_by_musicbrainz_id,
    verify_musicbrainz_match,
    get_entity_details
)
import argparse
from psycopg.types.json import Jsonb
from database.connection import get_connection


def extract_artist(artist_id):
    return get_artist_details(artist_id)

def parse_musicbrainz_date(value):
    if not value:
        return None

    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None

def transform_artist(artist):
    life_span = artist.get("life-span") or {}

    return {
        "musicbrainz_id": artist.get("id"),
        "name": artist.get("name"),
        "artist_type": artist.get("type"),
        "country": artist.get("country"),
        "begin_date": parse_musicbrainz_date(life_span.get("begin")),
        "end_date": parse_musicbrainz_date(life_span.get("end"))
    }

def enrich_artist_with_wikidata(artist_data):
    musicbrainz_id = artist_data["musicbrainz_id"]

    wikidata_id = find_artist_by_musicbrainz_id(musicbrainz_id)

    if wikidata_id and verify_musicbrainz_match(
        wikidata_id, musicbrainz_id
    ):
        artist_data["wikidata_id"] = wikidata_id
    else:
        artist_data["wikidata_id"] = None

    return artist_data


def load_artist(artist_data):
    query = """
        WITH updated AS (
            UPDATE artists
            SET
                wikidata_id = COALESCE(
                    %(wikidata_id)s,
                    wikidata_id
                ),
                name = %(name)s,
                artist_type = %(artist_type)s,
                country = %(country)s,
                begin_date = %(begin_date)s,
                end_date = %(end_date)s,
                updated_at = CURRENT_TIMESTAMP
            WHERE musicbrainz_id = %(musicbrainz_id)s
            RETURNING artist_id
        )
        SELECT artist_id FROM updated;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, artist_data)
            result = cur.fetchone()

            if result:
                return result[0]

            insert_query = """
                INSERT INTO artists (
                    musicbrainz_id,
                    wikidata_id,
                    name,
                    artist_type,
                    country,
                    begin_date,
                    end_date
                )
                VALUES (
                    %(musicbrainz_id)s,
                    %(wikidata_id)s,
                    %(name)s,
                    %(artist_type)s,
                    %(country)s,
                    %(begin_date)s,
                    %(end_date)s
                )
                ON CONFLICT (musicbrainz_id)
                DO UPDATE SET
                    wikidata_id = COALESCE(
                        EXCLUDED.wikidata_id,
                        artists.wikidata_id
                    ),
                    name = EXCLUDED.name,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING artist_id;
            """

            cur.execute(insert_query, artist_data)
            return cur.fetchone()[0]

def save_artist_source(artist_id, source_name, external_id, raw_data):
    query = """
        INSERT INTO artist_source_records (
            artist_id,
            source_name,
            external_id,
            raw_data
        )
        SELECT %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1
            FROM artist_source_records
            WHERE artist_id = %s
              AND source_name = %s
              AND external_id = %s
              AND raw_data = %s
        );
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    artist_id,
                    source_name,
                    external_id,
                    Jsonb(raw_data),
                    artist_id,
                    source_name,
                    external_id,
                    Jsonb(raw_data)
                )
            )

def import_artist(musicbrainz_id):
    artist = extract_artist(musicbrainz_id)

    if not artist:
        print("Failed to retrieve artist information.")
        return None

    transformed = transform_artist(artist)
    enriched = enrich_artist_with_wikidata(transformed)
    artist_id = load_artist(enriched)

    save_artist_source(
        artist_id=artist_id,
        source_name="MusicBrainz",
        external_id=enriched["musicbrainz_id"],
        raw_data=artist
    )

    if enriched["wikidata_id"]:
        wikidata_id = enriched["wikidata_id"]
        wikidata_response = get_entity_details(wikidata_id)

        if wikidata_response:
            save_artist_source(
                artist_id=artist_id,
                source_name="Wikidata",
                external_id=wikidata_id,
                raw_data=wikidata_response
            )

    return artist_id

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import an artist from MusicBrainz into PostgreSQL."
    )

    parser.add_argument(
        "musicbrainz_id",
        help="MusicBrainz artist identifier"
    )

    args = parser.parse_args()

    artist_id = import_artist(args.musicbrainz_id)

    if artist_id is not None:
        print("Artist imported successfully!")
        print("Database Artist ID:", artist_id)
        print("MusicBrainz ID:", args.musicbrainz_id)
    else:
        print("Artist import failed.")