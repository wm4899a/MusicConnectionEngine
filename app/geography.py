from database.connection import get_connection


def get_country_statistics():
    """
    Retrieve artist and album counts grouped by
    the artists' stored country codes.
    """

    query = """
        SELECT
            a.country,
            COUNT(DISTINCT a.artist_id) AS artist_count,
            COUNT(DISTINCT aa.album_id) AS album_count

        FROM artists AS a

        LEFT JOIN artist_albums AS aa
            ON aa.artist_id = a.artist_id

        WHERE a.country IS NOT NULL
          AND TRIM(a.country) <> ''

        GROUP BY a.country
        ORDER BY artist_count DESC, a.country;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()

    countries = []

    for country, artist_count, album_count in rows:
        countries.append({
            "country_code": country,
            "artist_count": artist_count,
            "album_count": album_count
        })

    return countries

def get_artists_by_country(country_code):
    """
    Return artists associated with a specific country.
    """

    query = """
        SELECT
            artist_id,
            name,
            country,
            artist_type
        FROM artists
        WHERE UPPER(country) = UPPER(%s)
        ORDER BY name;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (country_code,))
            rows = cur.fetchall()

    return [
        {
            "artist_id": artist_id,
            "name": name,
            "country": country,
            "artist_type": artist_type
        }
        for artist_id, name, country, artist_type in rows
    ]

if __name__ == "__main__":
    for country in get_country_statistics():
        print(
            f"{country['country_code']}: "
            f"{country['artist_count']} artists, "
            f"{country['album_count']} albums"
        )
