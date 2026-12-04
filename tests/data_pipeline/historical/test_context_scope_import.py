import csv
from unittest.mock import MagicMock

import pytest

from data_pipeline.historical.import_context_scopes import (
    REQUIRED_FIELDS,
    SCOPE_TYPES,
    load_scope_manifest,
    resolve_scope_entities,
    validate_context_registrations,
    persist_context_scopes,
)


def make_entry(**overrides):
    entry = {
        "context_wikidata_id": "Q829895",
        "context_type": "cultural_movement",
        "geographical_wikidata_id": "Q60",
        "scope_type": "cultural_center",
        "start_year": "1920",
        "end_year": "1935",
        "review_status": "pending",
        "rationale": "Historical scope test fixture.",
        "source_name": "Test source",
        "source_url": "https://example.org/history",
    }

    entry.update(overrides)

    return entry


def write_manifest(tmp_path, rows, fields=None):
    path = tmp_path / "context_scopes.csv"

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=fields or sorted(REQUIRED_FIELDS),
        )

        writer.writeheader()
        writer.writerows(rows)

    return path


# --------------------------------------------------
# Manifest validation
# --------------------------------------------------


def test_empty_manifest(tmp_path):
    path = write_manifest(tmp_path, [])

    assert load_scope_manifest(path) == []


def test_valid_manifest(tmp_path):
    path = write_manifest(tmp_path, [make_entry()])

    entries = load_scope_manifest(path)

    assert len(entries) == 1
    assert entries[0]["start_year"] == 1920
    assert entries[0]["end_year"] == 1935
    assert entries[0]["context_wikidata_id"] == "Q829895"


@pytest.mark.parametrize("scope_type", sorted(SCOPE_TYPES))
def test_valid_scope_types(tmp_path, scope_type):
    path = write_manifest(
        tmp_path,
        [make_entry(scope_type=scope_type)],
    )

    assert load_scope_manifest(path)[0]["scope_type"] == scope_type


@pytest.mark.parametrize(
    "status",
    ["pending", "approved", "rejected"],
)
def test_valid_review_statuses(tmp_path, status):
    path = write_manifest(
        tmp_path,
        [make_entry(review_status=status)],
    )

    assert load_scope_manifest(path)[0]["review_status"] == status


@pytest.mark.parametrize(
    "field,value",
    [
        ("context_wikidata_id", ""),
        ("context_wikidata_id", "P31"),
        ("context_wikidata_id", "Q0"),
        ("geographical_wikidata_id", ""),
        ("geographical_wikidata_id", "invalid"),
        ("geographical_wikidata_id", "Q0"),
        ("context_type", "unknown"),
        ("scope_type", "unknown"),
        ("review_status", "unknown"),
        ("rationale", ""),
        ("source_name", ""),
        ("source_url", ""),
        ("start_year", "-1900"),
        ("start_year", "0"),
        ("start_year", "unknown"),
        ("end_year", "0"),
        ("end_year", "1935.5"),
    ],
)
def test_invalid_fields(tmp_path, field, value):
    path = write_manifest(
        tmp_path,
        [make_entry(**{field: value})],
    )

    with pytest.raises(ValueError):
        load_scope_manifest(path)


def test_self_scope_rejected(tmp_path):
    path = write_manifest(
        tmp_path,
        [make_entry(geographical_wikidata_id="Q829895")],
    )

    with pytest.raises(ValueError, match="Self-scopes"):
        load_scope_manifest(path)


def test_reversed_boundaries(tmp_path):
    path = write_manifest(
        tmp_path,
        [make_entry(start_year="1940", end_year="1920")],
    )

    with pytest.raises(ValueError, match="Reversed"):
        load_scope_manifest(path)


def test_single_year_scope(tmp_path):
    path = write_manifest(
        tmp_path,
        [make_entry(start_year="1925", end_year="1925")],
    )

    entry = load_scope_manifest(path)[0]

    assert entry["start_year"] == entry["end_year"]


@pytest.mark.parametrize(
    "start,end,expected_start,expected_end",
    [
        ("", "", None, None),
        ("1920", "", 1920, None),
        ("", "1935", None, 1935),
    ],
)
def test_optional_boundaries(
    tmp_path,
    start,
    end,
    expected_start,
    expected_end,
):
    path = write_manifest(
        tmp_path,
        [make_entry(start_year=start, end_year=end)],
    )

    entry = load_scope_manifest(path)[0]

    assert entry["start_year"] == expected_start
    assert entry["end_year"] == expected_end


def test_whitespace_normalized(tmp_path):
    path = write_manifest(
        tmp_path,
        [make_entry(
            context_wikidata_id=" Q829895 ",
            source_name=" Test source ",
            start_year=" 1920 ",
        )],
    )

    entry = load_scope_manifest(path)[0]

    assert entry["context_wikidata_id"] == "Q829895"
    assert entry["source_name"] == "Test source"
    assert entry["start_year"] == 1920


def test_duplicate_scopes_rejected(tmp_path):
    path = write_manifest(
        tmp_path,
        [make_entry(), make_entry()],
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_scope_manifest(path)


def test_duplicate_with_different_review_status(tmp_path):
    path = write_manifest(
        tmp_path,
        [
            make_entry(review_status="pending"),
            make_entry(review_status="approved"),
        ],
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_scope_manifest(path)


@pytest.mark.parametrize(
    "overrides",
    [
        {"geographical_wikidata_id": "Q30"},
        {"scope_type": "affected_region"},
        {"start_year": "1921"},
        {"end_year": "1936"},
        {"context_type": "musical_movement"},
        {"context_wikidata_id": "Q123"},
    ],
)
def test_distinct_scopes_allowed(tmp_path, overrides):
    path = write_manifest(
        tmp_path,
        [make_entry(), make_entry(**overrides)],
    )

    assert len(load_scope_manifest(path)) == 2


def test_invalid_columns(tmp_path):
    path = write_manifest(
        tmp_path,
        [],
        fields=["context_wikidata_id"],
    )

    with pytest.raises(ValueError, match="columns"):
        load_scope_manifest(path)


def test_malformed_row(tmp_path):
    path = write_manifest(tmp_path, [])

    with path.open("a", encoding="utf-8") as handle:
        handle.write("Q829895,Q60\n")

    with pytest.raises(ValueError, match="Malformed"):
        load_scope_manifest(path)


# --------------------------------------------------
# Identity resolution
# --------------------------------------------------


def test_resolve_scope_entities():
    cur = MagicMock()

    cur.fetchall.return_value = [
        ("Q829895", 1),
        ("Q60", 2),
    ]

    result = resolve_scope_entities(
        cur,
        [make_entry()],
    )

    assert result == {
        "Q829895": 1,
        "Q60": 2,
    }


def test_unresolved_scope_entities():
    cur = MagicMock()

    cur.fetchall.return_value = [
        ("Q829895", 1),
    ]

    with pytest.raises(ValueError, match="Q60"):
        resolve_scope_entities(cur, [make_entry()])


def test_empty_identity_resolution():
    cur = MagicMock()

    assert resolve_scope_entities(cur, []) == {}

    cur.execute.assert_not_called()


# --------------------------------------------------
# Context registry validation
# --------------------------------------------------


def test_registered_context():
    cur = MagicMock()

    cur.fetchall.return_value = [
        (1, "cultural_movement"),
    ]

    validate_context_registrations(
        cur,
        [make_entry()],
        {"Q829895": 1, "Q60": 2},
    )


def test_unregistered_context():
    cur = MagicMock()
    cur.fetchall.return_value = []

    with pytest.raises(ValueError, match="Unregistered"):
        validate_context_registrations(
            cur,
            [make_entry()],
            {"Q829895": 1, "Q60": 2},
        )


def test_wrong_registered_context_type():
    cur = MagicMock()

    cur.fetchall.return_value = [
        (1, "historical_event"),
    ]

    with pytest.raises(ValueError, match="Unregistered"):
        validate_context_registrations(
            cur,
            [make_entry()],
            {"Q829895": 1, "Q60": 2},
        )


def test_empty_registry_validation():
    cur = MagicMock()

    validate_context_registrations(cur, [], {})

    cur.execute.assert_not_called()


# --------------------------------------------------
# Persistence
# --------------------------------------------------


def test_empty_persistence():
    cur = MagicMock()

    result = persist_context_scopes(cur, [])

    assert result == {
        "manifest_entries": 0,
        "persisted_entries": 0,
        "preserved_review_decisions": 0,
    }

    cur.executemany.assert_not_called()


@pytest.mark.parametrize("persisted_count", [0, 1])
def test_scope_persistence(tmp_path, persisted_count):
    path = write_manifest(tmp_path, [make_entry()])

    entries = load_scope_manifest(path)

    cur = MagicMock()

    cur.fetchall.side_effect = [
        [("Q829895", 1), ("Q60", 2)],
        [(1, "cultural_movement")],
    ]

    cur.rowcount = persisted_count

    result = persist_context_scopes(cur, entries)

    assert result == {
        "manifest_entries": 1,
        "persisted_entries": persisted_count,
        "preserved_review_decisions": 1 - persisted_count,
    }

    cur.executemany.assert_called_once()

    sql, values = cur.executemany.call_args.args

    assert "ON CONFLICT" in sql
    assert "approved" in sql
    assert "rejected" in sql

    assert values[0][:7] == (
        1,
        "cultural_movement",
        2,
        "cultural_center",
        1920,
        1935,
        "pending",
    )