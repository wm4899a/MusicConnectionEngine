from unittest.mock import patch

from app.graph_builder import build_artist_graph

def test_duplicate_artist_nodes():
    """Ensure duplicate relationships do not create duplicate nodes."""

    mock_connections = [
        ("Brian Eno", "collaboration", "forward",
         "Roxy Music", "mbid-123", False),

        ("Brian Eno", "member of band", "forward",
         "Roxy Music", "mbid-123", False)
    ]

    with patch(
        "app.graph_builder.find_artist_connections",
        return_value=mock_connections
    ):
        graph = build_artist_graph("Brian Eno")

    assert len(graph["nodes"]) == 2
    assert len(graph["edges"]) == 2

    assert graph["nodes"][1]["label"] == "Roxy Music"