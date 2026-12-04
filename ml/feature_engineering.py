import pandas as pd
from database.connection import get_connection
from collections import defaultdict, deque
import numpy as np

def load_album_genres():
    query = """
        SELECT
            a.album_id,
            a.title,
            a.musicbrainz_id,
            g.genre_id,
            g.name AS genre_name,
            ag.vote_count
        FROM albums a
        JOIN album_genres ag
            ON a.album_id = ag.album_id
        JOIN genres g
            ON ag.genre_id = g.genre_id
        ORDER BY a.album_id, g.name;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            columns = [desc.name for desc in cur.description]

    return pd.DataFrame(rows, columns=columns)

def build_genre_matrix(df):
    genre_matrix = pd.crosstab(
        df["album_id"],
        df["genre_name"]
    )

    genre_matrix = (genre_matrix > 0).astype(int)

    return genre_matrix

def load_genre_relationships():
    query = """
        SELECT
            child.name AS subgenre,
            parent.name AS parent_genre
        FROM genre_relationships gr
        JOIN genres child
            ON gr.source_genre_id = child.genre_id
        JOIN genres parent
            ON gr.target_genre_id = parent.genre_id
        WHERE gr.relationship_type = 'subgenre_of';
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            columns = [desc.name for desc in cur.description]

    return pd.DataFrame(rows, columns=columns)

def load_genre_influences():
    query = """
        SELECT
            source.name AS source_genre,
            target.name AS influenced_by
        FROM genre_relationships gr
        JOIN genres source
            ON gr.source_genre_id = source.genre_id
        JOIN genres target
            ON gr.target_genre_id = target.genre_id
        WHERE gr.relationship_type = 'influenced_by';
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            columns = [desc.name for desc in cur.description]

    return pd.DataFrame(rows, columns=columns)

def build_hierarchical_genre_matrix(
    genre_matrix,
    relationships,
    parent_weight=0.5
):
    if not 0 < parent_weight <= 1:
        raise ValueError("parent_weight must be in (0, 1].")

    hierarchical_matrix = genre_matrix.astype(float).copy()

    parents = defaultdict(set)

    for row in relationships.itertuples(index=False):
        parents[row.subgenre].add(row.parent_genre)

    for genre in genre_matrix.columns:
        has_genre = genre_matrix[genre] > 0

        if not has_genre.any():
            continue

        visited = {genre}
        queue = deque([(genre, 0)])

        while queue:
            current, depth = queue.popleft()

            for parent in sorted(parents[current]):
                if parent in visited:
                    continue

                visited.add(parent)

                distance = depth + 1
                weight = parent_weight ** distance

                if parent not in hierarchical_matrix.columns:
                    hierarchical_matrix[parent] = 0.0

                hierarchical_matrix.loc[has_genre, parent] = (
                    hierarchical_matrix.loc[has_genre, parent]
                    .clip(lower=weight)
                )

                queue.append((parent, distance))

    return hierarchical_matrix.sort_index(axis=1)

def build_influenced_genre_matrix(
    genre_matrix,
    influences,
    influence_weight=0.25
):
    if not 0 < influence_weight <= 1:
        raise ValueError("influence_weight must be in (0, 1].")

    influenced_matrix = genre_matrix.astype(float).copy()

    for row in influences.itertuples(index=False):
        source = row.source_genre
        target = row.influenced_by

        if source not in genre_matrix.columns:
            continue

        has_source = genre_matrix[source] > 0

        if not has_source.any():
            continue

        if target not in influenced_matrix.columns:
            influenced_matrix[target] = 0.0

        influenced_matrix.loc[has_source, target] = (
            influenced_matrix.loc[has_source, target]
            .clip(lower=influence_weight)
        )

    return influenced_matrix.sort_index(axis=1)

def build_combined_genre_matrix(
    genre_matrix,
    relationships,
    influences,
    parent_weight=0.5,
    influence_weight=0.25
):
    hierarchical = build_hierarchical_genre_matrix(
        genre_matrix,
        relationships,
        parent_weight=parent_weight,
    )

    influenced = build_influenced_genre_matrix(
        genre_matrix,
        influences,
        influence_weight=influence_weight,
    )

    combined = hierarchical.combine(
        influenced,
        lambda left, right: left.combine(right, max),
        fill_value=0.0,
    )

    return combined.sort_index(axis=1)

def apply_genre_specificity_weights(
    genre_matrix,
    strength=0.5,
):
    """Weight genre features according to their album frequency."""

    if not 0 <= strength <= 1:
        raise ValueError("strength must be between 0 and 1.")

    total_albums = len(genre_matrix)

    frequency = (genre_matrix > 0).sum(axis=0)

    idf = np.log(
        (total_albums + 1) / (frequency + 1)
    ) + 1

    weights = idf ** strength

    return genre_matrix.astype(float).mul(
        weights,
        axis=1,
    )
