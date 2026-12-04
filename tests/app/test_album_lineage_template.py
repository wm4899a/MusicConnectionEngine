"""Verify musical lineage presentation."""

import pytest

from flask import render_template
from app.main import app


@pytest.mark.parametrize("kind", ["recording", "work"])
def test_lineage_entity_links(kind):
    edge = {
        "entity_type": kind,
        "entity0_mbid": "source-id",
        "entity1_mbid": "target-id",
        "title0": "Source title",
        "title1": "Target title",
        "relationship_type": "arrangement",
        "source_relationship_id": 123,
        "entity0_on_album": True,
        "entity1_on_album": False,
    }

    with app.test_request_context():
        html = render_template(
            "partials/album_lineage.html",
            lineage=[edge],
        )

    assert f"https://musicbrainz.org/{kind}/source-id" in html
    assert f"https://musicbrainz.org/{kind}/target-id" in html

    assert "Source title" in html
    assert "Target title" in html
    assert "Relationship 123" in html
    assert html.count("Associated with this album") == 1

    other = "work" if kind == "recording" else "recording"

    assert f"https://musicbrainz.org/{other}/source-id" not in html


def test_empty_lineage():
    with app.test_request_context():
        html = render_template(
            "partials/album_lineage.html",
            lineage=[],
        )

    assert "Recording connections" in html
    assert "Composition connections" in html
    assert "No documented recording relationships" in html
    assert "No documented work relationships" in html
    assert "https://musicbrainz.org/" not in html


def test_lineage_relationship_filters():
    edges = [
        {
            "entity_type": "recording",
            "relationship_type": relationship,
            "entity0_mbid": "source-id",
            "entity1_mbid": "target-id",
            "title0": "Source recording",
            "title1": "Target recording",
            "source_relationship_id": index,
            "entity0_on_album": True,
            "entity1_on_album": False,
        }
        for index, relationship in enumerate(
            ["samples material", "remix", "remix"], 1
        )
    ]

    with app.test_request_context():
        html = render_template(
            "partials/album_lineage.html",
            lineage=edges,
        )

    assert html.count("data-lineage-filter") == 2
    assert 'value="samples material"' in html
    assert 'value="remix"' in html
    assert html.count('data-lineage-type="remix"') == 2
    assert "data-lineage-select-all" in html
    assert "data-lineage-clear" in html
    assert "js/album_lineage.js" in html
