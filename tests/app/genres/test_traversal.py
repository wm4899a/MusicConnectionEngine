import pytest

from app.genres.graph import GenreGraph
from app.genres.traversal import (
    traverse_hierarchy,
    get_ancestors,
    get_descendants,
    traverse_influences,
    get_influences,
    get_influenced_genres,
    find_genre_path,
    build_genre_network,
)


@pytest.fixture
def graph():
    genres = [
        {"genre_id": 1, "name": "jazz"},
        {"genre_id": 2, "name": "bebop"},
        {"genre_id": 3, "name": "hard bop"},
        {"genre_id": 4, "name": "soul jazz"},
        {"genre_id": 5, "name": "bossa nova"},
        {"genre_id": 6, "name": "isolated"},
        {"genre_id": 7, "name": "jazz subtype"},
    ]

    relationships = [
        (2, 1, "subgenre_of"),
        (3, 2, "subgenre_of"),
        (3, 1, "subgenre_of"),
        (4, 3, "subgenre_of"),
        (5, 1, "influenced_by"),
        (7, 2, "subgenre_of"),
    ]

    return GenreGraph(
        genres,
        [
            {
                "relationship_id": index,
                "source_genre_id": source,
                "target_genre_id": target,
                "relationship_type": kind,
            }
            for index, (source, target, kind)
            in enumerate(relationships, start=1)
        ]
    )


def test_direct_ancestors(graph):
    results = get_ancestors(graph, 3, max_depth=1)

    assert [
        (row["name"], row["depth"]) for row in results
    ] == [
        ("bebop", 1),
        ("jazz", 1),
    ]


def test_recursive_ancestors(graph):
    results = get_ancestors(graph, 4)

    assert [
        (row["name"], row["depth"]) for row in results
    ] == [
        ("hard bop", 1),
        ("bebop", 2),
        ("jazz", 2),
    ]


def test_direct_descendants(graph):
    results = get_descendants(graph, 1, max_depth=1)

    assert [row["genre_id"] for row in results] == [2, 3]


def test_recursive_descendants(graph):
    results = get_descendants(graph, 1)

    assert {
        row["genre_id"]: row["depth"]
        for row in results
    } == {
        2: 1,
        3: 1,
        4: 2,
        7: 2,
    }


def test_shortest_distance(graph):
    results = get_ancestors(graph, 3)

    distances = {
        row["genre_id"]: row["depth"]
        for row in results
    }

    assert distances[1] == 1


def test_no_duplicate_genres(graph):
    results = get_descendants(graph, 1)

    ids = [row["genre_id"] for row in results]

    assert len(ids) == len(set(ids))


def test_influence_excluded(graph):
    results = get_descendants(graph, 1)

    assert 5 not in [
        row["genre_id"] for row in results
    ]


def test_zero_depth(graph):
    assert get_ancestors(graph, 3, max_depth=0) == []
    assert get_descendants(graph, 1, max_depth=0) == []


def test_isolated_genre(graph):
    assert get_ancestors(graph, 6) == []
    assert get_descendants(graph, 6) == []


def test_unknown_genre(graph):
    assert get_ancestors(graph, 999) is None
    assert get_descendants(graph, 999) is None


def test_negative_depth(graph):
    with pytest.raises(ValueError, match="negative"):
        get_descendants(graph, 1, max_depth=-1)


def test_invalid_direction(graph):
    with pytest.raises(ValueError, match="direction"):
        traverse_hierarchy(graph, 1, "invalid")


def test_cycle_protection():
    genres = [
        {"genre_id": 1, "name": "a"},
        {"genre_id": 2, "name": "b"},
    ]

    relationships = [
        {
            "source_genre_id": 1,
            "target_genre_id": 2,
            "relationship_type": "subgenre_of",
        },
        {
            "source_genre_id": 2,
            "target_genre_id": 1,
            "relationship_type": "subgenre_of",
        },
    ]

    graph = GenreGraph(genres, relationships)

    results = get_ancestors(graph, 1)

    assert len(results) == 1
    assert results[0]["genre_id"] == 2
    assert results[0]["depth"] == 1

@pytest.fixture
def influence_graph():
    genres = [
        {"genre_id": 1, "name": "jazz"},
        {"genre_id": 2, "name": "bossa nova"},
        {"genre_id": 3, "name": "acid jazz"},
        {"genre_id": 4, "name": "funk"},
        {"genre_id": 5, "name": "bebop"},
        {"genre_id": 6, "name": "isolated"},
        {"genre_id": 7, "name": "example fusion"},
    ]

    relationships = [
        (2, 1, "influenced_by"),
        (3, 1, "influenced_by"),
        (3, 4, "influenced_by"),
        (5, 1, "subgenre_of"),
        (7, 3, "influenced_by"),
    ]

    return GenreGraph(
        genres,
        [
            {
                "relationship_id": index,
                "source_genre_id": source,
                "target_genre_id": target,
                "relationship_type": kind,
                "source_name": "Test source",
                "source_url": "https://example.com",
            }
            for index, (source, target, kind)
            in enumerate(relationships, start=1)
        ]
    )


def test_direct_influences(influence_graph):
    results = get_influences(influence_graph, 3)

    assert [
        row["name"] for row in results
    ] == ["funk", "jazz"]


def test_directly_influenced_genres(influence_graph):
    results = get_influenced_genres(influence_graph, 1)

    assert [
        row["name"] for row in results
    ] == ["acid jazz", "bossa nova"]


def test_recursive_influences(influence_graph):
    results = get_influences(
        influence_graph, 7, max_depth=None
    )

    assert {
        row["genre_id"]: row["depth"]
        for row in results
    } == {
        3: 1,
        1: 2,
        4: 2,
    }


def test_recursive_influenced_genres(influence_graph):
    results = get_influenced_genres(
        influence_graph, 1, max_depth=2
    )

    assert {
        row["genre_id"]: row["depth"]
        for row in results
    } == {
        2: 1,
        3: 1,
        7: 2,
    }


def test_default_influence_depth(influence_graph):
    results = get_influences(influence_graph, 7)

    assert len(results) == 1
    assert results[0]["genre_id"] == 3


def test_hierarchy_excluded_from_influences(influence_graph):
    results = get_influenced_genres(influence_graph, 1)

    assert 5 not in [
        row["genre_id"] for row in results
    ]


def test_influence_provenance(influence_graph):
    result = get_influences(influence_graph, 2)[0]

    relationship = result["relationship"]

    assert relationship["source_name"] == "Test source"
    assert relationship["source_url"] == "https://example.com"
    assert relationship["source_genre_id"] == 2
    assert relationship["target_genre_id"] == 1


def test_isolated_influences(influence_graph):
    assert get_influences(influence_graph, 6) == []
    assert get_influenced_genres(influence_graph, 6) == []


def test_unknown_influence_genre(influence_graph):
    assert get_influences(influence_graph, 999) is None
    assert get_influenced_genres(influence_graph, 999) is None


def test_zero_influence_depth(influence_graph):
    assert get_influences(
        influence_graph, 3, max_depth=0
    ) == []


def test_negative_influence_depth(influence_graph):
    with pytest.raises(ValueError, match="negative"):
        get_influences(
            influence_graph, 3, max_depth=-1
        )


def test_invalid_influence_direction(influence_graph):
    with pytest.raises(ValueError, match="direction"):
        traverse_influences(
            influence_graph, 1, "invalid"
        )


def test_influence_cycle_protection():
    genres = [
        {"genre_id": 1, "name": "a"},
        {"genre_id": 2, "name": "b"},
    ]

    relationships = [
        {
            "source_genre_id": 1,
            "target_genre_id": 2,
            "relationship_type": "influenced_by",
        },
        {
            "source_genre_id": 2,
            "target_genre_id": 1,
            "relationship_type": "influenced_by",
        },
    ]

    graph = GenreGraph(genres, relationships)

    results = get_influences(
        graph, 1, max_depth=None
    )

    assert len(results) == 1
    assert results[0]["genre_id"] == 2
    assert results[0]["depth"] == 1

def test_direct_genre_path(graph):
    result = find_genre_path(graph, 2, 1)

    assert result["hops"] == 1
    assert [
        genre["genre_id"] for genre in result["genres"]
    ] == [2, 1]


def test_reverse_genre_path(graph):
    result = find_genre_path(graph, 1, 2)

    assert result["hops"] == 1

    relationship = result["relationships"][0]

    assert relationship["source_genre_id"] == 2
    assert relationship["target_genre_id"] == 1
    assert relationship["traversal_direction"] == "reverse"
    assert relationship["from_genre_id"] == 1
    assert relationship["to_genre_id"] == 2


def test_shortest_genre_path(graph):
    result = find_genre_path(graph, 3, 1)

    assert result["hops"] == 1


def test_multihop_genre_path(graph):
    result = find_genre_path(graph, 4, 1)

    assert result["hops"] == 2

    assert [
        genre["genre_id"] for genre in result["genres"]
    ] == [4, 3, 1]


def test_mixed_relationship_path(graph):
    result = find_genre_path(graph, 3, 5)

    assert result["hops"] == 2

    assert [
        row["relationship_type"]
        for row in result["relationships"]
    ] == [
        "subgenre_of",
        "influenced_by",
    ]


def test_relationship_type_path_filter(graph):
    result = find_genre_path(
        graph,
        3,
        5,
        relationship_types={"subgenre_of"},
    )

    assert result is None


def test_influence_only_path(influence_graph):
    result = find_genre_path(
        influence_graph,
        7,
        1,
        relationship_types={"influenced_by"},
    )

    assert result["hops"] == 2

    assert [
        genre["genre_id"] for genre in result["genres"]
    ] == [7, 3, 1]


def test_path_provenance(influence_graph):
    result = find_genre_path(influence_graph, 2, 1)

    relationship = result["relationships"][0]

    assert relationship["source_name"] == "Test source"
    assert relationship["source_url"] == "https://example.com"
    assert relationship["traversal_direction"] == "forward"


def test_path_depth_limit(graph):
    assert find_genre_path(
        graph, 4, 1, max_depth=1
    ) is None

    assert find_genre_path(
        graph, 4, 1, max_depth=2
    )["hops"] == 2


def test_unlimited_path_depth(graph):
    result = find_genre_path(
        graph, 4, 1, max_depth=None
    )

    assert result["hops"] == 2


def test_same_genre_path(graph):
    result = find_genre_path(graph, 1, 1)

    assert result["hops"] == 0
    assert result["relationships"] == []
    assert len(result["genres"]) == 1


def test_isolated_genre_path(graph):
    assert find_genre_path(graph, 6, 1) is None


def test_unknown_genre_path(graph):
    assert find_genre_path(graph, 999, 1) is None
    assert find_genre_path(graph, 1, 999) is None


def test_negative_path_depth(graph):
    with pytest.raises(ValueError, match="negative"):
        find_genre_path(graph, 1, 2, max_depth=-1)


def test_zero_path_depth(graph):
    assert find_genre_path(
        graph, 1, 2, max_depth=0
    ) is None

    assert find_genre_path(
        graph, 1, 1, max_depth=0
    )["hops"] == 0


def test_empty_relationship_type_filter(graph):
    assert find_genre_path(
        graph, 1, 2, relationship_types=set()
    ) is None

def test_network_zero_depth(graph):
    result = build_genre_network(graph, 1, max_depth=0)

    assert result["node_count"] == 1
    assert result["edge_count"] == 0
    assert result["nodes"][0]["id"] == 1


def test_direct_network(graph):
    result = build_genre_network(graph, 1, max_depth=1)

    assert {
        node["id"] for node in result["nodes"]
    } == {1, 2, 3, 5}


def test_recursive_network(graph):
    result = build_genre_network(graph, 1, max_depth=2)

    assert {
        node["id"]: node["depth"]
        for node in result["nodes"]
    } == {
        1: 0,
        2: 1,
        3: 1,
        5: 1,
        4: 2,
        7: 2,
    }


def test_network_central_node(graph):
    result = build_genre_network(graph, 1)

    central = [
        node for node in result["nodes"]
        if node["type"] == "central_genre"
    ]

    assert len(central) == 1
    assert central[0]["id"] == 1
    assert central[0]["depth"] == 0


def test_network_unique_nodes(graph):
    result = build_genre_network(graph, 1, max_depth=5)

    ids = [
        node["id"] for node in result["nodes"]
    ]

    assert len(ids) == len(set(ids))


def test_network_valid_edge_endpoints(graph):
    result = build_genre_network(graph, 1, max_depth=2)

    ids = {
        node["id"] for node in result["nodes"]
    }

    assert all(
        edge["source"] in ids
        and edge["target"] in ids
        for edge in result["edges"]
    )


def test_network_preserves_edge_direction(graph):
    result = build_genre_network(graph, 1)

    assert any(
        edge["source"] == 2
        and edge["target"] == 1
        and edge["relationship_type"] == "subgenre_of"
        for edge in result["edges"]
    )


def test_network_preserves_cross_edges(graph):
    result = build_genre_network(graph, 1, max_depth=1)

    assert any(
        edge["source"] == 3
        and edge["target"] == 2
        for edge in result["edges"]
    )


def test_network_hierarchy_filter(graph):
    result = build_genre_network(
        graph,
        1,
        relationship_types={"subgenre_of"},
    )

    assert {
        node["id"] for node in result["nodes"]
    } == {1, 2, 3}

    assert all(
        edge["relationship_type"] == "subgenre_of"
        for edge in result["edges"]
    )


def test_network_influence_filter(graph):
    result = build_genre_network(
        graph,
        1,
        relationship_types={"influenced_by"},
    )

    assert result["node_count"] == 2
    assert result["edge_count"] == 1


def test_network_empty_filter(graph):
    result = build_genre_network(
        graph,
        1,
        relationship_types=set(),
    )

    assert result["node_count"] == 1
    assert result["edge_count"] == 0


def test_network_provenance(influence_graph):
    result = build_genre_network(
        influence_graph,
        2,
    )

    edge = result["edges"][0]

    assert edge["source_name"] == "Test source"
    assert edge["source_url"] == "https://example.com"


def test_network_isolated_genre(graph):
    result = build_genre_network(graph, 6, max_depth=5)

    assert result["node_count"] == 1
    assert result["edge_count"] == 0


def test_network_unknown_genre(graph):
    assert build_genre_network(graph, 999) is None


def test_network_negative_depth(graph):
    with pytest.raises(ValueError, match="negative"):
        build_genre_network(graph, 1, max_depth=-1)


def test_network_counts(graph):
    result = build_genre_network(graph, 1, max_depth=3)

    assert result["node_count"] == len(result["nodes"])
    assert result["edge_count"] == len(result["edges"])