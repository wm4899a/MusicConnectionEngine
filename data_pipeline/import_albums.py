from data_pipeline.musicbrainz_client import get_artist_albums
from data_pipeline.import_artists import parse_musicbrainz_date
from database.connection import get_connection
import argparse


def extract_albums(artist_musicbrainz_id):
    response = get_artist_albums(artist_musicbrainz_id)

    if not response:
        return []

    return response.get("release-groups", [])

def filter_studio_album_candidates(albums):
    filtered = []

    for album in albums:
        primary_type = album.get("primary-type")
        secondary_types = album.get("secondary-types") or []

        if primary_type == "Album" and not secondary_types:
            filtered.append(album)

    return filtered


def transform_album(album):
    release_date_raw = album.get("first-release-date") or None

    if release_date_raw:
        if len(release_date_raw) == 4:
            precision = "year"
        elif len(release_date_raw) == 7:
            precision = "month"
        elif len(release_date_raw) == 10:
            precision = "day"
        else:
            precision = None
    else:
        precision = None

    return {
        "musicbrainz_id": album.get("id"),
        "title": album.get("title"),
        "release_date": parse_musicbrainz_date(release_date_raw),
        "release_date_raw": release_date_raw,
        "release_date_precision": precision,
        "country": None,
        "city_or_scene": None,
        "sonic_description": None,
        "notes": None
    }


def load_album(album_data):
    update_query = """
        UPDATE albums
        SET
            title = %(title)s,
            release_date = %(release_date)s,
            release_date_raw = %(release_date_raw)s,
            release_date_precision = %(release_date_precision)s,
            updated_at = CURRENT_TIMESTAMP
        WHERE musicbrainz_id = %(musicbrainz_id)s
        RETURNING album_id;
    """

    insert_query = """
        INSERT INTO albums (
            musicbrainz_id,
            title,
            release_date,
            release_date_raw,
            release_date_precision,
            country,
            city_or_scene,
            sonic_description,
            notes
        )
        VALUES (
            %(musicbrainz_id)s,
            %(title)s,
            %(release_date)s,
            %(release_date_raw)s,
            %(release_date_precision)s,
            %(country)s,
            %(city_or_scene)s,
            %(sonic_description)s,
            %(notes)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            release_date = EXCLUDED.release_date,
            release_date_raw = EXCLUDED.release_date_raw,
            release_date_precision = EXCLUDED.release_date_precision,
            updated_at = CURRENT_TIMESTAMP
        RETURNING album_id;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(update_query, album_data)
            result = cur.fetchone()

            if result:
                return result[0]

            cur.execute(insert_query, album_data)
            return cur.fetchone()[0]

def link_artist_album(artist_id, album_id, artist_role="primary"):
    query = """
        INSERT INTO artist_albums (
            artist_id,
            album_id,
            artist_role
        )
        VALUES (%s, %s, %s)
        ON CONFLICT (artist_id, album_id)
        DO UPDATE SET
            artist_role = EXCLUDED.artist_role;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (artist_id, album_id, artist_role)
            )

def get_database_artist_id(musicbrainz_id):
    query = """
        SELECT artist_id
        FROM artists
        WHERE musicbrainz_id = %s;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (musicbrainz_id,))
            result = cur.fetchone()

    return result[0] if result else None

def import_album_batch(artist_musicbrainz_id, limit=5):
    artist_id = get_database_artist_id(artist_musicbrainz_id)

    if artist_id is None:
        raise ValueError(
            "Artist not found in PostgreSQL. Import the artist first."
        )

    albums = extract_albums(artist_musicbrainz_id)
    candidates = filter_studio_album_candidates(albums)

    print("Total release groups:", len(albums))
    print("Studio album candidates:", len(candidates))
    print("Albums selected for import:", min(limit, len(candidates)))

    imported = 0

    for album in candidates[:limit]:
        transformed = transform_album(album)

        database_album_id = load_album(transformed)

        link_artist_album(
            artist_id=artist_id,
            album_id=database_album_id
        )

        print(
            f"Imported: {transformed['title']} "
            f"(Album ID: {database_album_id})"
        )

        imported += 1

    return imported


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import an artist's albums from MusicBrainz."
    )

    parser.add_argument(
        "musicbrainz_id",
        help="MusicBrainz artist identifier"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of albums to import (default: 5)"
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")

    total_imported = import_album_batch(
        artist_musicbrainz_id=args.musicbrainz_id,
        limit=args.limit
    )

    print(f"\nBatch completed: {total_imported} albums processed.")

