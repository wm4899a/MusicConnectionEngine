import pytest

from data_pipeline.album_metadata.extraction import (
    extract_release,
    extract_recordings,
    extract_release_tracks,
    build_fingerprint,
    extract_personnel_relationships,
    extract_music_credits,
    extract_instrument_candidates,
    extract_credit_instruments,
    extract_release_labels,
    extract_recording_places,
)


@pytest.fixture
def instrument_relation():
    return {
        "type": "instrument",
        "type-id": "instrument-role-1",
        "artist": {
            "id": "artist-1",
            "name": "Test Musician",
            "type": "Person",
            "country": "ML",
        },
        "attributes": ["ngɔni", "solo"],
        "attribute-ids": {
            "ngɔni": "instrument-1",
            "solo": "qualifier-1",
        },
        "begin": "1996",
        "end": "1996",
    }


@pytest.fixture
def release_data(instrument_relation):
    return {
        "id": "release-1",
        "title": "Test Album",
        "date": "1996-05",
        "country": "ML",
        "status": "Official",
        "relations": [
            {
                "type": "producer",
                "artist": {
                    "id": "artist-2",
                    "name": "Test Producer",
                },
            }
        ],
        "media": [
            {
                "position": 1,
                "format": "CD",
                "track-count": 2,
                "tracks": [
                    {
                        "position": 1,
                        "number": "1",
                        "title": "Track One",
                        "recording": {
                            "id": "recording-1",
                            "title": "Track One",
                            "length": 180000,
                            "relations": [
                                instrument_relation,
                                {
                                    "type": "recorded at",
                                    "place": {
                                        "id": "place-1",
                                        "name": "Test Studio",
                                        "type": "Studio",
                                    },
                                    "begin": "1996",
                                },
                            ],
                        },
                    },
                    {
                        "position": 2,
                        "number": "2",
                        "title": "Track Two",
                        "recording": {
                            "id": "recording-2",
                            "title": "Track Two",
                            "length": 240000,
                        },
                    },
                ],
            }
        ],
        "label-info": [
            {
                "catalog-number": "ABC123",
                "label": {
                    "id": "label-1",
                    "name": "Test Label",
                },
            }
        ],
    }


# Release extraction


def test_extract_release(release_data):
    result = extract_release(release_data)

    assert result["musicbrainz_id"] == "release-1"
    assert result["title"] == "Test Album"
    assert result["track_count"] == 2
    assert result["release_date_raw"] == "1996-05"


def test_release_missing_optional_fields():
    result = extract_release({
        "id": "release-1",
        "title": "Test Album",
    })

    assert result["country"] is None
    assert result["status"] is None
    assert result["release_date_raw"] is None
    assert result["track_count"] == 0


def test_release_track_count_fallback(release_data):
    del release_data["media"][0]["track-count"]

    assert extract_release(release_data)["track_count"] == 2


# Recording extraction


def test_extract_recordings(release_data):
    result = extract_recordings(release_data)

    assert len(result) == 2
    assert result[0]["musicbrainz_id"] == "recording-1"
    assert result[0]["length_ms"] == 180000


def test_recording_deduplication(release_data):
    tracks = release_data["media"][0]["tracks"]
    tracks.append(tracks[0])

    assert len(extract_recordings(release_data)) == 2


def test_recording_without_id_skipped():
    data = {
        "media": [{
            "tracks": [{
                "recording": {"title": "Unknown"}
            }]
        }]
    }

    assert extract_recordings(data) == []


def test_empty_recordings():
    assert extract_recordings({}) == []


# Track membership


def test_extract_release_tracks(release_data):
    result = extract_release_tracks(release_data)

    assert len(result) == 2
    assert result[0]["medium_position"] == 1
    assert result[0]["track_position"] == 1
    assert result[1]["track_position"] == 2


def test_repeated_recording_preserves_membership(release_data):
    tracks = release_data["media"][0]["tracks"]

    tracks.append({
        **tracks[0],
        "position": 3,
        "number": "3",
    })

    assert len(extract_recordings(release_data)) == 2
    assert len(extract_release_tracks(release_data)) == 3


def test_empty_tracks():
    assert extract_release_tracks({}) == []


# Fingerprints


def test_fingerprint_deterministic():
    data = {"artist": "artist-1", "role": "instrument"}

    assert build_fingerprint(data) == build_fingerprint(data)


def test_fingerprint_key_order_independent():
    assert build_fingerprint({
        "a": 1,
        "b": 2,
    }) == build_fingerprint({
        "b": 2,
        "a": 1,
    })


def test_fingerprint_distinguishes_values():
    assert build_fingerprint({
        "role": "producer",
    }) != build_fingerprint({
        "role": "instrument",
    })


def test_fingerprint_length():
    assert len(build_fingerprint({"id": 1})) == 64


# Personnel credits


def test_extract_music_credits(release_data):
    result = extract_music_credits(release_data)

    assert len(result) == 2
    assert {row["role"] for row in result} == {
        "producer",
        "instrument",
    }


def test_credit_scopes(release_data):
    result = extract_music_credits(release_data)

    assert {row["scope"] for row in result} == {
        "release",
        "recording",
    }


def test_credit_deduplication(instrument_relation):
    result = extract_personnel_relationships(
        [instrument_relation, instrument_relation],
        "recording",
        "recording-1",
    )

    assert len(result) == 1


def test_invalid_credit_scope():
    with pytest.raises(ValueError):
        extract_personnel_relationships(
            [],
            "invalid",
            "entity-1",
        )


def test_non_artist_relationship_skipped():
    result = extract_personnel_relationships(
        [{
            "type": "recorded at",
            "place": {"id": "place-1"},
        }],
        "recording",
        "recording-1",
    )

    assert result == []


def test_credit_preserves_attributes(instrument_relation):
    result = extract_personnel_relationships(
        [instrument_relation],
        "recording",
        "recording-1",
    )[0]

    assert result["attributes"]["ids"] == {
        "ngɔni": "instrument-1",
        "solo": "qualifier-1",
    }

    assert result["begin_date_raw"] == "1996"


def test_credit_fingerprint_ignores_artist_name(
    instrument_relation,
):
    first = extract_personnel_relationships(
        [instrument_relation],
        "recording",
        "recording-1",
    )[0]

    instrument_relation["artist"]["name"] = "Updated Name"

    second = extract_personnel_relationships(
        [instrument_relation],
        "recording",
        "recording-1",
    )[0]

    assert first["credit_fingerprint"] == (
        second["credit_fingerprint"]
    )


# Instrument normalization


def test_extract_instrument_candidates(release_data):
    credits = extract_music_credits(release_data)
    candidates = extract_instrument_candidates(credits)

    assert len(candidates) == 2

    assert {
        row["musicbrainz_id"] for row in candidates
    } == {"instrument-1", "qualifier-1"}


def test_verified_instrument_filter(release_data):
    credits = extract_music_credits(release_data)

    result = extract_credit_instruments(
        credits,
        {"instrument-1"},
    )

    assert len(result) == 1
    assert result[0]["instrument_musicbrainz_id"] == (
        "instrument-1"
    )


def test_no_verified_instruments(release_data):
    credits = extract_music_credits(release_data)

    assert extract_credit_instruments(credits, set()) == []


def test_instrument_association_deduplication(release_data):
    credits = extract_music_credits(release_data)

    result = extract_credit_instruments(
        credits + credits,
        {"instrument-1"},
    )

    assert len(result) == 1


# Record labels


def test_extract_release_labels(release_data):
    result = extract_release_labels(release_data)

    assert len(result) == 1
    assert result[0]["name"] == "Test Label"
    assert result[0]["catalogue_number"] == "ABC123"


def test_label_deduplication(release_data):
    labels = release_data["label-info"]
    labels.append(labels[0])

    assert len(extract_release_labels(release_data)) == 1


def test_missing_catalogue_number(release_data):
    del release_data["label-info"][0]["catalog-number"]

    result = extract_release_labels(release_data)

    assert result[0]["catalogue_number"] == ""


def test_missing_label_identity():
    assert extract_release_labels({
        "label-info": [{
            "label": {"name": "Unknown"},
        }]
    }) == []


# Recording locations


def test_extract_recording_places(release_data):
    result = extract_recording_places(release_data)

    assert len(result) == 1
    assert result[0]["place_name"] == "Test Studio"
    assert result[0]["relationship_type"] == "recorded at"
    assert result[0]["recording_musicbrainz_id"] == (
        "recording-1"
    )


def test_place_relationship_deduplication(release_data):
    tracks = release_data["media"][0]["tracks"]
    tracks.append(tracks[0])

    assert len(extract_recording_places(release_data)) == 1


def test_empty_recording_places():
    assert extract_recording_places({}) == []


def test_place_relationship_fingerprint(release_data):
    first = extract_recording_places(release_data)
    second = extract_recording_places(release_data)

    assert first == second
    assert len(first[0]["relationship_fingerprint"]) == 64