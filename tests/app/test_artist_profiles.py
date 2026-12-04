from datetime import date
from unittest.mock import MagicMock, patch
from uuid import UUID

from app.artist_profiles import get_artist_profile

def test_get_artist_profile():
    profile = get_artist_profile("Brian Eno")

    assert profile is not None
    assert profile["name"] == "Brian Eno"
    assert profile["artist_type"] == "Person"
    assert isinstance(profile["albums"], list)

    for album in profile["albums"]:
        assert "album_id" in album
        assert "title" in album
        assert "release_date" in album
        assert "artist_role" in album
        assert "musicbrainz_id" in album
        assert "cover_art_url" in album


def test_get_artist_profile_case_insensitive():
    profile = get_artist_profile("brian eno")

    assert profile is not None
    assert profile["name"] == "Brian Eno"


def test_get_artist_profile_not_found():
    profile = get_artist_profile(
        "Nonexistent Artist 123456789"
    )

    assert profile is None

def test_artist_profile_album_artwork():
    mbid = UUID("bc72eaef-880a-30a0-b661-d6cdbd75c8da")

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value

    cursor.fetchone.return_value = (
        1,
        "Brian Eno",
        "Person",
        "United Kingdom",
        None,
        None,
        None,
        None,
    )

    cursor.fetchall.return_value = [
        (
            10,
            "Possible Musics",
            date(1980, 1, 1),
            "primary",
            None,
            mbid,
        ),
        (
            11,
            "Album Without Identifier",
            None,
            "primary",
            None,
            None,
        ),
    ]

    with patch("app.artist_profiles.get_connection") as mock_connection:
        mock_connection.return_value.__enter__.return_value = connection

        profile = get_artist_profile("Brian Eno")

    first_album, second_album = profile["albums"]

    assert first_album["musicbrainz_id"] == str(mbid)

    assert first_album["cover_art_url"] == (
        f"https://coverartarchive.org/release-group/{mbid}/front-250"
    )

    assert first_album["release_date"] == "1980-01-01"

    assert second_album["musicbrainz_id"] is None
    assert second_album["cover_art_url"] is None
    assert second_album["release_date"] is None


def test_artist_profile_not_found_mocked():
    with patch("app.artist_profiles.get_connection") as mock_connection:
        connection = mock_connection.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value

        cursor.fetchone.return_value = None

        assert get_artist_profile("Unknown Artist") is None

        cursor.fetchall.assert_not_called()
