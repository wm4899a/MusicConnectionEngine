"""Regression tests for population-aware geographic exploration."""

import os
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs

import pytest

from app.main import app


class GeographyParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.map_population = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if attrs.get("id") == "geography-map":
            self.map_population = attrs.get("data-population")

        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])


@pytest.fixture
def client():
    with app.test_client() as client:
        yield client


requires_db = pytest.mark.skipif(
    os.getenv("MCE_RUN_DB_TESTS") != "1",
    reason="Requires live catalog database",
)


@pytest.mark.parametrize("route", [
    "/explore/geography",
    "/explore/geography/areas/1",
    "/api/geography/countries",
    "/api/geography/countries/US/artists",
])
def test_invalid_geographic_population(client, route):
    response = client.get(
        route + "?population=invalid"
    )
    assert response.status_code == 400


@requires_db
@pytest.mark.parametrize("population", [
    "album", "contributors", "all",
])
def test_world_map_population(client, population):
    response = client.get(
        f"/explore/geography?population={population}"
    )

    assert response.status_code == 200

    parser = GeographyParser()
    parser.feed(response.get_data(as_text=True))

    assert parser.map_population == population

    country_links = [
        parse_qs(urlsplit(link).query)
        for link in parser.links
        if urlsplit(link).path == "/explore/geography"
        and "country" in parse_qs(urlsplit(link).query)
    ]

    assert country_links
    assert all(
        link.get("population") == [population]
        for link in country_links
    )


@requires_db
@pytest.mark.parametrize("population", [
    "album", "contributors", "all",
])
def test_regional_population_navigation(client, population):
    response = client.get(
        f"/explore/geography?country=US&population={population}",
        follow_redirects=True,
    )

    assert response.status_code == 200

    parser = GeographyParser()
    parser.feed(response.get_data(as_text=True))

    regional_links = [
        parse_qs(urlsplit(link).query)
        for link in parser.links
        if urlsplit(link).path.startswith(
            "/explore/geography/areas/"
        )
        and "role" in parse_qs(urlsplit(link).query)
    ]

    assert regional_links
    assert all(
        link.get("population") == [population]
        for link in regional_links
    )


@requires_db
def test_legacy_geography_api_default(client):
    default = client.get("/api/geography/countries")
    explicit = client.get(
        "/api/geography/countries?population=all"
    )

    assert default.status_code == 200
    assert explicit.status_code == 200
    assert default.json == explicit.json


@requires_db
def test_default_atlas_population(client):
    response = client.get("/explore/geography")
    assert response.status_code == 200

    parser = GeographyParser()
    parser.feed(response.get_data(as_text=True))

    assert parser.map_population == "album"
