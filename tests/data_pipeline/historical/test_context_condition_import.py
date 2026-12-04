from unittest.mock import MagicMock

import pytest

from data_pipeline.historical.import_context_conditions import (
    validate_assignments,
    validate_context_approval,
    load_assignments,
    persist_assignments,
)


def assignment(**overrides):
    return {
        "context_wikidata_id": "Q11409",
        "context_type": "historical_period",
        "condition_key": "institutionalized_racial_segregation",
        "review_status": "approved",
        "rationale": "Test rationale",
        "source_name": "Test source",
        "source_url": "https://example.org/history",
        **overrides,
    }


def test_valid_assignment():
    rows = [assignment()]
    assert validate_assignments(rows) == rows


def test_duplicate_assignment():
    with pytest.raises(ValueError, match="Duplicate"):
        validate_assignments([
            assignment(),
            assignment(),
        ])


@pytest.mark.parametrize("field,value", [
    ("context_wikidata_id", "invalid"),
    ("context_wikidata_id", "Q0"),
    ("condition_key", "Invalid Key"),
    ("review_status", "unknown"),
    ("rationale", ""),
    ("source_name", ""),
    ("source_url", ""),
    ("source_url", "not-a-url"),
    ("source_url", "ftp://example.org"),
])
def test_invalid_assignment(field, value):
    with pytest.raises(ValueError):
        validate_assignments([
            assignment(**{field: value})
        ])


def test_approved_context():
    validate_context_approval("approved", "approved")


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_unapproved_context(status):
    with pytest.raises(ValueError, match="approved context"):
        validate_context_approval(status, "approved")


def test_pending_assignment():
    validate_context_approval("pending", "pending")


def test_insert_assignment():
    cur = MagicMock()

    cur.fetchone.side_effect = [
        (1, "approved"),
        ("institutionalized_racial_segregation",),
        None,
    ]

    result = persist_assignments(cur, [assignment()])

    assert result["new_assignments"] == 1
    assert result["unchanged_assignments"] == 0


def test_idempotent_assignment():
    cur = MagicMock()

    cur.fetchone.side_effect = [
        (1, "approved"),
        ("institutionalized_racial_segregation",),
        (
            "approved",
            "Test rationale",
            "Test source",
            "https://example.org/history",
        ),
    ]

    result = persist_assignments(cur, [assignment()])

    assert result["new_assignments"] == 0
    assert result["unchanged_assignments"] == 1


def test_reject_changed_assignment():
    cur = MagicMock()

    cur.fetchone.side_effect = [
        (1, "approved"),
        ("institutionalized_racial_segregation",),
        (
            "rejected",
            "Previous review",
            "Test source",
            "https://example.org/history",
        ),
    ]

    with pytest.raises(ValueError, match="Existing assignment differs"):
        persist_assignments(cur, [assignment()])


def test_unknown_context():
    cur = MagicMock()
    cur.fetchone.return_value = None

    with pytest.raises(ValueError, match="Unknown historical context"):
        persist_assignments(cur, [assignment()])


def test_unknown_condition():
    cur = MagicMock()

    cur.fetchone.side_effect = [
        (1, "approved"),
        None,
    ]

    with pytest.raises(ValueError, match="Unknown historical condition"):
        persist_assignments(cur, [assignment()])


def test_project_manifest():
    rows = load_assignments()

    assert len(rows) >= 7

    assert any(
        row["context_wikidata_id"] == "Q11409"
        for row in rows
    )

    assert any(
        row["context_wikidata_id"] == "Q865365"
        for row in rows
    )
