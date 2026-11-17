from data_pipeline.albums.import_albums import transform_album

def test_transform_album_full_date():
    album = {
        "id": "12345678-1234-1234-1234-123456789abc",
        "title": "Test Album",
        "primary-type": "Album",
        "secondary-types": [],
        "first-release-date": "1994-06-28"
    }

    result = transform_album(album)

    assert result["title"] == "Test Album"
    assert result["primary_type"] == "Album"
    assert result["secondary_types"] == []
    assert result["release_date_raw"] == "1994-06-28"
    assert result["release_date_precision"] == "day"
    assert str(result["release_date"]) == "1994-06-28"


def test_transform_album_year_only():
    album = {
        "id": "12345678-1234-1234-1234-123456789abd",
        "title": "Year Only Album",
        "primary-type": "Album",
        "secondary-types": [],
        "first-release-date": "2005"
    }

    result = transform_album(album)

    assert result["release_date"] is None
    assert result["release_date_raw"] == "2005"
    assert result["release_date_precision"] == "year"


def test_transform_album_compilation():
    album = {
        "id": "12345678-1234-1234-1234-123456789abe",
        "title": "Compilation Album",
        "primary-type": "Album",
        "secondary-types": ["Compilation"],
        "first-release-date": "1996-12-17"
    }

    result = transform_album(album)

    assert result["primary_type"] == "Album"
    assert result["secondary_types"] == ["Compilation"]
    assert result["release_date_precision"] == "day"
