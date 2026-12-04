import csv
from unittest.mock import MagicMock, patch

import pytest

from data_pipeline.historical.import_context_registry import (
    CONTEXT_TYPES,
    load_context_manifest,
    resolve_context_entities,
    persist_context_registry,
    run_import,
)


FIELDS = [
    "wikidata_id",
    "context_type",
    "review_status",
    "rationale",
    "source_name",
    "source_url",
]


def make_entry(**overrides):

    entry = {
        "wikidata_id": "Q362",
        "context_type": "historical_event",
        "review_status": "pending",
        "rationale": "Historical conflict",
        "source_name": "Wikidata",
        "source_url": "https://www.wikidata.org/wiki/Q362",
    }

    entry.update(overrides)

    return entry


def write_manifest(tmp_path, entries, fields=None):

    path = tmp_path / "context_manifest.csv"

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields or FIELDS,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(entries)

    return path


def test_valid_manifest(tmp_path):

    entry = make_entry()

    path = write_manifest(tmp_path, [entry])

    assert load_context_manifest(path) == [entry]


@pytest.mark.parametrize(
    "context_type",
    sorted(CONTEXT_TYPES),
)
def test_supported_context_types(tmp_path, context_type):

    entry = make_entry(context_type=context_type)

    path = write_manifest(tmp_path, [entry])

    assert load_context_manifest(path) == [entry]


@pytest.mark.parametrize(
    "status",
    ["pending", "approved", "rejected"],
)
def test_supported_review_statuses(tmp_path, status):

    entry = make_entry(review_status=status)

    path = write_manifest(tmp_path, [entry])

    assert load_context_manifest(path) == [entry]


@pytest.mark.parametrize(
    "qid",
    ["", "362", "Q0", "q362", "QABC"],
)
def test_invalid_wikidata_identity(tmp_path, qid):

    path = write_manifest(
        tmp_path,
        [make_entry(wikidata_id=qid)],
    )

    with pytest.raises(
        ValueError,
        match="Invalid Wikidata identity",
    ):
        load_context_manifest(path)


def test_invalid_context_type(tmp_path):

    path = write_manifest(
        tmp_path,
        [make_entry(context_type="unknown")],
    )

    with pytest.raises(
        ValueError,
        match="Invalid context type",
    ):
        load_context_manifest(path)


def test_invalid_review_status(tmp_path):

    path = write_manifest(
        tmp_path,
        [make_entry(review_status="unknown")],
    )

    with pytest.raises(
        ValueError,
        match="Invalid review status",
    ):
        load_context_manifest(path)


@pytest.mark.parametrize("rationale", ["", "   "])
def test_missing_rationale(tmp_path, rationale):

    path = write_manifest(
        tmp_path,
        [make_entry(rationale=rationale)],
    )

    with pytest.raises(
        ValueError,
        match="Missing rationale",
    ):
        load_context_manifest(path)


@pytest.mark.parametrize(
    "field",
    ["source_name", "source_url"],
)
def test_approval_requires_sources(tmp_path, field):

    entry = make_entry(review_status="approved")
    entry[field] = ""

    path = write_manifest(tmp_path, [entry])

    with pytest.raises(
        ValueError,
        match="Approved context requires sources",
    ):
        load_context_manifest(path)


def test_pending_without_sources(tmp_path):

    path = write_manifest(
        tmp_path,
        [
            make_entry(
                source_name="",
                source_url="",
            )
        ],
    )

    result = load_context_manifest(path)[0]

    assert result["source_name"] is None
    assert result["source_url"] is None


def test_duplicate_classification_rejected(tmp_path):

    path = write_manifest(
        tmp_path,
        [make_entry(), make_entry()],
    )

    with pytest.raises(
        ValueError,
        match="Duplicate context classification",
    ):
        load_context_manifest(path)


def test_multiple_context_types_allowed(tmp_path):

    path = write_manifest(
        tmp_path,
        [
            make_entry(),
            make_entry(context_type="historical_period"),
        ],
    )

    assert len(load_context_manifest(path)) == 2


def test_invalid_manifest_columns(tmp_path):

    path = write_manifest(
        tmp_path,
        [make_entry()],
        fields=FIELDS[:-1],
    )

    with pytest.raises(
        ValueError,
        match="Invalid context manifest columns",
    ):
        load_context_manifest(path)


def test_malformed_manifest_row(tmp_path):

    path = tmp_path / "context_manifest.csv"

    path.write_text(
        ",".join(FIELDS) + "\nQ362,historical_event\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Malformed manifest row",
    ):
        load_context_manifest(path)


def test_empty_manifest(tmp_path):

    path = write_manifest(tmp_path, [])

    assert load_context_manifest(path) == []


def test_whitespace_normalization(tmp_path):

    entry = make_entry(
        wikidata_id=" Q362 ",
        rationale=" Historical conflict ",
    )

    path = write_manifest(tmp_path, [entry])

    result = load_context_manifest(path)[0]

    assert result["wikidata_id"] == "Q362"
    assert result["rationale"] == "Historical conflict"


def test_entity_resolution():

    cur = MagicMock()
    cur.fetchall.return_value = [("Q362", 42)]

    result = resolve_context_entities(
        cur,
        [make_entry()],
    )

    assert result[0]["entity_id"] == 42
    assert result[0]["wikidata_id"] == "Q362"


def test_missing_entity_rejected():

    cur = MagicMock()
    cur.fetchall.return_value = []

    with pytest.raises(
        ValueError,
        match="Unresolved historical entities",
    ):
        resolve_context_entities(cur, [make_entry()])


def test_empty_entity_resolution():

    cur = MagicMock()

    assert resolve_context_entities(cur, []) == []

    cur.execute.assert_not_called()


def test_registry_persistence():

    cur = MagicMock()
    cur.fetchall.return_value = [("Q362", 42)]
    cur.rowcount = 1

    result = persist_context_registry(
        cur,
        [make_entry()],
    )

    assert result == {
        "manifest_entries": 1,
        "persisted_entries": 1,
        "preserved_review_decisions": 0,
    }

    rows = cur.executemany.call_args.args[1]

    assert rows[0]["entity_id"] == 42


def test_preserved_review_decision_count():

    cur = MagicMock()
    cur.fetchall.return_value = [("Q362", 42)]
    cur.rowcount = 0

    result = persist_context_registry(
        cur,
        [make_entry()],
    )

    assert result["persisted_entries"] == 0
    assert result["preserved_review_decisions"] == 1


def test_review_protection_sql():

    cur = MagicMock()
    cur.fetchall.return_value = [("Q362", 42)]
    cur.rowcount = 1

    persist_context_registry(cur, [make_entry()])

    sql = " ".join(
        cur.executemany.call_args.args[0].split()
    )

    assert "EXCLUDED.review_status = 'pending'" in sql

    assert (
        "historical_context_registry.review_status "
        "IN ('approved', 'rejected')"
    ) in sql


def test_empty_registry_persistence():

    cur = MagicMock()

    result = persist_context_registry(cur, [])

    assert result == {
        "manifest_entries": 0,
        "persisted_entries": 0,
        "preserved_review_decisions": 0,
    }

    cur.executemany.assert_not_called()


def test_unresolved_entity_prevents_persistence():

    cur = MagicMock()
    cur.fetchall.return_value = []

    with pytest.raises(ValueError):
        persist_context_registry(cur, [make_entry()])

    cur.executemany.assert_not_called()


@pytest.mark.parametrize("apply", [False, True])
def test_import_transaction_management(tmp_path, apply):

    path = write_manifest(tmp_path, [make_entry()])

    module = (
        "data_pipeline.historical.import_context_registry"
    )

    with patch(f"{module}.get_connection") as mocked:

        conn = mocked.return_value.__enter__.return_value

        cur = conn.cursor.return_value.__enter__.return_value

        cur.fetchall.return_value = [("Q362", 42)]
        cur.rowcount = 1

        result = run_import(path=path, apply=apply)

        assert result["persisted_entries"] == 1

        if apply:
            conn.commit.assert_called_once()
            conn.rollback.assert_not_called()

        else:
            conn.rollback.assert_called_once()
            conn.commit.assert_not_called()


def test_import_failure_rolls_back(tmp_path):

    path = write_manifest(tmp_path, [make_entry()])

    module = (
        "data_pipeline.historical.import_context_registry"
    )

    with patch(f"{module}.get_connection") as mocked:

        conn = mocked.return_value.__enter__.return_value

        cur = conn.cursor.return_value.__enter__.return_value

        cur.fetchall.return_value = []

        with pytest.raises(ValueError):
            run_import(path=path, apply=True)

        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()