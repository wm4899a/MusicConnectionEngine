from flask import render_template
from app.main import app


def render_context(artists):
    with app.test_request_context():
        return render_template(
            "partials/album_release_context.html",
            album={"artists": artists},
        )


def test_release_after_death_indicator():
    html = render_context([
        {
            "artist_id": 1,
            "name": "Artist A",
            "release_timing": "after_death",
            "death_date_raw": "1999",
        },
        {
            "artist_id": 2,
            "name": "Artist B",
            "release_timing": "unknown",
            "death_date_raw": None,
        },
    ])

    assert "Released after the death of" in html
    assert "Artist A" in html
    assert "1999" in html
    assert "Artist B" not in html
    assert "MusicBrainz" in html
    assert "/explore/artists/1" in html


def test_unknown_timing_does_not_display_indicator():
    html = render_context([
        {
            "artist_id": 1,
            "name": "Artist A",
            "release_timing": "unknown",
        }
    ])

    assert "release-context" not in html


def test_legacy_artist_metadata():
    html = render_context([
        {"artist_id": 1, "name": "Artist A"}
    ])

    assert "release-context" not in html
