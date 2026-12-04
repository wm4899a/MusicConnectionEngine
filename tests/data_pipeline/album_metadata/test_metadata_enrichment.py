from unittest.mock import MagicMock, patch

import pytest

from data_pipeline.album_metadata.enrichment import (
    enrich_album,
    persist_album_metadata,
)

MODULE = "data_pipeline.album_metadata.enrichment"


@pytest.fixture
def connection():
    conn = MagicMock()
    conn.__enter__.return_value = conn

    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur

    return conn, cur


@pytest.fixture
def release_data():
    return {
        "id": "release-1",
        "title": "Test Album",
        "release-group": {
            "id": "group-1",
        },
    }


def test_dry_run_rolls_back(connection, release_data):
    conn, cur = connection

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            return_value={"album_id": 1},
        ):
            result = enrich_album(
                1,
                release_data,
                dry_run=True,
            )

    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()

    assert result["dry_run"] is True


def test_default_is_dry_run(connection, release_data):
    conn, cur = connection

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            return_value={"album_id": 1},
        ):
            result = enrich_album(1, release_data)

    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()

    assert result["dry_run"] is True


def test_permanent_import_commits(connection, release_data):
    conn, cur = connection

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            return_value={"album_id": 1},
        ):
            result = enrich_album(
                1,
                release_data,
                dry_run=False,
            )

    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()

    assert result["dry_run"] is False


@pytest.mark.parametrize("dry_run", [True, False])
def test_failed_import_rolls_back(
    connection, release_data, dry_run
):
    conn, cur = connection

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            side_effect=RuntimeError("Import failed"),
        ):
            with pytest.raises(RuntimeError):
                enrich_album(
                    1,
                    release_data,
                    dry_run=dry_run,
                )

    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()


def test_provenance_forwarded(connection, release_data):
    conn, cur = connection

    provenance = {"sample": {"album_id": "1"}}

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            return_value={"album_id": 1},
        ) as persist:

            enrich_album(
                1,
                release_data,
                provenance=provenance,
            )

    persist.assert_called_once_with(
        cur,
        1,
        release_data,
        provenance=provenance,
    )


def test_identity_failure_prevents_writes(release_data):
    cur = MagicMock()

    with patch(
        f"{MODULE}.validate_album_identity",
        side_effect=ValueError("Identity mismatch"),
    ):
        with patch(f"{MODULE}.upsert_release") as upsert:

            with pytest.raises(ValueError):
                persist_album_metadata(
                    cur,
                    1,
                    release_data,
                )

    upsert.assert_not_called()


def test_incomplete_track_metadata_rejected(release_data):
    cur = MagicMock()

    release_data["media"] = [
        {
            "position": 1,
            "track-count": 5,
            "tracks": [],
        }
    ]

    with patch(f"{MODULE}.validate_album_identity"):
        with patch(f"{MODULE}.upsert_release") as upsert:

            with pytest.raises(
                ValueError,
                match="Incomplete release track metadata",
            ):
                persist_album_metadata(
                    cur,
                    1,
                    release_data,
                )

    upsert.assert_not_called()


def test_commit_failure_rolls_back(connection, release_data):
    conn, cur = connection

    conn.commit.side_effect = RuntimeError("Commit failed")

    with patch(f"{MODULE}.get_connection", return_value=conn):
        with patch(
            f"{MODULE}.persist_album_metadata",
            return_value={"album_id": 1},
        ):
            with pytest.raises(RuntimeError):
                enrich_album(
                    1,
                    release_data,
                    dry_run=False,
                )

    conn.commit.assert_called_once()
    conn.rollback.assert_called_once()