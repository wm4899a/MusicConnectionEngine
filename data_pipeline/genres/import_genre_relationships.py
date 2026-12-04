from database.connection import get_connection
from data_pipeline.genres.import_genres import normalize_genre_name

VALID_RELATIONSHIP_TYPES = {
    "subgenre_of",
    "influenced_by",
    "fusion_of",
    "related_to"
}


def validate_relationship(source_genre, target_genre, relationship_type):
    source = normalize_genre_name(source_genre)
    target = normalize_genre_name(target_genre)

    if not source or not target:
        raise ValueError("Both genres must have valid names.")

    if source == target:
        raise ValueError("A genre cannot relate to itself.")

    if relationship_type not in VALID_RELATIONSHIP_TYPES:
        raise ValueError(
            f"Unsupported relationship type: {relationship_type}"
        )

    return source, target

def insert_genre_relationship(
    source_genre,
    target_genre,
    relationship_type,
    source_name,
    source_url=None
):
    source, target = validate_relationship(
        source_genre,
        target_genre,
        relationship_type
    )

    if not isinstance(source_name, str) or not source_name.strip():
        raise ValueError("A source name is required.")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT genre_id, name
                FROM genres
                WHERE name IN (%s, %s);
                """,
                (source, target)
            )

            genre_ids = {
                name: genre_id
                for genre_id, name in cur.fetchall()
            }

            if source not in genre_ids or target not in genre_ids:
                raise ValueError(
                    f"Unknown genre: {source if source not in genre_ids else target}"
                )

            if relationship_type == "subgenre_of":
                cur.execute(
                    """
                    WITH RECURSIVE ancestors(genre_id) AS (SELECT target_genre_id
                                                           FROM genre_relationships
                                                           WHERE source_genre_id = %s
                                                             AND relationship_type = 'subgenre_of'

                                                           UNION

                                                           SELECT gr.target_genre_id
                                                           FROM genre_relationships gr
                                                                    JOIN ancestors a
                                                                         ON gr.source_genre_id = a.genre_id
                                                           WHERE gr.relationship_type = 'subgenre_of')
                    SELECT genre_id
                    FROM ancestors
                    WHERE genre_id = %s LIMIT 1;
                    """,
                    (genre_ids[target], genre_ids[source]),
                )

                if cur.fetchone() is not None:
                    raise ValueError(
                        f"Adding {source} -> {target} would create a hierarchy cycle."
                    )

            cur.execute(
                """
                INSERT INTO genre_relationships (
                    source_genre_id,
                    target_genre_id,
                    relationship_type,
                    source_name,
                    source_url
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (
                    source_genre_id,
                    target_genre_id,
                    relationship_type
                )
                DO NOTHING
                RETURNING relationship_id;
                """,
                (
                    genre_ids[source],
                    genre_ids[target],
                    relationship_type,
                    source_name.strip(),
                    source_url
                )
            )

            result = cur.fetchone()

    return {
        "status": "inserted" if result else "already_exists",
        "relationship_id": result[0] if result else None
    }