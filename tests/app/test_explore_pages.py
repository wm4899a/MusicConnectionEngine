"""Page and API regression tests for the linked music catalog."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.main import app
from app.explore import safe_reference


@pytest.fixture
def client():
    return app.test_client()


@pytest.mark.parametrize('url', [
    '/explore/artists?page=0', '/explore/artists?page=abc',
    '/explore/artists?country=USA', '/explore/artists?initial=AB',
    '/explore/albums?page=-1', '/explore/genres?page=100001',
    '/explore/genres?q=' + 'x'*256,
])
def test_invalid_catalog_parameters(client, url):
    assert client.get(url).status_code == 400


@pytest.mark.parametrize('url', [
    'javascript:alert(1)', 'data:text/html,test', '//example.com', None,
])
def test_unsafe_reference(url):
    assert safe_reference(url) is None


def test_safe_reference():
    assert safe_reference('https://musicbrainz.org/genre/test') == 'https://musicbrainz.org/genre/test'


def test_home(client):
    response = client.get('/')
    assert response.status_code == 200
    assert b'Discover how music connects' in response.data
    for path in (b'/explore/artists', b'/explore/albums', b'/explore/genres', b'/explore/geography'):
        assert path in response.data


def test_legacy_explorer_preserved(client):
    response = client.get('/connections')
    assert response.status_code == 200
    assert b'network-workspace' in response.data


def test_artist_search(client):
    response = client.get('/explore/artists?q=Brian+Eno')
    assert response.status_code == 200
    assert b'Brian Eno' in response.data
    assert b'/explore/artists/' in response.data


def test_country_pagination(client):
    rows = [{'artist_id': 1, 'name': '<unsafe>', 'country': 'GB', 'artist_type': 'Person'}]
    with patch('app.explore.catalog_page', return_value=(rows, 42)) as mocked:
        response = client.get('/explore/artists?country=GB&q=eno&page=2')
    assert response.status_code == 200
    assert b'Page 2 of 3' in response.data
    assert b'country=GB' in response.data and b'q=eno' in response.data
    assert b'&lt;unsafe&gt;' in response.data and b'<unsafe>' not in response.data
    assert mocked.call_args.args[-2:] == (2, 20)


def test_album_catalog(client):
    response = client.get('/explore/albums?q=Another+Green+World')
    assert response.status_code == 200
    assert b'Another Green World' in response.data
    assert b'/explore/albums/10516' in response.data


def test_album_profile(client):
    response = client.get('/explore/albums/10516')
    assert response.status_code == 200
    assert b'Another Green World' in response.data
    assert b'Musical characteristics' in response.data
    assert b'Median tempo' in response.data
    assert b'14 of 14 stored distinct recordings' in response.data
    assert b'sonic-catalog' in response.data
    assert b'Estimated key' in response.data


def test_genre_catalog(client):
    response = client.get('/explore/genres?q=jazz')
    assert response.status_code == 200
    assert b'jazz' in response.data.lower()


def test_genre_profile(client):
    from app.genres.graph import load_genre_graph
    genre = load_genre_graph().find_genre('jazz')
    assert genre is not None
    response = client.get(f"/explore/genres/{genre['genre_id']}")
    assert response.status_code == 200
    assert b'Genre evolution network' in response.data
    assert b'Associated albums' in response.data
    assert b'Associated artists' in response.data


def test_geography(client):
    response = client.get('/explore/geography')
    assert response.status_code == 200
    assert b'country=GB' in response.data


@pytest.mark.parametrize('kind', ['artists', 'albums', 'genres'])
def test_missing_detail(client, kind):
    assert client.get(f'/explore/{kind}/999999999').status_code == 404


@pytest.mark.parametrize('limit', ['0', '21', 'abc'])
def test_invalid_sonic_limit(client, limit):
    assert client.get(f'/api/explore/albums/10516/similar?limit={limit}').status_code == 400


def test_sonic_response(client):
    class Model:
        baseline = SimpleNamespace(indices={1: 0}, artists={2: {3}})

        def recommend(self, album_id, limit, different_artist):
            assert (album_id, limit, different_artist) == (1, 10, True)
            return [{'album_id': 2, 'title': 'Example', 'similarity': 0.7,
                     'shared_genres': [10], 'shared_instruments': [20], 'median_bpm': 120}]

    with patch('app.explore.sonic_model', return_value=(Model(), {10: 'jazz'}, {20: 'piano'}, {3: 'Artist'})):
        response = client.get('/api/explore/albums/1/similar?different_artist=1')
    assert response.status_code == 200
    result = response.get_json()['recommendations'][0]
    assert result['shared_genres'] == ['jazz']
    assert result['shared_instruments'] == ['piano']
    assert result['artists'] == ['Artist']
    assert result['median_bpm'] == 120.0


def test_artist_id_profile(client):
    profile = {'artist_id': 17, 'name': 'Example', 'albums': [
        {'album_id': i, 'title': f'Album {i}', 'release_date': None, 'cover_art_url': None}
        for i in range(1, 13)
    ]}
    with patch('app.explore.get_artist_profile', return_value=profile) as lookup, \
         patch('app.explore.enrichment.artist_information', return_value={'summary': {}, 'locations': [], 'aliases': [], 'genres': []}):
        response = client.get('/explore/artists/17?page=2')
    lookup.assert_called_once_with(None, artist_id=17)
    assert response.status_code == 200
    assert b'Page 2 of 2' in response.data
    assert b'/explore/albums/11' in response.data
    assert b'/explore/albums/12' in response.data
    assert b'href="/explore/albums/1"' not in response.data
