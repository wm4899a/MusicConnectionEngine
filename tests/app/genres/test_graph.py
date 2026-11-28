import pytest

from app.genres.graph import GenreGraph


@pytest.fixture
def graph():
    genres = [
        {"genre_id": 1, "name": "jazz"},
        {"genre_id": 2, "name": "bebop"},
        {"genre_id": 3, "name": "hard bop"},
        {"genre_id": 4, "name": "bossa nova"},
        {"genre_id": 5, "name": "isolated genre"},
    ]

    relationships = [
        {
            "relationship_id": 1,
            "source_genre_id": 2,
            "target_genre_id": 1,
            "relationship_type": "subgenre_of",
        },
        {
            "relationship_id": 2,
            "source_genre_id": 3,
            "target_genre_id": 2,
            "relationship_type": "subgenre_of",
        },
        {
            "relationship_id": 3,
            "source_genre_id": 4,
            "target_genre_id": 1,
            "relationship_type": "influenced_by",
            "source_name": "Wikidata",
            "source_url": "https://example.com",
        },
    ]

    return GenreGraph(genres, relationships)


def test_graph_construction(graph):
    assert len(graph.genres) == 5
    assert len(graph.relationships) == 3


def test_get_genre(graph):
    assert graph.get_genre(1)["name"] == "jazz"


def test_case_insensitive_lookup(graph):
    assert graph.find_genre("  JAZZ  ")["genre_id"] == 1


def test_unknown_genre(graph):
    assert graph.get_genre(999) is None
    assert graph.find_genre("unknown") is None


def test_outgoing_relationships(graph):
    relationships = graph.get_outgoing(2)

    assert len(relationships) == 1
    assert relationships[0]["target_genre_id"] == 1


def test_incoming_relationships(graph):
    relationships = graph.get_incoming(1)

    assert len(relationships) == 2


def test_relationship_type_filter(graph):
    subgenres = graph.get_incoming(1, "subgenre_of")
    influences = graph.get_incoming(1, "influenced_by")

    assert len(subgenres) == 1
    assert subgenres[0]["source_genre_id"] == 2

    assert len(influences) == 1
    assert influences[0]["source_genre_id"] == 4


def test_provenance_preserved(graph):
    relationship = graph.get_outgoing(4)[0]

    assert relationship["source_name"] == "Wikidata"
    assert relationship["source_url"] == "https://example.com"


def test_isolated_genre(graph):
    assert graph.get_genre(5) is not None
    assert graph.get_outgoing(5) == []
    assert graph.get_incoming(5) == []


def test_empty_graph():
    graph = GenreGraph([], [])

    assert graph.genres == {}
    assert graph.relationships == []


def test_invalid_relationship():
    genres = [
        {"genre_id": 1, "name": "jazz"},
    ]

    relationships = [
        {
            "source_genre_id": 1,
            "target_genre_id": 999,
            "relationship_type": "subgenre_of",
        },
    ]

    with pytest.raises(ValueError, match="unknown genre"):
        GenreGraph(genres, relationships)