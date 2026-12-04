import pytest

from data_pipeline.runners.import_bulk_geographic_expansion import (
    qualifying_artists,
    attach_artist_ids,
    load_candidates,
)


def test_qualifying_artists():
    candidates = {
        "a": {"name": "Artist A", "country": "KG"},
        "b": {"name": "Artist B", "country": "KG"},
    }

    groups = [{
        "credits": [{
            "artist_mbid": "a",
            "artist_name": "Artist A",
        }]
    }]

    assert qualifying_artists(
        candidates, groups
    ) == {"a": candidates["a"]}


def test_unknown_artist_rejected():
    groups = [{
        "credits": [{
            "artist_mbid": "unknown",
            "artist_name": "Unknown",
        }]
    }]

    with pytest.raises(ValueError):
        qualifying_artists({}, groups)


def test_name_conflict():
    candidates = {
        "a": {"name": "Artist A", "country": "KG"}
    }

    groups = [{
        "credits": [{
            "artist_mbid": "a",
            "artist_name": "Different Artist",
        }]
    }]

    with pytest.raises(ValueError):
        qualifying_artists(candidates, groups)


def test_artist_id_assignment():
    groups = [{
        "credits": [{
            "artist_mbid": "a",
            "artist_id": None,
        }]
    }]

    attach_artist_ids(groups, {"a": 123})

    assert groups[0]["credits"][0]["artist_id"] == 123


def test_candidate_loading(tmp_path):
    path = tmp_path / "candidates.csv"

    path.write_text(
        "musicbrainz_id,name,country\n"
        "12345678-1234-1234-1234-123456789012,"
        "Artist A,KG\n",
        encoding="utf-8",
    )

    assert len(load_candidates(path)) == 1


def test_duplicate_candidates(tmp_path):
    path = tmp_path / "candidates.csv"

    path.write_text(
        "musicbrainz_id,name,country\n"
        "12345678-1234-1234-1234-123456789012,A,KG\n"
        "12345678-1234-1234-1234-123456789012,B,KG\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_candidates(path)