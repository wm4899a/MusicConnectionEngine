import pytest

from data_pipeline.runners.backfill_relationship_attributes import (
    validate_snapshot,
    validate_relationship,
    verify_source_links,
    prepare_updates,
)
from unittest.mock import MagicMock

from psycopg.types.json import Jsonb

from data_pipeline.runners.backfill_relationship_attributes import (
    apply_updates,
)


SNAPSHOT = "2026-11-28 00:22:06.607977+00"

ATTRIBUTE = {
    "id": "attribute-uuid",
    "name": "keyboard",
    "credit": None,
    "value": None,
}


def make_metadata(**overrides):
    return {
        "source": "MusicBrainz",
        "snapshot": SNAPSHOT,
        "link_id": "100",
        **overrides,
    }


def test_valid_snapshot(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")
    (tmp_path / "TIMESTAMP").write_text(SNAPSHOT)

    assert validate_snapshot(tmp_path) == SNAPSHOT


def test_unsupported_schema(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("30")

    with pytest.raises(RuntimeError, match="Unsupported"):
        validate_snapshot(tmp_path)


def test_empty_snapshot(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")
    (tmp_path / "TIMESTAMP").write_text("")

    with pytest.raises(RuntimeError, match="Missing snapshot"):
        validate_snapshot(tmp_path)


def test_valid_relationship():
    assert validate_relationship(
        make_metadata(), SNAPSHOT
    ) == "100"


def test_invalid_source():
    with pytest.raises(ValueError, match="Unexpected"):
        validate_relationship(
            make_metadata(source="Unknown"), SNAPSHOT
        )


def test_snapshot_mismatch():
    with pytest.raises(ValueError, match="snapshot mismatch"):
        validate_relationship(
            make_metadata(snapshot="different"), SNAPSHOT
        )


@pytest.mark.parametrize("link_id", [
    None,
    "",
    "invalid",
    100,
])
def test_invalid_link_identifier(link_id):
    with pytest.raises(ValueError, match="Invalid"):
        validate_relationship(
            make_metadata(link_id=link_id), SNAPSHOT
        )


def test_verify_source_links():
    def reader(table):
        assert table == "link"
        return iter([["100"], ["200"]])

    verify_source_links(reader, {"100", "200"})


def test_missing_source_link():
    def reader(table):
        return iter([["100"]])

    with pytest.raises(RuntimeError, match="unresolved"):
        verify_source_links(reader, {"100", "200"})


def test_prepare_populated_attributes():
    relationships = {
        "artist_relationships": [
            (1, make_metadata()),
        ]
    }

    updates, totals = prepare_updates(
        relationships, {"100": [ATTRIBUTE]}
    )

    payload, relationship_id = (
        updates["artist_relationships"][0]
    )

    assert payload.obj == [ATTRIBUTE]
    assert relationship_id == 1
    assert totals["inspected"] == 1
    assert totals["pending_updates"] == 1
    assert totals["with_attributes"] == 1


def test_prepare_empty_attributes():
    relationships = {
        "artist_relationships": [
            (1, make_metadata()),
        ]
    }

    updates, totals = prepare_updates(
        relationships, {}
    )

    payload, _ = updates["artist_relationships"][0]

    assert payload.obj == []
    assert totals["without_attributes"] == 1
    assert totals["pending_updates"] == 1


def test_already_current_relationship():
    relationships = {
        "artist_relationships": [
            (1, make_metadata(attributes=[ATTRIBUTE])),
        ]
    }

    updates, totals = prepare_updates(
        relationships, {"100": [ATTRIBUTE]}
    )

    assert updates["artist_relationships"] == []
    assert totals["already_current"] == 1
    assert totals["pending_updates"] == 0


def test_conflicting_attributes_not_overwritten():
    relationships = {
        "artist_relationships": [
            (1, make_metadata(attributes=[])),
        ]
    }

    updates, totals = prepare_updates(
        relationships, {"100": [ATTRIBUTE]}
    )

    assert updates["artist_relationships"] == []
    assert totals["conflicting_attributes"] == 1
    assert totals["pending_updates"] == 0


def test_original_metadata_not_modified():
    metadata = make_metadata(begin="1970")
    original = metadata.copy()

    prepare_updates(
        {"artist_relationships": [(1, metadata)]},
        {"100": [ATTRIBUTE]},
    )

    assert metadata == original
    assert "attributes" not in metadata

def make_mock_connection(rowcount=1):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.rowcount = rowcount

    return conn, cur


def test_apply_updates_success():
    conn, cur = make_mock_connection()

    updates = {
        "artist_relationships": [
            (Jsonb([ATTRIBUTE]), 1),
        ]
    }

    result = apply_updates(conn, updates, SNAPSHOT)

    assert result == 1

    conn.transaction.assert_called_once()
    cur.executemany.assert_called_once()

    query, parameters = cur.executemany.call_args.args

    assert "jsonb_set" in query
    assert "artist_relationships" in query
    assert "NOT (metadata ? 'attributes')" in query
    assert parameters[0][0].obj == [ATTRIBUTE]
    assert parameters[0][1] == 1
    assert parameters[0][2] == SNAPSHOT


def test_apply_empty_updates():
    conn, cur = make_mock_connection()

    result = apply_updates(
        conn,
        {"artist_relationships": []},
        SNAPSHOT,
    )

    assert result == 0
    cur.executemany.assert_not_called()


def test_apply_rejects_unexpected_table():
    conn, cur = make_mock_connection()

    updates = {
        "artists": [
            (Jsonb([ATTRIBUTE]), 1),
        ]
    }

    with pytest.raises(ValueError, match="Unexpected table"):
        apply_updates(conn, updates, SNAPSHOT)

    cur.executemany.assert_not_called()


def test_apply_detects_update_count_mismatch():
    conn, cur = make_mock_connection(rowcount=0)

    updates = {
        "artist_relationships": [
            (Jsonb([ATTRIBUTE]), 1),
        ]
    }

    with pytest.raises(
        RuntimeError,
        match="Unexpected update count",
    ):
        apply_updates(conn, updates, SNAPSHOT)


def test_apply_multiple_tables():
    conn, cur = make_mock_connection()

    updates = {
        "artist_relationships": [
            (Jsonb([ATTRIBUTE]), 1),
        ],
        "artist_work_relationships": [
            (Jsonb([]), 2),
        ],
        "recording_work_relationships": [
            (Jsonb([ATTRIBUTE]), 3),
        ],
    }

    result = apply_updates(conn, updates, SNAPSHOT)

    assert result == 3
    assert cur.executemany.call_count == 3
    conn.transaction.assert_called_once()


def test_apply_propagates_database_error():
    conn, cur = make_mock_connection()

    cur.executemany.side_effect = RuntimeError(
        "Database execution failed"
    )

    updates = {
        "artist_relationships": [
            (Jsonb([ATTRIBUTE]), 1),
        ]
    }

    with pytest.raises(
        RuntimeError,
        match="Database execution failed",
    ):
        apply_updates(conn, updates, SNAPSHOT)

    transaction = conn.transaction.return_value

    assert transaction.__exit__.call_args.args[0] is RuntimeError

    conn.commit.assert_not_called()