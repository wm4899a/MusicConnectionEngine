import pytest

from data_pipeline.runners.import_bulk_genre_relationships import (
    normalize_edge,
    defer_hierarchy_cycles,
    prepare_import,
)


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("subgenre", (2, 1, "subgenre_of")),
        ("influenced by", (1, 2, "influenced_by")),
        ("fusion of", (1, 2, "fusion_of")),
    ],
)
def test_relationship_direction(kind, expected):
    assert normalize_edge(1, 2, kind) == expected


def test_valid_hierarchy():
    candidates = {
        (1, 2, "subgenre_of"),
        (2, 3, "subgenre_of"),
    }

    accepted, deferred = defer_hierarchy_cycles(
        set(), candidates
    )

    assert accepted == candidates
    assert not deferred


def test_cycle_deferred():
    existing = {
        (1, 2, "subgenre_of"),
        (2, 3, "subgenre_of"),
    }

    candidates = {
        (3, 1, "subgenre_of"),
        (4, 3, "subgenre_of"),
    }

    accepted, deferred = defer_hierarchy_cycles(
        existing, candidates
    )

    assert deferred == {
        (3, 1, "subgenre_of")
    }

    assert accepted == {
        (4, 3, "subgenre_of")
    }


def test_multiple_new_cycle_edges():
    candidates = {
        (1, 2, "subgenre_of"),
        (2, 3, "subgenre_of"),
        (3, 1, "subgenre_of"),
    }

    accepted, deferred = defer_hierarchy_cycles(
        set(), candidates
    )

    assert not accepted
    assert deferred == candidates


def test_existing_cycle_rejected():
    existing = {
        (1, 2, "subgenre_of"),
        (2, 1, "subgenre_of"),
    }

    with pytest.raises(ValueError):
        defer_hierarchy_cycles(existing, set())


def test_reciprocal_influences_preserved():
    candidates = {
        (1, 2, "influenced_by"),
        (2, 1, "influenced_by"),
    }

    accepted, deferred = defer_hierarchy_cycles(
        set(), candidates
    )

    assert accepted == candidates
    assert not deferred


def test_import_reconciliation():
    candidates = {
        ("a", "b", "subgenre_of"): {
            "source_url": "https://musicbrainz.org/genre/a"
        },
        ("b", "c", "influenced_by"): {
            "source_url": "https://musicbrainz.org/genre/b"
        },
    }

    inserts, deferred, totals = prepare_import(
        candidates,
        {"a": 1, "b": 2, "c": 3},
        {(1, 2, "subgenre_of")},
    )

    assert len(inserts) == 1
    assert inserts[0][:3] == (2, 3, "influenced_by")
    assert not deferred
    assert totals["already_imported"] == 1
    assert totals["projected_relationships"] == 2


def test_import_idempotency():
    candidates = {
        ("a", "b", "subgenre_of"): {
            "source_url": "https://musicbrainz.org/genre/a"
        }
    }

    inserts, deferred, totals = prepare_import(
        candidates,
        {"a": 1, "b": 2},
        {(1, 2, "subgenre_of")},
    )

    assert not inserts
    assert not deferred
    assert totals["new_relationships"] == 0


def test_missing_genre_rejected():
    candidates = {
        ("a", "b", "subgenre_of"): {}
    }

    with pytest.raises(ValueError, match="Unresolved"):
        prepare_import(
            candidates,
            {"a": 1},
            set(),
        )