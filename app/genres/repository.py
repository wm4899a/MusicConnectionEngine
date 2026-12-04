"""Database access for the genre knowledge graph."""

from database.connection import get_connection


def load_genres():
    """Retrieve all genres, including isolated genres."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    genre_id,
                    name,
                    description
                FROM genres
                ORDER BY genre_id
            """)

            return [
                {
                    "genre_id": genre_id,
                    "name": name,
                    "description": description,
                }
                for genre_id, name, description
                in cur.fetchall()
            ]


def load_relationships():
    """Retrieve typed genre relationships and their provenance."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    relationship_id,
                    source_genre_id,
                    target_genre_id,
                    relationship_type,
                    source_name,
                    source_url
                FROM genre_relationships
                ORDER BY relationship_id
            """)

            return [
                {
                    "relationship_id": relationship_id,
                    "source_genre_id": source_genre_id,
                    "target_genre_id": target_genre_id,
                    "relationship_type": relationship_type,
                    "source_name": source_name,
                    "source_url": source_url,
                }
                for (
                    relationship_id,
                    source_genre_id,
                    target_genre_id,
                    relationship_type,
                    source_name,
                    source_url,
                ) in cur.fetchall()
            ]