from data_pipeline.albums.import_albums import filter_album_candidates


def test_filter_excludes_compilations_by_default():
    albums = [
        {
            "title": "Standard Album",
            "primary-type": "Album",
            "secondary-types": []
        },
        {
            "title": "Compilation Album",
            "primary-type": "Album",
            "secondary-types": ["Compilation"]
        },
        {
            "title": "Single Release",
            "primary-type": "Single",
            "secondary-types": []
        }
    ]

    result = filter_album_candidates(albums)

    assert len(result) == 1
    assert result[0]["title"] == "Standard Album"


def test_filter_includes_compilations_when_enabled():
    albums = [
        {
            "title": "Standard Album",
            "primary-type": "Album",
            "secondary-types": []
        },
        {
            "title": "Compilation Album",
            "primary-type": "Album",
            "secondary-types": ["Compilation"]
        },
        {
            "title": "Single Release",
            "primary-type": "Single",
            "secondary-types": []
        }
    ]

    result = filter_album_candidates(
        albums,
        include_compilations=True
    )

    assert len(result) == 2

    titles = [album["title"] for album in result]

    assert "Standard Album" in titles
    assert "Compilation Album" in titles
    assert "Single Release" not in titles
