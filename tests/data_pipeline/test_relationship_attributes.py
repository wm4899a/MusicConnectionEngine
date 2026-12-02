from data_pipeline.musicbrainz.relationship_attributes import (
    load_relationship_attributes,
)
from data_pipeline.musicbrainz.relationship_attributes import (
    to_credit_attributes,
)

from data_pipeline.album_metadata.extraction import (
    extract_personnel_relationships,
)

def decode(value):
    return None if value == r"\N" else value


def make_reader(tables):
    def rows(table):
        yield from tables.get(table, [])

    return rows


def attribute_type(type_id, uuid, name):
    return [type_id, "", "", "", uuid, name]


def test_load_basic_attributes():
    tables = {
        "link_attribute_type": [
            attribute_type("1", "uuid-1", "keyboard"),
            attribute_type("2", "uuid-2", "accordion"),
        ],
        "link_attribute": [
            ["100", "1"],
            ["100", "2"],
        ],
    }

    result = load_relationship_attributes(
        make_reader(tables), {"100"}, decode
    )

    assert len(result["100"]) == 2
    assert result["100"][0]["name"] == "accordion"
    assert result["100"][1]["name"] == "keyboard"


def test_preserves_credit_and_text_value():
    tables = {
        "link_attribute_type": [
            attribute_type("1", "uuid-1", "instrument"),
        ],
        "link_attribute": [["100", "1"]],
        "link_attribute_credit": [
            ["100", "1", "electric piano"],
        ],
        "link_attribute_text_value": [
            ["100", "1", "additional information"],
        ],
    }

    result = load_relationship_attributes(
        make_reader(tables), {"100"}, decode
    )

    assert result["100"] == [{
        "id": "uuid-1",
        "name": "instrument",
        "credit": "electric piano",
        "value": "additional information",
    }]


def test_excludes_unrequested_links():
    tables = {
        "link_attribute_type": [
            attribute_type("1", "uuid-1", "keyboard"),
        ],
        "link_attribute": [
            ["100", "1"],
            ["200", "1"],
        ],
    }

    result = load_relationship_attributes(
        make_reader(tables), {"100"}, decode
    )

    assert set(result) == {"100"}


def test_unknown_attribute_type():
    tables = {
        "link_attribute": [["100", "999"]],
    }

    result = load_relationship_attributes(
        make_reader(tables), {"100"}, decode
    )

    assert result == {}


def test_empty_targets_skip_scanning():
    def rows(table):
        raise AssertionError("Source should not be scanned")

    assert load_relationship_attributes(
        rows, set(), decode
    ) == {}


def test_duplicate_attribute_rows():
    tables = {
        "link_attribute_type": [
            attribute_type("1", "uuid-1", "keyboard"),
        ],
        "link_attribute": [
            ["100", "1"],
            ["100", "1"],
        ],
    }

    result = load_relationship_attributes(
        make_reader(tables), {"100"}, decode
    )

    assert len(result["100"]) == 1


def test_numeric_link_identifiers():
    tables = {
        "link_attribute_type": [
            attribute_type("1", "uuid-1", "keyboard"),
        ],
        "link_attribute": [["100", "1"]],
    }

    result = load_relationship_attributes(
        make_reader(tables), {100}, decode
    )

    assert "100" in result


def test_each_source_table_scanned_once():
    scanned = []

    def rows(table):
        scanned.append(table)
        return iter([])

    load_relationship_attributes(
        rows, {"100", "200"}, decode
    )

    assert scanned == [
        "link_attribute_type",
        "link_attribute",
        "link_attribute_credit",
        "link_attribute_text_value",
    ]

def test_credit_attribute_adapter():
    attributes = [
        {
            "id": "uuid-1",
            "name": "keyboard",
            "credit": "electric piano",
            "value": None,
        },
        {
            "id": "uuid-2",
            "name": "solo",
            "credit": None,
            "value": "featured",
        },
    ]

    assert to_credit_attributes(attributes) == {
        "attributes": ["keyboard", "solo"],
        "attribute-ids": {
            "keyboard": "uuid-1",
            "solo": "uuid-2",
        },
        "attribute-credits": {
            "keyboard": "electric piano",
        },
        "attribute-values": {
            "solo": "featured",
        },
    }


def test_empty_credit_attributes():
    assert to_credit_attributes([]) == {
        "attributes": [],
        "attribute-ids": {},
        "attribute-credits": {},
        "attribute-values": {},
    }


def test_credit_fingerprint_compatibility():
    base = {
        "artist": {
            "id": "artist-uuid",
            "name": "Example Artist",
        },
        "type": "instrument",
        "type-id": "relationship-uuid",
        "begin": "1970",
        "end": "1975",
        "target-credit": "",
    }

    original = {
        **base,
        "attributes": ["solo", "keyboard"],
        "attribute-ids": {
            "solo": "uuid-2",
            "keyboard": "uuid-1",
        },
        "attribute-credits": {
            "keyboard": "electric piano",
        },
        "attribute-values": {},
    }

    adapted = {
        **base,
        **to_credit_attributes([
            {
                "id": "uuid-1",
                "name": "keyboard",
                "credit": "electric piano",
                "value": None,
            },
            {
                "id": "uuid-2",
                "name": "solo",
                "credit": None,
                "value": None,
            },
        ]),
    }

    old_credit = extract_personnel_relationships(
        [original], "recording", "recording-uuid"
    )[0]

    new_credit = extract_personnel_relationships(
        [adapted], "recording", "recording-uuid"
    )[0]

    assert old_credit == new_credit

    assert (
        old_credit["credit_fingerprint"]
        == new_credit["credit_fingerprint"]
    )