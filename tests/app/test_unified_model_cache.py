from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from app import unified_connections
from ml import unified_album_engine


@pytest.fixture(autouse=True)
def clean_cache():

    unified_connections.clear_unified_model_cache()

    yield

    unified_connections.clear_unified_model_cache()


def test_repeated_requests_reuse_engine(monkeypatch):

    engine = object()
    calls = []

    def load():
        calls.append(1)
        return engine, {}, {}, {}

    monkeypatch.setattr(
        unified_album_engine,
        "load_unified_engine",
        load,
    )

    first = unified_connections.unified_model()
    second = unified_connections.unified_model()

    assert first is engine
    assert second is first
    assert len(calls) == 1


def test_concurrent_requests_share_engine(monkeypatch):

    engine = object()
    calls = []

    workers = 8

    barrier = Barrier(workers)
    loading_started = Event()
    release_loader = Event()

    def load():
        calls.append(1)
        loading_started.set()

        assert release_loader.wait(timeout=5)

        return engine, {}, {}, {}

    monkeypatch.setattr(
        unified_album_engine,
        "load_unified_engine",
        load,
    )

    def request_engine():
        barrier.wait(timeout=5)
        return unified_connections.unified_model()

    with ThreadPoolExecutor(max_workers=workers) as pool:

        futures = [
            pool.submit(request_engine)
            for _ in range(workers)
        ]

        try:
            assert loading_started.wait(timeout=5)
        finally:
            release_loader.set()

        results = [
            future.result(timeout=5)
            for future in futures
        ]

    assert len(calls) == 1
    assert all(result is engine for result in results)


def test_cache_invalidation_reloads_engine(monkeypatch):

    calls = []

    def load():
        engine = object()
        calls.append(engine)
        return engine, {}, {}, {}

    monkeypatch.setattr(
        unified_album_engine,
        "load_unified_engine",
        load,
    )

    first = unified_connections.unified_model()

    unified_connections.clear_unified_model_cache()

    second = unified_connections.unified_model()

    assert first is not second
    assert len(calls) == 2


def test_failed_initialization_can_retry(monkeypatch):

    engine = object()
    calls = []

    def load():
        calls.append(1)

        if len(calls) == 1:
            raise RuntimeError("Temporary loading failure")

        return engine, {}, {}, {}

    monkeypatch.setattr(
        unified_album_engine,
        "load_unified_engine",
        load,
    )

    with pytest.raises(RuntimeError):
        unified_connections.unified_model()

    assert unified_connections.unified_model() is engine
    assert unified_connections.unified_model() is engine
    assert len(calls) == 2
