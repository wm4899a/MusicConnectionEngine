from collections import defaultdict

from data_pipeline.historical.artist_profiles import (
    LOCATION_EVIDENCE_TYPES,
    ACTIVITY_TEMPORAL_PROPERTIES,
    LIFESPAN_TEMPORAL_PROPERTIES,
    build_artist_profile,
)
from data_pipeline.historical.chronology import (
    extract_release_year,
)


def fetch_dict_rows(cur):
    """Convert query results into dictionaries."""

    columns = [
        column.name
        for column in cur.description
    ]

    return [
        dict(zip(columns, row))
        for row in cur.fetchall()
    ]


def load_artist_location_statements(cur, artist_ids):
    """Retrieve geographical evidence in bulk."""

    if not artist_ids:
        return []

    cur.execute("""
        SELECT
            artist_id,
            entity_id,
            property_name,
            wikidata_statement_id,
            statement_rank,
            qualifiers,
            source_name,
            source_url,
            source_references
        FROM historical_statements
        WHERE artist_id = ANY(%s)
          AND property_name = ANY(%s)
        ORDER BY artist_id, statement_id
    """, (
        list(artist_ids),
        sorted(LOCATION_EVIDENCE_TYPES),
    ))

    return fetch_dict_rows(cur)


def load_artist_temporal_statements(cur, artist_ids):
    """Retrieve activity and lifespan evidence in bulk."""

    if not artist_ids:
        return []

    properties = (
        ACTIVITY_TEMPORAL_PROPERTIES
        | LIFESPAN_TEMPORAL_PROPERTIES
    )

    cur.execute("""
        SELECT
            artist_id,
            property_name,
            wikidata_statement_id,
            statement_rank,
            raw_time,
            qualifiers,
            source_name,
            source_url,
            source_references
        FROM historical_temporal_facts
        WHERE artist_id = ANY(%s)
          AND property_name = ANY(%s)
        ORDER BY artist_id, temporal_fact_id
    """, (
        list(artist_ids),
        sorted(properties),
    ))

    return fetch_dict_rows(cur)


def load_artist_album_chronology(cur, artist_ids):
    """Retrieve full and partial album release chronology."""

    if not artist_ids:
        return []

    cur.execute("""
        SELECT DISTINCT
            aa.artist_id,
            a.album_id,
            a.title,
            a.release_date,
            a.release_date_raw,
            a.release_date_precision
        FROM artist_albums aa
        JOIN albums a
            ON a.album_id = aa.album_id
        WHERE aa.artist_id = ANY(%s)
          AND (
              a.release_date IS NOT NULL
              OR a.release_date_raw IS NOT NULL
          )
        ORDER BY
            aa.artist_id,
            a.album_id
    """, (list(artist_ids),))

    records = fetch_dict_rows(cur)

    chronology = []

    for record in records:

        year = extract_release_year(
            release_date=record["release_date"],
            release_date_raw=record["release_date_raw"],
        )

        if year is None:
            continue

        chronology.append({
            **record,
            "release_year": year,
            "date_source": (
                "release_date"
                if record["release_date"] is not None
                else "release_date_raw"
            ),
        })

    return sorted(
        chronology,
        key=lambda record: (
            record["artist_id"],
            record["release_year"],
            record["album_id"],
        ),
    )


def group_by_artist(statements):
    """Group retrieved evidence by artist identity."""

    grouped = defaultdict(list)

    for statement in statements:

        grouped[statement["artist_id"]].append(
            statement
        )

    return grouped


def load_artist_profiles(cur, artist_ids):
    """Build historical profiles using bulk evidence retrieval."""

    artist_ids = list(dict.fromkeys(artist_ids))

    if not artist_ids:
        return {}

    locations = group_by_artist(
        load_artist_location_statements(
            cur, artist_ids
        )
    )

    temporal = group_by_artist(
        load_artist_temporal_statements(
            cur, artist_ids
        )
    )

    chronology = group_by_artist(
        load_artist_album_chronology(
            cur, artist_ids
        )
    )

    profiles = {}

    for artist_id in artist_ids:

        profile = build_artist_profile(
            artist_id,
            locations.get(artist_id, []),
            temporal.get(artist_id, []),
        )

        albums = chronology.get(artist_id, [])

        profile["album_chronology"] = albums

        profile["observed_release_years"] = sorted({
            album["release_year"]
            for album in albums
        })

        profiles[artist_id] = profile

    return profiles