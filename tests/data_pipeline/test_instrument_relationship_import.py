import json

from unittest.mock import MagicMock, patch

import pytest

from data_pipeline.runners.import_instrument_relationships import (
    normalize_relationship,
    relationship_key,
    load_relationships,
    load_bulk_relationships,
    prepare_import,
    validate_directed_graph,
    connected_instruments,
    apply_import,
    run,
    DEFERRED_RELATIONSHIPS,
)


MODULE = "data_pipeline.runners.import_instrument_relationships"

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
C = "33333333-3333-4333-8333-333333333333"


def make_relationship(source=A, target=B, kind="subtype_of"):
    return {
        "source_musicbrainz_id": source,
        "target_musicbrainz_id": target,
        "relationship_type": kind,
        "source_name": "MusicBrainz",
        "source_url": (
            f"https://musicbrainz.org/instrument/{source}"
        ),
    }


def make_candidates(*rows):
    return {
        relationship_key(row): row
        for row in rows
    }


def make_insert():
    return {
        "source_id": 1,
        "target_id": 2,
        "relationship_type": "subtype_of",
        "source_url": (
            f"https://musicbrainz.org/instrument/{A}"
        ),
    }


def write_cache(tmp_path, resolved=None, external=None):
    path = tmp_path / "ontology.json"

    path.write_text(json.dumps({
        "resolved_relationships": resolved or [],
        "external_relationships": external or [],
    }), encoding="utf-8")

    return path


def test_normalize_valid_relationship():
    row = make_relationship()

    assert normalize_relationship(row) == row


def test_invalid_uuid():
    with pytest.raises(ValueError):
        normalize_relationship(
            make_relationship(source="invalid")
        )


def test_reject_self_reference():
    with pytest.raises(ValueError, match="self-reference"):
        normalize_relationship(
            make_relationship(source=A, target=A)
        )


def test_reject_unsupported_type():
    with pytest.raises(ValueError, match="Unsupported"):
        normalize_relationship(
            make_relationship(kind="unknown")
        )


def test_reject_invalid_source():
    row = make_relationship()
    row["source_name"] = "Unknown"

    with pytest.raises(ValueError, match="Invalid relationship source"):
        normalize_relationship(row)


def test_reject_invalid_source_url():
    row = make_relationship()
    row["source_url"] = "https://example.com"

    with pytest.raises(ValueError, match="Invalid relationship source URL"):
        normalize_relationship(row)


def test_symmetric_normalization():
    row = normalize_relationship(
        make_relationship(B, A, "related_to")
    )

    assert relationship_key(row) == (A, B, "related_to")


def test_load_relationships(tmp_path):
    path = write_cache(
        tmp_path,
        resolved=[make_relationship()],
    )

    candidates, deferred, totals = load_relationships(path)

    assert len(candidates) == 1
    assert not deferred
    assert totals["verified_candidates"] == 1


def test_duplicate_candidates(tmp_path):
    row = make_relationship()

    path = write_cache(
        tmp_path,
        resolved=[row],
        external=[row],
    )

    candidates, _, totals = load_relationships(path)

    assert len(candidates) == 1
    assert totals["duplicate_candidates"] == 1


def test_deferred_relationships(tmp_path):
    rows = [
        make_relationship(source, target, kind)
        for source, target, kind
        in DEFERRED_RELATIONSHIPS
    ]

    path = write_cache(
        tmp_path,
        resolved=[make_relationship()],
        external=rows,
    )

    candidates, deferred, totals = load_relationships(path)

    assert len(candidates) == 1
    assert len(deferred) == 3
    assert totals["deferred_relationships"] == 3


def test_empty_candidate_set(tmp_path):
    path = write_cache(tmp_path)

    with pytest.raises(RuntimeError, match="Empty"):
        load_relationships(path)


def test_prepare_new_relationship():
    candidates = make_candidates(make_relationship())

    inserts, totals = prepare_import(
        candidates,
        {A: 1, B: 2},
        set(),
    )

    assert inserts == [make_insert()]
    assert totals["new_relationships"] == 1
    assert totals["projected_relationships"] == 1


def test_prepare_existing_relationship():
    inserts, totals = prepare_import(
        make_candidates(make_relationship()),
        {A: 1, B: 2},
        {(1, 2, "subtype_of")},
    )

    assert inserts == []
    assert totals["already_imported"] == 1


def test_unresolved_endpoint():
    with pytest.raises(ValueError, match="Unresolved"):
        prepare_import(
            make_candidates(make_relationship()),
            {A: 1},
            set(),
        )


def test_prepare_symmetric_database_ids():
    inserts, _ = prepare_import(
        make_candidates(
            make_relationship(A, B, "related_to")
        ),
        {A: 20, B: 10},
        set(),
    )

    assert inserts[0]["source_id"] == 10
    assert inserts[0]["target_id"] == 20


def test_preserve_unrelated_existing_relationship():
    inserts, totals = prepare_import(
        make_candidates(make_relationship()),
        {A: 1, B: 2, C: 3},
        {(2, 3, "subtype_of")},
    )

    assert len(inserts) == 1
    assert totals["existing_not_reproduced"] == 1
    assert totals["projected_relationships"] == 2


def test_acyclic_graph():
    validate_directed_graph(
        {
            (1, 2, "subtype_of"),
            (2, 3, "subtype_of"),
        },
        "subtype_of",
    )


def test_multiple_parents_allowed():
    validate_directed_graph(
        {
            (1, 2, "subtype_of"),
            (1, 3, "subtype_of"),
        },
        "subtype_of",
    )


@pytest.mark.parametrize(
    "kind",
    ["subtype_of", "derived_from", "part_of", "hybrid_of"],
)
def test_reject_directed_cycle(kind):
    with pytest.raises(ValueError, match="Cycle detected"):
        validate_directed_graph(
            {
                (1, 2, kind),
                (2, 3, kind),
                (3, 1, kind),
            },
            kind,
        )


def test_symmetric_relationship_excluded_from_cycle_check():
    validate_directed_graph(
        {
            (1, 2, "subtype_of"),
            (2, 1, "related_to"),
        },
        "subtype_of",
    )


def test_prepare_rejects_projected_cycle():
    with pytest.raises(ValueError, match="Cycle detected"):
        prepare_import(
            make_candidates(make_relationship(A, B)),
            {A: 1, B: 2},
            {(2, 1, "subtype_of")},
        )


def test_connected_instruments():
    assert connected_instruments({
        (1, 2, "subtype_of"),
        (2, 3, "derived_from"),
    }) == {1, 2, 3}


def test_apply_success():
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_database_state",
            side_effect=[
                ({A: 1, B: 2}, set()),
                ({A: 1, B: 2}, {(1, 2, "subtype_of")}),
            ],
        ),
        patch(
            f"{MODULE}.upsert_instrument_relationship",
            return_value=True,
        ) as upsert,
    ):
        result = apply_import(conn, [make_insert()])

    assert result == 1
    upsert.assert_called_once()
    conn.transaction.assert_called_once()


def test_apply_conflict():
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_database_state",
            return_value=({A: 1, B: 2}, set()),
        ),
        patch(
            f"{MODULE}.upsert_instrument_relationship",
            return_value=False,
        ),
    ):
        with pytest.raises(RuntimeError, match="conflict"):
            apply_import(conn, [make_insert()])


def test_apply_failed_reconciliation():
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_database_state",
            return_value=({A: 1, B: 2}, set()),
        ),
        patch(
            f"{MODULE}.upsert_instrument_relationship",
            return_value=True,
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="reconciliation failed",
        ):
            apply_import(conn, [make_insert()])


def test_apply_database_error():
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_database_state",
            return_value=({A: 1, B: 2}, set()),
        ),
        patch(
            f"{MODULE}.upsert_instrument_relationship",
            side_effect=RuntimeError("Database failure"),
        ),
    ):
        with pytest.raises(RuntimeError, match="Database failure"):
            apply_import(conn, [make_insert()])

    transaction = conn.transaction.return_value

    assert transaction.__exit__.call_args.args[0] is RuntimeError
    conn.commit.assert_not_called()


@pytest.mark.parametrize(
    "apply,existing,expected",
    [
        (False, set(), 0),
        (True, set(), 1),
        (True, {(1, 2, "subtype_of")}, 0),
    ],
)
def test_run_modes(apply, existing, expected):
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_relationships",
            return_value=(
                make_candidates(make_relationship()),
                {},
                {"verified_candidates": 1},
            ),
        ),
        patch(
            f"{MODULE}.get_connection"
        ) as connection,
        patch(
            f"{MODULE}.load_database_state",
            return_value=({A: 1, B: 2}, existing),
        ),
        patch(
            f"{MODULE}.apply_import",
            return_value=1,
        ) as execute,
    ):
        connection.return_value.__enter__.return_value = conn

        result = run(apply=apply)

    assert result["inserted"] == expected

    if expected:
        execute.assert_called_once()
        conn.commit.assert_called_once()
    else:
        execute.assert_not_called()
        conn.commit.assert_not_called()

def write_bulk_fixture(
    tmp_path,
    kind="subtype",
    deprecated=False,
    edges=None,
):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")

    dump = tmp_path / "mbdump"
    dump.mkdir()

    def write_rows(table, rows):
        (dump / table).write_text(
            "".join(
                "\t".join(map(str, row)) + "\n"
                for row in rows
            ),
            encoding="utf-8",
        )

    write_rows("instrument", [
        [1, A, "Instrument A", 2, 0, "", "", ""],
        [2, B, "Instrument B", 2, 0, "", "", ""],
        [3, C, "Instrument C", 2, 0, "", "", ""],
    ])

    write_rows("link_type", [[
        100, r"\N", 0, A,
        "instrument", "instrument",
        kind, "", "", "", "", "",
        "t" if deprecated else "f",
        "f", 0, 0,
    ]])

    write_rows("link", [
        [200, 100],
    ])

    if edges is None:
        edges = [(1, 2)]

    write_rows("l_instrument_instrument", [
        [index, 200, source, target, 0, "", 0, "", ""]
        for index, (source, target)
        in enumerate(edges, start=1)
    ])

    return tmp_path


@pytest.mark.parametrize(
    "source_kind,normalized_kind,source,target",
    [
        ("subtype", "subtype_of", B, A),
        ("derivation", "derived_from", B, A),
        ("parts", "part_of", B, A),
        ("hybrid of", "hybrid_of", A, B),
        ("related to", "related_to", A, B),
    ],
)
def test_bulk_relationship_directions(
    tmp_path,
    source_kind,
    normalized_kind,
    source,
    target,
):
    root = write_bulk_fixture(
        tmp_path,
        kind=source_kind,
    )

    candidates, deferred, totals = (
        load_bulk_relationships(root)
    )

    assert set(candidates) == {
        (source, target, normalized_kind)
    }

    assert not deferred
    assert totals["verified_candidates"] == 1


@pytest.mark.parametrize(
    "kind",
    ["children", "unknown"],
)
def test_bulk_unsupported_relationship_deferred(
    tmp_path,
    kind,
):
    root = write_bulk_fixture(
        tmp_path,
        edges=[(1, 2)],
    )

    path = root / "mbdump" / "link_type"

    existing = path.read_text().rstrip("\n").split("\t")
    unsupported = existing.copy()

    unsupported[0] = "101"
    unsupported[6] = kind

    with path.open("a", encoding="utf-8") as file:
        file.write("\t".join(unsupported) + "\n")

    with (root / "mbdump" / "link").open("a") as file:
        file.write("201\t101\n")

    with (
        root / "mbdump" / "l_instrument_instrument"
    ).open("a") as file:
        file.write(
            "\t".join([
                "2", "201", "1", "3",
                "0", "", "0", "", "",
            ]) + "\n"
        )

    candidates, deferred, totals = (
        load_bulk_relationships(root)
    )

    assert len(candidates) == 1
    assert len(deferred) == 1
    assert totals["deferred_records"] == 1

    row = next(iter(deferred.values()))

    assert row["source_relationship_type"] == kind
    assert row["source_relationship_id"] == "2"
    assert row["raw_record"]


def test_bulk_duplicate_relationships(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        edges=[(1, 2), (1, 2)],
    )

    candidates, _, totals = load_bulk_relationships(root)

    assert len(candidates) == 1
    assert totals["duplicate_candidates"] == 1


def test_bulk_symmetric_duplicates(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        kind="related to",
        edges=[(1, 2), (2, 1)],
    )

    candidates, _, totals = load_bulk_relationships(root)

    assert len(candidates) == 1
    assert totals["duplicate_candidates"] == 1


def test_bulk_missing_instrument(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        edges=[(1, 999)],
    )

    with pytest.raises(
        ValueError,
        match="Unresolved bulk instrument",
    ):
        load_bulk_relationships(root)


def test_bulk_missing_link(tmp_path):
    root = write_bulk_fixture(tmp_path)

    (root / "mbdump" / "link").write_text("")

    with pytest.raises(
        ValueError,
        match="Unresolved bulk relationship type",
    ):
        load_bulk_relationships(root)


def test_bulk_self_reference(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        edges=[(1, 1)],
    )

    with pytest.raises(ValueError, match="self-reference"):
        load_bulk_relationships(root)


def test_bulk_unsupported_schema(tmp_path):
    root = write_bulk_fixture(tmp_path)

    (root / "SCHEMA_SEQUENCE").write_text("30")

    with pytest.raises(RuntimeError, match="Unsupported"):
        load_bulk_relationships(root)


def test_bulk_empty_source(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        edges=[],
    )

    with pytest.raises(RuntimeError, match="Empty"):
        load_bulk_relationships(root)


def test_bulk_deprecated_source(tmp_path):
    root = write_bulk_fixture(
        tmp_path,
        deprecated=True,
    )

    with pytest.raises(RuntimeError, match="Empty"):
        load_bulk_relationships(root)


def test_bulk_mode_selection():
    conn = MagicMock()

    with (
        patch(
            f"{MODULE}.load_bulk_relationships",
            return_value=(
                make_candidates(make_relationship()),
                {},
                {"verified_candidates": 1},
            ),
        ) as bulk_loader,
        patch(
            f"{MODULE}.load_relationships"
        ) as cache_loader,
        patch(
            f"{MODULE}.get_connection"
        ) as connection,
        patch(
            f"{MODULE}.load_database_state",
            return_value=({A: 1, B: 2}, set()),
        ),
        patch(
            f"{MODULE}.apply_import"
        ) as execute,
    ):
        connection.return_value.__enter__.return_value = conn

        result = run(bulk=True)

    bulk_loader.assert_called_once()
    cache_loader.assert_not_called()
    execute.assert_not_called()

    assert result["inserted"] == 0