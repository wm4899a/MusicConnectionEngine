from app.artist_connections import find_artist_connections

def build_artist_graph(artist_name):
    """Construct a graph of documented musical relationships."""

    connections = find_artist_connections(artist_name)

    nodes = []
    edges = []

    seen_nodes = set()

    nodes.append({
        "id": artist_name,
        "label": artist_name,
        "type": "central_artist"
    })

    for source, relation, direction, target, mbid, imported in connections:

        if mbid not in seen_nodes:
            nodes.append({
                "id": mbid,
                "label": target,
                "type": "connected_artist",
                "imported": imported
            })

            seen_nodes.add(mbid)
              
        edges.append({
            "source": artist_name,
            "target": mbid,
            "relationship": relation,
            "direction": direction
        })

    return {
        "nodes": nodes,
        "edges": edges
    }