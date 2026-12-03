"""Explainable geographical associations for album discovery."""

from ml.musical_evidence import SparseOverlapIndex
from database.connection import get_connection


class AlbumGeographicalEvidence:
    """Compare stored country associations of credited artists."""

    def __init__(self, album_ids, album_artists, countries):
        self.album_ids = sorted(set(album_ids))

        self.album_artists = {
            album_id: set(album_artists.get(album_id, ()))
            for album_id in self.album_ids
        }

        self.countries = {
            artist_id: country.strip().upper()
            for artist_id, country in countries.items()
            if isinstance(country, str) and country.strip()
        }

        features = {
            album_id: {
                self.countries[artist_id]
                for artist_id in self.album_artists[album_id]
                if artist_id in self.countries
            }
            for album_id in self.album_ids
        }

        self.index = SparseOverlapIndex(
            self.album_ids,
            features,
        )

    def scores(self, album_id):
        """Return geographical scores across the catalog."""

        return self.index.scores(album_id)

    def supporting_artists(self, album_id, country):
        return sorted(
            artist_id
            for artist_id in self.album_artists[album_id]
            if self.countries.get(artist_id) == country
        )

    def compare(self, left_id, right_id):
        result = self.index.compare(
            left_id, right_id
        )

        result["shared_countries"] = [
            {
                "country_code": country,
                "left_artist_ids": self.supporting_artists(
                    left_id, country
                ),
                "right_artist_ids": self.supporting_artists(
                    right_id, country
                ),
                "similarity_contribution": (
                    1 / result["union_count"]
                ),
            }
            for country in result["shared"]
        ]

        result["evidence_type"] = (
            "credited_artist_country_association"
        )

        result["recording_location_established"] = False
        result["cultural_similarity_established"] = False

        return result


def load_geographical_evidence(album_ids, album_artists):
    """Load country associations without changing the database."""

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT artist_id, country
            FROM artists
            WHERE country IS NOT NULL
              AND TRIM(country) <> ''
        """)

        countries = dict(cur.fetchall())

        conn.rollback()

    return AlbumGeographicalEvidence(
        album_ids,
        album_artists,
        countries,
    )
