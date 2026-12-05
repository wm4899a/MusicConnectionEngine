"""Read-only access to completed, versioned overnight discovery artifacts."""
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3

MODES = {'album': ('unified', 'genre', 'musical'), 'recording': ('audio',)}
RESOLUTIONS = ('0.5', '1.0', '2.0')
MAX_ID = 2**63 - 1


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
    db.execute('PRAGMA query_only=ON')
    return db


def valid_id(value):
    return type(value) is int and 1 <= value <= MAX_ID


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def album_metrics(score, coverage, strength):
    if not (all(map(finite, (score, coverage, strength))) and
            0 < score <= 1.00000001 and 0 < coverage <= 1.00000001 and
            0 <= strength <= 1.00000001 and abs(score - coverage * strength) < 1e-8):
        raise ValueError('Invalid album evidence')
    return {'ranking_score': score, 'evidence_coverage': coverage, 'observed_strength': strength}


class SnapshotStore:
    """Configured by an operator; never accepts filesystem paths from requests.

    Keep artifacts unchanged while serving; restart the app after changing runs.
    IDs and scores describe the frozen catalog, not a live or expanded catalog.
    """
    def __init__(self, root):
        root = Path(root).expanduser().resolve()
        out = root / 'discovery_followup'
        manifest = read_json(root / 'manifest.json')
        status = read_json(out / 'status.json')
        provenance = read_json(out / 'provenance.json')
        if manifest.get('status') != 'complete' or status.get('status') != 'complete' or not status.get('journeys_complete') or not status.get('stress_complete'):
            raise ValueError('Research or discovery run incomplete')
        if not manifest['snapshot_db'].startswith('mce_research_'):
            raise ValueError('Unexpected source database')
        self.snapshot_db = manifest['snapshot_db']
        self.neighbors_path = root / 'neighbors.sqlite3'
        self.journeys_path = out / 'listening_journeys.sqlite3'
        with closing(connect(self.neighbors_path)) as db:
            row = db.execute("SELECT value FROM metadata WHERE key='provenance'").fetchone()
            if row is None:
                raise ValueError('Missing neighbor provenance')
            stored = json.loads(row[0])
            expected = {'snapshot_db': manifest['snapshot_db'],
                        'snapshot_sha256': manifest['snapshot_sha256'],
                        'source_sha256': manifest['source_archive_sha256'],
                        'audio_sha256': manifest['artifact_sha256']['recording_audio_index.npz'],
                        'k': 20}
            if stored != provenance['neighbor_provenance'] or any(stored.get(k) != v for k, v in expected.items()):
                raise ValueError('Neighbor provenance mismatch')
            if digest(self.neighbors_path) != provenance['neighbor_db_sha256']:
                raise ValueError('Neighbor database fingerprint mismatch')
            counts = {f'{k}/{m}': n for k, m, n in db.execute('SELECT kind,mode,count(*) FROM results GROUP BY kind,mode')}
            audit = read_json(out / 'index_audit.json')
            if counts != audit['references'] or set(counts) != {'album/unified','album/genre','album/musical','recording/audio'}:
                raise ValueError('Reference counts mismatch')
            if any(counts[f'album/{m}'] != stored['album_count'] for m in MODES['album']):
                raise ValueError('Album reference count mismatch')
        with closing(connect(self.journeys_path)) as db:
            n, success = db.execute("SELECT count(*),count(*) FILTER (WHERE result!='null') FROM journeys").fetchone()
            summary = read_json(out / 'journey_summary.json')
            if not summary['complete'] or n != stored['album_count'] or n != summary['references'] or success != summary['successful']:
                raise ValueError('Journey count mismatch')
        self.memberships = {res: read_json(out / f'community_membership_{res}.json') for res in RESOLUTIONS}
        self.snapshot = {'run_id': manifest['run_id'], 'source_revision': manifest['git_head'],
                         'snapshot_sha256': manifest['snapshot_sha256'], 'scope': 'frozen_catalog',
                         'experimental': True}

    def neighbors(self, kind, entity_id, mode, limit=20):
        if kind not in MODES or mode not in MODES[kind] or not valid_id(entity_id) or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError('Invalid neighbor request')
        with closing(connect(self.neighbors_path)) as db:
            row = db.execute('SELECT neighbors FROM results WHERE kind=? AND reference_id=? AND mode=?', (kind,entity_id,mode)).fetchone()
        if row is None:
            return None
        raw = json.loads(row[0])
        if not isinstance(raw, list) or len(raw) > 20:
            raise ValueError('Invalid neighbor list')
        result = []
        seen = {entity_id}
        previous = None
        for rank, item in enumerate(raw, 1):
            other, score, third, fourth = item
            if not valid_id(other) or other in seen or not finite(score) or not 0 < score <= 1.00000001:
                raise ValueError('Invalid neighbor identity or score')
            key = (-score, other)
            if previous is not None and key < previous:
                raise ValueError('Invalid neighbor order')
            previous = key
            seen.add(other)
            if kind == 'album':
                metrics = album_metrics(score, third, fourth)
            else:
                if type(third) is not int or third not in (3,4,5) or not finite(fourth) or fourth < 0 or score > third/5 + 1e-8:
                    raise ValueError('Invalid audio evidence')
                metrics = {'ranking_score':score, 'shared_features':third, 'bpm_delta':fourth}
            result.append({'rank':rank, f'{kind}_id':other, **metrics})
        return {'reference_id':entity_id, 'kind':kind, 'mode':mode, 'snapshot':self.snapshot,
                'available_count':len(result), 'recommendations':result[:limit]}

    def journey(self, album_id):
        if not valid_id(album_id):
            raise ValueError('Invalid album ID')
        with closing(connect(self.journeys_path)) as db:
            row = db.execute('SELECT result FROM journeys WHERE anchor=?', (album_id,)).fetchone()
        if row is None:
            return None
        value = json.loads(row[0])
        if value is not None:
            path, edges = value['path'], value['transitions']
            if value['anchor'] != album_id or not 3 <= len(path) <= 5 or path[0] != album_id or len(set(path)) != len(path) or not all(map(valid_id,path)) or len(edges) != len(path)-1:
                raise ValueError('Invalid journey structure')
            transitions = []
            for a,b,edge in zip(path,path[1:],edges):
                metrics = album_metrics(*edge)
                if metrics['ranking_score'] < .08 or metrics['evidence_coverage'] < .15:
                    raise ValueError('Journey threshold violation')
                transitions.append({'from_album_id':a,'to_album_id':b, **metrics})
            gap, score = value['endpoint_year_gap'], value['geometric_mean_score']
            expected = math.exp(sum(math.log(min(1,e['ranking_score'])) for e in transitions)/len(transitions))
            if type(gap) is not int or gap < 20 or not finite(score) or abs(score-expected)>1e-8:
                raise ValueError('Invalid journey metrics')
            value = {'path':path,'transitions':transitions,'endpoint_year_gap':gap,'geometric_mean_score':score}
        return {'reference_id':album_id, 'snapshot':self.snapshot, 'journey':value,
                'method':'bounded_beam_search', 'historical_influence_claim':False}

    def communities(self, album_id):
        if self.neighbors('album', album_id, 'unified', 1) is None:
            return None
        memberships = {res: self.memberships[res].get(str(album_id)) for res in RESOLUTIONS}
        if any(v is not None and (type(v) is not int or v < 0) for v in memberships.values()):
            raise ValueError('Invalid community membership')
        return {'reference_id':album_id,'snapshot':self.snapshot,'memberships':memberships,
                'method':'mutual_top20_louvain','verified_cultural_scene':False}
