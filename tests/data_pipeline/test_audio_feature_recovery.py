import pytest

from data_pipeline.runners.recover_audio_features import (
    register_submission,
    valid_bpm,
)


def test_new_submission():
    records = {}
    conflicts = set()

    assert register_submission(
        records, conflicts, "a", ("120",)
    ) == "accepted"

    assert records == {"a": ("120",)}


def test_identical_duplicate():
    records = {"a": ("120",)}
    conflicts = set()

    assert register_submission(
        records, conflicts, "a", ("120",)
    ) == "identical_duplicate"

    assert len(records) == 1
    assert not conflicts


def test_conflicting_duplicate():
    records = {"a": ("120",)}
    conflicts = set()

    assert register_submission(
        records, conflicts, "a", ("140",)
    ) == "conflicting_duplicate"

    assert not records
    assert conflicts == {"a"}


def test_conflicting_record_not_reintroduced():
    records = {}
    conflicts = {"a"}

    assert register_submission(
        records, conflicts, "a", ("120",)
    ) == "previously_conflicted"

    assert not records


@pytest.mark.parametrize("value", ["20", "120.5", "400"])
def test_valid_bpm(value):
    assert valid_bpm(value) == float(value)


@pytest.mark.parametrize(
    "value",
    [None, "", "nan", "inf", "-10", "401", "invalid"],
)
def test_invalid_bpm(value):
    assert valid_bpm(value) is None