from data_pipeline.musicbrainz_client import get_artist_details
from datetime import date
from data_pipeline.wikidata_client import (
    find_artist_by_musicbrainz_id,
    verify_musicbrainz_match
)

from database.connection import get_connection

BETTY_DAVIS_ID = "bb17dc42-ecaf-42ca-aa35-b23207573060"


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
            INSERT INTO artists (musicbrainz_id, \
                                 wikidata_id, \
                                 name, \
                                 artist_type, \
                                 country, \
                                 begin_date, \
                                 end_date)
            VALUES (%(musicbrainz_id)s, \
                    %(wikidata_id)s, \
                    %(name)s, \
                    %(artist_type)s, \
                    %(country)s, \
                    %(begin_date)s, \
                    %(end_date)s) ON CONFLICT (musicbrainz_id)
        DO \
            UPDATE SET
                wikidata_id = COALESCE ( \
                EXCLUDED.wikidata_id, \
                artists.wikidata_id \
                ), \
                name = EXCLUDED.name, \
                artist_type = EXCLUDED.artist_type, \
                country = EXCLUDED.country, \
                begin_date = EXCLUDED.begin_date, \
                end_date = EXCLUDED.end_date, \
                updated_at = CURRENT_TIMESTAMP \
                RETURNING artist_id; \
            """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, artist_data)
            artist_id = cur.fetchone()[0]

    return artist_id

if __name__ == "__main__":
    artist = extract_artist(BETTY_DAVIS_ID)

    if artist:
        transformed = transform_artist(artist)
        enriched = enrich_artist_with_wikidata(transformed)
        artist_id = load_artist(enriched)

        print("Artist imported successfully!")
        print("Database Artist ID:", artist_id)
        print("Name:", enriched["name"])
        print("MusicBrainz ID:", enriched["musicbrainz_id"])
        print("Wikidata ID:", enriched["wikidata_id"])
    else:
        print("Failed to retrieve artist information.")