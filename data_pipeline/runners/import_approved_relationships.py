import argparse
import csv
import re
from collections import Counter
from pathlib import Path
from uuid import UUID

from database.connection import get_connection
from data_pipeline.genres.import_genre_relationships import (
    insert_genre_relationship,
)
from data_pipeline.genres.import_genres import normalize_genre_name


DEFAULT_FILE = Path(
    "data_pipeline/data/genres/reverse_subgenre_candidates.csv"
)

QID_PATTERN = re.compile(r"Q[1-9][0-9]*\Z")


def read_approved_relationships(path):
    """Read and validate approved relationship candidates."""
    relationships = {}

    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        required = {
            "approved",
            "source_name",
            "source_mbid",
            "source_qid",
            "target_name",
            "target_qid",
            "relationship_type",
            "source_url",
        }

        if not required.issubset(reader.fieldnames or []):
            raise ValueError("CSV is missing required columns.")

        for row in reader:
            if row["approved"].strip().lower() != "yes":
                continue

            source = normalize_genre_name(row["source_name"])
            target = normalize_genre_name(row["target_name"])
            relationship_type = row["relationship_type"].strip()
            source_qid = row["source_qid"].strip()
            target_qid = row["target_qid"].strip()
            source_url = row["source_url"].strip()

            if not source or not target or source == target:
                raise ValueError(f"Invalid relationship: {row}")

            if relationship_type != "subgenre_of":
                raise ValueError(
                    f"Unexpected relationship type: {relationship_type}"
                )

            if not (
                QID_PATTERN.fullmatch(source_qid)
                and QID_PATTERN.fullmatch(target_qid)
            ):
                raise ValueError(f"Invalid Wikidata identifiers: {row}")

            if source_url != f"https://www.wikidata.org/wiki/{source_qid}":
                raise ValueError(f"Invalid provenance URL: {row}")

            try:
                source_mbid = str(UUID(row["source_mbid"].strip()))
            except (ValueError, AttributeError) as error:
                raise ValueError(
                    f"Invalid MusicBrainz ID for {source}"
                ) from error

            key = (source, target, relationship_type)

            identity = {
                "source": source,
                "target": target,
                "source_mbid": source_mbid,
                "relationship_type": relationship_type,
                "source_url": source_url,
            }

            if key in relationships and relationships[key] != identity:
                raise ValueError(f"Conflicting relationship: {key}")

            relationships[key] = identity

    return list(relationships.values())


def validate_database_identities(relationships):
    """Ensure every approved relationship references matching genres."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name, musicbrainz_id FROM genres")
            existing = {
                name: str(mbid) if mbid else None
                for name, mbid in cur.fetchall()
            }

    for relationship in relationships:
        source = relationship["source"]
        target = relationship["target"]

        if source not in existing:
            raise ValueError(f"Missing source genre: {source}")

        if target not in existing:
            raise ValueError(f"Missing target genre: {target}")

        if existing[source] != relationship["source_mbid"]:
            raise ValueError(
                f"MusicBrainz identity mismatch for {source}"
            )


def import_approved(path, apply=False):
    relationships = read_approved_relationships(path)
    validate_database_identities(relationships)

    print(f"Approved relationships: {len(relationships)}")

    if not apply:
        print("DRY RUN: No database changes performed.")
        return

    summary = Counter()

    for relationship in relationships:
        result = insert_genre_relationship(
            source_genre=relationship["source"],
            target_genre=relationship["target"],
            relationship_type=relationship["relationship_type"],
            source_name="Wikidata",
            source_url=relationship["source_url"],
        )

        summary[result["status"]] += 1

        print(
            f"{relationship['source']} -> "
            f"{relationship['target']}: {result['status']}"
        )

    print("\nImport summary:", dict(summary))


def main():
    parser = argparse.ArgumentParser(
        description="Import approved genre relationships"
    )

    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_FILE,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write approved relationships to PostgreSQL",
    )

    args = parser.parse_args()
    import_approved(args.file, apply=args.apply)


if __name__ == "__main__":
    main()
