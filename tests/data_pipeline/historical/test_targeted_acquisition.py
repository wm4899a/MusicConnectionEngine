"""Tests for targeted historical entity acquisition."""

from unittest.mock import Mock

import pytest

from data_pipeline.historical.targeted_acquisition import (
    normalize_qids,
    prepare_targeted_batch,
)


def test_valid_identities():
    assert normalize_qids(["Q114", "Q423"]) == [
        "Q114", "Q423"
    ]


def test_normalized_identities():
    assert normalize_qids([" q114 "]) == ["Q114"]


def test_duplicate_identities_removed():
    assert normalize_qids([
        "Q114", "Q423", "Q114"
    ]) == ["Q114", "Q423"]


@pytest.mark.parametrize("qid", [
    "",
    "Q0",
    "Q-12",
    "P31",
    "Kenya",
    "Q123abc",
    "Q" + "1" * 32,
])
def test_invalid_identity(qid):
    with pytest.raises(ValueError):
        normalize_qids([qid])


def test_empty_identity_selection():
    with pytest.raises(ValueError):
        normalize_qids([])


def test_batch_limit():
    with pytest.raises(ValueError):
        normalize_qids([
            f"Q{i}" for i in range(1, 52)
        ])


def test_maximum_valid_batch():
    assert len(normalize_qids([
        f"Q{i}" for i in range(1, 51)
    ])) == 50


def test_prepare_targeted_batch():
    cur = Mock()

    cur.fetchall.return_value = [
        (1, "Q114"),
        (2, "Q423"),
    ]

    result = prepare_targeted_batch(
        cur, ["Q114", "Q423"]
    )

    assert result == [
        (1, "Q114"),
        (2, "Q423"),
    ]

    assert cur.execute.call_args.args[1] == (
        ["Q114", "Q423"],
        ["pending"],
    )


def test_retry_failed_targets():
    cur = Mock()

    prepare_targeted_batch(
        cur,
        ["Q114"],
        retry_failed=True,
    )

    assert cur.execute.call_args.args[1] == (
        ["Q114"],
        ["pending", "failed"],
    )


def test_existing_identities_not_overwritten():
    cur = Mock()

    prepare_targeted_batch(cur, ["Q114"])

    query = cur.executemany.call_args.args[0]

    assert "ON CONFLICT (wikidata_id) DO NOTHING" in query


def test_existing_queue_status_not_reset():
    cur = Mock()

    prepare_targeted_batch(cur, ["Q114"])

    query = cur.execute.call_args_list[0].args[0]

    assert "ON CONFLICT (entity_id) DO NOTHING" in query


def test_invalid_input_prevents_database_operations():
    cur = Mock()

    with pytest.raises(ValueError):
        prepare_targeted_batch(cur, ["invalid"])

    cur.execute.assert_not_called()
    cur.executemany.assert_not_called()
