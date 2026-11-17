import pandas as pd
from database.connection import get_connection

def load_album_genres():
    query = """
        SELECT
            a.album_id,
            a.title,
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

def build_hierarchical_genre_matrix(genre_matrix, relationships, parent_weight=0.5):
    hierarchical_matrix = genre_matrix.astype(float).copy()

    for _, relationship in relationships.iterrows():
        subgenre = relationship["subgenre"]
        parent = relationship["parent_genre"]

        if subgenre not in hierarchical_matrix.columns:
            continue

        if parent not in hierarchical_matrix.columns:
            hierarchical_matrix[parent] = 0.0

        has_subgenre = hierarchical_matrix[subgenre] > 0

        hierarchical_matrix.loc[has_subgenre, parent] = (
            hierarchical_matrix.loc[has_subgenre, parent]
            .clip(lower=parent_weight)
        )

    return hierarchical_matrix