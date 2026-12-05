"""Lightweight, read-only catalog previews."""

from flask import Blueprint, jsonify, abort

from database.connection import get_connection


preview_bp = Blueprint("quick_previews", __name__)


QUERIES = {
    "albums": """
        SELECT a.title,
               a.musicbrainz_id::text AS musicbrainz_id,
               a.release_date::text AS release_date,
               (
                   SELECT string_agg(
                       DISTINCT ar.name, ', ' ORDER BY ar.name
                   )
                   FROM artist_albums aa
                   JOIN artists ar USING (artist_id)
                   WHERE aa.album_id = a.album_id
               ) AS artist_names,
               r.article_extract AS description,
               r.article_url AS source_url,
               r.article_license AS source_license
        FROM albums a
        LEFT JOIN catalog_depth_references r
          ON r.entity_kind = 'album'
         AND r.entity_id = a.album_id
         AND r.musicbrainz_id = a.musicbrainz_id
         AND r.status = 'complete'
        WHERE a.album_id = %s
    """,

    "artists": """
        SELECT a.name AS title,
               a.artist_type,
               a.country,
               a.region,
               a.begin_date::text AS begin_date,
               a.end_date::text AS end_date,
               COALESCE(
                   NULLIF(TRIM(e.article_extract), ''),
                   NULLIF(TRIM(r.article_extract), ''),
                   NULLIF(TRIM(a.description), '')
               ) AS description,
               CASE
                   WHEN NULLIF(TRIM(e.article_extract), '')
                        IS NOT NULL THEN e.article_url
                   WHEN NULLIF(TRIM(r.article_extract), '')
                        IS NOT NULL THEN r.article_url
               END AS source_url,
               CASE
                   WHEN NULLIF(TRIM(e.article_extract), '')
                        IS NOT NULL THEN e.article_license
                   WHEN NULLIF(TRIM(r.article_extract), '')
                        IS NOT NULL THEN r.article_license
               END AS source_license
        FROM artists a
        LEFT JOIN entity_article_enrichment e
          ON e.entity_kind = 'artist'
         AND e.entity_id = a.artist_id
         AND e.wikidata_id = a.wikidata_id
         AND e.status = 'complete'
        LEFT JOIN catalog_depth_references r
          ON r.entity_kind = 'artist'
         AND r.entity_id = a.artist_id
         AND r.musicbrainz_id = a.musicbrainz_id
         AND r.status = 'complete'
        WHERE a.artist_id = %s
    """,

    "genres": """
        SELECT name AS title,
               description,
               description_source AS source_name,
               description_source_url AS source_url
        FROM genres
        WHERE genre_id = %s
    """,
}


def load_preview(kind, entity_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(QUERIES[kind], (entity_id,))
            row = cur.fetchone()

            result = (
                dict(zip(
                    [column.name for column in cur.description],
                    row
                ))
                if row else None
            )

        conn.rollback()

    if result and kind == "albums":
        from app.explore import artwork

        mbid = result.pop("musicbrainz_id")
        result["cover_art_url"] = artwork(mbid) if mbid else None

    return result


@preview_bp.get("/api/explore/previews/<kind>/<int:entity_id>")
def preview(kind, entity_id):
    if kind not in QUERIES:
        abort(404)

    if not 1 <= entity_id <= 9223372036854775807:
        abort(404)

    result = load_preview(kind, entity_id)

    if result is None:
        abort(404)

    return jsonify(result)
