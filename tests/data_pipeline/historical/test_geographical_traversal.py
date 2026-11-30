import pytest

from data_pipeline.historical.geography import (
    build_geographical_adjacency,
    combine_geographical_validity,
    traverse_geographical_hierarchy,
)


def make_relationship(
    source=1,
    target=2,
    relationship_type="administrative_location",
    rank="normal",
    qualifiers=None,
):
    return {
        "source_entity_id": source,
        "target_entity_id": target,
        "relationship_type": relationship_type,
        "statement_rank": rank,
        "qualifiers": qualifiers or {},
        "source_name": "Wikidata",
        "wikidata_statement_id": f"Q{source}$test-{target}",
        "source_references": [],
    }


def make_time(year):
    return {
        "snaktype": "value",
        "datatype": "time",
        "datavalue": {
            "type": "time",
            "value": {
                "time": f"+{year:04d}-00-00T00:00:00Z",
                "precision": 9,
                "calendarmodel": (
                    "http://www.wikidata.org/entity/Q1985727"
                ),
                "before": 0,
                "after": 0,
            },
        },
    }


def make_period(start=1900, end=1950):
    return {
        "P580": [make_time(start)],
        "P582": [make_time(end)],
    }


def traverse(relationships, **kwargs):
    adjacency = build_geographical_adjacency(
        relationships
    )

    return traverse_geographical_hierarchy(
        1,
        adjacency,
        **kwargs,
    )


@pytest.mark.parametrize(
    "relationship_type",
    ["administrative_location", "country"],
)
def test_supported_relationships(relationship_type):

    relationship = make_relationship(
        relationship_type=relationship_type,
    )

    adjacency = build_geographical_adjacency(
        [relationship]
    )

    assert adjacency == {1: [relationship]}


@pytest.mark.parametrize(
    "relationship_type",
    [
        "continent",
        "part_of",
        "location",
        "country_of_origin",
        "influenced_by",
    ],
)
def test_unsupported_relationships(relationship_type):

    assert build_geographical_adjacency([
        make_relationship(
            relationship_type=relationship_type
        )
    ]) == {}


def test_self_relationship_excluded():

    assert build_geographical_adjacency([
        make_relationship(source=1, target=1)
    ]) == {}


def test_deprecated_relationship_excluded():

    assert build_geographical_adjacency([
        make_relationship(rank="deprecated")
    ]) == {}


def test_preferred_relationship_preserved():

    relationship = make_relationship(rank="preferred")

    assert build_geographical_adjacency(
        [relationship]
    ) == {1: [relationship]}


@pytest.mark.parametrize(
    "statuses,expected",
    [
        (["valid"], "valid"),
        (["undated"], "undated"),
        (["uncertain"], "uncertain"),
        (["invalid"], "invalid"),
        (["valid", "valid"], "valid"),
        (["undated", "undated"], "undated"),
        (["valid", "undated"], "uncertain"),
        (["valid", "uncertain"], "uncertain"),
        (["invalid", "valid"], "invalid"),
        (["invalid", "uncertain"], "invalid"),
    ],
)
def test_combined_path_validity(statuses, expected):

    assert combine_geographical_validity(
        statuses
    ) == expected


@pytest.mark.parametrize(
    "statuses",
    [[], ["unknown"], ["valid", "unknown"]],
)
def test_invalid_path_statuses(statuses):

    with pytest.raises(ValueError):
        combine_geographical_validity(statuses)


def test_empty_graph():

    assert traverse([]) == {
        "paths": [],
        "truncated": False,
    }


def test_direct_geographical_path():

    result = traverse([make_relationship()])

    path = result["paths"][0]

    assert path["source_entity_id"] == 1
    assert path["target_entity_id"] == 2
    assert path["entity_path"] == [1, 2]
    assert path["depth"] == 1
    assert path["validity"] == "undated"


def test_multilevel_geographical_path():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(2, 3),
        make_relationship(3, 4),
    ])

    assert [
        path["entity_path"]
        for path in result["paths"]
    ] == [
        [1, 2],
        [1, 2, 3],
        [1, 2, 3, 4],
    ]


def test_multiple_geographical_parents():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(1, 3),
    ])

    assert {
        path["target_entity_id"]
        for path in result["paths"]
    } == {2, 3}


def test_multiple_paths_to_same_destination():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(1, 3),
        make_relationship(2, 4),
        make_relationship(3, 4),
    ])

    paths = [
        path["entity_path"]
        for path in result["paths"]
        if path["target_entity_id"] == 4
    ]

    assert paths == [
        [1, 2, 4],
        [1, 3, 4],
    ]


def test_cycle_prevention():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(2, 3),
        make_relationship(3, 1),
    ])

    assert len(result["paths"]) == 2

    for path in result["paths"]:
        identities = path["entity_path"]
        assert len(identities) == len(set(identities))


def test_country_relationship_is_terminal():

    result = traverse([
        make_relationship(1, 2, "country"),
        make_relationship(2, 3),
    ])

    assert [
        path["entity_path"]
        for path in result["paths"]
    ] == [[1, 2]]


def test_partial_entity_relationship_excluded():

    result = traverse([
        make_relationship(
            qualifiers={"P518": [{"snaktype": "value"}]}
        )
    ])

    assert result["paths"] == []


def test_historically_valid_relationship():

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ], year=1925)

    assert result["paths"][0]["validity"] == "valid"


@pytest.mark.parametrize("year", [1899, 1951])
def test_historically_invalid_relationship_excluded(year):

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ], year=year)

    assert result["paths"] == []


def test_uncertain_boundary_relationship():

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ], year=1900)

    assert result["paths"][0]["validity"] == "uncertain"


def test_undated_relationship_excluded_in_strict_mode():

    result = traverse([
        make_relationship()
    ], year=1925, include_uncertain=False)

    assert result["paths"] == []


def test_valid_relationship_in_strict_mode():

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ], year=1925, include_uncertain=False)

    assert len(result["paths"]) == 1


def test_uncertain_relationship_excluded_in_strict_mode():

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ], year=1900, include_uncertain=False)

    assert result["paths"] == []


def test_temporal_relationship_without_requested_year():

    result = traverse([
        make_relationship(
            qualifiers=make_period()
        )
    ])

    assert result["paths"][0]["validity"] == "uncertain"


def test_mixed_path_validity():

    result = traverse([
        make_relationship(
            1, 2,
            qualifiers=make_period(),
        ),
        make_relationship(2, 3),
    ], year=1925)

    path = result["paths"][-1]

    assert path["relationship_validities"] == [
        "valid",
        "undated",
    ]

    assert path["validity"] == "uncertain"


def test_invalid_intermediate_relationship_blocks_path():

    result = traverse([
        make_relationship(
            1, 2,
            qualifiers=make_period(),
        ),
        make_relationship(
            2, 3,
            qualifiers=make_period(1960, 1980),
        ),
        make_relationship(3, 4),
    ], year=1925)

    assert len(result["paths"]) == 1
    assert result["paths"][0]["target_entity_id"] == 2


def test_original_relationship_evidence_preserved():

    relationship = make_relationship()

    result = traverse([relationship])

    assert result["paths"][0]["relationships"] == [
        relationship
    ]


def test_requested_year_preserved():

    result = traverse([
        make_relationship()
    ], year=1925)

    assert result["paths"][0]["year"] == 1925


def test_depth_limit():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(2, 3),
        make_relationship(3, 4),
    ], max_depth=2)

    assert len(result["paths"]) == 2
    assert result["paths"][-1]["depth"] == 2


def test_zero_depth():

    result = traverse([
        make_relationship()
    ], max_depth=0)

    assert result["paths"] == []


def test_path_limit():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(1, 3),
        make_relationship(1, 4),
    ], max_paths=2)

    assert len(result["paths"]) == 2
    assert result["truncated"] is True


def test_exact_path_limit_not_truncated():

    result = traverse([
        make_relationship(1, 2),
        make_relationship(1, 3),
    ], max_paths=2)

    assert len(result["paths"]) == 2
    assert result["truncated"] is False


@pytest.mark.parametrize(
    "depth",
    [-1, 11, None, True, 2.5],
)
def test_invalid_depth(depth):

    with pytest.raises(ValueError):
        traverse([], max_depth=depth)


@pytest.mark.parametrize(
    "limit",
    [0, -1, None, True, 2.5],
)
def test_invalid_path_limit(limit):

    with pytest.raises(ValueError):
        traverse([], max_paths=limit)


@pytest.mark.parametrize(
    "year",
    [0, -1900, True, "1925", 1925.5],
)
def test_invalid_year(year):

    with pytest.raises(ValueError):
        traverse([], year=year)

from data_pipeline.historical.geography import (
    filter_geographical_relationships,
    load_geographical_entity_ids,
)


@pytest.mark.parametrize(
    "eligible,expected_count",
    [
        ({1, 2}, 1),
        ({1}, 0),
        ({2}, 0),
        (set(), 0),
        ({1, 2, 3}, 1),
    ],
)
def test_geographical_endpoint_eligibility(
    eligible,
    expected_count,
):
    relationships = [
        make_relationship(1, 2)
    ]

    result = filter_geographical_relationships(
        relationships,
        eligible,
    )

    assert len(result) == expected_count


@pytest.mark.parametrize(
    "relationship_type",
    [
        "continent",
        "part_of",
        "location",
        "influenced_by",
        "country_of_origin",
    ],
)
def test_geographical_filter_relationship_types(
    relationship_type,
):
    relationships = [
        make_relationship(
            relationship_type=relationship_type
        )
    ]

    assert filter_geographical_relationships(
        relationships,
        {1, 2},
    ) == []


def test_geographical_filter_preserves_evidence():

    relationship = make_relationship(
        qualifiers=make_period()
    )

    assert filter_geographical_relationships(
        [relationship],
        {1, 2},
    ) == [relationship]


def test_geographical_filter_blocks_nonplace_bridge():

    relationships = [
        make_relationship(1, 2),
        make_relationship(2, 3),
    ]

    filtered = filter_geographical_relationships(
        relationships,
        {1, 3},
    )

    adjacency = build_geographical_adjacency(
        filtered
    )

    result = traverse_geographical_hierarchy(
        1,
        adjacency,
    )

    assert result["paths"] == []


def test_load_geographical_entity_ids():

    from unittest.mock import Mock

    cur = Mock()

    cur.fetchall.return_value = [
        (1,),
        (2,),
        (3,),
    ]

    assert load_geographical_entity_ids(cur) == {
        1, 2, 3
    }

    cur.execute.assert_called_once()