import os
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation

from data_pipeline.album_metadata.extraction import (
    extract_release,
    extract_recordings,
    extract_release_tracks,
)


LONG_TITLE = "Musical composition — " * 40

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "database"
    / "migrations"
    / "021_album_metadata_constraints.sql"
)


@pytest.fixture
def extended_metadata():
    return {
        "id": str(uuid4()),
        "title": LONG_TITLE,
        "status": "Official",
        "media": [
            {
                "position": 1,
                "format": "CD",
                "track-count": 2,
                "tracks": [
                    {
                        "position": 0,
                        "number": "0",
                        "title": LONG_TITLE,
                        "recording": {
                            "id": str(uuid4()),
                            "title": LONG_TITLE,
                            "length": 120000,
                        },
                    },
                    {
                        "position": 1,
                        "number": "1",
                        "title": "First regular track",
                        "recording": {
                            "id": str(uuid4()),
                            "title": "First regular track",
                            "length": 180000,
                        },
                    },
                ],
            }
        ],
    }


def test_long_release_title_preserved(extended_metadata):
    result = extract_release(extended_metadata)

    assert len(result["title"]) > 255
    assert result["title"] == LONG_TITLE


def test_long_recording_title_preserved(extended_metadata):
    result = extract_recordings(extended_metadata)

    assert result[0]["title"] == LONG_TITLE


def test_long_track_title_preserved(extended_metadata):
    result = extract_release_tracks(extended_metadata)

    assert result[0]["track_title"] == LONG_TITLE


def test_zero_position_preserved(extended_metadata):
    result = extract_release_tracks(extended_metadata)

    assert len(result) == 2
    assert result[0]["track_position"] == 0
    assert result[1]["track_position"] == 1
    assert result[0]["medium_position"] == 1


@pytest.mark.skipif(
    os.getenv("MCE_RUN_DB_TESTS") != "1",
    reason="Requires local PostgreSQL integration testing",
)
def test_metadata_constraint_migration():
    from database.connection import get_connection

    conn = get_connection()

    try:
        with conn.cursor() as cur:
            # Temporary tables isolate the migration test from
            # the actual catalog and its stored records.
            for table in (
                "album_releases",
                "recordings",
                "release_recordings",
            ):
                cur.execute(
                    f"CREATE TEMP TABLE {table} "
                    f"(LIKE public.{table} INCLUDING ALL)"
                )

            cur.execute(
                "SET LOCAL search_path TO pg_temp, public"
            )

            cur.execute(MIGRATION.read_text())

            cur.execute("""
                INSERT INTO album_releases (
                    album_id, musicbrainz_id, title
                )
                VALUES (%s, %s, %s)
                RETURNING release_id, title
            """, (1, uuid4(), LONG_TITLE))

            release_id, release_title = cur.fetchone()

            assert release_title == LONG_TITLE

            cur.execute("""
                INSERT INTO recordings (
                    musicbrainz_id, title, length_ms
                )
                VALUES (%s, %s, %s)
                RETURNING recording_id, title
            """, (uuid4(), LONG_TITLE, 120000))

            recording_id, recording_title = cur.fetchone()

            assert recording_title == LONG_TITLE

            cur.execute("""
                INSERT INTO release_recordings (
                    release_id,
                    recording_id,
                    medium_position,
                    track_position,
                    track_title
                )
                VALUES (%s, %s, 1, 0, %s)
                RETURNING track_position, track_title
            """, (release_id, recording_id, LONG_TITLE))

            position, track_title = cur.fetchone()

            assert position == 0
            assert track_title == LONG_TITLE

            # Negative track positions must remain invalid.
            with pytest.raises(CheckViolation):
                with conn.transaction():
                    cur.execute("""
                        INSERT INTO release_recordings (
                            release_id,
                            recording_id,
                            medium_position,
                            track_position
                        )
                        VALUES (%s, %s, 1, -1)
                    """, (release_id, recording_id))

            # Medium positions must remain strictly positive.
            with pytest.raises(CheckViolation):
                with conn.transaction():
                    cur.execute("""
                        INSERT INTO release_recordings (
                            release_id,
                            recording_id,
                            medium_position,
                            track_position
                        )
                        VALUES (%s, %s, 0, 1)
                    """, (release_id, recording_id))

    finally:
        conn.rollback()
        conn.close()
