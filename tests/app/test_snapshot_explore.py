import pytest
from app.snapshot_explore import build_exploration, verify_identities

class Store:
    memberships = {'0.5': {'1': 2, '2': 2, '3': 8}, '1.0': {'1': 5, '2': 9}, '2.0': {}}
    def neighbors(self, kind, entity_id, mode, limit):
        if entity_id == 99:
            return None
        key = f'{kind}_id'
        return {'kind': kind, 'mode': mode, 'snapshot': {'scope': 'frozen_catalog'},
                'recommendations': [{key: 2, 'rank': 1}]}
    def journey(self, entity_id):
        return {'journey': {'path': [1, 2, 3]}}

def metadata(store, kind, ids):
    return {i: {'title': str(i)} for i in ids}

def test_album_payload_and_community():
    data = build_exploration(Store(), 'album', 1, 'genre', metadata)
    assert set(data['metadata']) == {'1', '2', '3'}
    assert data['journey']['path'] == [1, 2, 3]
    assert data['communities'][0]['size'] == 2
    assert data['communities'][0]['neighbors'] == [{'album_id': 2, 'rank': 1}]
    assert data['communities'][1]['neighbors'] == []
    assert data['communities'][2]['community_id'] is None

def test_recording_payload():
    data = build_exploration(Store(), 'recording', 1, 'audio', metadata)
    assert set(data['metadata']) == {'1', '2'}
    assert 'journey' not in data

def test_absent_reference():
    assert build_exploration(Store(), 'recording', 99, 'audio', metadata) is None

def test_invalid_mode():
    with pytest.raises(ValueError):
        build_exploration(Store(), 'recording', 1, 'genre', metadata)

def test_incomplete_metadata():
    with pytest.raises(ValueError):
        build_exploration(Store(), 'album', 1, 'genre', lambda *a: {})

def test_equal_identity():
    verify_identities([1], {1: 'a'}, {1: 'a'})

@pytest.mark.parametrize('frozen,current', [({1:'a'},{}), ({1:'a'},{1:'b'}), ({1:None},{1:None}), ({},{})])
def test_reject_bad_identity(frozen, current):
    with pytest.raises(ValueError):
        verify_identities([1], frozen, current)
