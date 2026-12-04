import pytest

from data_pipeline.historical.relationships import (
    ENTITY_RELATIONSHIP_PROPERTIES,
    extract_entity_relationships,
)


def make_claim(
    pid,
    target,
    sid="Q100$statement-1",
    rank="normal",
):
    return {
        "id": sid,
        "rank": rank,
        "mainsnak": {
            "property": pid,
            "snaktype": "value",
            "datatype": "wikibase-item",
            "datavalue": {
                "value": {"id": target},
            },
        },
    }


def make_entity(pid, claims):
    return {
        "id": "Q100",
        "claims": {
            pid: claims,
        },
    }


# Property configuration


def test_unique_relationship_properties():
    assert len(ENTITY_RELATIONSHIP_PROPERTIES) == 22

    assert len(set(
        ENTITY_RELATIONSHIP_PROPERTIES.values()
    )) == 22


@pytest.mark.parametrize(
    "name,pid",
    list(ENTITY_RELATIONSHIP_PROPERTIES.items()),
)
def test_supported_relationship_extraction(name, pid):
    entity = make_entity(
        pid,
        [make_claim(pid, "Q200")],
    )

    result = extract_entity_relationships(entity)

    assert len(result) == 1
    assert result[0]["relationship_type"] == name
    assert result[0]["property_id"] == pid


# Identity and direction


def test_relationship_direction_preserved():
    entity = make_entity(
        "P737",
        [make_claim("P737", "Q200")],
    )

    result = extract_entity_relationships(entity)[0]

    assert result["source_wikidata_id"] == "Q100"
    assert result["target_wikidata_id"] == "Q200"
    assert result["relationship_type"] == "influenced_by"


def test_self_reference_excluded():
    entity = make_entity(
        "P279",
        [make_claim("P279", "Q100")],
    )

    assert extract_entity_relationships(entity) == []


def test_missing_target_excluded():
    claim = make_claim("P361", None)

    entity = make_entity("P361", [claim])

    assert extract_entity_relationships(entity) == []


def test_missing_statement_id_rejected():
    claim = make_claim("P361", "Q200")

    del claim["id"]

    entity = make_entity("P361", [claim])

    with pytest.raises(ValueError, match="statement identity"):
        extract_entity_relationships(entity)


def test_duplicate_statement_id_rejected():
    first = make_claim("P361", "Q200")
    second = make_claim("P361", "Q300")

    entity = make_entity("P361", [first, second])

    with pytest.raises(ValueError, match="Duplicate"):
        extract_entity_relationships(entity)


def test_distinct_statements_preserved():
    entity = make_entity(
        "P361",
        [
            make_claim("P361", "Q200", "Q100$first"),
            make_claim("P361", "Q200", "Q100$second"),
        ],
    )

    result = extract_entity_relationships(entity)

    assert len(result) == 2


# Claim filtering


def test_deprecated_relationship_excluded():
    entity = make_entity(
        "P737",
        [
            make_claim(
                "P737",
                "Q200",
                rank="deprecated",
            ),
        ],
    )

    assert extract_entity_relationships(entity) == []


def test_preferred_relationship_preserved():
    entity = make_entity(
        "P737",
        [
            make_claim(
                "P737",
                "Q200",
                rank="preferred",
            ),
        ],
    )

    result = extract_entity_relationships(entity)[0]

    assert result["statement_rank"] == "preferred"


@pytest.mark.parametrize(
    "snaktype",
    ["novalue", "somevalue"],
)
def test_non_value_relationship_excluded(snaktype):
    claim = make_claim("P361", "Q200")

    claim["mainsnak"]["snaktype"] = snaktype

    entity = make_entity("P361", [claim])

    assert extract_entity_relationships(entity) == []


def test_invalid_datatype_excluded():
    claim = make_claim("P361", "Q200")

    claim["mainsnak"]["datatype"] = "string"

    entity = make_entity("P361", [claim])

    assert extract_entity_relationships(entity) == []


def test_unsupported_property_excluded():
    entity = make_entity(
        "P999999",
        [make_claim("P999999", "Q200")],
    )

    assert extract_entity_relationships(entity) == []


def test_empty_relationships():
    assert extract_entity_relationships({
        "id": "Q100",
        "claims": {},
    }) == []


# Evidence preservation


def test_relationship_qualifiers_preserved():
    claim = make_claim("P361", "Q200")

    claim["qualifiers"] = {
        "P580": [{"snaktype": "value"}],
        "P582": [{"snaktype": "value"}],
    }

    entity = make_entity("P361", [claim])

    result = extract_entity_relationships(entity)[0]

    assert result["qualifiers"] == claim["qualifiers"]


def test_relationship_references_preserved():
    claim = make_claim("P737", "Q200")

    claim["references"] = [
        {"hash": "reference-1"},
        {"hash": "reference-2"},
    ]

    entity = make_entity("P737", [claim])

    result = extract_entity_relationships(entity)[0]

    assert result["source_references"] == claim["references"]


def test_relationship_source_metadata():
    entity = make_entity(
        "P737",
        [make_claim("P737", "Q200")],
    )

    result = extract_entity_relationships(entity)[0]

    assert result["source_name"] == "Wikidata"

    assert result["source_url"] == (
        "https://www.wikidata.org/wiki/Q100"
    )

    assert result["wikidata_statement_id"] == (
        "Q100$statement-1"
    )


def test_missing_evidence_defaults():
    entity = make_entity(
        "P361",
        [make_claim("P361", "Q200")],
    )

    result = extract_entity_relationships(entity)[0]

    assert result["qualifiers"] == {}
    assert result["source_references"] == []