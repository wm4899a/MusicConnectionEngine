from data_pipeline.albums.import_albums import extract_artist_credits


def test_extract_multiple_artist_credits():
    album_details = {
        "title": "Fela Ransome Kuti and His Koola Lobitos",
        "artist-credit": [
            {
                "name": "Fela Ransome Kuti",
                "artist": {
                    "id": "6514cffa-fbe0-4965-ad88-e998ead8a82a",
                    "name": "Fela Kuti"
                }
            },
            {
                "joinphrase": " and His ",
                "name": "Koola Lobitos",
                "artist": {
                    "id": "0caf8763-7875-4f47-8bce-9932c6629604",
                    "name": "Koola Lobitos"
                }
            }
        ]
    }

    result = extract_artist_credits(album_details)

    assert len(result) == 2

    assert result[0]["name"] == "Fela Kuti"
    assert result[0]["credited_as"] == "Fela Ransome Kuti"

    assert result[1]["name"] == "Koola Lobitos"
    assert result[1]["credited_as"] == "Koola Lobitos"


def test_extract_artist_credits_with_missing_data():
    album_details = {
        "title": "Incomplete Album",
        "artist-credit": [
            {
                "name": "Unknown Artist"
            },
            " & ",
            {
                "name": "Valid Artist",
                "artist": {
                    "id": "12345678-1234-1234-1234-123456789abc",
                    "name": "Valid Artist"
                }
            }
        ]
    }

    result = extract_artist_credits(album_details)

    assert len(result) == 1
    assert result[0]["name"] == "Valid Artist"
    assert result[0]["credited_as"] == "Valid Artist"
