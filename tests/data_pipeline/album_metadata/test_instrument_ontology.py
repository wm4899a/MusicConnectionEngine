import pytest

from data_pipeline.album_metadata.instrument_ontology import (
    extract_instrument,
    extract_instrument_relationships,
)


def make_instrument(relations=None):
    return {
        "id": "instrument-1",
        "name": "Test Instrument",
        "type": "String instrument",
        "description": "Test description",
        "relations": relations or [],
    }


def make_relation(kind, direction, target):
    return {
        "type": kind,
        "direction": direction,
        "instrument": {
            "id": target,
            "name": "Target Instrument",
        },
    }


def test_extract_instrument():
    result = extract_instrument(make_instrument())

    assert result["musicbrainz_id"] == "instrument-1"
    assert result["name"] == "Test Instrument"
    assert result["instrument_type"] == "String instrument"
    assert result["description"] == "Test description"


def test_missing_optional_instrument_metadata():
    result = extract_instrument({
        "id": "instrument-1",
        "name": "Test Instrument",
    })

    assert result["instrument_type"] is None
    assert result["description"] is None


@pytest.mark.parametrize("field", ["id", "name"])
def test_missing_instrument_identity(field):
    data = make_instrument()
    del data[field]

    with pytest.raises(ValueError):
        extract_instrument(data)


@pytest.mark.parametrize(
    "direction,source,target",
    [
        ("forward", "instrument-2", "instrument-1"),
        ("backward", "instrument-1", "instrument-2"),
    ],
)
def test_subtype_direction(direction, source, target):
    data = make_instrument([
        make_relation(
            "subtype", direction, "instrument-2"
        )
    ])

    result = extract_instrument_relationships(data)

    assert len(result) == 1
    assert result[0]["source_musicbrainz_id"] == source
    assert result[0]["target_musicbrainz_id"] == target
    assert result[0]["relationship_type"] == "subtype_of"


@pytest.mark.parametrize(
    "direction,source,target",
    [
        ("forward", "instrument-2", "instrument-1"),
        ("backward", "instrument-1", "instrument-2"),
    ],
)
def test_derivation_direction(direction, source, target):
    data = make_instrument([
        make_relation(
            "derivation", direction, "instrument-2"
        )
    ])

    result = extract_instrument_relationships(data)

    assert len(result) == 1
    assert result[0]["source_musicbrainz_id"] == source
    assert result[0]["target_musicbrainz_id"] == target
    assert result[0]["relationship_type"] == "derived_from"


def test_symmetric_relationship_normalization():
    data = make_instrument([
        make_relation(
            "related to", "forward", "instrument-0"
        ),
        make_relation(
            "related to", "backward", "instrument-0"
        ),
    ])

    result = extract_instrument_relationships(data)

    assert len(result) == 1
    assert result[0]["source_musicbrainz_id"] == "instrument-0"
    assert result[0]["target_musicbrainz_id"] == "instrument-1"
    assert result[0]["relationship_type"] == "related_to"


def test_duplicate_relationships():
    relation = make_relation(
        "subtype", "backward", "instrument-2"
    )

    data = make_instrument([relation, relation])

    assert len(extract_instrument_relationships(data)) == 1


def test_self_relationship_skipped():
    data = make_instrument([
        make_relation(
            "subtype", "backward", "instrument-1"
        )
    ])

    assert extract_instrument_relationships(data) == []


@pytest.mark.parametrize(
    "kind",
    ["hybrid of", "parts", "unknown"],
)
def test_unsupported_relationship_skipped(kind):
    data = make_instrument([
        make_relation(kind, "forward", "instrument-2")
    ])

    assert extract_instrument_relationships(data) == []


def test_invalid_direction_skipped():
    data = make_instrument([
        make_relation(
            "subtype", "invalid", "instrument-2"
        )
    ])

    assert extract_instrument_relationships(data) == []


def test_missing_target_skipped():
    data = make_instrument([
        {
            "type": "subtype",
            "direction": "backward",
        }
    ])

    assert extract_instrument_relationships(data) == []


def test_empty_relationships():
    assert extract_instrument_relationships(
        make_instrument()
    ) == []


def test_relationship_provenance():
    data = make_instrument([
        make_relation(
            "subtype", "backward", "instrument-2"
        )
    ])

    result = extract_instrument_relationships(data)[0]

    assert result["source_name"] == "MusicBrainz"
    assert result["source_url"] == (
        "https://musicbrainz.org/instrument/instrument-1"
    )