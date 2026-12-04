import json

from types import SimpleNamespace

import pytest
import requests

from data_pipeline.runners import acquire_album_lyrics as runner


def write_manifest(tmp_path, ids, budget):

    path = tmp_path / "manifest.json"

    path.write_text(json.dumps({
        "recording_ids": ids,
        "request_budget": budget,
    }))

    return path


def test_valid_manifest(tmp_path):

    path = write_manifest(tmp_path, [3, 1, 2], 10)

    assert runner.load_manifest(path) == [3, 1, 2]


@pytest.mark.parametrize("ids,budget", [
    ([1, 1], 10),
    ([0], 10),
    ([-1], 10),
    (["1"], 10),
    ([True], 10),
    ([1, 2], 1),
    ([1], 0),
    ([1], True),
])
def test_invalid_manifest(tmp_path, ids, budget):

    path = write_manifest(tmp_path, ids, budget)

    with pytest.raises(ValueError):
        runner.load_manifest(path)


def candidate(rid):

    return (
        rid,
        str(rid + 100),
        {},
        f"Recording {rid}",
        180000,
    )


def test_manifest_order_preserved():

    result = runner.order_candidates(
        [3, 1, 2],
        [candidate(1), candidate(2), candidate(3)],
    )

    assert [row[0] for row in result] == [3, 1, 2]


def test_ambiguous_candidates_excluded():

    result = runner.order_candidates(
        [1, 2, 3],
        [candidate(1), candidate(1), candidate(2)],
    )

    assert [row[0] for row in result] == [2]


def configure_session(monkeypatch, statuses):

    class FakeSession:

        def __init__(self):
            self.headers = {}
            self.calls = []
            self.statuses = iter(statuses)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, **kwargs):

            self.calls.append((url, kwargs))

            status = next(self.statuses)

            if isinstance(status, Exception):
                raise status

            return SimpleNamespace(
                status_code=status,
                headers={"Retry-After": "60"},
                json=lambda: {},
            )

    session = FakeSession()

    monkeypatch.setattr(
        runner.requests, "Session", lambda: session
    )

    sleeps = []

    monkeypatch.setattr(
        runner.time, "sleep", sleeps.append
    )

    return session, sleeps


@pytest.mark.parametrize("status", [
    401, 403, 429, 500, 503,
])
def test_server_stop(monkeypatch, status):

    session, sleeps = configure_session(
        monkeypatch, [status, 200]
    )

    result = runner.acquire(
        [candidate(1), candidate(2)],
        {},
        None,
    )

    assert result["server_stop"] == 1
    assert result["requests"] == 1
    assert len(session.calls) == 1
    assert sleeps == [1]


def test_network_failure_stops_batch(monkeypatch):

    session, _ = configure_session(
        monkeypatch,
        [requests.ConnectionError(), 200],
    )

    result = runner.acquire(
        [candidate(1), candidate(2)],
        {},
        None,
    )

    assert result["request_failed"] == 1
    assert len(session.calls) == 1


def test_validated_record_imported(monkeypatch):

    session, sleeps = configure_session(
        monkeypatch, [200]
    )

    monkeypatch.setattr(
        runner,
        "validate_response",
        lambda candidate, data: "Synthetic text",
    )

    monkeypatch.setattr(
        runner,
        "build_record",
        lambda *args: {"recording_id": 1},
    )

    imported = []

    def fake_import(record, *, apply):

        imported.append((record, apply))

        return {"status": "inserted"}

    monkeypatch.setattr(
        runner, "import_lyrics", fake_import
    )

    result = runner.acquire(
        [candidate(1)], {}, None
    )

    assert result["validated"] == 1
    assert result["inserted"] == 1

    assert imported == [
        ({"recording_id": 1}, True)
    ]

    assert session.calls[0][1] == {
        "timeout": 30,
        "allow_redirects": False,
    }

    assert sleeps == [1]


def test_invalid_lyrics_not_imported(monkeypatch):

    configure_session(monkeypatch, [200])

    def reject(*args):
        raise ValueError("Identity mismatch")

    def forbidden(*args, **kwargs):
        pytest.fail("Rejected lyrics must not be imported")

    monkeypatch.setattr(
        runner, "validate_response", reject
    )

    monkeypatch.setattr(
        runner, "import_lyrics", forbidden
    )

    result = runner.acquire(
        [candidate(1)], {}, None
    )

    assert result["validation_failed"] == 1
    assert result.get("inserted", 0) == 0


def test_dry_run_never_acquires(monkeypatch):

    monkeypatch.setattr(
        "sys.argv",
        ["acquire_album_lyrics", "--limit", "1"],
    )

    monkeypatch.setattr(
        runner, "load_manifest", lambda path: [1]
    )

    monkeypatch.setattr(
        runner,
        "load_candidates",
        lambda ids: [candidate(1)],
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Dry run attempted acquisition")

    monkeypatch.setattr(
        runner, "acquire", forbidden
    )

    runner.main()


def test_apply_requires_review(monkeypatch):

    monkeypatch.setattr(
        "sys.argv",
        ["acquire_album_lyrics", "--apply"],
    )

    with pytest.raises(SystemExit) as exc:
        runner.main()

    assert exc.value.code == 2
