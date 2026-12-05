import os

import pytest

from app.catalog_enrichment import ARTIST_ARTICLE_JOINS
from database.connection import get_connection


@pytest.mark.skipif(
    os.getenv("MCE_RUN_DB_TESTS") != "1",
    reason="Requires local PostgreSQL integration testing",
)
def test_artist_article_selection():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute(f"""
            WITH artists AS (
                SELECT id AS artist_id,
                       md5(id::text)::uuid AS musicbrainz_id,
                       'Q' || id::text AS wikidata_id
                FROM generate_series(1, 5) AS ids(id)
            ),
            entity_article_enrichment AS (
                SELECT 'artist' AS entity_kind,
                       artist_id AS entity_id,
                       wikidata_id,
                       'complete' AS status,
                       'Primary article' AS article_title,
                       CASE WHEN artist_id = 2
                            THEN ' '
                            ELSE 'Primary text'
                       END AS article_extract,
                       'https://example.org/primary' AS article_url,
                       'Primary license' AS article_license
                FROM artists
                WHERE artist_id IN (1, 2)
            ),
            catalog_depth_references AS (
                SELECT 'artist' AS entity_kind,
                       artist_id AS entity_id,
                       musicbrainz_id,
                       CASE WHEN artist_id = 4
                            THEN 'Q999'
                            ELSE wikidata_id
                       END AS wikidata_id,
                       'complete' AS status,
                       'Fallback article' AS article_title,
                       'Fallback text' AS article_extract,
                       'https://example.org/fallback' AS article_url,
                       'Fallback license' AS article_license
                FROM artists
                WHERE artist_id IN (1, 2, 3, 4)
            )
            SELECT a.artist_id,
                   article.extract,
                   article.url,
                   article.license
            FROM artists a
            {ARTIST_ARTICLE_JOINS}
            ORDER BY a.artist_id
        """)

        assert cur.fetchall() == [
            (1, "Primary text",
             "https://example.org/primary", "Primary license"),
            (2, "Fallback text",
             "https://example.org/fallback", "Fallback license"),
            (3, "Fallback text",
             "https://example.org/fallback", "Fallback license"),
            (4, None, None, None),
            (5, None, None, None),
        ]

        conn.rollback()
