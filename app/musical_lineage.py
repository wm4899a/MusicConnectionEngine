"""Retrieve documented recording and composition lineage."""


def get_album_lineage(album_id, fetch_rows, limit_per_type=30):
    """Return typed lineage evidence without inferring similarity."""

    if not 1 <= limit_per_type <= 100:
        raise ValueError("Invalid lineage limit")

    if not fetch_rows(
        "SELECT to_regclass("
        "'public.musical_lineage_relationships'"
        ") AS present"
    )[0]["present"]:
        return []

    return fetch_rows("""
        WITH local_recordings AS (
            SELECT DISTINCT
                r.recording_id,
                r.musicbrainz_id
            FROM album_releases ar
            JOIN release_recordings rr USING (release_id)
            JOIN recordings r USING (recording_id)
            WHERE ar.album_id = %s
        ),
        local_entities AS (
            SELECT
                'recording' AS entity_type,
                musicbrainz_id
            FROM local_recordings

            UNION

            SELECT
                'work',
                w.musicbrainz_id
            FROM local_recordings lr
            JOIN recording_work_relationships rw
                USING (recording_id)
            JOIN musical_works w USING (work_id)
            WHERE rw.relationship_type = 'performance'
        ),
        edges AS (
            SELECT l.*
            FROM local_entities le
            JOIN musical_lineage_relationships l
                ON l.entity_type = le.entity_type
               AND l.entity0_mbid = le.musicbrainz_id

            UNION

            SELECT l.*
            FROM local_entities le
            JOIN musical_lineage_relationships l
                ON l.entity_type = le.entity_type
               AND l.entity1_mbid = le.musicbrainz_id
        ),
        ranked AS (
            SELECT
                e.*,
                ROW_NUMBER() OVER (
                    PARTITION BY e.entity_type, e.relationship_type
                    ORDER BY
                        CASE
                            WHEN e.relationship_type =
                                'samples material' THEN 0
                            WHEN e.relationship_type =
                                'remix' THEN 1
                            ELSE 2
                        END,
                        e.relationship_type,
                        e.source_table,
                        e.source_relationship_id
                ) AS position
            FROM edges e
        )
        SELECT
            e.entity_type,
            e.relationship_type,
            e.entity0_mbid,
            e.entity1_mbid,
            x.source_title AS title0,
            y.source_title AS title1,
            e.forward_phrase,
            e.reverse_phrase,
            e.source_table,
            e.source_relationship_id,
            e.relationship_type_id,
            e.metadata,
            (a.musicbrainz_id IS NOT NULL)
                AS entity0_on_album,
            (b.musicbrainz_id IS NOT NULL)
                AS entity1_on_album
        FROM ranked e
        JOIN musical_lineage_entities x
            ON x.entity_type = e.entity_type
           AND x.musicbrainz_id = e.entity0_mbid
        JOIN musical_lineage_entities y
            ON y.entity_type = e.entity_type
           AND y.musicbrainz_id = e.entity1_mbid
        LEFT JOIN local_entities a
            ON a.entity_type = e.entity_type
           AND a.musicbrainz_id = e.entity0_mbid
        LEFT JOIN local_entities b
            ON b.entity_type = e.entity_type
           AND b.musicbrainz_id = e.entity1_mbid
        WHERE e.position <= %s
        ORDER BY e.entity_type, e.relationship_type, e.position
    """, (album_id, limit_per_type))
