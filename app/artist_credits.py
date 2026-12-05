"""Read-only queries for documented artist contributions."""

CREDIT_PAGE_SIZE = 10

ROLE_COUNTS_SQL = """
    SELECT role, COUNT(*) AS credit_count
    FROM music_credits
    WHERE artist_id = %s
    GROUP BY role
    ORDER BY credit_count DESC, role
"""

CREDIT_DETAILS_SQL = """
    WITH credit_page AS MATERIALIZED (
        SELECT
            credit_id,
            role,
            credited_as,
            source_name,
            recording_id,
            release_id
        FROM music_credits
        WHERE artist_id = %s
        ORDER BY role, credit_id
        LIMIT %s OFFSET %s
    )
    SELECT
        c.credit_id,
        c.role,
        c.credited_as,
        c.source_name,
        c.recording_id,
        c.release_id,
        r.title AS recording_title,
        ar.title AS release_title,
        ar.album_id
    FROM credit_page c
    LEFT JOIN recordings r
        ON r.recording_id = c.recording_id
    LEFT JOIN album_releases ar
        ON ar.release_id = c.release_id
    ORDER BY c.role, c.credit_id
"""


def get_artist_credits(artist_id, page, query_rows):
    """Return role counts and a bounded page of documented credits."""

    if page < 1:
        raise ValueError("Credit page must be positive.")

    roles = query_rows(ROLE_COUNTS_SQL, (artist_id,))

    total = sum(item["credit_count"] for item in roles)

    rows = []

    offset = (page - 1) * CREDIT_PAGE_SIZE

    if offset < total:
        rows = query_rows(
            CREDIT_DETAILS_SQL,
            (artist_id, CREDIT_PAGE_SIZE, offset),
        )

    return {
        "roles": roles,
        "rows": rows,
        "total": total,
        "page": page,
        "size": CREDIT_PAGE_SIZE,
    }
