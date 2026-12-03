"""Verify consistent navigation between musical perspectives."""

import pytest
from flask import render_template
from html.parser import HTMLParser

from app.main import app


class NavigationParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "a" and "data-perspective" in attrs:
            self.links[attrs["data-perspective"]] = attrs


@pytest.mark.parametrize("page_type,active", [
    ("atlas", "time"),
    ("geography", "geography"),
    ("area", "geography"),
    ("history", "history"),
    ("genres", "evolution"),
    ("genre", "evolution"),
    ("network", "people"),
    ("compare", "people"),
])
def test_atlas_perspectives(page_type, active):
    with app.test_request_context():
        html = render_template(
            "partials/atlas_navigation.html",
            page_type=page_type,
            start=1960,
            end=1969,
        )

    parser = NavigationParser()
    parser.feed(html)

    assert set(parser.links) == {
        "time", "geography", "history",
        "evolution", "people",
    }

    selected = [
        key for key, attrs in parser.links.items()
        if attrs.get("aria-current") == "true"
    ]

    assert selected == [active]

    assert parser.links["geography"]["href"] == "/explore/geography"
    assert parser.links["evolution"]["href"] == "/explore/genres"
    assert parser.links["people"]["href"] == "/explore/networks"

    if page_type == "atlas":
        assert "start=1960" in parser.links["time"]["href"]
        assert "end=1969" in parser.links["time"]["href"]


def test_dedicated_history_page():
    with app.test_client() as client:
        response = client.get("/explore/history")

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    assert "Music through history" in html
    assert 'aria-label="Atlas perspectives"' in html
    assert 'class="sidebar shop-sidebar"' in html
    assert 'id="history-search-form"' in html
    assert 'id="history-comparison-form"' in html
    assert "history_page.js" in html

    parser = NavigationParser()
    parser.feed(html)

    assert parser.links["history"]["href"] == "/explore/history"
    assert parser.links["history"]["aria-current"] == "true"


def test_history_artist_prefill():
    with app.test_client() as client:
        response = client.get(
            "/explore/history?artist=Nina+Simone"
        )

    assert response.status_code == 200
    assert b'value="Nina Simone"' in response.data


def test_invalid_history_artist():
    with app.test_client() as client:
        response = client.get(
            "/explore/history?artist=" + "x" * 256
        )

    assert response.status_code == 400


@pytest.mark.parametrize("route", [
    "/connections",
    "/explore/history",
    "/explore/lab",
])
def test_consistent_website_branding(route):
    with app.test_client() as client:
        response = client.get(route)

    assert response.status_code == 200
    assert b"Music<br>Connection<br>Engine" in response.data
    assert b"A record of the world." in response.data
    assert b">MCE<" not in response.data


def test_legacy_sidebar_preserves_controls():
    with app.test_client() as client:
        response = client.get("/connections")

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    assert 'class="sidebar shop-sidebar"' in html
    assert 'class="shop-mark"' in html

    for control in [
        "network-mode",
        "path-mode",
        "geography-mode",
        "history-mode",
    ]:
        assert f'id="{control}"' in html
