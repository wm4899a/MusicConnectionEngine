from app.connection_engine import ConnectionIndex, compare_features
import pytest


@pytest.fixture
def index():
    return ConnectionIndex({1:'A',2:'B',3:'C',4:'D',5:'E'}, [
        ('album', 10, 'Joint record', [1,2,2]),
        ('recording', 11, 'Shared recording', [2,3]),
        ('work', 12, 'Shared composition', [3,4]),
        ('relationship', 13, 'member of band', [4,5]),
    ])


@pytest.mark.parametrize('depth,count',[(1,2),(2,3),(3,4),(4,5)])
def test_network_depth(index, depth, count):
    assert len(index.walk(1,depth)['nodes']) == count


def test_evidence(index):
    assert index.evidence(1,2)==[{'kind':'album','id':10,'label':'Joint record','participants':2}]


def test_shortest_path(index):
    result=index.walk(1,4,target=5)
    assert [e['target'] for e in result['path']]==[2,3,4,5]


def test_reverse_path(index):
    assert len(index.walk(5,4,target=1)['path'])==4


def test_depth_no_path(index):
    assert index.walk(1,3,target=5)['path'] is None


def test_filtered_path(index):
    assert index.walk(1,4,kinds=['album'],target=5)['path'] is None


def test_truncation(index):
    result=index.walk(1,4,limit=2,target=5)
    assert result['truncated'] and result['path'] is None


def test_large_event():
    index=ConnectionIndex(dict.fromkeys(range(60),'artist'),[('album',1,'Large anthology',range(60))])
    assert index.walk(0,1)['large_events_skipped']==1
    assert index.evidence(0,59)[0]['id']==1


def test_same_artist(index):
    assert index.walk(1,1,target=1)['path']==[]


@pytest.mark.parametrize('start,depth',[(99,1),(1,0),(1,7)])
def test_invalid(index,start,depth):
    with pytest.raises(ValueError): index.walk(start,depth)


def test_compare_missing():
    report=compare_features(({},0,None,None),({'genres':{1:'jazz'}},1,120,'US'))
    assert report['groups'][0]['jaccard'] is None
    assert report['audio']['left_bpm'] is None


def test_compare_overlap():
    report=compare_features(({'genres':{1:'jazz',2:'funk'}},1,110,'US'),({'genres':{2:'funk',3:'soul'}},1,120,'GB'))
    assert report['groups'][0]['shared']==['funk']
    assert report['groups'][0]['jaccard']==pytest.approx(1/3)
