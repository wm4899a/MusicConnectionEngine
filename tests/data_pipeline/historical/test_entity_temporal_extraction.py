import pytest

from data_pipeline.historical.extraction import (
    extract_entity_temporal_facts,
    extract_artist_temporal_facts,
)
from data_pipeline.historical.properties import (
    ENTITY_TEMPORAL_PROPERTIES,
)


def make_claim(
    property_id="P580",
    time="+1960-00-00T00:00:00Z",
    precision=9,
    rank="normal",
    snaktype="value",
    datatype="time",
):
    return {
        "id": f"Q123${property_id}-test",
        "rank": rank,
        "mainsnak": {
            "snaktype": snaktype,
            "datatype": datatype,
            "datavalue": {
                "value": {
                    "time": time,
                    "precision": precision,
                    "calendarmodel": (
                        "http://www.wikidata.org/entity/Q1985727"
                    ),
                    "before": 0,
                    "after": 0,
                    "timezone": 0,
                },
                "type": "time",
            },
        },
    }


def make_entity(property_id="P580", **kwargs):
    return {
        "id": "Q123",
        "claims": {
            property_id: [
                make_claim(property_id, **kwargs)
            ],
        },
    }


@pytest.mark.parametrize(
    "name,property_id",
    ENTITY_TEMPORAL_PROPERTIES.items(),
)
def test_supported_entity_temporal_properties(
    name,
    property_id,
):
    entity = make_entity(property_id)

    facts = extract_entity_temporal_facts(42, entity)

    assert len(facts) == 1
    assert facts[0]["property_name"] == name
    assert facts[0]["property_id"] == property_id


def test_entity_subject_identity():
    facts = extract_entity_temporal_facts(
        42,
        make_entity(),
    )

    assert facts[0]["entity_id"] == 42
    assert facts[0]["subject_wikidata_id"] == "Q123"
    assert "artist_id" not in facts[0]


def test_artist_subject_identity_preserved():
    facts = extract_artist_temporal_facts(
        10,
        make_entity("P569"),
    )

    assert facts[0]["artist_id"] == 10
    assert "entity_id" not in facts[0]


def test_statement_identity_preserved():
    facts = extract_entity_temporal_facts(
        42,
        make_entity(),
    )

    assert facts[0]["wikidata_statement_id"] == (
        "Q123$P580-test"
    )


@pytest.mark.parametrize("precision", range(15))
def test_supported_date_precisions(precision):
    facts = extract_entity_temporal_facts(
        42,
        make_entity(precision=precision),
    )

    assert facts[0]["time_precision"] == precision


@pytest.mark.parametrize(
    "precision",
    [-1, 15, None, "9", True],
)
def test_invalid_date_precision(precision):
    with pytest.raises(ValueError):
        extract_entity_temporal_facts(
            42,
            make_entity(precision=precision),
        )


def test_raw_time_preserved():
    entity = make_entity()

    expected = entity["claims"]["P580"][0][
        "mainsnak"
    ]["datavalue"]["value"]

    facts = extract_entity_temporal_facts(42, entity)

    assert facts[0]["raw_time"] == expected
    assert facts[0]["time_value"] == expected["time"]
    assert facts[0]["calendar_model"] == (
        expected["calendarmodel"]
    )


def test_partial_date_preserved():
    facts = extract_entity_temporal_facts(
        42,
        make_entity(
            time="+1960-00-00T00:00:00Z",
            precision=8,
        ),
    )

    assert facts[0]["time_value"] == (
        "+1960-00-00T00:00:00Z"
    )
    assert facts[0]["time_precision"] == 8


def test_deprecated_claim_excluded():
    assert extract_entity_temporal_facts(
        42,
        make_entity(rank="deprecated"),
    ) == []


def test_preferred_rank_preserved():
    facts = extract_entity_temporal_facts(
        42,
        make_entity(rank="preferred"),
    )

    assert facts[0]["statement_rank"] == "preferred"


@pytest.mark.parametrize(
    "snaktype",
    ["novalue", "somevalue"],
)
def test_nonvalue_claims_excluded(snaktype):
    assert extract_entity_temporal_facts(
        42,
        make_entity(snaktype=snaktype),
    ) == []


def test_wrong_datatype_excluded():
    assert extract_entity_temporal_facts(
        42,
        make_entity(datatype="string"),
    ) == []


def test_missing_time_excluded():
    assert extract_entity_temporal_facts(
        42,
        make_entity(time=None),
    ) == []


def test_empty_claims():
    assert extract_entity_temporal_facts(
        42,
        {"id": "Q123", "claims": {}},
    ) == []


def test_unsupported_property_excluded():
    assert extract_entity_temporal_facts(
        42,
        make_entity("P999999"),
    ) == []


def test_references_and_qualifiers_preserved():
    entity = make_entity()

    claim = entity["claims"]["P580"][0]

    claim["references"] = [
        {"hash": "reference-test", "snaks": {}}
    ]

    claim["qualifiers"] = {
        "P1480": [
            {"snaktype": "value"}
        ]
    }

    facts = extract_entity_temporal_facts(42, entity)

    assert facts[0]["source_references"] == (
        claim["references"]
    )
    assert facts[0]["qualifiers"] == claim["qualifiers"]


def test_source_provenance_preserved():
    facts = extract_entity_temporal_facts(
        42,
        make_entity(),
    )

    assert facts[0]["source_name"] == "Wikidata"
    assert facts[0]["source_url"] == (
        "https://www.wikidata.org/wiki/Q123"
    )


def test_missing_statement_identity_rejected():
    entity = make_entity()

    del entity["claims"]["P580"][0]["id"]

    with pytest.raises(ValueError):
        extract_entity_temporal_facts(42, entity)


def test_multiple_temporal_properties():
    entity = {
        "id": "Q123",
        "claims": {
            "P580": [
                make_claim("P580", time="+1960-00-00T00:00:00Z")
            ],
            "P582": [
                make_claim("P582", time="+1970-00-00T00:00:00Z")
            ],
            "P585": [
                make_claim("P585", time="+1965-00-00T00:00:00Z")
            ],
        },
    }

    facts = extract_entity_temporal_facts(42, entity)

    assert len(facts) == 3

    assert {
        fact["property_name"] for fact in facts
    } == {
        "start_time",
        "end_time",
        "point_in_time",
    }


def test_artist_only_property_excluded():
    assert extract_entity_temporal_facts(
        42,
        make_entity("P569"),
    ) == []