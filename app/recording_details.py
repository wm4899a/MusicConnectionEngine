"""Recording details and authorized lyrical content."""

import hashlib

from ml.lyrical_insights import CONCEPTS

from database.connection import get_connection



def select_concept_suggestions(matches, limit=3):
    """Return the highest-ranked recognized concept suggestions."""

    if not isinstance(matches, list):
        return []

    results = []
    seen = set()

    for match in matches:
        if not isinstance(match, dict):
            continue

        concept_id = match.get("concept_id")

        if not isinstance(concept_id, str):
            continue

        if concept_id not in CONCEPTS or concept_id in seen:
            continue

        if match.get("status") != "suggestion":
            continue

        seen.add(concept_id)

        results.append({
            "concept_id": concept_id,
            "description": CONCEPTS[concept_id],
        })

        if len(results) >= limit:
            break

    return results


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
                    insight.reviewed_summary,
                    suggestions.concept_matches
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
                LEFT JOIN LATERAL (
                    SELECT i.concept_matches
                    FROM lyric_semantic_profiles p
                    JOIN lyric_insights i
                        ON i.profile_id = p.profile_id
                    WHERE p.lyric_id = l.lyric_id
                      AND p.content_sha256 = l.content_sha256
                      AND l.analysis_permitted
                      AND i.generator_version = 'concept_retrieval_v1'
                    ORDER BY
                        i.generated_at DESC,
                        i.insight_id DESC
                    LIMIT 1
                ) suggestions ON TRUE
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
                    source, url, fingerprint, summary, matches,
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
                        "concept_suggestions": select_concept_suggestions(
                            matches
                        ),
                    }

        conn.rollback()

    return details
