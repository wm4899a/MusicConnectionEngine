from unittest.mock import MagicMock

import pytest
from psycopg.types.json import Jsonb

from data_pipeline.historical.repository import (
    upsert_historical_temporal_facts,
)


def make_fact(**overrides):

    fact = {
        "artist_id": 10,
        "wikidata_statement_id": "Q123$temporal-test",
        "property_id": "P571",
        "property_name": "inception",
        "time_value": "+1960-00-00T00:00:00Z",
        "time_precision": 9,
        "calendar_model": (
            "http://www.wikidata.org/entity/Q1985727"
        ),
        "statement_rank": "normal",
        "raw_time": {
            "time": "+1960-00-00T00:00:00Z",
            "precision": 9,
        },
        "qualifiers": {},
        "source_references": [],
        "source_name": "Wikidata",
        "source_url": "https://www.wikidata.org/wiki/Q123",
    }

    fact.update(overrides)

    return fact


def make_cursor(rowcount=1):

    cur = MagicMock()
    cur.rowcount = rowcount

    return cur


def get_inserted_rows(cur):

    return cur.executemany.call_args.args[1]


def test_empty_batch():

    cur = make_cursor()

    assert upsert_historical_temporal_facts(cur, []) == 0

    cur.executemany.assert_not_called()


def test_artist_temporal_persistence():

    cur = make_cursor()

    result = upsert_historical_temporal_facts(
        cur,
        [make_fact()],
    )

    assert result == 1

    row = get_inserted_rows(cur)[0]

    assert row["artist_id"] == 10
    assert row["entity_id"] is None


def test_entity_temporal_persistence():

    cur = make_cursor()

    fact = make_fact(
        artist_id=None,
        entity_id=42,
    )

    result = upsert_historical_temporal_facts(
        cur,
        [fact],
    )

    assert result == 1

    row = get_inserted_rows(cur)[0]

    assert row["artist_id"] is None
    assert row["entity_id"] == 42


def test_entity_without_artist_key():

    cur = make_cursor()

    fact = make_fact(entity_id=42)

    del fact["artist_id"]

    assert upsert_historical_temporal_facts(
        cur,
        [fact],
    ) == 1

    row = get_inserted_rows(cur)[0]

    assert row["artist_id"] is None
    assert row["entity_id"] == 42


@pytest.mark.parametrize(
    "artist_id,entity_id",
    [
        (None, None),
        (10, 42),
    ],
)
def test_invalid_subject_combinations(
    artist_id,
    entity_id,
):

    cur = make_cursor()

    fact = make_fact(
        artist_id=artist_id,
        entity_id=entity_id,
    )

    with pytest.raises(
        ValueError,
        match="exactly one subject",
    ):
        upsert_historical_temporal_facts(cur, [fact])

    cur.executemany.assert_not_called()


def test_duplicate_statement_identity_rejected():

    cur = make_cursor(rowcount=2)

    facts = [
        make_fact(),
        make_fact(),
    ]

    with pytest.raises(
        ValueError,
        match="Duplicate temporal statement identity",
    ):
        upsert_historical_temporal_facts(cur, facts)

    cur.executemany.assert_not_called()


def test_cross_subject_duplicate_rejected():

    cur = make_cursor(rowcount=2)

    facts = [
        make_fact(),
        make_fact(
            artist_id=None,
            entity_id=42,
        ),
    ]

    with pytest.raises(
        ValueError,
        match="Duplicate temporal statement identity",
    ):
        upsert_historical_temporal_facts(cur, facts)

    cur.executemany.assert_not_called()


def test_mixed_subject_batch():

    cur = make_cursor(rowcount=2)

    facts = [
        make_fact(),
        make_fact(
            artist_id=None,
            entity_id=42,
            wikidata_statement_id="Q456$entity-test",
        ),
    ]

    assert upsert_historical_temporal_facts(
        cur,
        facts,
    ) == 2

    rows = get_inserted_rows(cur)

    assert rows[0]["artist_id"] == 10
    assert rows[0]["entity_id"] is None

    assert rows[1]["artist_id"] is None
    assert rows[1]["entity_id"] == 42


@pytest.mark.parametrize(
    "field",
    [
        "raw_time",
        "qualifiers",
        "source_references",
    ],
)
def test_jsonb_serialization(field):

    cur = make_cursor()

    fact = make_fact()

    upsert_historical_temporal_facts(cur, [fact])

    row = get_inserted_rows(cur)[0]

    assert isinstance(row[field], Jsonb)
    assert row[field].obj == fact[field]


@pytest.mark.parametrize(
    "field",
    [
        "wikidata_statement_id",
        "property_id",
        "property_name",
        "time_value",
        "time_precision",
        "calendar_model",
        "statement_rank",
        "source_name",
        "source_url",
    ],
)
def test_statement_metadata_preserved(field):

    cur = make_cursor()

    fact = make_fact()

    upsert_historical_temporal_facts(cur, [fact])

    row = get_inserted_rows(cur)[0]

    assert row[field] == fact[field]


def test_identity_conflict_rejected():

    cur = make_cursor(rowcount=0)

    with pytest.raises(
        ValueError,
        match="Temporal statement identity conflict",
    ):
        upsert_historical_temporal_facts(
            cur,
            [make_fact()],
        )


def test_partial_batch_conflict_rejected():

    cur = make_cursor(rowcount=1)

    facts = [
        make_fact(),
        make_fact(
            wikidata_statement_id="Q456$second-test",
        ),
    ]

    with pytest.raises(
        ValueError,
        match="Temporal statement identity conflict",
    ):
        upsert_historical_temporal_facts(cur, facts)


def test_invalid_later_fact_prevents_insertion():

    cur = make_cursor()

    facts = [
        make_fact(),
        make_fact(
            artist_id=None,
            entity_id=None,
            wikidata_statement_id="Q456$invalid",
        ),
    ]

    with pytest.raises(ValueError):

        upsert_historical_temporal_facts(cur, facts)

    cur.executemany.assert_not_called()


def test_input_fact_not_mutated():

    cur = make_cursor()

    fact = make_fact()
    original = fact.copy()

    upsert_historical_temporal_facts(cur, [fact])

    assert fact == original


def test_null_safe_subject_conflict_protection():

    cur = make_cursor()

    upsert_historical_temporal_facts(
        cur,
        [make_fact()],
    )

    sql = cur.executemany.call_args.args[0]
    normalized = " ".join(sql.split())

    assert (
        "historical_temporal_facts.artist_id "
        "IS NOT DISTINCT FROM EXCLUDED.artist_id"
    ) in normalized

    assert (
        "historical_temporal_facts.entity_id "
        "IS NOT DISTINCT FROM EXCLUDED.entity_id"
    ) in normalized