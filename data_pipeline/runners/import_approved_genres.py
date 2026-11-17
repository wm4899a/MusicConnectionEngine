import argparse
import csv
import re
from pathlib import Path
from uuid import UUID

from database.connection import get_connection
from data_pipeline.genres.import_genres import (
    load_genre,
    normalize_genre_name,
)

DEFAULT_FILE = Path(
    "data_pipeline/data/genres/reverse_subgenre_candidates.csv"
)

QID_PATTERN = re.compile(r"Q[1-9][0-9]*\Z")


def read_approved_genres(path):
    """Read approved new genre identities from the review CSV."""
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        required = {
            "genre_approved",
            "status",
            "source_name",
            "source_mbid",
            "source_qid",
        }

        if not required.issubset(reader.fieldnames or []):
            raise ValueError("CSV is missing required columns.")

        approved = {}

        for row in reader:
            if row["genre_approved"].strip().lower() != "yes":
                continue

            if row["status"] != "new_genre":
                raise ValueError("Approved genre has an unexpected status.")

            name = normalize_genre_name(row["source_name"])
            qid = row["source_qid"].strip()

            if not name or not QID_PATTERN.fullmatch(qid):
                raise ValueError(f"Invalid genre identity: {row}")

            try:
                mbid = str(UUID(row["source_mbid"].strip()))
            except (ValueError, AttributeError) as error:
                raise ValueError(
                    f"Invalid MusicBrainz ID for {name}"
                ) from error

            identity = (name, mbid, qid)

            if qid in approved and approved[qid] != identity:
                raise ValueError(f"Conflicting identity for {qid}")

            approved[qid] = identity

    names = [item[0] for item in approved.values()]
    mbids = [item[1] for item in approved.values()]

    if len(names) != len(set(names)):
        raise ValueError("Multiple approved identities share a name.")

    if len(mbids) != len(set(mbids)):
        raise ValueError("Multiple approved identities share a MusicBrainz ID.")

    return approved


def inspect_existing(approved):
    """Check PostgreSQL for existing records and identity conflicts."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name, musicbrainz_id FROM genres"
            )
            existing = cur.fetchall()

    by_name = {
        name: str(mbid) if mbid else None
        for name, mbid in existing
    }

    by_mbid = {
        str(mbid): name
        for name, mbid in existing
        if mbid
    }

    new = []
    already_exists = []

    for name, mbid, qid in approved.values():
        existing_mbid = by_name.get(name)
        existing_name = by_mbid.get(mbid)

        if name in by_name and existing_mbid not in (None, mbid):
            raise ValueError(f"Conflicting MusicBrainz ID for {name}")

        if existing_name and existing_name != name:
            raise ValueError(
                f"MusicBrainz ID already belongs to {existing_name}"
            )

        if name in by_name:
            already_exists.append((name, mbid, qid))
        else:
            new.append((name, mbid, qid))

    return new, already_exists


def import_approved(path, apply=False):
    approved = read_approved_genres(path)
    new, existing = inspect_existing(approved)

    print(f"Approved unique genres: {len(approved)}")
    print(f"New genres: {len(new)}")
    print(f"Already existing: {len(existing)}")

    if not apply:
        print("DRY RUN: No database changes performed.")
        return

    inserted = 0

    for name, mbid, qid in new:
        genre_id = load_genre({
            "name": name,
            "musicbrainz_id": mbid,
        })

        print(f"Imported: {name} (ID: {genre_id}, Wikidata: {qid})")
        inserted += 1

    print(f"\nImport complete: {inserted} new genres.")


def main():
    parser = argparse.ArgumentParser(
        description="Import approved MusicBrainz genre identities"
    )

    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_FILE,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write approved genres to PostgreSQL",
    )

    args = parser.parse_args()
    import_approved(args.file, apply=args.apply)


if __name__ == "__main__":
    main()
