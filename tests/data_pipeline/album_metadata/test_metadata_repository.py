from unittest.mock import MagicMock

import pytest

from data_pipeline.album_metadata.repository import (
    validate_album_identity,
)


@pytest.fixture
def cursor():
    cur = MagicMock()
    cur.fetchone.return_value = ("group-1",)
    return cur


@pytest.fixture
def release():
    return {
        "id": "release-1",
        "title": "Test Album",
    }


@pytest.fixture
def provenance():
    return {
        "sample": {
            "album_id": "1",
            "musicbrainz_id": "group-1",
        },
        "result": {
            "album_id": "1",
            "musicbrainz_id": "group-1",
            "status": "success",
            "release_id": "release-1",
        },
        "editions": {
            "releases": [
                {
                    "id": "release-1",
                    "title": "Test Album",
                }
            ],
        },
    }


def test_direct_identity_validation(cursor, release):
    release["release-group"] = {"id": "group-1"}

    assert validate_album_identity(
        cursor, 1, release
    ) is True


def test_direct_identity_mismatch(cursor, release):
    release["release-group"] = {"id": "wrong-group"}

    with pytest.raises(ValueError):
        validate_album_identity(cursor, 1, release)


def test_missing_album(cursor, release):
    cursor.fetchone.return_value = None

    with pytest.raises(ValueError):
        validate_album_identity(cursor, 1, release)


def test_missing_database_identity(cursor, release):
    cursor.fetchone.return_value = (None,)

    with pytest.raises(ValueError):
        validate_album_identity(cursor, 1, release)


def test_missing_provenance(cursor, release):
    with pytest.raises(ValueError):
        validate_album_identity(cursor, 1, release)


def test_valid_cached_provenance(
    cursor, release, provenance
):
    assert validate_album_identity(
        cursor, 1, release, provenance
    ) is True


def test_provenance_album_mismatch(
    cursor, release, provenance
):
    provenance["sample"]["album_id"] = "2"

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_provenance_group_mismatch(
    cursor, release, provenance
):
    provenance["result"]["musicbrainz_id"] = "wrong-group"

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_unsuccessful_pilot_retrieval(
    cursor, release, provenance
):
    provenance["result"]["status"] = "failed"

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_selected_release_mismatch(
    cursor, release, provenance
):
    provenance["result"]["release_id"] = "wrong-release"

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_missing_edition_evidence(
    cursor, release, provenance
):
    provenance["editions"]["releases"] = []

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_duplicate_edition_evidence(
    cursor, release, provenance
):
    editions = provenance["editions"]["releases"]
    editions.append(editions[0].copy())

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_edition_title_mismatch(
    cursor, release, provenance
):
    provenance["editions"]["releases"][0]["title"] = (
        "Wrong Album"
    )

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )


def test_explicit_mismatch_overrides_provenance(
    cursor, release, provenance
):
    release["release-group"] = {"id": "wrong-group"}

    with pytest.raises(ValueError):
        validate_album_identity(
            cursor, 1, release, provenance
        )