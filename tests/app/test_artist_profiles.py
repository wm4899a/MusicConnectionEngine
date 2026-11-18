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


def test_get_artist_profile_case_insensitive():
    profile = get_artist_profile("brian eno")

    assert profile is not None
    assert profile["name"] == "Brian Eno"


def test_get_artist_profile_not_found():
    profile = get_artist_profile(
        "Nonexistent Artist 123456789"
    )

    assert profile is None
