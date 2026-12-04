import argparse
import csv
from pathlib import Path
from data_pipeline.artists.import_artists import import_artist
from data_pipeline.albums.import_albums import (
    import_album_batch,
    get_database_artist_id,
    get_existing_album_mbids,
    extract_albums,
    filter_album_candidates,
)
from database.connection import get_connection

MANIFEST_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "artists"
    / "artist_manifest.csv"
)

PILOT_ARTISTS = {
    "Asha Puthli",
    "Baris Manco",
    "Curtis Mayfield",
    "Miriam Makeba",
    "Nusrat Fateh Ali Khan",
}

def get_verified_artists():
    """Retrieve artists with approved MusicBrainz identifiers."""

    with MANIFEST_PATH.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        artists = list(csv.DictReader(file))

    return [
        artist for artist in artists
        if artist["status"].strip() in {"verified", "verified_existing"}
        and artist["musicbrainz_id"].strip()
    ]

def preview_batch(limit=5, pilot=False, new_only=False):
    """Preview verified artists selected for importing."""

    artists = get_verified_artists()

    if pilot:
        artists = [
            artist for artist in artists
            if artist["original_name"] in PILOT_ARTISTS
        ]

    if new_only:
        artists = [
            artist for artist in artists
            if get_database_artist_id(
                artist["musicbrainz_id"]
            ) is None
        ]

    artists = artists[:limit]

    print("\nMusicConnectionEngine — Batch Import Preview")
    print("-" * 45)

    for artist in artists:
        name = artist["matched_name"] or artist["original_name"]
        print(f"{name} | {artist['musicbrainz_id']}")

    print(f"\nArtists selected: {len(artists)}")

def run_batch(
    limit=5,
    pilot=False,
    album_limit=5,
    new_only=False,
    new_albums_only=False,
    artists_only=False
):
    """Import verified artists and their albums."""

    artists = get_verified_artists()

    if pilot:
        artists = [
            artist for artist in artists
            if artist["original_name"] in PILOT_ARTISTS
        ]

    if new_only:
        artists = [
            artist for artist in artists
            if get_database_artist_id(
                artist["musicbrainz_id"]
            ) is None
        ]

    if limit < 1:
        raise ValueError("limit must be at least 1")

    artists = artists[:limit]

    print(f"\nStarting batch import: {len(artists)} artists")

    succeeded = 0
    failed = 0
    albums_processed = 0

    for artist in artists:
        name = artist["matched_name"] or artist["original_name"]
        mbid = artist["musicbrainz_id"]

        print(f"\nProcessing: {name}", flush=True)

        try:
            artist_id = get_database_artist_id(mbid)

            if artist_id is None:
                artist_id = import_artist(mbid)

            if artist_id is None:
                raise RuntimeError("Artist import failed.")

            if artists_only:
                imported = 0
            else:
                imported = import_album_batch(
                    artist_musicbrainz_id=mbid,
                    limit=album_limit,
                    include_compilations=False,
                    new_only=new_albums_only
                )

            albums_processed += imported

            print(f"Completed: {name} ({imported} albums processed)")
            succeeded += 1

        except Exception as error:
            print(f"Failed: {name} — {error}")
            failed += 1
            continue

    print("\nBatch Import Summary")
    print("-" * 30)
    print(f"Artists succeeded: {succeeded}")
    print(f"Artists failed: {failed}")
    print(f"Albums processed: {albums_processed}")

def show_album_coverage():
    """Display the number of albums associated with each artist."""

    query = """
        SELECT
            ar.name,
            COUNT(DISTINCT aa.album_id) AS album_count
        FROM artists ar
        LEFT JOIN artist_albums aa
            ON ar.artist_id = aa.artist_id
        GROUP BY ar.artist_id, ar.name
        ORDER BY album_count DESC, ar.name;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            results = cur.fetchall()

    print("\nMusicConnectionEngine — Album Coverage")
    print("-" * 50)

    for name, count in results:
        print(f"{name:<35} {count:>3} albums")

def show_full_album_coverage():
    """Compare imported albums with qualifying MusicBrainz releases."""

    artists = get_verified_artists()

    print("\nMusicConnectionEngine — Discography Coverage")
    print("-" * 65)

    for artist in artists:
        mbid = artist["musicbrainz_id"]
        name = artist["matched_name"] or artist["original_name"]

        if get_database_artist_id(mbid) is None:
            continue

        albums = extract_albums(mbid)
        candidates = filter_album_candidates(albums)

        candidate_ids = {album["id"] for album in candidates}

        existing_ids = get_existing_album_mbids(list(candidate_ids))

        imported = len(existing_ids)
        qualifying = len(candidate_ids)

        percentage = (
            imported / qualifying * 100
            if qualifying else 0
        )

        print(
            f"{name:<25} "
            f"{imported:>3}/{qualifying:<3} "
            f"({percentage:.1f}%)"
        )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MusicConnectionEngine batch ingestion"
    )

    parser.add_argument(
        "--preview",
        action="store_true",
        help="Preview verified artists without importing"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of artists"
    )

    parser.add_argument(
        "--pilot",
        action="store_true",
        help="Select the five approved pilot artists"
    )

    parser.add_argument(
        "--import",
        dest="run_import",
        action="store_true",
        help="Import selected artists and their albums"
    )

    parser.add_argument(
        "--album-limit",
        type=int,
        default=5,
        help="Maximum albums per artist"
    )

    parser.add_argument(
        "--new-only",
        action="store_true",
        help="Select only artists not yet in PostgreSQL"
    )

    parser.add_argument(
        "--artists-only",
        action="store_true",
        help="Import artists without importing their albums"
    )

    parser.add_argument(
        "--new-albums-only",
        action="store_true",
        help="Import only albums not already in PostgreSQL"
    )

    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Display current album coverage by artist"
    )

    parser.add_argument(
        "--full-coverage",
        action="store_true",
        help="Compare imported albums against MusicBrainz discographies"
    )

    args = parser.parse_args()

    if args.preview:
        preview_batch(
            limit=args.limit,
            pilot=args.pilot,
            new_only=args.new_only
        )
    elif args.run_import:
        run_batch(
            limit=args.limit,
            pilot=args.pilot,
            album_limit=args.album_limit,
            new_only=args.new_only,
            new_albums_only=args.new_albums_only,
            artists_only=args.artists_only
        )
    elif args.coverage:
        show_album_coverage()
    elif args.full_coverage:
        show_full_album_coverage()
    else:
        parser.print_help()