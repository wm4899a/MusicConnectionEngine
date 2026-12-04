import csv
from database.connection import get_connection
from data_pipeline.genres.import_genre_relationships import (
    validate_relationship,
    insert_genre_relationship
)


REQUIRED_COLUMNS = {
    "source_genre",
    "target_genre",
    "relationship_type",
    "source_name",
    "source_url"
}


def load_relationship_csv(file_path):
    """Read and validate the structure of a relationship CSV."""

    with open(file_path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("CSV file is empty or missing headers.")

        missing = REQUIRED_COLUMNS - set(reader.fieldnames)

        if missing:
            raise ValueError(
                f"Missing required CSV columns: {sorted(missing)}"
            )

        return list(reader)

def validate_relationship_batch(relationships):
    """Validate relationship records without modifying the database."""

    valid_records = []
    errors = []

    for row_number, relationship in enumerate(relationships, start=2):
        try:
            source, target = validate_relationship(
                relationship["source_genre"],
                relationship["target_genre"],
                relationship["relationship_type"]
            )

            source_name = relationship["source_name"].strip()

            if not source_name:
                raise ValueError("A source name is required.")

            valid_records.append({
                "source_genre": source,
                "target_genre": target,
                "relationship_type": relationship["relationship_type"],
                "source_name": source_name,
                "source_url": relationship["source_url"].strip() or None
            })

        except (ValueError, AttributeError, KeyError) as error:
            errors.append({
                "row": row_number,
                "error": str(error)
            })

    return valid_records, errors

def check_genres_exist(valid_records):
    """Check genre existence in one database query."""

    genre_names = set()

    for record in valid_records:
        genre_names.add(record["source_genre"])
        genre_names.add(record["target_genre"])

    if not genre_names:
        return set(), set()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT name
                FROM genres
                WHERE name = ANY(%s);
                """,
                (list(genre_names),)
            )

            existing_genres = {
                row[0] for row in cur.fetchall()
            }

    missing_genres = genre_names - existing_genres

    return existing_genres, missing_genres

def check_existing_relationships(valid_records):
    """Find relationships already stored in PostgreSQL."""

    if not valid_records:
        return set()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    source.name,
                    target.name,
                    gr.relationship_type
                FROM genre_relationships gr
                JOIN genres source
                    ON gr.source_genre_id = source.genre_id
                JOIN genres target
                    ON gr.target_genre_id = target.genre_id;
                """
            )

            existing = set(cur.fetchall())

    return existing

def dry_run_relationship_batch(file_path):
    """Preview an import without modifying PostgreSQL."""

    relationships = load_relationship_csv(file_path)

    valid_records, errors = validate_relationship_batch(relationships)

    existing_genres, missing_genres = check_genres_exist(valid_records)
    existing_relationships = check_existing_relationships(valid_records)

    ready = []
    duplicates = []
    seen_relationships = set()

    for record in valid_records:
        source = record["source_genre"]
        target = record["target_genre"]

        if source not in existing_genres or target not in existing_genres:
            errors.append({
                "relationship": f"{source} -> {target}",
                "error": "One or more genres do not exist in PostgreSQL."
            })
            continue

        key = (source, target, record["relationship_type"])

        if key in existing_relationships or key in seen_relationships:
            duplicates.append(record)
        else:
            ready.append(record)

        seen_relationships.add(key)

    return {
        "total_records": len(relationships),
        "ready_to_import": ready,
        "duplicates": duplicates,
        "errors": errors,
        "missing_genres": sorted(missing_genres)
    }

def insert_relationship_batch(records):
    """Insert a validated batch in a single transaction."""

    if not records:
        return 0

    query = """
        INSERT INTO genre_relationships (
            source_genre_id,
            target_genre_id,
            relationship_type,
            source_name,
            source_url
        )
        SELECT
            source.genre_id,
            target.genre_id,
            %s,
            %s,
            %s
        FROM genres source
        CROSS JOIN genres target
        WHERE source.name = %s
          AND target.name = %s
        ON CONFLICT (
            source_genre_id,
            target_genre_id,
            relationship_type
        )
        DO NOTHING
        RETURNING relationship_id;
    """

    inserted_count = 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            for record in records:
                cur.execute(
                    query,
                    (
                        record["relationship_type"],
                        record["source_name"],
                        record["source_url"],
                        record["source_genre"],
                        record["target_genre"]
                    )
                )

                result = cur.fetchone()

                if result:
                    inserted_count += 1
                else:
                    cur.execute(
                        """
                        SELECT EXISTS(SELECT 1 FROM genres WHERE name = %s),
                               EXISTS(SELECT 1 FROM genres WHERE name = %s);
                        """,
                        (record["source_genre"], record["target_genre"])
                    )

                    source_exists, target_exists = cur.fetchone()

                    if not source_exists or not target_exists:
                        raise ValueError(
                            f"Unknown genre in relationship: "
                            f"{record['source_genre']} -> {record['target_genre']}"
                        )

    return inserted_count

def import_relationship_csv(file_path, dry_run=True):
    """Validate a CSV and optionally import its relationships."""

    results = dry_run_relationship_batch(file_path)

    if dry_run:
        return results

    if results["errors"]:
        raise ValueError(
            f"Import blocked: {len(results['errors'])} "
            "validation error(s) found."
        )

    records = results["ready_to_import"]

    inserted_count = insert_relationship_batch(records)

    return {
        "total_records": results["total_records"],
        "inserted": inserted_count,
        "duplicates": len(results["duplicates"]),
        "errors": results["errors"],
        "missing_genres": results["missing_genres"]
    }

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Import verified genre relationships from CSV."
    )

    parser.add_argument(
        "file_path",
        help="Path to the genre relationship CSV file"
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit validated relationships to PostgreSQL"
    )

    args = parser.parse_args()

    results = import_relationship_csv(
        args.file_path,
        dry_run=not args.apply
    )

    print("\n=== Genre Relationship Import ===")
    print("Total records:", results["total_records"])

    if args.apply:
        print("Inserted:", results["inserted"])
        print("Duplicates:", results["duplicates"])
    else:
        print("Ready to import:", len(results["ready_to_import"]))
        print("Duplicates:", len(results["duplicates"]))

    print("Errors:", len(results["errors"]))
    print("Missing genres:", results["missing_genres"])

    for error in results["errors"]:
        print("  -", error)