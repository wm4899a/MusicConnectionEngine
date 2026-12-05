"""Regression checks for enriched pages and explicit geography semantics."""
from unittest.mock import patch

import pytest

from app.main import app
from app import catalog_enrichment as e


@pytest.fixture
def client():
    return app.test_client()


def test_filter_parameters():
    assert e.artist_filter_params('alias', 'B') == ('alias',)*4 + ('B',)*3
    assert e.ARTIST_FILTER.count('%s') == 7
    assert 'artist_catalog_aliases' in e.ARTIST_FILTER
    assert e.SORT_NAME in e.ARTIST_FILTER


@pytest.mark.parametrize('role', e.AREA_ROLES)
def test_regional_params(role):
    params = e.regional_artist_params(10, role, 'name', 'N')
    assert len(params) == e.REGIONAL_ARTISTS.count('%s')
    assert params[:2] == (10, list(e.AREA_ROLES[role]))
    assert 'UNION ALL' not in e.SCOPE
    assert "IS DISTINCT FROM 'Country'" in e.ACTIVE_EDGE


@pytest.mark.parametrize('url', ['/explore/geography?country=USA',
    '/explore/geography/areas/1?role=invalid', '/explore/geography/areas/1?initial=AB',
    '/explore/search?q='+'x'*256])
def test_invalid_filters(client, url):
    assert client.get(url).status_code == 400


def test_country_redirect(client):
    with patch('app.explore.query_rows',return_value=[{'area_id': 99,'name':'Example'}]):
        response = client.get('/explore/geography?country=US')
    assert response.status_code == 302
    assert response.headers['Location'].endswith(
        '/explore/geography/areas/99?population=album'
    )

    for population in ('album', 'contributors', 'all'):
        with patch(
            'app.explore.query_rows',
            return_value=[{'area_id': 99, 'name': 'Example'}],
        ):
            response = client.get(
                f'/explore/geography?country=US&population={population}'
            )

        assert response.status_code == 302
        assert response.headers['Location'].endswith(
            f'/explore/geography/areas/99?population={population}'
        )


def test_unknown_country_fallback(client):
    with patch('app.explore.query_rows',return_value=[]):
        response = client.get('/explore/geography?country=ZZ')
    assert response.status_code == 200
    assert b'Browse artists by stored country code' in response.data


def test_area_page(client):
    area = {'area_id':99,'name':'Example State','area_type':'Subdivision','ended':False}
    artists = [{'artist_id':123,'name':'Example Artist','area_roles':['begin_area']}]
    children = [{'area_id':100,'name':'Example County','area_type':'County','artist_count':2}]
    with patch('app.explore.enrichment.area_information',return_value=(area, [])), \
         patch('app.explore.catalog_page',side_effect=[(artists, 41),(children,1)]) as query:
        response = client.get('/explore/geography/areas/99?role=begin_area&initial=E&page=2')
    assert response.status_code == 200
    assert b'Example County' in response.data and b'Example Artist' in response.data
    assert b'/explore/geography/areas/100' in response.data
    assert b'role=begin_area' in response.data and b'initial=E' in response.data
    assert query.call_args_list[0].args[1][1] == ['begin_area']


def test_missing_area(client):
    with patch('app.explore.enrichment.area_information',return_value=(None, [])):
        assert client.get('/explore/geography/areas/999').status_code == 404


def test_artist_article_escaped_and_attributed(client):
    profile = {'artist_id':1,'name':'Example','albums':[]}
    info = {'summary':{'article_extract':'<script>unsafe</script>', 'article_title':'Example',
            'article_url':'https://en.wikipedia.org/w/index.php?oldid=123'},
            'aliases':[{'name':'Alternate'}], 'locations':[], 'genres':[]}
    with patch('app.explore.get_artist_profile',return_value=profile), \
         patch('app.explore.enrichment.artist_information',return_value=info):
        response = client.get('/explore/artists/1')
    assert response.status_code == 200
    assert b'&lt;script&gt;unsafe&lt;/script&gt;' in response.data
    assert b'CC BY-SA 4.0' in response.data and b'Alternate' in response.data
    assert b'oldid=123' in response.data


def test_universal_search(client):
    with patch('app.explore.query_rows',side_effect=[
        [{'artist_id':1,'name':'Artist'}],
        [{'album_id':2,'title':'Album','musicbrainz_id':None}],
        [{'album_id':2,'artist_names':'Artist'}],
        [{'genre_id':3,'name':'Genre'}],
        [{'area_id':4,'name':'Place'}],
    ]) as query:
        response = client.get('/explore/search?q=example')
    assert response.status_code == 200
    for link in (b'/explore/artists/1',b'/explore/albums/2',b'/explore/genres/3',b'/explore/geography/areas/4'):
        assert link in response.data
    assert query.call_count == 5


def test_empty_search_no_queries(client):
    with patch('app.explore.query_rows') as query:
        assert client.get('/explore/search').status_code == 200
    query.assert_not_called()


def test_album_personnel_rendered(client):
    album = {'album_id': 1, 'title': 'Example Album', 'artists': [], 'genres': []}
    credits = [{'artist_id': 2, 'name': 'Example Producer', 'role': 'producer', 'credit_count': 3}]
    with patch('app.explore.get_album_details', return_value=album), \
         patch('app.explore.album_extra', return_value=(None, [], [], 0, None)), \
         patch('app.explore.enrichment.album_personnel', return_value=credits) as lookup, \
         patch('app.explore.album_story', return_value=None), \
         patch('app.explore.album_lineage', return_value=[]):
        response = client.get('/explore/albums/1')
    assert response.status_code == 200
    assert b'Example Producer' in response.data
    assert b'producer' in response.data
    lookup.assert_called_once_with(1)
