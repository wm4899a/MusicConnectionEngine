import argparse
import csv
from pathlib import Path
from database.connection import get_connection

from collections import defaultdict
from data_pipeline.artists.verify_artist_manifest import (
    normalize_artist_name,
    read_artist_manifest
)

def load_artist_csv(file_path):
    """Load artist names from an external CSV file."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames or "Artist / Band" not in reader.fieldnames:
            raise ValueError("CSV must contain an 'Artist / Band' column.")

        artists = []

        for row in reader:
            name = (row.get("Artist / Band") or "").strip()

            if name:
                artists.append(name)

    return artists

def find_duplicate_artists(artists):
    """Find artist names that normalize to the same value."""

    grouped = defaultdict(list)

    for name in artists:
        normalized = normalize_artist_name(name)
        grouped[normalized].append(name)

    return {
        normalized: names
        for normalized, names in grouped.items()
        if len(names) > 1
    }

def compare_with_manifest(artists):
    """Identify artists already represented in the manifest."""

    manifest = read_artist_manifest()

    existing_names = set()

    for record in manifest:
        for field in ("original_name", "matched_name"):
            name = (record.get(field) or "").strip()

            if name:
                existing_names.add(normalize_artist_name(name))

    existing = []
    new_candidates = []

    for artist in artists:
        normalized = normalize_artist_name(artist)

        if normalized in existing_names:
            existing.append(artist)
        else:
            new_candidates.append(artist)

    return existing, new_candidates

def compare_with_database(artists):
    """Compare artist names against existing PostgreSQL records."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name FROM artists")
            database_names = {
                normalize_artist_name(row[0])
                for row in cur.fetchall()
            }

    existing = []
    new_candidates = []

    for artist in artists:
        if normalize_artist_name(artist) in database_names:
            existing.append(artist)
        else:
            new_candidates.append(artist)

    return existing, new_candidates

def check_existing_musicbrainz_ids(approval_file):
    """Check approval candidates against existing database artist IDs."""

    with open(approval_file, encoding="utf-8") as file:
        candidates = list(csv.DictReader(file))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT musicbrainz_id
                FROM artists
                WHERE musicbrainz_id IS NOT NULL
            """)

            existing_ids = {row[0] for row in cur.fetchall()}

    duplicates = [
        artist for artist in candidates
        if artist["musicbrainz_id"] in existing_ids
    ]

    candidate_ids = [
        artist["musicbrainz_id"]
        for artist in candidates
        if artist["musicbrainz_id"]
    ]

    print("\nMusicBrainz ID Comparison")
    print("-" * 35)
    print(f"Approval candidates: {len(candidates)}")
    print(f"Already in PostgreSQL: {len(duplicates)}")
    print(f"Duplicate IDs within candidates: {len(candidate_ids) - len(set(candidate_ids))}")
    print(f"Not already in PostgreSQL: {len(candidates) - len(duplicates)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MusicConnectionEngine artist ingestion"
    )

    parser.add_argument(
        "--file",
        required=True,
        help="Path to the artist CSV"
    )

    args = parser.parse_args()

    artists = load_artist_csv(args.file)

    print(f"Successfully loaded {len(artists)} artist entries.")
    print("First five artists:", artists[:5])

    duplicates = find_duplicate_artists(artists)

    print(f"\nDuplicate groups found: {len(duplicates)}")

    for normalized, names in duplicates.items():
        print(f"{normalized}: {names}")

    existing, new_candidates = compare_with_manifest(artists)

    print("\nManifest Comparison")
    print("-" * 30)
    print(f"Already in manifest: {len(existing)}")
    print(f"New candidates: {len(new_candidates)}")

    db_existing, db_new = compare_with_database(artists)

    print("\nDatabase Comparison")
    print("-" * 30)
    print(f"Already in PostgreSQL: {len(db_existing)}")
    print(f"Not matched in PostgreSQL: {len(db_new)}")

    manifest_existing_names = {
        normalize_artist_name(name)
        for name in existing
    }

    database_existing_names = {
        normalize_artist_name(name)
        for name in db_existing
    }

    known_names = manifest_existing_names | database_existing_names

    remaining_candidates = [
        artist for artist in artists
        if normalize_artist_name(artist) not in known_names
    ]

    print("\nCombined Comparison")
    print("-" * 30)
    print(f"Known artists: {len(artists) - len(remaining_candidates)}")
    print(f"Remaining candidates: {len(remaining_candidates)}")

    output_path = Path("data_pipeline/data/artists/incoming/artist_candidates.csv")

    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["original_name"])

        for artist in remaining_candidates:
            writer.writerow([artist])

    print(f"\nCandidate list exported: {output_path}")
    print(f"Candidates exported: {len(remaining_candidates)}")