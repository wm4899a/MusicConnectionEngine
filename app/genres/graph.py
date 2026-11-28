"""In-memory representation of the genre knowledge graph."""

from collections import defaultdict

from app.genres.repository import (
    load_genres,
    load_relationships,
)


class GenreGraph:
    """Represent genres and their directed relationships."""

    def __init__(self, genres, relationships):
        self.genres = {
            genre["genre_id"]: genre
            for genre in genres
        }

        self.name_index = {
            genre["name"].strip().casefold(): genre_id
            for genre_id, genre in self.genres.items()
        }

        self.outgoing = defaultdict(list)
        self.incoming = defaultdict(list)
        self.relationships = []

        for relationship in relationships:
            source = relationship["source_genre_id"]
            target = relationship["target_genre_id"]

            if source not in self.genres or target not in self.genres:
                raise ValueError(
                    f"Relationship references an unknown genre: "
                    f"{source} -> {target}"
                )

            self.relationships.append(relationship)
            self.outgoing[source].append(relationship)
            self.incoming[target].append(relationship)

    def get_genre(self, genre_id):
        """Retrieve a genre by its database identifier."""
        return self.genres.get(genre_id)

    def find_genre(self, name):
        """Retrieve a genre by its case-insensitive name."""
        genre_id = self.name_index.get(name.strip().casefold())

        return self.get_genre(genre_id)

    def get_outgoing(self, genre_id, relationship_type=None):
        """Retrieve outgoing relationships, optionally filtered by type."""
        return [
            relationship
            for relationship in self.outgoing.get(genre_id, [])
            if relationship_type is None
            or relationship["relationship_type"] == relationship_type
        ]

    def get_incoming(self, genre_id, relationship_type=None):
        """Retrieve incoming relationships, optionally filtered by type."""
        return [
            relationship
            for relationship in self.incoming.get(genre_id, [])
            if relationship_type is None
            or relationship["relationship_type"] == relationship_type
        ]


def load_genre_graph():
    """Construct the genre graph using PostgreSQL records."""
    return GenreGraph(
        genres=load_genres(),
        relationships=load_relationships(),
    )