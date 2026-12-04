import sys

from types import SimpleNamespace
from unittest.mock import Mock

from ml.lyrical_model_cache import (
    _load_model,
    get_lyrical_model,
)


def test_model_reused(monkeypatch):

    constructor = Mock(return_value=object())

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        SimpleNamespace(SentenceTransformer=constructor),
    )

    _load_model.cache_clear()

    try:

        first = get_lyrical_model(
            "test-model",
            revision="revision-1",
        )

        second = get_lyrical_model(
            "test-model",
            revision="revision-1",
        )

        assert first is second
        assert constructor.call_count == 1

    finally:
        _load_model.cache_clear()


def test_different_revision_reloads_model(monkeypatch):

    constructor = Mock(side_effect=lambda *a, **k: object())

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        SimpleNamespace(SentenceTransformer=constructor),
    )

    _load_model.cache_clear()

    try:

        first = get_lyrical_model(
            "test-model",
            revision="revision-1",
        )

        second = get_lyrical_model(
            "test-model",
            revision="revision-2",
        )

        assert first is not second
        assert constructor.call_count == 2

    finally:
        _load_model.cache_clear()
