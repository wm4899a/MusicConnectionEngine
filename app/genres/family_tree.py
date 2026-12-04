"""Build bounded, source-based genre family trees."""


def build_family_tree(
    graph,
    genre_id,
    direction="children",
    max_depth=3,
    max_nodes=150,
):
    if direction not in {"parents", "children"}:
        raise ValueError("Invalid tree direction")

    if not 0 <= max_depth <= 5:
        raise ValueError("Invalid tree depth")

    if not 1 <= max_nodes <= 1000:
        raise ValueError("Invalid tree size")

    if graph.get_genre(genre_id) is None:
        return None

    remaining = max_nodes

    def visit(current_id, depth, ancestors):
        nonlocal remaining

        remaining -= 1
        genre = graph.get_genre(current_id)

        node = {
            "genre_id": current_id,
            "name": genre["name"],
            "children": [],
            "cycle": current_id in ancestors,
            "truncated": False,
        }

        if node["cycle"]:
            return node

        if direction == "children":
            edges = graph.get_incoming(current_id)
            endpoint = "source_genre_id"
        else:
            edges = graph.get_outgoing(current_id)
            endpoint = "target_genre_id"

        related = {
            edge[endpoint]
            for edge in edges
            if edge["relationship_type"] == "subgenre_of"
            and graph.get_genre(edge[endpoint]) is not None
        }

        related = sorted(
            related,
            key=lambda gid: (
                graph.get_genre(gid)["name"].casefold(),
                gid,
            ),
        )

        if depth >= max_depth:
            node["truncated"] = bool(related)
            return node

        for other_id in related:
            if remaining <= 0:
                node["truncated"] = True
                break

            node["children"].append(
                visit(
                    other_id,
                    depth + 1,
                    ancestors | {current_id},
                )
            )

        return node

    return visit(genre_id, 0, set())
