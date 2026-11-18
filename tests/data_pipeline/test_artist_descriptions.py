from data_pipeline.artists.artist_descriptions import extract_artist_description


def test_extract_valid_description():
    raw_data = {
        "entities": {
            "Q569003": {
                "descriptions": {
                    "en": {
                        "value": "British musician and producer"
                    }
                }
            }
        }
    }

    result = extract_artist_description(raw_data, "Q569003")

    assert result == "British musician and producer"


def test_extract_missing_description():
    raw_data = {
        "entities": {
            "Q569003": {
                "descriptions": {}
            }
        }
    }

    assert extract_artist_description(raw_data, "Q569003") is None


def test_extract_wrong_entity():
    raw_data = {
        "entities": {
            "Q123456": {
                "descriptions": {
                    "en": {"value": "Different artist"}
                }
            }
        }
    }

    assert extract_artist_description(raw_data, "Q569003") is None


def test_extract_whitespace_description():
    raw_data = {
        "entities": {
            "Q569003": {
                "descriptions": {
                    "en": {"value": "   "}
                }
            }
        }
    }

    assert extract_artist_description(raw_data, "Q569003") is None