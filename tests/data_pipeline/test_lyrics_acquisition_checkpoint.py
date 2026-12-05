from data_pipeline.runners.lyrics_acquisition_checkpoint import (
    AcquisitionCheckpoint,
)


def test_empty_checkpoint(tmp_path):
    checkpoint = AcquisitionCheckpoint(tmp_path / "checkpoint.sqlite")
    assert checkpoint.excluded_ids() == []
    assert checkpoint.summary() == {}


def test_checkpoint_persistence(tmp_path):
    path = tmp_path / "checkpoint.sqlite"

    first = AcquisitionCheckpoint(path)
    first.defer("123", 42, "duration_mismatch")

    second = AcquisitionCheckpoint(path)

    assert second.excluded_ids() == ["123"]
    assert second.summary() == {"duration_mismatch": 1}


def test_checkpoint_idempotence(tmp_path):
    checkpoint = AcquisitionCheckpoint(tmp_path / "checkpoint.sqlite")

    checkpoint.defer("123", 42, "duration_mismatch")
    checkpoint.defer("123", 42, "duration_mismatch")

    assert checkpoint.excluded_ids() == ["123"]
    assert checkpoint.summary() == {"duration_mismatch": 1}


def test_multiple_deferred_candidates(tmp_path):
    checkpoint = AcquisitionCheckpoint(tmp_path / "checkpoint.sqlite")

    checkpoint.defer("123", 42, "duration_mismatch")
    checkpoint.defer("456", 43, "missing_text")

    assert set(checkpoint.excluded_ids()) == {"123", "456"}
    assert checkpoint.summary() == {
        "duration_mismatch": 1,
        "missing_text": 1,
    }
