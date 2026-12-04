import hashlib

import numpy as np

from ml.thematic_search_loader import build_search_index


def semantic_row(rid=1, text="Synthetic lyrical text"):

    fingerprint = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    song = np.zeros(384)
    song[0] = 1

    return (
        rid,
        text,
        fingerprint,
        song,
        np.stack([song, song]),
        [10, 20],
        2,
    )


def test_valid_profile():

    index, stats = build_search_index([
        semantic_row()
    ])

    assert index.recording_ids == (1,)
    assert stats["searchable_recordings"] == 1
    assert stats["searchable_sections"] == 2


def test_duplicate_profile():

    index, stats = build_search_index([
        semantic_row(),
        semantic_row(),
    ])

    assert index.recording_ids == (1,)
    assert stats["searchable_sections"] == 2


def test_conflicting_lyrics():

    index, stats = build_search_index([
        semantic_row(text="Version one"),
        semantic_row(text="Version two"),
    ])

    assert index is None
    assert stats["conflicting_content_recordings"] == 1


def test_invalid_section_embedding():

    row = list(semantic_row())

    row[4] = np.zeros((2, 384))

    index, stats = build_search_index([row])

    assert index is None
    assert stats["invalid_section_profile_recordings"] == 1


def test_invalid_section_count():

    row = list(semantic_row())

    row[6] = 3

    index, stats = build_search_index([row])

    assert index is None
    assert stats["invalid_section_profile_recordings"] == 1


def test_invalid_token_counts():

    row = list(semantic_row())

    row[5] = [10, 300]

    index, stats = build_search_index([row])

    assert index is None
    assert stats["invalid_section_profile_recordings"] == 1


def test_conflicting_section_profiles():

    first = semantic_row()
    second = list(semantic_row())

    section = np.zeros(384)
    section[1] = 1

    second[4] = np.stack([section, section])

    index, stats = build_search_index([
        first, second
    ])

    assert index is None
    assert stats["conflicting_section_profile_recordings"] == 1


def test_pending_profile():

    row = list(semantic_row())

    row[3:] = [None, None, None, None]

    index, stats = build_search_index([
        row, semantic_row(rid=2)
    ])

    assert index.recording_ids == (2,)
    assert stats["pending_profile_rows"] == 1


def test_invalid_duplicate_excludes_recording():

    row = list(semantic_row())

    row[4] = np.zeros((2, 384))

    index, stats = build_search_index([
        semantic_row(), row
    ])

    assert index is None


def test_empty_corpus():

    index, stats = build_search_index([])

    assert index is None
    assert stats["searchable_recordings"] == 0


def test_deterministic_recording_order():

    index, stats = build_search_index([
        semantic_row(rid=3),
        semantic_row(rid=1),
        semantic_row(rid=2),
    ])

    assert index.recording_ids == (1, 2, 3)
    assert stats["searchable_sections"] == 6


def test_search_index_integration():

    index, stats = build_search_index([
        semantic_row(rid=1),
        semantic_row(rid=2),
    ])

    query = np.zeros(384)
    query[0] = 1

    results = index.search_vector(query)

    assert len(results) == 2
    assert results[0]["recording_id"] == 1
    assert results[0]["ranking_score"] == 1
