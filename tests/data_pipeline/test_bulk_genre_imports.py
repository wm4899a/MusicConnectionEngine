import pytest

from ml.album_hybrid_similarity import expand_features

from data_pipeline.musicbrainz.external_ids import (
    extract_wikidata_id,
    partition_identity_mappings,
)

from data_pipeline.runners.import_bulk_genres import (
    prepare_import,
)


def test_new_genre_and_mapping():
    genres, mappings, conflicts = prepare_import(
        {"a": "jazz", "b": "bebop"},
        {"a": "Q100", "b": "Q200"},
        {"a": (1, "jazz", "Q100")},
    )

    assert genres == [("b", "bebop")]
    assert mappings == [("b", "Q200")]
    assert not conflicts


def test_existing_genre_receives_mapping():
    genres, mappings, _ = prepare_import(
        {"a": "jazz"},
        {"a": "Q100"},
        {"a": (1, "jazz", None)},
    )

    assert not genres
    assert mappings == [("a", "Q100")]


def test_existing_name_preserved():
    genres, mappings, conflicts = prepare_import(
        {"a": "hardcore techno"},
        {"a": "Q100"},
        {"a": (1, "hardcore", "Q100")},
    )

    assert not genres
    assert not mappings
    assert not conflicts


def test_mapping_conflict_deferred():
    _, mappings, conflicts = prepare_import(
        {"a": "jazz"},
        {"a": "Q200"},
        {"a": (1, "jazz", "Q100")},
    )

    assert not mappings
    assert len(conflicts) == 1


def test_shared_qid_deferred():
    _, mappings, conflicts = prepare_import(
        {"a": "jazz", "b": "bebop"},
        {"b": "Q100"},
        {"a": (1, "jazz", "Q100")},
    )

    assert not mappings
    assert len(conflicts) == 1


def test_name_collision():
    with pytest.raises(ValueError, match="collision"):
        prepare_import(
            {"b": "Jazz"},
            {},
            {"a": (1, "jazz", "Q100")},
        )


def test_idempotency():
    genres, mappings, conflicts = prepare_import(
        {"a": "jazz"},
        {"a": "Q100"},
        {"a": (1, "jazz", "Q100")},
    )

    assert not genres
    assert not mappings
    assert not conflicts


def test_wikidata_url():
    assert extract_wikidata_id(
        "https://www.wikidata.org/wiki/Q100"
    ) == "Q100"


def test_invalid_wikidata_url():
    with pytest.raises(ValueError):
        extract_wikidata_id(
            "https://example.com/wiki/Q100"
        )


def test_conflicting_source_mappings():
    accepted, deferred = partition_identity_mappings([
        ("a", "Q100"),
        ("b", "Q200"),
        ("c", "Q200"),
    ])

    assert accepted == {"a": "Q100"}
    assert set(deferred) == {"b", "c"}


def test_multiple_qids():
    accepted, deferred = partition_identity_mappings([
        ("a", "Q100"),
        ("a", "Q200"),
    ])

    assert not accepted
    assert "a" in deferred


def test_genre_hierarchy_compatibility():
    assert expand_features(
        {10}, {10: {20}}
    ) == {
        10: 1.0,
        20: 0.35,
    }