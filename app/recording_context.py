"""Read-only musical evidence for individual recordings."""

import math

from flask import Blueprint, abort, jsonify

from database.connection import get_connection


recording_context_bp = Blueprint(
    "recording_context", __name__
)


def finite_audio(profile):
    """Exclude non-finite measurements without treating zero as missing."""
    return {
        key: value
        for key, value in profile.items()
        if value is not None
        and (
            not isinstance(value, float)
            or math.isfinite(value)
        )
    }


def load_recording_context(recording_id):

    with get_connection() as conn, conn.cursor() as cur:

        cur.execute("""
            SET TRANSACTION
            ISOLATION LEVEL REPEATABLE READ,
            READ ONLY
        """)

        def rows(sql, params):
            cur.execute(sql, params)
            columns = [column.name for column in cur.description]
            return [
                dict(zip(columns, row))
                for row in cur.fetchall()
            ]

        identity = rows("""
            SELECT recording_id, title
            FROM recordings
            WHERE recording_id = %s
        """, (recording_id,))

        if not identity:
            return None

        audio = rows("""
            SELECT bpm, key_key, key_scale,
                   danceability, onset_rate,
                   average_loudness, dynamic_complexity,
                   source_name, source_snapshot::text
            FROM recording_audio_features
            WHERE recording_id = %s
        """, (recording_id,))

        credits = rows("""
            SELECT mc.credit_id,
                   a.artist_id,
                   a.name,
                   mc.role,
                   mc.credited_as,
                   mc.source_name,
                   COALESCE(
                       array_agg(DISTINCT i.name ORDER BY i.name)
                       FILTER (WHERE i.name IS NOT NULL),
                       ARRAY[]::text[]
                   ) AS instruments
            FROM music_credits mc
            JOIN artists a USING (artist_id)
            LEFT JOIN music_credit_instruments mci USING (credit_id)
            LEFT JOIN instruments i USING (instrument_id)
            WHERE mc.recording_id = %s
            GROUP BY mc.credit_id, a.artist_id, a.name,
                     mc.role, mc.credited_as, mc.source_name
            ORDER BY mc.role, a.name, mc.credit_id
            LIMIT 51
        """, (recording_id,))

        works = rows("""
            SELECT DISTINCT
                   w.work_id,
                   w.title,
                   w.musicbrainz_id::text AS musicbrainz_id,
                   rw.relationship_type
            FROM recording_work_relationships rw
            JOIN musical_works w USING (work_id)
            WHERE rw.recording_id = %s
            ORDER BY w.title, w.work_id, rw.relationship_type
            LIMIT 21
        """, (recording_id,))

        performances = [
            work["work_id"]
            for work in works[:20]
            if work["relationship_type"] == "performance"
        ]

        related = []

        if performances:

            related = rows("""
                SELECT w.work_id,
                       w.title AS work_title,
                       candidate.recording_id,
                       candidate.title
                FROM musical_works w

                CROSS JOIN LATERAL (
                    SELECT DISTINCT r.recording_id, r.title
                    FROM recording_work_relationships rw
                    JOIN recordings r USING (recording_id)
                    WHERE rw.work_id = w.work_id
                      AND rw.relationship_type = 'performance'
                      AND rw.recording_id <> %s
                    ORDER BY r.title, r.recording_id
                    LIMIT 5
                ) candidate

                WHERE w.work_id = ANY(%s::bigint[])
                ORDER BY w.title, w.work_id,
                         candidate.title, candidate.recording_id
            """, (recording_id, performances))

        conn.rollback()

    return {
        **identity[0],
        "audio": finite_audio(audio[0]) if audio else {},
        "credits": credits[:50],
        "credits_truncated": len(credits) > 50,
        "works": works[:20],
        "works_truncated": len(works) > 20,
        "related_performances": related,
    }


@recording_context_bp.get(
    "/api/explore/recordings/<int:recording_id>/context"
)
def recording_context(recording_id):

    if not 1 <= recording_id <= 9223372036854775807:
        abort(404)

    result = load_recording_context(recording_id)

    if result is None:
        abort(404)

    return jsonify(result)
