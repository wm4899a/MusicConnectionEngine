import numpy as np
import networkx as nx
import pytest
from scripts.research_analysis import top_indices, overlap, exposure, add_credit_group, audio_scores
from scripts.overnight_research import completion_marker


def test_rank_ties_and_exclusion():
    assert top_indices([.8,.8,.9,0],[20,10,30,40],[True,True,False,True]).tolist()==[1,0]


def test_empty_overlap():
    assert overlap([],[]) is None
    assert overlap([1,2],[2,3])==pytest.approx(1/3)


def test_exposure_uses_eligible_denominator():
    result=exposure(np.array([0]),np.array([True,True,False]),np.array(['US','OTHER','US']))
    assert result['US']['difference']==.5
    assert result['OTHER']['difference']==-.5


def test_credit_projection_deduplicates_and_bounds():
    g=nx.Graph()
    assert add_credit_group(g,[1,1,2,3])
    assert g.number_of_edges()==3
    assert g[1][2]['weight']==.5
    assert add_credit_group(g,[1,2])
    assert g[1][2]['shared_recordings']==2
    assert g[1][2]['weight']==1.5
    assert not add_credit_group(g,list(range(21)))


def test_audio_missingness_and_monotonicity():
    matrix=np.array([[100,1,2,3,4],[100,1,2,np.nan,np.nan],[np.nan,1,2,3,4],[200,1,2,3,4],[100,1,np.nan,np.nan,np.nan]])
    score,count=audio_scores(matrix,matrix[0],np.ones(5))
    assert score[0]==1
    assert score[1]==pytest.approx(.6)
    assert score[2]==0
    assert 0<score[3]<score[1]
    assert score[4]==0
    assert count.tolist()==[5,3,4,5,2]


def test_exact_completion_marker(tmp_path):
    p=tmp_path/'log';p.write_text('not OVERNIGHT FINAL ENRICHMENT COMPLETE\n')
    assert not completion_marker(p)
    p.write_text('start\nOVERNIGHT FINAL ENRICHMENT COMPLETE\n')
    assert completion_marker(p)


def test_recording_experiment_writes_valid_artifacts(tmp_path, monkeypatch):
    import json
    from scripts import research_analysis as a
    monkeypatch.setattr(a,'rows',lambda *_: [(1,100.,1.,2.,3.,4.,'C','major'),
                                            (2,101.,1.,2.,3.,4.,'C','major'),
                                            (3,180.,4.,5.,6.,7.,'A','minor')])
    a.recording_experiment(tmp_path,3)
    report=json.loads((tmp_path/'recordings.json').read_text())
    assert report['eligible_rows']==3
    assert all(len(r['neighbors'])==2 for r in report['details'])
    with np.load(tmp_path/'recording_audio_index.npz',allow_pickle=False) as index:
        assert index['matrix'].shape==(3,5)


def test_network_experiment_writes_distinct_layers(tmp_path, monkeypatch):
    import json
    from scripts import research_analysis as a
    def fake(query,params=()):
        if 'FROM artists' in query:return [(1,'A','US'),(2,'B','GH'),(3,'C',None),(4,'D','BR')]
        if 'FROM artist_relationships' in query:return [(1,2,'member of band'),(2,3,'collaboration')]
        return [(1,[1,2]),(2,[2,3]),(3,[1,2,3])]
    monkeypatch.setattr(a,'rows',fake)
    a.network_experiment(tmp_path,3)
    report=json.loads((tmp_path/'network.json').read_text())
    assert report['layers']['documented']['edges']==2
    assert report['layers']['recording_co_credit']['edges']==3
    assert report['layers']['documented']['isolates']==1
    assert report['layers']['documented']['different_country_share']==1
