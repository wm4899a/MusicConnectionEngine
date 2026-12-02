import pytest

from data_pipeline.album_metadata.personnel_eligibility import (
    personnel_eligibility,
)


@pytest.fixture
def valid_credit():
    return {
        "artist_musicbrainz_id": "12345678-1234-1234-1234-123456789abc",
        "artist_name": "Example Musician",
        "artist_type": "Person",
        "artist_country": "US",
    }


@pytest.mark.parametrize(
    "artist_type",
    ["Person", "Group", "Orchestra", "Choir", None],
)
def test_eligible_artist_types(valid_credit, artist_type):
    valid_credit["artist_type"] = artist_type

    assert personnel_eligibility(valid_credit) == (
        True, "eligible"
    )


@pytest.mark.parametrize("artist_type", ["Character", "Other"])
def test_deferred_artist_types(valid_credit, artist_type):
    valid_credit["artist_type"] = artist_type

    assert personnel_eligibility(valid_credit) == (
        False, "artist_type_requires_review"
    )


@pytest.mark.parametrize("mbid", [None, "", "invalid-id"])
def test_invalid_musicbrainz_id(valid_credit, mbid):
    valid_credit["artist_musicbrainz_id"] = mbid

    assert personnel_eligibility(valid_credit) == (
        False, "invalid_musicbrainz_id"
    )


@pytest.mark.parametrize("name", [None, "", "   "])
def test_missing_artist_name(valid_credit, name):
    valid_credit["artist_name"] = name

    assert personnel_eligibility(valid_credit) == (
        False, "missing_artist_name"
    )


@pytest.mark.parametrize(
    "name",
    [
        "[unknown]",
        "[anonymous]",
        "[no artist]",
        "[various artists]",
        "[data]",
        "  [UNKNOWN]  ",
    ],
)
def test_placeholder_identity(valid_credit, name):
    valid_credit["artist_name"] = name

    assert personnel_eligibility(valid_credit) == (
        False, "placeholder_identity"
    )


def test_missing_country_is_eligible(valid_credit):
    valid_credit["artist_country"] = None

    assert personnel_eligibility(valid_credit) == (
        True, "eligible"
    )