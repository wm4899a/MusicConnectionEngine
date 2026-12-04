import csv
from unittest.mock import Mock

import pytest

from data_pipeline.historical.import_region_memberships import (
    REQUIRED_FIELDS,
    parse_optional_year,
    load_region_manifest,
    resolve_region_entities,
    persist_region_memberships,
)


def make_entry(**overrides):

    entry = {
        "member_wikidata_id": "Q1",
        "region_wikidata_id": "Q2",
        "membership_type": "cultural_region",
        "start_year": "",
        "end_year": "",
        "review_status": "pending",
        "rationale": "Test regional membership.",
        "source_name": "Test source",
        "source_url": "https://example.com/source",
    }

    entry.update(overrides)

    return entry


def write_manifest(tmp_path, entries, fields=None):

    path = tmp_path / "region_memberships.csv"

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=(
                fields if fields is not None
                else sorted(REQUIRED_FIELDS)
            ),
        )

        writer.writeheader()
        writer.writerows(entries)

    return path


@pytest.mark.parametrize(
    "value,expected",
    [
        ("", None),
        ("1900", 1900),
        ("2026", 2026),
        ("1", 1),
        ("2147483647", 2147483647),
    ],
)
def test_optional_year(value, expected):

    assert parse_optional_year(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "-1900",
        "1900.5",
        "unknown",
        "2147483648",
        "1900s",
    ],
)
def test_invalid_year(value):

    with pytest.raises(ValueError):
        parse_optional_year(value)


def test_empty_manifest(tmp_path):

    path = write_manifest(tmp_path, [])

    assert load_region_manifest(path) == []


def test_valid_manifest(tmp_path):

    path = write_manifest(
        tmp_path,
        [make_entry()],
    )

    entries = load_region_manifest(path)

    assert len(entries) == 1
    assert entries[0]["member_wikidata_id"] == "Q1"
    assert entries[0]["region_wikidata_id"] == "Q2"
    assert entries[0]["start_year"] is None
    assert entries[0]["end_year"] is None


@pytest.mark.parametrize(
    "membership_type",
    [
        "cultural_region",
        "historical_region",
        "geographical_region",
        "musical_region",
    ],
)
def test_supported_membership_types(
    tmp_path,
    membership_type,
):

    path = write_manifest(tmp_path, [
        make_entry(membership_type=membership_type)
    ])

    assert load_region_manifest(path)[0][
        "membership_type"
    ] == membership_type


@pytest.mark.parametrize(
    "status",
    ["pending", "approved", "rejected"],
)
def test_supported_review_statuses(tmp_path, status):

    path = write_manifest(tmp_path, [
        make_entry(review_status=status)
    ])

    assert load_region_manifest(path)[0][
        "review_status"
    ] == status


@pytest.mark.parametrize(
    "field,value",
    [
        ("member_wikidata_id", ""),
        ("member_wikidata_id", "invalid"),
        ("region_wikidata_id", "Q0"),
        ("region_wikidata_id", "P31"),
        ("region_wikidata_id", "Q1"),
        ("membership_type", "unknown"),
        ("review_status", "unknown"),
        ("rationale", ""),
        ("source_name", ""),
        ("source_url", ""),
        ("start_year", "-1900"),
        ("end_year", "unknown"),
    ],
)
def test_invalid_manifest_entries(
    tmp_path,
    field,
    value,
):

    path = write_manifest(tmp_path, [
        make_entry(**{field: value})
    ])

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_whitespace_normalization(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(
            member_wikidata_id=" Q1 ",
            start_year=" 1900 ",
            rationale=" Regional evidence. ",
        )
    ])

    entry = load_region_manifest(path)[0]

    assert entry["member_wikidata_id"] == "Q1"
    assert entry["start_year"] == 1900
    assert entry["rationale"] == "Regional evidence."


def test_bounded_membership(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(
            start_year="1900",
            end_year="1950",
        )
    ])

    entry = load_region_manifest(path)[0]

    assert entry["start_year"] == 1900
    assert entry["end_year"] == 1950


def test_reversed_boundaries(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(
            start_year="1950",
            end_year="1900",
        )
    ])

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_duplicate_memberships(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(),
        make_entry(),
    ])

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_duplicate_memberships_different_status(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(review_status="pending"),
        make_entry(review_status="approved"),
    ])

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_multiple_region_memberships(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(region_wikidata_id="Q2"),
        make_entry(region_wikidata_id="Q3"),
    ])

    assert len(load_region_manifest(path)) == 2


def test_multiple_historical_periods(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(
            start_year="1900",
            end_year="1950",
        ),
        make_entry(
            start_year="1960",
            end_year="1980",
        ),
    ])

    assert len(load_region_manifest(path)) == 2


def test_multiple_membership_types(tmp_path):

    path = write_manifest(tmp_path, [
        make_entry(
            membership_type="cultural_region"
        ),
        make_entry(
            membership_type="musical_region"
        ),
    ])

    assert len(load_region_manifest(path)) == 2


def test_invalid_manifest_columns(tmp_path):

    path = write_manifest(
        tmp_path,
        [],
        fields=["invalid_column"],
    )

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_malformed_manifest_row(tmp_path):

    path = write_manifest(tmp_path, [])

    with path.open("a", encoding="utf-8") as handle:
        handle.write("Q1,Q2\n")

    with pytest.raises(ValueError):
        load_region_manifest(path)


def test_resolve_region_entities():

    cur = Mock()

    cur.fetchall.return_value = [
        ("Q1", 101),
        ("Q2", 102),
    ]

    identities = resolve_region_entities(
        cur,
        [make_entry()],
    )

    assert identities == {
        "Q1": 101,
        "Q2": 102,
    }

    cur.execute.assert_called_once()


def test_unresolved_region_entity():

    cur = Mock()

    cur.fetchall.return_value = [
        ("Q1", 101),
    ]

    with pytest.raises(
        ValueError,
        match="Q2",
    ):
        resolve_region_entities(
            cur,
            [make_entry()],
        )


def test_empty_identity_resolution():

    cur = Mock()

    assert resolve_region_entities(cur, []) == {}

    cur.execute.assert_not_called()


def test_empty_membership_persistence():

    cur = Mock()

    result = persist_region_memberships(
        cur,
        [],
    )

    assert result == {
        "manifest_entries": 0,
        "persisted_entries": 0,
        "preserved_review_decisions": 0,
    }

    cur.executemany.assert_not_called()


def test_membership_persistence():

    cur = Mock()

    cur.fetchall.return_value = [
        ("Q1", 101),
        ("Q2", 102),
    ]

    cur.rowcount = 1

    entry = make_entry(
        start_year=1900,
        end_year=1950,
    )

    result = persist_region_memberships(
        cur,
        [entry],
    )

    assert result == {
        "manifest_entries": 1,
        "persisted_entries": 1,
        "preserved_review_decisions": 0,
    }

    sql, values = cur.executemany.call_args.args

    assert values == [(
        101,
        102,
        "cultural_region",
        1900,
        1950,
        "pending",
        "Test regional membership.",
        "Test source",
        "https://example.com/source",
    )]


def test_preserved_review_decision():

    cur = Mock()

    cur.fetchall.return_value = [
        ("Q1", 101),
        ("Q2", 102),
    ]

    cur.rowcount = 0

    result = persist_region_memberships(
        cur,
        [make_entry(
            start_year=None,
            end_year=None,
        )],
    )

    assert result == {
        "manifest_entries": 1,
        "persisted_entries": 0,
        "preserved_review_decisions": 1,
    }