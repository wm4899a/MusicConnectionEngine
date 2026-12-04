from app.genres.family_tree import build_family_tree


class FakeGraph:
    def __init__(self):
        self.genres = {
            i: {"genre_id": i, "name": f"Genre {i}"}
            for i in range(1, 6)
        }

        self.edges = [
            self.edge(2, 1),
            self.edge(3, 1),
            self.edge(4, 2),
            self.edge(4, 3),
            self.edge(5, 1, "influenced_by"),
        ]

    @staticmethod
    def edge(source, target, kind="subgenre_of"):
        return {
            "source_genre_id": source,
            "target_genre_id": target,
            "relationship_type": kind,
        }

    def get_genre(self, genre_id):
        return self.genres.get(genre_id)

    def get_incoming(self, genre_id):
        return [
            e for e in self.edges
            if e["target_genre_id"] == genre_id
        ]

    def get_outgoing(self, genre_id):
        return [
            e for e in self.edges
            if e["source_genre_id"] == genre_id
        ]


def test_subgenre_tree():
    tree = build_family_tree(FakeGraph(), 1)

    assert [
        node["genre_id"]
        for node in tree["children"]
    ] == [2, 3]


def test_multiple_parent_branches_preserved():
    tree = build_family_tree(FakeGraph(), 1)

    assert all(
        node["children"][0]["genre_id"] == 4
        for node in tree["children"]
    )


def test_parent_tree():
    tree = build_family_tree(
        FakeGraph(), 4, direction="parents"
    )

    assert [
        node["genre_id"]
        for node in tree["children"]
    ] == [2, 3]


def test_cycle_protection():
    graph = FakeGraph()
    graph.edges.append(graph.edge(1, 4))

    tree = build_family_tree(graph, 1)

    cycle = (
        tree["children"][0]
        ["children"][0]
        ["children"][0]
    )

    assert cycle["genre_id"] == 1
    assert cycle["cycle"] is True
    assert cycle["children"] == []


def test_depth_limit():
    tree = build_family_tree(
        FakeGraph(), 1, max_depth=1
    )

    assert tree["children"][0]["truncated"] is True
    assert tree["children"][0]["children"] == []


def test_node_limit():
    tree = build_family_tree(
        FakeGraph(), 1, max_nodes=1
    )

    assert tree["children"] == []
    assert tree["truncated"] is True


def test_unknown_genre():
    assert build_family_tree(FakeGraph(), 999) is None
