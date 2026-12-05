import pytest

from data_pipeline.runners import run_lyrics_expansion as runner
from data_pipeline.runners import process_lyrics_corpus as corpus


def result(selected, counts=None, retry_after=None):
    return {
        "selected": selected,
        "counts": counts or {},
        "retry_after": retry_after,
    }


def test_retry_delay():
    assert runner.retry_delay(1) == 60
    assert runner.retry_delay(2) == 120
    assert runner.retry_delay(3) == 240
    assert runner.retry_delay(6) == 900
    assert runner.retry_delay(1, "300") == 300
    assert runner.retry_delay(1, "invalid") == 60


def test_batch_continuation_and_recovery(monkeypatch):
    responses = iter([
        (75, result(1000, {
            "inserted": 500,
            "throttled": 1,
        }, "120")),
        (0, result(1000, {
            "inserted": 990,
            "validation_failed": 10,
        })),
        (0, result(0)),
    ])

    delays = []
    processed = []

    monkeypatch.setattr(
        runner, "acquire",
        lambda *args: next(responses)
    )
    monkeypatch.setattr(
        runner.time, "sleep", delays.append
    )
    monkeypatch.setattr(
        runner, "process_lyrics",
        lambda: processed.append(True)
    )
    monkeypatch.setattr(
        corpus, "load_pending", lambda limit: []
    )

    runner.run("review.json", "checkpoint.sqlite")

    assert delays == [120, 30]
    assert len(processed) == 2


def test_retry_limit(monkeypatch):
    delays = []

    monkeypatch.setattr(
        runner, "acquire",
        lambda *args: (75, result(1000, {
            "throttled": 1
        }))
    )
    monkeypatch.setattr(
        runner.time, "sleep", delays.append
    )

    with pytest.raises(RuntimeError, match="Repeated temporary"):
        runner.run("review.json", "checkpoint.sqlite")

    assert len(delays) == runner.MAX_RETRIES - 1


def test_no_progress_stops_safely(monkeypatch):
    monkeypatch.setattr(
        runner, "acquire",
        lambda *args: (0, result(1000))
    )

    with pytest.raises(RuntimeError, match="no progress"):
        runner.run("review.json", "checkpoint.sqlite")


def test_fatal_error_stops_safely(monkeypatch):
    monkeypatch.setattr(
        runner, "acquire",
        lambda *args: (1, result(1000, {
            "fatal_http_error": 1
        }))
    )

    with pytest.raises(RuntimeError, match="exit code 1"):
        runner.run("review.json", "checkpoint.sqlite")


def test_resume_pending_semantic_processing(monkeypatch):
    pending = iter([[(42, "Example")], []])
    processed = []

    monkeypatch.setattr(
        runner, "acquire",
        lambda *args: (0, result(0))
    )
    monkeypatch.setattr(
        corpus, "load_pending",
        lambda limit: next(pending)
    )
    monkeypatch.setattr(
        runner, "process_lyrics",
        lambda: processed.append(True)
    )

    runner.run("review.json", "checkpoint.sqlite")

    assert len(processed) == 1
