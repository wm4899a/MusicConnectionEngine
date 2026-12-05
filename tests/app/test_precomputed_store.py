import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from app.precomputed_store import SnapshotStore, digest


class TestSnapshotStore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root/'discovery_followup'; self.out.mkdir()
        self.prov = dict(snapshot_db='mce_research_test',snapshot_sha256='snapshot',source_sha256='source',audio_sha256='audio',k=20,album_count=2,audio_count=1)
        self.write(self.root/'manifest.json',dict(status='complete',snapshot_db='mce_research_test',snapshot_sha256='snapshot',source_archive_sha256='source',artifact_sha256={'recording_audio_index.npz':'audio'},run_id='test',git_head='test'))
        self.write(self.out/'status.json',dict(status='complete',journeys_complete=True,stress_complete=True))
        path=self.root/'neighbors.sqlite3'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)')
            db.execute('INSERT INTO metadata VALUES (?,?)',('provenance',json.dumps(self.prov)))
            db.execute('CREATE TABLE results(kind TEXT,reference_id INTEGER,mode TEXT,neighbors TEXT,PRIMARY KEY(kind,reference_id,mode))')
            for mode in ('genre','musical','unified'):
                db.execute('INSERT INTO results VALUES (?,?,?,?)',('album',1,mode,'[[2,0.4,0.5,0.8]]'))
                db.execute('INSERT INTO results VALUES (?,?,?,?)',('album',2,mode,'[]'))
            db.execute('INSERT INTO results VALUES (?,?,?,?)',('recording',10,'audio','[[11,0.5,3,2.0]]'))
        self.write(self.out/'provenance.json',dict(neighbor_provenance=self.prov,neighbor_db_sha256=digest(path)))
        self.write(self.out/'index_audit.json',dict(references={'album/genre':2,'album/musical':2,'album/unified':2,'recording/audio':1}))
        with sqlite3.connect(self.out/'listening_journeys.sqlite3') as db:
            db.execute('CREATE TABLE journeys(anchor INTEGER PRIMARY KEY,result TEXT)')
            db.execute('INSERT INTO journeys VALUES (?,?)',(1,json.dumps(dict(anchor=1,path=[1,2,3],transitions=[[.4,.5,.8],[.4,.5,.8]],endpoint_year_gap=20,geometric_mean_score=.4))))
            db.execute('INSERT INTO journeys VALUES (?,?)',(2,'null'))
        self.write(self.out/'journey_summary.json',dict(complete=True,references=2,successful=1))
        for res in ('0.5','1.0','2.0'): self.write(self.out/f'community_membership_{res}.json',{'1':0})

    @staticmethod
    def write(path,value): path.write_text(json.dumps(value))

    def test_album_and_audio(self):
        store=SnapshotStore(self.root)
        self.assertEqual(store.neighbors('album',1,'unified')['recommendations'][0]['evidence_coverage'],.5)
        self.assertEqual(store.neighbors('recording',10,'audio')['recommendations'][0]['shared_features'],3)

    def test_empty_vs_absent(self):
        store=SnapshotStore(self.root)
        self.assertEqual(store.neighbors('album',2,'unified')['recommendations'],[])
        self.assertIsNone(store.neighbors('album',99,'unified'))
        self.assertIsNone(store.journey(99))
        self.assertIsNone(store.journey(2)['journey'])

    def test_journey_and_memberships(self):
        store=SnapshotStore(self.root)
        self.assertEqual(store.journey(1)['journey']['path'],[1,2,3])
        self.assertEqual(store.communities(1)['memberships']['1.0'],0)
        self.assertIsNone(store.communities(2)['memberships']['1.0'])

    def test_invalid_request(self):
        with self.assertRaises(ValueError): SnapshotStore(self.root).neighbors('album',1,'audio')

    def test_incomplete_run(self):
        self.write(self.out/'status.json',{'status':'budget_checkpoint'})
        with self.assertRaises(ValueError): SnapshotStore(self.root)

    def test_fingerprint(self):
        self.write(self.out/'provenance.json',dict(neighbor_provenance=self.prov,neighbor_db_sha256='wrong'))
        with self.assertRaises(ValueError): SnapshotStore(self.root)


if __name__=='__main__': unittest.main()
