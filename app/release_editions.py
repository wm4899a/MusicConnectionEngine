"""Read-only release-edition and record-label discovery."""

from flask import Blueprint, abort, jsonify
from database.connection import get_connection


release_editions_bp = Blueprint("release_editions", __name__)


def load_release_editions(album_id):
    with get_connection() as conn, conn.cursor() as cur:

        cur.execute("""
            SET TRANSACTION
            ISOLATION LEVEL REPEATABLE READ,
            READ ONLY
        """)

        cur.execute(
            "SELECT title FROM albums WHERE album_id = %s",
            (album_id,)
        )

        album = cur.fetchone()

        if album is None:
            return None

        cur.execute("""
            WITH editions AS (
                SELECT release_id,
                       musicbrainz_id::text AS musicbrainz_id,
                       title, release_date_raw, country,
                       status, track_count,
                       COUNT(*) OVER () AS total
                FROM album_releases
                WHERE album_id = %s
                ORDER BY release_id
                LIMIT 20
            )
            SELECT e.*,
                   COALESCE(labels.items, '[]'::jsonb) AS labels
            FROM editions e
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(
                    jsonb_build_object(
                        'name', l.name,
                        'musicbrainz_id', l.musicbrainz_id::text,
                        'catalogue_number', rl.catalogue_number
                    ) ORDER BY l.name, l.label_id, rl.catalogue_number
                ) AS items
                FROM release_labels rl
                JOIN record_labels l USING (label_id)
                WHERE rl.release_id = e.release_id
            ) labels ON TRUE
            ORDER BY e.release_id
        """, (album_id,))

        columns = [column.name for column in cur.description]

        editions = [
            dict(zip(columns, row))
            for row in cur.fetchall()
        ]

        total = editions[0]["total"] if editions else 0

        for edition in editions:
            edition.pop("total")

        conn.rollback()

    return {
        "album_id": album_id,
        "title": album[0],
        "total": total,
        "editions": editions,
        "truncated": total > len(editions),
    }


@release_editions_bp.get(
    "/api/explore/albums/<int:album_id>/editions"
)
def release_editions(album_id):

    if not 1 <= album_id <= 9223372036854775807:
        abort(404)

    result = load_release_editions(album_id)

    if result is None:
        abort(404)

    return jsonify(result)
