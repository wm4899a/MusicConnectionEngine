from data_pipeline.clients.musicbrainz_client import (
    get_artist_albums,
    get_album_details
)
from data_pipeline.artists.import_artists import (
    parse_musicbrainz_date,
    import_artist
)
from database.connection import get_connection
import argparse
from psycopg.types.json import Jsonb
from data_pipeline.genres.import_genres import import_album_genres


def extract_albums(artist_musicbrainz_id):
    """Retrieve albums, distinguishing API failures from empty results."""
    response = get_artist_albums(artist_musicbrainz_id)

    if response is None:
        raise RuntimeError(
            f"MusicBrainz album retrieval failed for "
            f"{artist_musicbrainz_id}"
        )

    return response.get("release-groups", [])


def filter_album_candidates(albums, include_compilations=False):
    filtered = []

    for album in albums:
        primary_type = album.get("primary-type")
        secondary_types = album.get("secondary-types") or []

        if primary_type != "Album":
            continue

        if not secondary_types:
            filtered.append(album)
        elif include_compilations and secondary_types == ["Compilation"]:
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
        "primary_type": album.get("primary-type"),
        "secondary_types": album.get("secondary-types") or [],
        "release_date": parse_musicbrainz_date(release_date_raw),
        "release_date_raw": release_date_raw,
        "release_date_precision": precision,
        "country": None,
        "city_or_scene": None,
        "sonic_description": None,
        "notes": None
    }

def extract_artist_credits(album_details):
    credits = []

    for credit in album_details.get("artist-credit", []):
        if not isinstance(credit, dict):
            continue

        artist = credit.get("artist")

        if not artist:
            continue

        credits.append({
            "musicbrainz_id": artist.get("id"),
            "name": artist.get("name"),
            "credited_as": credit.get("name")
        })

    return credits


def link_album_credits(album_id, album_details):
    credits = extract_artist_credits(album_details)

    linked_count = 0
    missing_count = 0

    for credit in credits:
        musicbrainz_id = credit["musicbrainz_id"]

        if not musicbrainz_id:
            missing_count += 1
            continue

        artist_id = get_database_artist_id(musicbrainz_id)

        if artist_id is None:
            print(f"Importing missing artist: {credit['name']}")

            artist_id = import_artist(musicbrainz_id)

            if artist_id is None:
                print(f"Could not import artist: {credit['name']}")
                missing_count += 1
                continue

        link_artist_album(
            artist_id=artist_id,
            album_id=album_id,
            artist_role="primary",
            credited_as=credit["credited_as"]
        )

        linked_count += 1

    print(
        f"Artist credits: {linked_count} linked, "
        f"{missing_count} missing"
    )

    return linked_count, missing_count

def load_album(album_data):
    update_query = """
        UPDATE albums
        SET
            title = %(title)s,
            primary_type = %(primary_type)s,
            secondary_types = %(secondary_types)s,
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
            primary_type,
            secondary_types,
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
            %(primary_type)s,
            %(secondary_types)s,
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
            primary_type = EXCLUDED.primary_type,
            secondary_types = EXCLUDED.secondary_types,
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


def save_album_source(album_id, source_name, external_id, raw_data):
    query = """
        INSERT INTO album_source_records (
            album_id,
            source_name,
            external_id,
            raw_data
        )
        SELECT %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1
            FROM album_source_records
            WHERE album_id = %s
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
                    album_id,
                    source_name,
                    external_id,
                    Jsonb(raw_data),
                    album_id,
                    source_name,
                    external_id,
                    Jsonb(raw_data)
                )
            )


def link_artist_album(
    artist_id,
    album_id,
    artist_role="primary",
    credited_as=None
):
    query = """
        INSERT INTO artist_albums (
            artist_id,
            album_id,
            artist_role,
            credited_as
        )
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (artist_id, album_id)
        DO UPDATE SET
            artist_role = EXCLUDED.artist_role,
            credited_as = COALESCE(
                EXCLUDED.credited_as,
                artist_albums.credited_as
            );
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    artist_id,
                    album_id,
                    artist_role,
                    credited_as
                )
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

def get_existing_album_mbids(musicbrainz_ids):
    """Return MusicBrainz IDs already stored in PostgreSQL."""

    if not musicbrainz_ids:
        return set()

    query = """
        SELECT musicbrainz_id
        FROM albums
        WHERE musicbrainz_id = ANY(%s::uuid[]);
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (musicbrainz_ids,))
            rows = cur.fetchall()

    return {str(row[0]) for row in rows}

def import_album_batch(
        artist_musicbrainz_id,
        limit=5,
        include_compilations=False,
        new_only=False
):

    artist_id = get_database_artist_id(artist_musicbrainz_id)

    if artist_id is None:
        raise ValueError(
            "Artist not found in PostgreSQL. Import the artist first."
        )

    albums = extract_albums(artist_musicbrainz_id)
    candidates = filter_album_candidates(
        albums,
        include_compilations=include_compilations
    )

    candidates.sort(
        key=lambda album: (
            album.get("first-release-date") or "9999",
            album.get("id") or ""
        )
    )

    if new_only:
        candidate_ids = [
            album["id"] for album in candidates
        ]

        existing_ids = get_existing_album_mbids(candidate_ids)

        candidates = [
            album for album in candidates
            if album["id"] not in existing_ids
        ]

    print("Total release groups:", len(albums))
    print("Qualifying album release groups:", len(candidates))
    print(
        "Albums selected for import:",
        len(candidates) if limit is None else min(limit, len(candidates))
    )

    imported = 0

    for album in candidates if limit is None else candidates[:limit]:
        album_details = get_album_details(album["id"])

        if album_details is None:
            raise RuntimeError(
                f"MusicBrainz album details unavailable for "
                f"{album['id']} ({album.get('title')})"
            )

        transformed = transform_album(album)

        database_album_id = load_album(transformed)

        link_album_credits(
            album_id=database_album_id,
            album_details=album_details
        )

        import_album_genres(
            album_id=database_album_id,
            album_details=album_details
        )

        save_album_source(
            album_id=database_album_id,
            source_name="MusicBrainz",
            external_id=transformed["musicbrainz_id"],
            raw_data=album_details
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

    parser.add_argument(
        "--include-compilations",
        action="store_true",
        help="Include compilation albums in the import"
    )

    parser.add_argument(
        "--new-only",
        action="store_true",
        help="Import only albums not already in PostgreSQL"
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")

    total_imported = import_album_batch(
        artist_musicbrainz_id=args.musicbrainz_id,
        limit=args.limit,
        include_compilations=args.include_compilations,
        new_only=args.new_only
    )

    print(f"\nBatch completed: {total_imported} albums processed.")

