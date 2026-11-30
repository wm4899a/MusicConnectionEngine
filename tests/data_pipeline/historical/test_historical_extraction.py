import pytest

from data_pipeline.historical.extraction import (
    extract_valid_claims,
    extract_statement_metadata,
    extract_artist_statements,
    extract_artist_temporal_facts,
)


def make_claim(
    pid,
    value,
    datatype="wikibase-item",
    rank="normal",
    statement_id="Q100$test-statement",
):
    return {
        "id": statement_id,
        "rank": rank,
        "mainsnak": {
            "property": pid,
            "snaktype": "value",
            "datatype": datatype,
            "datavalue": {
                "value": value,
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


@pytest.fixture
def movement_claim():
    return make_claim("P135", {"id": "Q200"})


@pytest.fixture
def time_value():
    return {
        "time": "+1950-00-00T00:00:00Z",
        "precision": 9,
        "calendarmodel": (
            "http://www.wikidata.org/entity/Q1985727"
        ),
        "timezone": 0,
        "before": 0,
        "after": 0,
    }


# Claim filtering


def test_valid_claim_extraction(movement_claim):
    entity = make_entity("P135", [movement_claim])

    result = list(
        extract_valid_claims(
            entity, "P135", "wikibase-item"
        )
    )

    assert len(result) == 1
    assert result[0][1]["id"] == "Q200"


@pytest.mark.parametrize("rank", ["normal", "preferred"])
def test_supported_ranks(rank):
    claim = make_claim(
        "P135", {"id": "Q200"}, rank=rank
    )

    entity = make_entity("P135", [claim])

    assert len(extract_artist_statements(1, entity)) == 1


def test_deprecated_claim_excluded():
    claim = make_claim(
        "P135", {"id": "Q200"}, rank="deprecated"
    )

    entity = make_entity("P135", [claim])

    assert extract_artist_statements(1, entity) == []


@pytest.mark.parametrize("snaktype", ["novalue", "somevalue"])
def test_non_value_claim_excluded(
    movement_claim, snaktype
):
    movement_claim["mainsnak"]["snaktype"] = snaktype

    entity = make_entity("P135", [movement_claim])

    assert extract_artist_statements(1, entity) == []


def test_wrong_datatype_excluded():
    claim = make_claim(
        "P135",
        {"id": "Q200"},
        datatype="string",
    )

    entity = make_entity("P135", [claim])

    assert extract_artist_statements(1, entity) == []


def test_non_dictionary_value_excluded():
    claim = make_claim("P135", "invalid")

    entity = make_entity("P135", [claim])

    assert extract_artist_statements(1, entity) == []


def test_unsupported_property_excluded():
    claim = make_claim("P999999", {"id": "Q200"})

    entity = make_entity("P999999", [claim])

    assert extract_artist_statements(1, entity) == []


def test_missing_target_identity_excluded():
    claim = make_claim("P135", {})

    entity = make_entity("P135", [claim])

    assert extract_artist_statements(1, entity) == []


# Statement identity and evidence


def test_statement_metadata(movement_claim):
    result = extract_statement_metadata(
        movement_claim,
        "Q100",
        "P135",
        "movement",
    )

    assert result["wikidata_statement_id"] == (
        "Q100$test-statement"
    )

    assert result["property_id"] == "P135"
    assert result["property_name"] == "movement"
    assert result["statement_rank"] == "normal"
    assert result["source_name"] == "Wikidata"
    assert result["source_url"] == (
        "https://www.wikidata.org/wiki/Q100"
    )


def test_missing_statement_identity_rejected(
    movement_claim,
):
    del movement_claim["id"]

    entity = make_entity("P135", [movement_claim])

    with pytest.raises(ValueError, match="statement identity"):
        extract_artist_statements(1, entity)


def test_qualifiers_preserved(movement_claim):
    qualifiers = {
        "P580": [{"snaktype": "value"}],
        "P582": [{"snaktype": "value"}],
    }

    movement_claim["qualifiers"] = qualifiers

    entity = make_entity("P135", [movement_claim])

    result = extract_artist_statements(1, entity)[0]

    assert result["qualifiers"] == qualifiers


def test_references_preserved(movement_claim):
    references = [
        {
            "hash": "reference-1",
            "snaks": {
                "P248": [{"snaktype": "value"}],
            },
        }
    ]

    movement_claim["references"] = references

    entity = make_entity("P135", [movement_claim])

    result = extract_artist_statements(1, entity)[0]

    assert result["source_references"] == references


def test_missing_evidence_defaults(movement_claim):
    entity = make_entity("P135", [movement_claim])

    result = extract_artist_statements(1, entity)[0]

    assert result["qualifiers"] == {}
    assert result["source_references"] == []


def test_artist_and_target_identity(movement_claim):
    entity = make_entity("P135", [movement_claim])

    result = extract_artist_statements(42, entity)[0]

    assert result["artist_id"] == 42
    assert result["subject_wikidata_id"] == "Q100"
    assert result["target_wikidata_id"] == "Q200"


def test_distinct_statements_preserved():
    first = make_claim(
        "P135",
        {"id": "Q200"},
        statement_id="Q100$first",
    )

    second = make_claim(
        "P135",
        {"id": "Q200"},
        statement_id="Q100$second",
    )

    entity = make_entity("P135", [first, second])

    result = extract_artist_statements(1, entity)

    assert len(result) == 2

    assert {
        row["wikidata_statement_id"]
        for row in result
    } == {"Q100$first", "Q100$second"}


def test_empty_artist_statements():
    assert extract_artist_statements(
        1, {"id": "Q100"}
    ) == []


# Temporal extraction


def test_temporal_fact_extraction(time_value):
    claim = make_claim(
        "P569",
        time_value,
        datatype="time",
    )

    entity = make_entity("P569", [claim])

    result = extract_artist_temporal_facts(1, entity)[0]

    assert result["property_name"] == "birth_date"
    assert result["time_value"] == time_value["time"]
    assert result["time_precision"] == 9
    assert result["artist_id"] == 1
    assert result["subject_wikidata_id"] == "Q100"


@pytest.mark.parametrize("precision", [7, 8, 9, 10, 11])
def test_temporal_precision_preserved(
    time_value, precision
):
    time_value["precision"] = precision

    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    entity = make_entity("P569", [claim])

    result = extract_artist_temporal_facts(1, entity)[0]

    assert result["time_precision"] == precision


@pytest.mark.parametrize(
    "precision",
    [-1, 15, None, "9", True],
)
def test_invalid_temporal_precision(
    time_value, precision
):
    time_value["precision"] = precision

    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    entity = make_entity("P569", [claim])

    with pytest.raises(ValueError, match="precision"):
        extract_artist_temporal_facts(1, entity)


def test_calendar_model_preserved(time_value):
    time_value["calendarmodel"] = (
        "http://www.wikidata.org/entity/Q1985786"
    )

    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    entity = make_entity("P569", [claim])

    result = extract_artist_temporal_facts(1, entity)[0]

    assert result["calendar_model"] == (
        time_value["calendarmodel"]
    )


def test_raw_temporal_evidence_preserved(time_value):
    time_value["before"] = 1
    time_value["after"] = 2

    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    entity = make_entity("P569", [claim])

    result = extract_artist_temporal_facts(1, entity)[0]

    assert result["raw_time"] == time_value
    assert result["raw_time"]["before"] == 1
    assert result["raw_time"]["after"] == 2


def test_missing_time_value_excluded(time_value):
    del time_value["time"]

    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    entity = make_entity("P569", [claim])

    assert extract_artist_temporal_facts(1, entity) == []


def test_deprecated_temporal_claim_excluded(time_value):
    claim = make_claim(
        "P569",
        time_value,
        datatype="time",
        rank="deprecated",
    )

    entity = make_entity("P569", [claim])

    assert extract_artist_temporal_facts(1, entity) == []


def test_temporal_references_preserved(time_value):
    claim = make_claim(
        "P569", time_value, datatype="time"
    )

    claim["references"] = [{"hash": "reference-1"}]

    entity = make_entity("P569", [claim])

    result = extract_artist_temporal_facts(1, entity)[0]

    assert result["source_references"] == claim["references"]


def test_empty_temporal_facts():
    assert extract_artist_temporal_facts(
        1, {"id": "Q100"}
    ) == []