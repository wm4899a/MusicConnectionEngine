"""Human-readable labels for musical connection evidence."""


def add_connection_labels(row, labels, reference_artist_ids):
    """Attach catalog names while preserving numerical evidence."""

    artists = labels.get("artists", {})
    genres = labels.get("genres", {})
    instruments = labels.get("instruments", {})
    works = labels.get("works", {})
    countries = labels.get("countries", {})

    def artist_labels(ids):
        return [
            {
                "artist_id": artist_id,
                "artist_name": artists.get(artist_id),
            }
            for artist_id in sorted(ids)
        ]

    mbid = labels.get("album_mbids", {}).get(row["album_id"])

    row["cover_art_url"] = (
        f"https://coverartarchive.org/release-group/{mbid}/front-250"
        if mbid else None
    )

    row["credited_artists"] = artist_labels(
        row["artist_ids"]
    )

    row["reference_credited_artists"] = artist_labels(
        reference_artist_ids
    )

    dimensions = row["dimensions"]

    for item in dimensions["genre"]["details"][
        "genre_contributions"
    ]:
        item["genre_name"] = genres.get(item["genre_id"])

    for item in dimensions["instrument"]["details"][
        "instrument_contributions"
    ]:
        item["instrument_name"] = instruments.get(
            item["instrument_id"]
        )

    for item in dimensions["personnel"]["details"].get(
        "shared_personnel", []
    ):
        item["artist_name"] = artists.get(item["artist_id"])

    work_details = dimensions["works"]["details"]

    work_details["shared_work_labels"] = [
        {
            "work_id": work_id,
            "work_title": works.get(work_id),
        }
        for work_id in work_details["shared"]
    ]

    for item in dimensions["geography"]["details"][
        "shared_countries"
    ]:
        item["country_name"] = countries.get(
            item["country_code"]
        )

        item["left_artists"] = artist_labels(
            item["left_artist_ids"]
        )

        item["right_artists"] = artist_labels(
            item["right_artist_ids"]
        )

    return row


def load_connection_labels(genres, instruments, artists):
    """Load catalog labels once, without modifying the database."""

    from database.connection import get_connection

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT work_id, title
            FROM musical_works
        """)

        works = dict(cur.fetchall())

        cur.execute("""
            SELECT DISTINCT ON (UPPER(TRIM(country_code)))
                UPPER(TRIM(country_code)), name
            FROM musicbrainz_areas
            WHERE country_code IS NOT NULL
              AND TRIM(country_code) <> ''
              AND LOWER(area_type::text) = 'country'
            ORDER BY
                UPPER(TRIM(country_code)),
                area_id
        """)

        countries = dict(cur.fetchall())

        cur.execute("""
            SELECT album_id, musicbrainz_id
            FROM albums
            WHERE musicbrainz_id IS NOT NULL
        """)

        album_mbids = dict(cur.fetchall())

        conn.rollback()

    return {
        "artists": artists,
        "genres": genres,
        "instruments": instruments,
        "works": works,
        "countries": countries,
        "album_mbids": album_mbids,
    }
