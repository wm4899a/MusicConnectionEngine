import pytest

from data_pipeline.runners.import_bulk_instruments import (
    normalize_instrument_row,
    load_instruments,
    prepare_import,
    is_missing,
)
from unittest.mock import MagicMock

from data_pipeline.runners.import_bulk_instruments import (
    apply_import,
)


MBID = "c1dbb66d-2356-417a-81ad-f688fee33257"


def make_row():
    return [
        "687",
        MBID,
        "guitarrón mexicano",
        "2",
        "0",
        "2026-11-28",
        "",
        "A traditional Mexican string instrument.",
    ]


def make_instrument(**overrides):
    return {
        "musicbrainz_id": MBID,
        "name": "guitarrón mexicano",
        "instrument_type": "String instrument",
        "description": "A traditional Mexican string instrument.",
        **overrides,
    }


def test_normalize_instrument():
    assert normalize_instrument_row(
        make_row()
    ) == make_instrument()


@pytest.mark.parametrize("type_id, expected", [
    ("1", "Wind instrument"),
    ("2", "String instrument"),
    ("3", "Percussion instrument"),
    ("4", "Electronic instrument"),
    ("5", "Other instrument"),
    ("6", "Ensemble"),
    ("7", "Family"),
])
def test_classification_mapping(type_id, expected):
    row = make_row()
    row[3] = type_id

    assert (
        normalize_instrument_row(row)["instrument_type"]
        == expected
    )


def test_missing_classification():
    row = make_row()
    row[3] = r"\N"

    assert normalize_instrument_row(row)["instrument_type"] is None


def test_missing_description():
    row = make_row()
    row[7] = ""

    assert normalize_instrument_row(row)["description"] is None


def test_invalid_uuid():
    row = make_row()
    row[1] = "invalid"

    with pytest.raises(ValueError):
        normalize_instrument_row(row)


def test_missing_name():
    row = make_row()
    row[2] = ""

    with pytest.raises(ValueError, match="Missing instrument name"):
        normalize_instrument_row(row)


def test_unsupported_classification():
    row = make_row()
    row[3] = "999"

    with pytest.raises(ValueError, match="Unsupported instrument type"):
        normalize_instrument_row(row)


def test_invalid_column_count():
    with pytest.raises(ValueError, match="column count"):
        normalize_instrument_row(make_row()[:-1])


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_metadata(value):
    assert is_missing(value)


def test_populated_metadata():
    assert not is_missing("String instrument")


def test_prepare_new_instrument():
    source = {MBID: make_instrument()}

    inserts, updates, totals = prepare_import(source, {})

    assert inserts == [make_instrument()]
    assert updates == []
    assert totals["new_instruments"] == 1


def test_prepare_existing_instrument():
    source = {MBID: make_instrument()}

    inserts, updates, totals = prepare_import(source, source)

    assert inserts == []
    assert updates == []
    assert totals["unchanged"] == 1


def test_recover_missing_description():
    source = {MBID: make_instrument()}
    existing = {MBID: make_instrument(description=None)}

    inserts, updates, totals = prepare_import(source, existing)

    assert inserts == []
    assert updates == [{
        "musicbrainz_id": MBID,
        "description": source[MBID]["description"],
    }]
    assert totals["recoverable_description"] == 1


def test_recover_missing_classification():
    source = {MBID: make_instrument()}
    existing = {MBID: make_instrument(instrument_type=None)}

    _, updates, totals = prepare_import(source, existing)

    assert updates == [{
        "musicbrainz_id": MBID,
        "instrument_type": "String instrument",
    }]
    assert totals["recoverable_instrument_type"] == 1


def test_preserve_existing_description():
    source = {MBID: make_instrument()}
    existing = {
        MBID: make_instrument(
            description="Existing verified description."
        )
    }

    inserts, updates, totals = prepare_import(source, existing)

    assert inserts == []
    assert updates == []
    assert totals["preserved_description_differences"] == 1


def test_detect_missing_source_identity():
    _, _, totals = prepare_import(
        {},
        {MBID: make_instrument()},
    )

    assert totals["existing_missing_from_source"] == 1


def test_load_valid_source(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")
    (tmp_path / "mbdump").mkdir()

    (tmp_path / "mbdump" / "instrument").write_text(
        "\t".join(make_row()) + "\n",
        encoding="utf-8",
    )

    assert load_instruments(tmp_path) == {
        MBID: make_instrument()
    }


def test_duplicate_source_identity(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")
    (tmp_path / "mbdump").mkdir()

    row = "\t".join(make_row()) + "\n"

    (tmp_path / "mbdump" / "instrument").write_text(
        row * 2,
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_instruments(tmp_path)


def test_unsupported_source_schema(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("30")

    with pytest.raises(RuntimeError, match="Unsupported"):
        load_instruments(tmp_path)


def test_empty_source(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")
    (tmp_path / "mbdump").mkdir()
    (tmp_path / "mbdump" / "instrument").write_text("")

    with pytest.raises(RuntimeError, match="Empty"):
        load_instruments(tmp_path)

def make_mock_connection(rowcount=1):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.rowcount = rowcount

    return conn, cur


def test_apply_insert():
    conn, cur = make_mock_connection()

    result = apply_import(
        conn, [make_instrument()], []
    )

    assert result["inserted"] == 1
    assert result["updated"] == 0

    conn.transaction.assert_called_once()
    cur.execute.assert_called_once()

    query, parameters = cur.execute.call_args.args

    assert "INSERT INTO instruments" in query
    assert "ON CONFLICT" in query
    assert parameters == make_instrument()


def test_apply_update():
    conn, cur = make_mock_connection()

    updates = [{
        "musicbrainz_id": MBID,
        "description": "Recovered description.",
    }]

    result = apply_import(conn, [], updates)

    assert result["updated"] == 1
    assert result["inserted"] == 0

    query, parameters = cur.execute.call_args.args

    assert "UPDATE instruments" in query
    assert "ELSE instrument_type" in query
    assert "ELSE description" in query

    assert parameters == (
        None,
        "Recovered description.",
        MBID,
    )


def test_apply_empty_import():
    conn, cur = make_mock_connection()

    result = apply_import(conn, [], [])

    assert result["inserted"] == 0
    assert result["updated"] == 0
    cur.execute.assert_not_called()


def test_apply_insertion_count_mismatch():
    conn, cur = make_mock_connection(rowcount=0)

    with pytest.raises(
        RuntimeError,
        match="Unexpected instrument insertion count",
    ):
        apply_import(conn, [make_instrument()], [])


def test_apply_update_count_mismatch():
    conn, cur = make_mock_connection(rowcount=0)

    with pytest.raises(
        RuntimeError,
        match="Unexpected instrument update count",
    ):
        apply_import(conn, [], [{
            "musicbrainz_id": MBID,
            "description": "Recovered description.",
        }])


def test_apply_combined_import():
    conn, cur = make_mock_connection()

    result = apply_import(
        conn,
        [make_instrument()],
        [{
            "musicbrainz_id": MBID,
            "description": "Recovered description.",
        }],
    )

    assert result["inserted"] == 1
    assert result["updated"] == 1

    assert cur.execute.call_count == 2
    conn.transaction.assert_called_once()


def test_apply_propagates_database_error():
    conn, cur = make_mock_connection()

    cur.execute.side_effect = RuntimeError(
        "Database execution failed"
    )

    with pytest.raises(
        RuntimeError,
        match="Database execution failed",
    ):
        apply_import(conn, [make_instrument()], [])

    transaction = conn.transaction.return_value

    assert transaction.__exit__.call_args.args[0] is RuntimeError

    conn.commit.assert_not_called()