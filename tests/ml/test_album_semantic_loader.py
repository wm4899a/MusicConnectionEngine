import hashlib

import numpy as np

from ml.album_semantic_loader import (
    select_editions,
    prepare_recordings,
)


def test_earliest_edition_selected():
    rows = [
        (1, 10, "a", "2005"),
        (1, 20, "b", "1973"),
        (1, 30, "c", "2020"),
    ]

    assert select_editions(rows) == {1: 20}


def test_dated_edition_preferred():
    rows = [
        (1, 10, "a", None),
        (1, 20, "b", "1973"),
    ]

    assert select_editions(rows) == {1: 20}


def test_deterministic_edition_tie():
    rows = [
        (1, 10, "b", "1973"),
        (1, 20, "a", "1973"),
    ]

    assert select_editions(rows) == {1: 20}

    assert select_editions(
        reversed(rows)
    ) == {1: 20}


def test_separate_album_editions():
    rows = [
        (1, 10, "a", "1973"),
        (2, 20, "b", "1985"),
    ]

    assert select_editions(rows) == {1: 10, 2: 20}


def semantic_row(rid, text, pending=False):
    fingerprint = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    vector = np.zeros(384)
    vector[0] = 1

    return (
        rid,
        text,
        fingerprint,
        None if pending else vector,
    )


def test_pending_profile_not_invalid():
    index, stats = prepare_recordings([
        semantic_row(1, "Example one"),
        semantic_row(2, "Example two", pending=True),
    ])

    assert index.recording_ids == (1,)
    assert stats["pending_profile_rows"] == 1
    assert stats["invalid_recordings"] == 0


def test_conflict_detected_without_second_profile():
    index, stats = prepare_recordings([
        semantic_row(1, "First version"),
        semantic_row(1, "Second version", pending=True),
    ])

    assert index is None
    assert stats["conflicting_content_recordings"] == 1


def test_identical_pending_version_does_not_exclude():
    index, stats = prepare_recordings([
        semantic_row(1, "Same text"),
        semantic_row(1, "Same text", pending=True),
    ])

    assert index.recording_ids == (1,)
    assert stats["conflicting_content_recordings"] == 0


def test_corrupt_authorized_content():
    rid, text, _, vector = semantic_row(1, "Example")

    index, stats = prepare_recordings([
        (rid, text, "incorrect_hash", vector)
    ])

    assert index is None
    assert stats["invalid_authorized_content_recordings"] == 1
