
from unittest.mock import patch

from app.graph_traversal import (
    find_connection_path,
    find_connection_details
)


def test_two_hop_connection():
    """Find a path through an intermediate artist."""

    relationships = {
        "Group A": [
            ("Group A", "member of band", "backward",
             "Artist B", "mbid-b", True)
        ],
        "Artist B": [
            ("Artist B", "member of band", "forward",
             "Group C", "mbid-c", True)
        ],
        "Group C": []
    }

    with patch(
        "app.graph_traversal.find_artist_connections",
        side_effect=lambda name: relationships.get(name, [])
    ):
        path = find_connection_path("Group A", "Group C")

    assert path == ["Group A", "Artist B", "Group C"]


def test_disconnected_artists():
    """Return None when no path can be found."""

    with patch(
        "app.graph_traversal.find_artist_connections",
        return_value=[]
    ):
        result = find_connection_path("Artist A", "Artist B")

    assert result is None


def test_cyclic_relationships():
    """Avoid revisiting artists in a cycle."""

    relationships = {
        "Artist A": [
            ("Artist A", "collaboration", "forward",
             "Artist B", "mbid-b", True)
        ],
        "Artist B": [
            ("Artist B", "collaboration", "forward",
             "Artist A", "mbid-a", True),
            ("Artist B", "collaboration", "forward",
             "Artist C", "mbid-c", True)
        ],
        "Artist C": []
    }

    with patch(
        "app.graph_traversal.find_artist_connections",
        side_effect=lambda name: relationships.get(name, [])
    ):
        result = find_connection_path("Artist A", "Artist C")

    assert result == ["Artist A", "Artist B", "Artist C"]


def test_relationship_metadata():
    """Verify relationships are preserved in the path."""

    relationships = [
        ("Artist A", "member of band", "forward",
         "Group B", "mbid-b", True)
    ]

    with patch(
        "app.graph_traversal.find_artist_connections",
        side_effect=lambda name: (
            relationships if name == "Artist A" else []
        )
    ):
        result = find_connection_details("Artist A", "Group B")

    assert result["hops"] == 1
    assert result["artists"] == ["Artist A", "Group B"]

    assert result["relationships"][0]["relationship"] == (
        "member of band"
    )


def test_external_artists_not_traversed():
    """External references must not be expanded."""

    relationships = [
        ("Artist A", "collaboration", "forward",
         "Artist B", "mbid-b", False)
    ]

    with patch(
        "app.graph_traversal.find_artist_connections",
        return_value=relationships
    ):
        result = find_connection_path("Artist A", "Artist B")

    assert result is None


def test_depth_limit():
    """A path beyond the permitted depth is not returned."""

    relationships = {
        "A": [("A", "collaboration", "forward", "B", "b", True)],
        "B": [("B", "collaboration", "forward", "C", "c", True)],
        "C": []
    }

    with patch(
        "app.graph_traversal.find_artist_connections",
        side_effect=lambda name: relationships.get(name, [])
    ):
        result = find_connection_details(
            "A", "C", max_depth=1
        )

    assert result is None
