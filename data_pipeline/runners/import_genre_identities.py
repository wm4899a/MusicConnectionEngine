import csv
from pathlib import Path
from uuid import UUID
from collections import defaultdict

from database.connection import get_connection
from data_pipeline.genres.import_genre_external_ids import (
    link_genre_wikidata_id,
)

DATA_DIR = Path("data_pipeline/data/genres")

SOURCE_FILES = [
    "reverse_subgenre_candidates.csv",
    "wikidata_candidates_batch50.csv",
    "wikidata_candidates_pilot.csv",
    "genre_identity_discovery.csv",
]


def read_identity_candidates(data_dir=DATA_DIR):
    """Read unique MusicBrainz-to-Wikidata identity pairs."""

    identities = {}

    for filename in SOURCE_FILES:
        path = data_dir / filename

        with path.open(newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)

            for row in reader:
                if row.get("status") in {"identity_conflict", "ambiguous"}:
                    continue

                mbid = row.get("source_mbid", "").strip()
                qid = row.get("source_qid", "").strip()

                if not mbid or not qid:
                    continue

                # Validate MusicBrainz UUID.
                try:
                    mbid = str(UUID(mbid))
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid MusicBrainz ID in {filename}: {mbid}"
                    ) from exc

                # Preserve the source files for later auditing.
                key = (mbid, qid)

                if key not in identities:
                    identities[key] = {
                        "musicbrainz_id": mbid,
                        "wikidata_id": qid,
                        "source_file": filename,
                    }

    return list(identities.values())

def validate_identity_candidates(candidates):
    """Separate verified identities from unmatched or conflicting ones."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT genre_id, name, musicbrainz_id
                FROM genres
                WHERE musicbrainz_id IS NOT NULL
            """)

            genres = {
                str(mbid): (genre_id, name)
                for genre_id, name, mbid in cur.fetchall()
            }

    verified = []
    unmatched = []
    conflicts = []

    qid_to_genres = defaultdict(set)
    genre_to_qids = defaultdict(set)

    # First pass: identify all competing mappings.
    for candidate in candidates:
        mbid = candidate["musicbrainz_id"]
        qid = candidate["wikidata_id"]

        if mbid not in genres:
            continue

        genre_id, _ = genres[mbid]

        qid_to_genres[qid].add(genre_id)
        genre_to_qids[genre_id].add(qid)

    # Second pass: reject every conflicting candidate.
    for candidate in candidates:
        mbid = candidate["musicbrainz_id"]
        qid = candidate["wikidata_id"]

        if mbid not in genres:
            unmatched.append(candidate)
            continue

        genre_id, name = genres[mbid]

        if (
            len(qid_to_genres[qid]) > 1
            or len(genre_to_qids[genre_id]) > 1
        ):
            conflicts.append(candidate)
            continue

        verified.append({
            **candidate,
            "genre_id": genre_id,
            "genre_name": name,
        })

    return {
        "verified": verified,
        "unmatched": unmatched,
        "conflicts": conflicts,
    }

def check_existing_identity_mappings(verified):
    """Check verified mappings against stored Wikidata identities."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT genre_id, external_id
                FROM genre_external_ids
                WHERE source = 'wikidata'
            """)
            existing = cur.fetchall()

    existing_by_genre = {
        genre_id: qid for genre_id, qid in existing
    }
    existing_by_qid = {
        qid: genre_id for genre_id, qid in existing
    }

    new = []
    already_exists = []
    conflicts = []

    for candidate in verified:
        genre_id = candidate["genre_id"]
        qid = candidate["wikidata_id"]

        stored_qid = existing_by_genre.get(genre_id)
        stored_genre = existing_by_qid.get(qid)

        if (
            (stored_qid is not None and stored_qid != qid)
            or (stored_genre is not None and stored_genre != genre_id)
        ):
            conflicts.append(candidate)
        elif stored_qid == qid:
            already_exists.append(candidate)
        else:
            new.append(candidate)

    return {
        "new": new,
        "already_exists": already_exists,
        "conflicts": conflicts,
    }

def import_identity_batch(apply=False):
    """Validate candidate identities and optionally import them."""

    candidates = read_identity_candidates()
    validation = validate_identity_candidates(candidates)
    mappings = check_existing_identity_mappings(validation["verified"])

    print(f"Verified identities: {len(validation['verified'])}")
    print(f"Unmatched identities: {len(validation['unmatched'])}")
    print(f"Candidate conflicts: {len(validation['conflicts'])}")
    print(f"Existing mapping conflicts: {len(mappings['conflicts'])}")
    print(f"Already stored: {len(mappings['already_exists'])}")
    print(f"New mappings: {len(mappings['new'])}")

    if validation["conflicts"] or mappings["conflicts"]:
        raise ValueError("Identity conflicts detected; import aborted")

    if not apply:
        print("\nDRY RUN: No database changes performed.")
        return

    inserted = 0
    already_exists = len(mappings["already_exists"])

    for candidate in mappings["new"]:
        result = link_genre_wikidata_id(
            candidate["genre_name"],
            candidate["wikidata_id"],
            musicbrainz_id=candidate["musicbrainz_id"],
        )

        if result["status"] == "inserted":
            inserted += 1
        elif result["status"] == "already_exists":
            already_exists += 1

    print(f"\nImported mappings: {inserted}")
    print(f"Already existing mappings: {already_exists}")

def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write verified Wikidata identity mappings to PostgreSQL",
    )

    args = parser.parse_args()
    import_identity_batch(apply=args.apply)


if __name__ == "__main__":
    main()
