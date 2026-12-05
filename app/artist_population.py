"""Shared catalog population definitions.

Population membership describes stored catalog associations,
not an artist's professional identity or artistic importance.

SQL expressions expect the artists table to use alias `a`.
"""

DEFAULT_POPULATION = "album"

ALBUM_ASSOCIATED = """
EXISTS (
    SELECT 1
    FROM artist_albums aa
    WHERE aa.artist_id = a.artist_id
)
""".strip()

CREDIT_ASSOCIATED = """
EXISTS (
    SELECT 1
    FROM music_credits mc
    WHERE mc.artist_id = a.artist_id
)
""".strip()

POPULATION_LABELS = {
    "album": "Album-associated artists",
    "contributors": "Contributors",
    "all": "All identities",
}

_POPULATION_FILTERS = {
    "album": ALBUM_ASSOCIATED,
    "contributors": (
        f"NOT ({ALBUM_ASSOCIATED}) "
        f"AND ({CREDIT_ASSOCIATED})"
    ),
    "all": "TRUE",
}

POPULATION_CLASSIFICATION = f"""
CASE
    WHEN {ALBUM_ASSOCIATED}
        THEN 'Album-associated'
    WHEN {CREDIT_ASSOCIATED}
        THEN 'Contributor-only'
    ELSE 'Other identity'
END
""".strip()


def population_predicate(population):
    """Return a fixed SQL predicate for an allowed population."""
    if population not in _POPULATION_FILTERS:
        raise ValueError("Invalid artist population.")

    return _POPULATION_FILTERS[population]
