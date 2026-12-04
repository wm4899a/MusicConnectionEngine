"""Interface release regression checks using bounded fixture queries."""
from unittest.mock import patch
import pytest
from app.main import app

@pytest.mark.parametrize('path,text', [('/explore/crates', b'My Crates'),('/explore/lab', b'Connection Lab'),('/explore/about', b'Sources &amp; methodology')])
def test_tool_pages(path,text):
    with patch('app.explore.query_rows') as query:
        response=app.test_client().get(path)
    assert response.status_code==200 and text in response.data
    query.assert_not_called()

@pytest.mark.parametrize('query',['start=abc','start=1980&end=1970','start=1800&end=2000','start=999&end=1000','page=0'])
def test_invalid_atlas(query):
    with patch('app.explore.query_rows') as mocked:
        assert app.test_client().get('/explore/atlas?'+query).status_code==400
    mocked.assert_not_called()

def test_atlas_with_dates():
    rows=[{'album_id':7,'title':'Example record','release_date':'1975-01-01','musicbrainz_id':None}]
    with patch('app.explore.catalog_page',return_value=(rows,21)), patch('app.explore.query_rows',side_effect=[[{'year':1975,'total':21}],[{'album_id':7,'artist_names':'Example artist'}]]):
        response=app.test_client().get('/explore/atlas?start=1975&end=1975')
    assert response.status_code==200 and b'Example record' in response.data and b'Example artist' in response.data
    assert b'page=2' in response.data

def test_surprise():
    with patch('app.explore.query_rows',return_value=[{'album_id':7}]):
        response=app.test_client().get('/explore/surprise')
    assert response.status_code==302 and response.location.endswith('/explore/albums/7')

def test_optional_enrichment_missing():
    from app.explore import album_story,album_lineage
    with patch('app.explore.query_rows',return_value=[{'present':None}]):
        assert album_story(7) is None and album_lineage(7)==[]

@pytest.mark.parametrize(
    "raw_date, year, precision",
    [
        ("1918", 1918, "year"),
        ("1925", 1925, "year"),
        ("1938-11", 1938, "month"),
    ],
)
def test_atlas_partial_date_display(raw_date, year, precision):
    rows = [{
        "album_id": 7,
        "title": "Early record",
        "release_date": None,
        "release_date_raw": raw_date,
        "release_date_precision": precision,
        "release_year": year,
        "musicbrainz_id": None,
    }]

    with patch(
        "app.explore.catalog_page",
        return_value=(rows, 1),
    ), patch(
        "app.explore.query_rows",
        side_effect=[
            [{"year": year, "total": 1}],
            [{"album_id": 7, "artist_names": "Example artist"}],
        ],
    ):
        response = app.test_client().get(
            f"/explore/atlas?start={year}&end={year}"
        )

    assert response.status_code == 200
    assert b"Early record" in response.data
    assert str(year).encode() in response.data
    assert b"Date unknown" not in response.data
    assert b"1 dated catalog entries" in response.data
    assert b"1910s" in response.data