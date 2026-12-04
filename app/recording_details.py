"""Recording details and authorized lyrical content."""

import hashlib

from database.connection import get_connection


def get_recording_details(recording_id):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
            """)

            cur.execute("""
                SELECT
                    recording_id,
                    title,
                    length_ms,
                    musicbrainz_id
                FROM recordings
                WHERE recording_id = %s
            """, (recording_id,))

            row = cur.fetchone()

            if row is None:
                return None

            rid, title, duration, mbid = row

            details = {
                "recording_id": rid,
                "title": title,
                "length_ms": duration,
                "musicbrainz_id": str(mbid) if mbid else None,
                "albums": [],
                "lyrics": None,
            }

            cur.execute("""
                SELECT DISTINCT
                    al.album_id,
                    al.title
                FROM release_recordings rr
                JOIN album_releases rel
                    ON rel.release_id = rr.release_id
                JOIN albums al
                    ON al.album_id = rel.album_id
                WHERE rr.recording_id = %s
                ORDER BY al.title, al.album_id
            """, (recording_id,))

            details["albums"] = [
                {
                    "album_id": album_id,
                    "title": album_title,
                }
                for album_id, album_title in cur.fetchall()
            ]

            cur.execute("""
                SELECT
                    l.lyric_id,
                    l.lyrics_text,
                    l.language_code,
                    l.source_name,
                    l.source_url,
                    l.content_sha256,
                    insight.reviewed_summary
                FROM recording_lyrics l
                LEFT JOIN LATERAL (
                    SELECT i.reviewed_summary
                    FROM lyric_semantic_profiles p
                    JOIN lyric_insights i
                        ON i.profile_id = p.profile_id
                    WHERE p.lyric_id = l.lyric_id
                      AND p.content_sha256 = l.content_sha256
                      AND l.analysis_permitted
                      AND i.reviewed_summary IS NOT NULL
                      AND i.reviewed_by IS NOT NULL
                      AND i.reviewed_at IS NOT NULL
                    ORDER BY
                        i.reviewed_at DESC,
                        i.insight_id DESC
                    LIMIT 1
                ) insight ON TRUE
                WHERE l.recording_id = %s
                  AND l.identity_status = 'approved'
                  AND l.rights_status = 'verified'
                  AND l.storage_permitted
                  AND l.display_permitted
                  AND l.lyrics_text IS NOT NULL
                ORDER BY
                    (insight.reviewed_summary IS NOT NULL) DESC,
                    l.updated_at DESC,
                    l.lyric_id DESC
                LIMIT 1
            """, (recording_id,))

            lyric = cur.fetchone()

            if lyric is not None:

                (
                    lid, text, language,
                    source, url, fingerprint, summary,
                ) = lyric

                actual_hash = hashlib.sha256(
                    text.encode("utf-8")
                ).hexdigest()

                if actual_hash == fingerprint:

                    details["lyrics"] = {
                        "lyric_id": lid,
                        "text": text,
                        "language": language,
                        "source": source,
                        "source_url": url,
                        "reviewed_summary": summary,
                    }

        conn.rollback()

    return details
