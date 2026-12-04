from unittest.mock import MagicMock, patch

import pytest

from data_pipeline.runners.backfill_credit_instruments import (
    audit_associations,
    apply_backfill,
    run,
)


MODULE = "data_pipeline.runners.backfill_credit_instruments"


def make_connection(rowcount=23246):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.rowcount = rowcount

    return conn, cur


def make_audit(**overrides):
    return {
        "existing_associations": 95780,
        "candidate_associations": 119026,
        "recoverable_associations": 23246,
        "unreproduced_associations": 0,
        "existing_instruments": 40,
        "candidate_instruments": 346,
        **overrides,
    }


def completed_audit():
    return make_audit(
        existing_associations=119026,
        recoverable_associations=0,
        existing_instruments=346,
    )


def test_audit_associations():
    conn, cur = make_connection()

    cur.fetchone.return_value = (
        95780, 119026, 23246, 0, 40, 346
    )

    assert audit_associations(conn) == make_audit()

    query = cur.execute.call_args.args[0]

    assert "SELECT DISTINCT" in query
    assert "jsonb_each_text" in query
    assert "EXCEPT" in query
    assert "mc.role = 'instrument'" in query


def test_apply_success():
    conn, cur = make_connection()

    with patch(
        f"{MODULE}.audit_associations",
        return_value=completed_audit(),
    ):
        result = apply_backfill(conn, 23246)

    assert result == 23246
    conn.transaction.assert_called_once()

    query = cur.execute.call_args.args[0]

    assert "INSERT INTO music_credit_instruments" in query
    assert "ON CONFLICT" in query
    assert "DO NOTHING" in query


def test_insertion_count_mismatch():
    conn, _ = make_connection(rowcount=100)

    with pytest.raises(RuntimeError, match="Expected"):
        apply_backfill(conn, 23246)

    conn.commit.assert_not_called()


def test_remaining_recoverable_associations():
    conn, _ = make_connection()

    with patch(
        f"{MODULE}.audit_associations",
        return_value=make_audit(
            recoverable_associations=1
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="Recoverable associations remain",
        ):
            apply_backfill(conn, 23246)

    conn.commit.assert_not_called()


def test_unreproduced_associations():
    conn, _ = make_connection()

    with patch(
        f"{MODULE}.audit_associations",
        return_value=make_audit(
            recoverable_associations=0,
            unreproduced_associations=1,
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="Existing associations could not be reproduced",
        ):
            apply_backfill(conn, 23246)

    conn.commit.assert_not_called()


def test_database_error_propagates():
    conn, cur = make_connection()

    cur.execute.side_effect = RuntimeError(
        "Database failure"
    )

    with pytest.raises(
        RuntimeError,
        match="Database failure",
    ):
        apply_backfill(conn, 23246)

    transaction = conn.transaction.return_value

    assert transaction.__exit__.call_args.args[0] is RuntimeError

    conn.commit.assert_not_called()


def test_dry_run():
    conn, _ = make_connection()

    with (
        patch(f"{MODULE}.get_connection") as connection,
        patch(
            f"{MODULE}.audit_associations",
            return_value=make_audit(),
        ),
        patch(f"{MODULE}.apply_backfill") as apply,
    ):
        connection.return_value.__enter__.return_value = conn

        result = run()

    assert result["inserted"] == 0
    apply.assert_not_called()
    conn.commit.assert_not_called()


def test_apply_run():
    conn, _ = make_connection()

    with (
        patch(f"{MODULE}.get_connection") as connection,
        patch(
            f"{MODULE}.audit_associations",
            return_value=make_audit(),
        ),
        patch(
            f"{MODULE}.apply_backfill",
            return_value=23246,
        ) as apply,
    ):
        connection.return_value.__enter__.return_value = conn

        result = run(apply=True)

    assert result["inserted"] == 23246

    apply.assert_called_once_with(conn, 23246)
    conn.commit.assert_called_once()


def test_idempotent_run():
    conn, _ = make_connection()

    with (
        patch(f"{MODULE}.get_connection") as connection,
        patch(
            f"{MODULE}.audit_associations",
            return_value=completed_audit(),
        ),
        patch(f"{MODULE}.apply_backfill") as apply,
    ):
        connection.return_value.__enter__.return_value = conn

        result = run(apply=True)

    assert result["inserted"] == 0
    apply.assert_not_called()
    conn.commit.assert_not_called()


def test_failed_initial_reconciliation():
    conn, _ = make_connection()

    with (
        patch(f"{MODULE}.get_connection") as connection,
        patch(
            f"{MODULE}.audit_associations",
            return_value=make_audit(
                unreproduced_associations=1
            ),
        ),
        patch(f"{MODULE}.apply_backfill") as apply,
    ):
        connection.return_value.__enter__.return_value = conn

        with pytest.raises(
            RuntimeError,
            match="Existing association reconciliation failed",
        ):
            run(apply=True)

    apply.assert_not_called()
    conn.commit.assert_not_called()