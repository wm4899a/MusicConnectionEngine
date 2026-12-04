import hashlib

import numpy as np
import pytest

from ml.semantic_evidence import (
    EMBEDDING_DIMENSIONS,
    build_recording_index,
)


def row(rid=1, text="Example lyrical text", axis=0):
    vector = np.zeros(EMBEDDING_DIMENSIONS)
    vector[axis] = 1

    fingerprint = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return rid, text, fingerprint, vector


def test_valid_profile():
    index, stats = build_recording_index([row()])

    assert index.recording_ids == (1,)
    assert stats["accepted_recordings"] == 1


def test_duplicate_profiles():
    index, stats = build_recording_index([
        row(), row()
    ])

    assert index.recording_ids == (1,)
    assert stats["duplicate_profiles"] == 1


def test_conflicting_content():
    index, stats = build_recording_index([
        row(text="First version"),
        row(text="Second version"),
        row(rid=2),
    ])

    assert index.recording_ids == (2,)
    assert stats["conflicting_recordings"] == 1


def test_conflicting_embeddings():
    index, stats = build_recording_index([
        row(axis=0),
        row(axis=1),
    ])

    assert index is None
    assert stats["conflicting_recordings"] == 1


def test_invalid_fingerprint():
    rid, text, _, vector = row()

    index, stats = build_recording_index([
        (rid, text, "invalid", vector)
    ])

    assert index is None
    assert stats["invalid_content"] == 1


@pytest.mark.parametrize("embedding", [
    None,
    [1, 0],
    np.zeros(EMBEDDING_DIMENSIONS),
    np.ones(EMBEDDING_DIMENSIONS),
    np.full(EMBEDDING_DIMENSIONS, np.nan),
    np.full(EMBEDDING_DIMENSIONS, np.inf),
])
def test_invalid_embedding(embedding):
    rid, text, fingerprint, _ = row()

    index, stats = build_recording_index([
        (rid, text, fingerprint, embedding)
    ])

    assert index is None
    assert stats["invalid_embedding"] == 1


def test_invalid_duplicate_excludes_recording():
    rid, text, _, vector = row()

    index, stats = build_recording_index([
        row(),
        (rid, text, "invalid", vector),
    ])

    assert index is None
    assert stats["excluded_recordings"] == 1


def test_empty_corpus():
    index, stats = build_recording_index([])

    assert index is None
    assert stats["accepted_recordings"] == 0


def test_deterministic_ordering():
    index, _ = build_recording_index([
        row(rid=3),
        row(rid=1),
        row(rid=2),
    ])

    assert index.recording_ids == (1, 2, 3)
