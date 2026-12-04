from app.album_details import get_album_details


def test_get_album_details():
    album = get_album_details(9746)

    assert album is not None
    assert album["title"] == "Mixing Colours"
    assert album["release_date"] == "2020-03-20"
    assert isinstance(album["artists"], list)
    assert isinstance(album["genres"], list)


def test_album_has_multiple_artists():
    album = get_album_details(9746)

    artist_names = [artist["name"] for artist in album["artists"]]

    assert "Brian Eno" in artist_names
    assert "Roger Eno" in artist_names


def test_get_album_details_not_found():
    album = get_album_details(-1)

    assert album is None

def test_album_cover_art_url():
    album = get_album_details(9335)

    expected_mbid = "6477da93-2286-4919-a898-031caa34c307"

    assert album["musicbrainz_id"] == expected_mbid

    assert album["cover_art_url"] == (
        f"https://coverartarchive.org/"
        f"release-group/{expected_mbid}/front-500"
    )
