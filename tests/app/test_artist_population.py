"""Verify mutually exclusive catalog population rules."""

import sqlite3

import pytest

from app.artist_population import (
    DEFAULT_POPULATION,
    POPULATION_CLASSIFICATION,
    population_predicate,
)


@pytest.fixture
def catalog():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE artists (artist_id INTEGER PRIMARY KEY);
            CREATE TABLE artist_albums (artist_id INTEGER);
            CREATE TABLE music_credits (artist_id INTEGER);

            INSERT INTO artists VALUES (1), (2), (3), (4);
            INSERT INTO artist_albums VALUES (1), (2);
            INSERT INTO music_credits VALUES (2), (3), (3);
        """)

        yield db


@pytest.mark.parametrize(
    "population, expected",
    [
        ("album", [1, 2]),
        ("contributors", [3]),
        ("all", [1, 2, 3, 4]),
    ],
)
def test_population_membership(catalog, population, expected):
    predicate = population_predicate(population)

    rows = catalog.execute(
        f"SELECT a.artist_id FROM artists a "
        f"WHERE {predicate} ORDER BY a.artist_id"
    ).fetchall()

    assert [row[0] for row in rows] == expected


def test_population_classification(catalog):
    rows = catalog.execute(
        f"SELECT a.artist_id, {POPULATION_CLASSIFICATION} "
        "FROM artists a ORDER BY a.artist_id"
    ).fetchall()

    assert rows == [
        (1, "Album-associated"),
        (2, "Album-associated"),
        (3, "Contributor-only"),
        (4, "Other identity"),
    ]


def test_default_population():
    assert DEFAULT_POPULATION == "album"


@pytest.mark.parametrize(
    "value",
    ["", "unknown", "all; DROP TABLE artists"],
)
def test_invalid_population(value):
    with pytest.raises(ValueError):
        population_predicate(value)
