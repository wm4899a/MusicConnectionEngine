import json

import pytest

from data_pipeline.runners.import_lrclib_identities import (
    prepare_candidate,
)


@pytest.fixture
def candidate():

    return [
        100,
        200,
        "track",
        "artist",
        "album",
        180.0,
        181.0,
        1.0,
        False,
        1,
        0,
        0,
        1,
        1,
    ]


def test_valid_candidate(candidate):

    rid, lid, url, evidence = prepare_candidate(candidate)

    assert rid == 100
    assert lid == "200"
    assert url == "https://lrclib.net/api/get/200"

    evidence = json.loads(evidence)

    assert evidence["duration_difference"] == 1
    assert evidence["identity_basis"] == "album_artist_proxy"
    assert evidence["has_plain_lyrics"] is True
    assert "lyrics_text" not in evidence


@pytest.mark.parametrize("index,value", [
    (0, -1),
    (1, 0),
    (2, ""),
    (3, " "),
    (4, ""),
    (5, 0),
    (6, float("nan")),
    (7, 3.0),
    (7, 0.1),
    (9, 0),
    (11, 1),
    (12, 2),
    (13, 2),
])
def test_invalid_candidate(candidate, index, value):

    candidate[index] = value

    with pytest.raises(ValueError):
        prepare_candidate(candidate)


def test_synchronized_only(candidate):

    candidate[9] = 0
    candidate[10] = 1

    _, _, _, evidence = prepare_candidate(candidate)

    evidence = json.loads(evidence)

    assert evidence["has_synced_lyrics"] is True
    assert evidence["has_plain_lyrics"] is False


def test_duration_boundary(candidate):

    candidate[6] = 182.0
    candidate[7] = 2.0

    prepare_candidate(candidate)
