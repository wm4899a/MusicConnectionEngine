"""Tests for bulk instrument identity ingestion."""

from unittest.mock import MagicMock, patch

import pytest

from data_pipeline.runners.import_instrument_identities import (
    load_source_identities,
    prepare_import,
    apply_import,
    run,
)


MODULE = "data_pipeline.runners.import_instrument_identities"

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
OLD = "33333333-3333-4333-8333-333333333333"

INSTRUMENTS = {A: 1, B: 2}


def make_alias(alias_id=100, mbid=A):
    return {
        "source_alias_id": alias_id,
        "musicbrainz_id": mbid,
        "name": "Guitar",
        "source_name": "MusicBrainz",
    }


def make_redirect(old_mbid=OLD, target=A):
    return {
        "old_musicbrainz_id": old_mbid,
        "musicbrainz_id": target,
        "source_name": "MusicBrainz",
    }


def write_source_fixture(tmp_path):
    (tmp_path / "SCHEMA_SEQUENCE").write_text("31")

    dump = tmp_path / "mbdump"
    dump.mkdir()

    (dump / "instrument").write_text(
        f"10\t{A}\tGuitar\n"
        f"20\t{B}\tViolin\n"
    )

    alias = [
        "100", "10", "Guitarra", "es", "0",
        "2026-11-28 00:22:06+00",
        "1", "Guitarra",
        *([r"\N"] * 6),
        "t", "f",
    ]

    (dump / "instrument_alias").write_text(
        "\t".join(alias) + "\n",
        encoding="utf-8",
    )

    (dump / "instrument_gid_redirect").write_text(
        f"{OLD}\t10\t2026-11-28 00:22:06+00\n"
    )

    return tmp_path


def test_load_source_identities(tmp_path):
    root = write_source_fixture(tmp_path)

    aliases, redirects, totals = load_source_identities(root)

    assert len(aliases) == 1
    assert len(redirects) == 1
    assert aliases[100]["musicbrainz_id"] == A
    assert aliases[100]["name"] == "Guitarra"
    assert redirects[OLD]["musicbrainz_id"] == A
    assert totals["explicit_locales"] == 1


def test_unsupported_schema(tmp_path):
    root = write_source_fixture(tmp_path)

    (root / "SCHEMA_SEQUENCE").write_text("30")

    with pytest.raises(RuntimeError, match="Unsupported"):
        load_source_identities(root)


def test_duplicate_source_alias(tmp_path):
    root = write_source_fixture(tmp_path)

    path = root / "mbdump" / "instrument_alias"
    path.write_text(path.read_text() * 2)

    with pytest.raises(ValueError, match="Duplicate"):
        load_source_identities(root)


def test_unresolved_source_alias(tmp_path):
    root = write_source_fixture(tmp_path)

    path = root / "mbdump" / "instrument_alias"
    path.write_text(
        path.read_text().replace("100\t10\t", "100\t999\t")
    )

    with pytest.raises(ValueError, match="Unresolved"):
        load_source_identities(root)


def test_duplicate_redirect(tmp_path):
    root = write_source_fixture(tmp_path)

    path = root / "mbdump" / "instrument_gid_redirect"
    path.write_text(path.read_text() * 2)

    with pytest.raises(ValueError, match="Duplicate"):
        load_source_identities(root)


def test_source_redirect_collision(tmp_path):
    root = write_source_fixture(tmp_path)

    path = root / "mbdump" / "instrument_gid_redirect"
    path.write_text(path.read_text().replace(OLD, A))

    with pytest.raises(ValueError, match="collides"):
        load_source_identities(root)


def test_unresolved_source_redirect(tmp_path):
    root = write_source_fixture(tmp_path)

    path = root / "mbdump" / "instrument_gid_redirect"
    path.write_text(
        f"{OLD}\t999\t2026-11-28 00:22:06+00\n"
    )

    with pytest.raises(ValueError, match="Unresolved"):
        load_source_identities(root)


def test_prepare_new_identities():
    aliases, redirects, totals = prepare_import(
        {100: make_alias()},
        {OLD: make_redirect()},
        INSTRUMENTS,
        {},
        {},
    )

    assert len(aliases) == 1
    assert len(redirects) == 1

    assert aliases[0]["instrument_id"] == 1
    assert redirects[0]["instrument_id"] == 1

    assert "musicbrainz_id" not in aliases[0]
    assert "musicbrainz_id" not in redirects[0]

    assert totals["new_aliases"] == 1
    assert totals["new_redirects"] == 1


def test_import_idempotency():
    aliases, redirects, totals = prepare_import(
        {100: make_alias()},
        {OLD: make_redirect()},
        INSTRUMENTS,
        {100: 1},
        {OLD: 1},
    )

    assert not aliases
    assert not redirects

    assert totals["aliases_already_imported"] == 1
    assert totals["redirects_already_imported"] == 1


def test_existing_alias_conflict():
    with pytest.raises(ValueError, match="alias identity conflict"):
        prepare_import(
            {100: make_alias()},
            {},
            INSTRUMENTS,
            {100: 2},
            {},
        )


def test_existing_redirect_conflict():
    with pytest.raises(ValueError, match="redirect conflict"):
        prepare_import(
            {},
            {OLD: make_redirect()},
            INSTRUMENTS,
            {},
            {OLD: 2},
        )


def test_database_redirect_collision():
    with pytest.raises(ValueError, match="collides"):
        prepare_import(
            {},
            {B: make_redirect(old_mbid=B)},
            INSTRUMENTS,
            {},
            {},
        )


def test_unresolved_database_alias():
    with pytest.raises(ValueError, match="Unresolved"):
        prepare_import(
            {100: make_alias(mbid=OLD)},
            {},
            INSTRUMENTS,
            {},
            {},
        )


def test_unresolved_database_redirect():
    with pytest.raises(ValueError, match="Unresolved"):
        prepare_import(
            {},
            {OLD: make_redirect(target=B)},
            {A: 1},
            {},
            {},
        )


def test_existing_records_preserved():
    _, _, totals = prepare_import(
        {100: make_alias()},
        {},
        INSTRUMENTS,
        {200: 2},
        {},
    )

    assert totals["existing_aliases_not_reproduced"] == 1
    assert totals["projected_aliases"] == 2


def test_ambiguous_aliases_preserved():
    aliases, _, _ = prepare_import(
        {
            100: make_alias(alias_id=100, mbid=A),
            101: make_alias(alias_id=101, mbid=B),
        },
        {},
        INSTRUMENTS,
        {},
        {},
    )

    assert len(aliases) == 2
    assert {row["instrument_id"] for row in aliases} == {1, 2}


def make_connection(rowcounts):
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value

    def execute_many(sql, rows):
        cursor.rowcount = next(rowcounts)

    cursor.executemany.side_effect = execute_many

    return conn


def test_apply_import():
    conn = make_connection(iter([1, 1]))

    result = apply_import(
        conn,
        [{"source_alias_id": 100}],
        [{"old_musicbrainz_id": OLD}],
    )

    assert result == (1, 1)

    conn.commit.assert_not_called()


def test_alias_insertion_count_mismatch():
    conn = make_connection(iter([0, 1]))

    with pytest.raises(RuntimeError, match="Alias insertion"):
        apply_import(conn, [{}], [{}])


def test_redirect_insertion_count_mismatch():
    conn = make_connection(iter([1, 0]))

    with pytest.raises(RuntimeError, match="Redirect insertion"):
        apply_import(conn, [{}], [{}])


def test_dry_run_no_database_writes():
    with (
        patch(
            f"{MODULE}.load_source_identities",
            return_value=(
                {100: make_alias()},
                {OLD: make_redirect()},
                {},
            ),
        ),
        patch(
            f"{MODULE}.load_database_state",
            return_value=(INSTRUMENTS, {}, {}),
        ),
        patch(f"{MODULE}.get_connection") as connection,
        patch(f"{MODULE}.apply_import") as execute,
    ):
        conn = connection.return_value.__enter__.return_value

        result = run()

        execute.assert_not_called()
        conn.commit.assert_not_called()
        conn.rollback.assert_called_once()

        assert result["database_modifications"] == 0


def test_apply_failure_rolls_back():
    with (
        patch(
            f"{MODULE}.load_source_identities",
            return_value=(
                {100: make_alias()},
                {OLD: make_redirect()},
                {},
            ),
        ),
        patch(
            f"{MODULE}.load_database_state",
            return_value=(INSTRUMENTS, {}, {}),
        ),
        patch(f"{MODULE}.get_connection") as connection,
        patch(
            f"{MODULE}.apply_import",
            side_effect=RuntimeError("Insertion failed"),
        ),
    ):
        conn = connection.return_value.__enter__.return_value

        with pytest.raises(RuntimeError, match="Insertion failed"):
            run(apply=True)

        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()