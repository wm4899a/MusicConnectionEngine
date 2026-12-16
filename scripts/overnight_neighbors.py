#!/usr/bin/env python3
"""Private, resumable all-catalog neighbor precomputation; no catalog writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import time
from collections import defaultdict

import numpy as np

MODES = ('unified', 'genre', 'musical')
K = 20
SEED = 42

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def top(scores, ids, eligible, k=K):
    scores, ids = np.asarray(scores), np.asarray(ids)
    pos = np.flatnonzero(eligible & np.isfinite(scores) & (scores > 0))
    if len(pos) > k:
        values = scores[pos]
        threshold = np.partition(values, len(values)-k)[len(values)-k]
        pos = pos[values >= threshold]
    return pos[np.lexsort((ids[pos], -scores[pos]))[:k]]


def self_test():
    rng = np.random.default_rng(42)
    for n in (0, 1, 10, 1000):
        ids = rng.permutation(n)
        s = rng.integers(0, 10, n).astype(float)
        mask = rng.random(n) > .2
        if n: s[0] = np.nan
        expected = sorted((i for i in range(n) if mask[i] and np.isfinite(s[i]) and s[i] > 0), key=lambda i: (-s[i], ids[i]))[:K]
        assert top(s, ids, mask).tolist() == expected
    print('PASS: exact ranking, deterministic ties, empty inputs, exclusions', flush=True)


def verified_run(root):
    manifest = json.loads((root/'manifest.json').read_text())
    if manifest.get('status') != 'complete':
        raise RuntimeError('Research controller did not complete successfully')
    db = manifest['snapshot_db']
    if not db.startswith('mce_research_'):
        raise RuntimeError('Refusing non-research database')
    index = root/'recording_audio_index.npz'
    if digest(index) != manifest['artifact_sha256']['recording_audio_index.npz']:
        raise RuntimeError('Audio index fingerprint mismatch')
    if digest(root/'source.tar') != manifest['source_archive_sha256']:
        raise RuntimeError('Source archive fingerprint mismatch')
    source = root/'source'
    if not (source/'ml/unified_album_engine.py').is_file():
        raise RuntimeError('Frozen source not found')
    os.environ['DB_NAME'] = db
    os.chdir(source)
    sys.path.insert(0, str(source))
    from database.connection import get_connection
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT current_database(), current_setting(\'default_transaction_read_only\')')
        if cur.fetchone() != (db, 'on'):
            raise RuntimeError('Expected exact read-only research database')
        cur.execute('SELECT COUNT(*) FROM albums')
        albums = cur.fetchone()[0]
        cur.execute('SELECT COUNT(*) FROM recording_audio_features')
        audio = cur.fetchone()[0]
        conn.rollback()
    return manifest, albums, audio


def init_store(path, provenance):
    db = sqlite3.connect(path, timeout=1)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA synchronous=FULL')
    db.executescript('''CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS results (kind TEXT NOT NULL, reference_id INTEGER NOT NULL,
       mode TEXT NOT NULL, neighbors TEXT NOT NULL, PRIMARY KEY(kind,reference_id,mode));''')
    expected = json.dumps(provenance, sort_keys=True)
    previous = db.execute("SELECT value FROM metadata WHERE key='provenance'").fetchone()
    if previous and previous[0] != expected:
        raise RuntimeError('Checkpoint belongs to different source, inputs or settings')
    db.execute("INSERT OR IGNORE INTO metadata VALUES ('provenance',?)", (expected,))
    db.commit()
    return db


def done_ids(db, kind, modes):
    return {r[0] for r in db.execute('SELECT reference_id FROM results WHERE kind=? GROUP BY reference_id HAVING COUNT(*)=?', (kind, modes))}


def insert(db, kind, rid, mode, rows):
    db.execute('INSERT OR REPLACE INTO results VALUES (?,?,?,?)', (kind, int(rid), mode, json.dumps(rows, allow_nan=False, separators=(',',':'))))


def log_progress(kind, n, total, start, initial):
    elapsed = time.monotonic()-start
    rate = (n-initial)/max(elapsed, .001)
    eta = (total-n)/rate/60 if rate else 0
    print(f'{kind}: {n:,}/{total:,} ({100*n/max(total,1):.2f}%) | {rate:.1f}/s | ETA {eta:.1f} min at observed rate', flush=True)


def albums_job(db, deadline, expected):
    from ml.unified_album_engine import load_unified_engine
    from ml.connection_scoring import calculate_connection_scores, DEFAULT_WEIGHTS
    engine, _, _, _ = load_unified_engine()
    ids = np.asarray(engine.album_ids, dtype=np.int64)
    if len(ids) != expected or len(set(ids)) != expected:
        raise RuntimeError('Unexpected album catalog size')
    by_artist = defaultdict(list)
    for p, aid in enumerate(ids):
        for artist in engine.baseline.artists.get(int(aid), ()):
            by_artist[artist].append(p)
    completed = done_ids(db,'album',len(MODES))
    order = list(range(len(ids))); random.Random(SEED).shuffle(order)
    start = time.monotonic(); initial = n = len(completed)
    print(f'ALBUMS START: {n:,}/{len(ids):,}; {len(MODES)} modes, top {K}',flush=True)
    for p in order:
        aid = int(ids[p])
        if aid in completed: continue
        if time.monotonic() >= deadline: break
        base = engine.score_catalog(aid)
        eligible = np.ones(len(ids),dtype=bool); eligible[p] = False
        for artist in engine.baseline.artists.get(aid, ()):
            eligible[by_artist[artist]] = False
        configs = [('unified',base)]
        for mode, weights in [('genre',{'genre':1.0}),('musical',{d:DEFAULT_WEIGHTS[d] for d in ('genre','instrument','audio')})]:
            configs.append((mode,calculate_connection_scores(base['similarities'],base['evidence'],weights=weights)))
        for mode, r in configs:
            idx = top(r['ranking_score'],ids,eligible)
            out = [[int(ids[i]),float(r['ranking_score'][i]),float(r['evidence_coverage'][i]),float(r['observed_strength'][i])] for i in idx]
            insert(db,'album',aid,mode,out)
        n += 1
        if n % 100 == 0: db.commit()
        if n % 500 == 0: log_progress('Albums',n,len(ids),start,initial)
    db.commit(); log_progress('Albums',n,len(ids),start,initial)
    return n == len(ids)


def recordings_job(db, root, deadline, expected):
    from scripts.research_analysis import audio_scores
    with np.load(root/'recording_audio_index.npz',allow_pickle=False) as data:
        ids,matrix,scales,eligible = (data[k] for k in ('ids','matrix','scales','eligible'))
    if len(ids) != expected or len(set(ids)) != expected or matrix.shape != (expected,5) or scales.shape != (5,):
        raise RuntimeError('Unexpected audio index shape')
    if not np.isfinite(scales).all() or np.any(scales<=0): raise RuntimeError('Invalid scales')
    positions = np.flatnonzero(eligible).tolist()
    random.Random(SEED).shuffle(positions)
    completed = done_ids(db,'recording',1)
    start=time.monotonic(); initial=n=len(completed)
    print(f'RECORDINGS START: {n:,}/{len(positions):,}; exact audio neighbors, top {K}',flush=True)
    for p in positions:
        rid=int(ids[p])
        if rid in completed: continue
        if time.monotonic() >= deadline: break
        score,count=audio_scores(matrix,matrix[p],scales)
        mask=eligible.copy(); mask[p]=False
        idx=top(score,ids,mask)
        out=[[int(ids[i]),float(score[i]),int(count[i]),float(abs(matrix[i,0]-matrix[p,0]))] for i in idx]
        insert(db,'recording',rid,'audio',out)
        n+=1
        if n%100==0: db.commit()
        if n%1000==0: log_progress('Recordings',n,len(positions),start,initial)
    db.commit(); log_progress('Recordings',n,len(positions),start,initial)
    return n == len(positions)


def status(db):
    print('COMMITTED CHECKPOINT COUNTS',flush=True)
    for kind,mode,count in db.execute('SELECT kind,mode,COUNT(*) FROM results GROUP BY kind,mode'):
        print(f'{kind:12s} {mode:12s} {count:,}',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['run','status','self-test'])
    p.add_argument('--run-dir',type=Path)
    p.add_argument('--hours',type=float,default=8)
    a=p.parse_args()
    if a.command=='self-test': self_test(); return
    if a.run_dir is None: p.error('--run-dir required')
    root=a.run_dir.expanduser().resolve(); path=root/'neighbors.sqlite3'
    if a.command=='status':
        if not path.is_file(): raise SystemExit('No checkpoint yet')
        with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db: status(db)
        return
    if not 0<a.hours<=24: p.error('--hours must be >0 and <=24')
    import fcntl
    os.umask(0o077)
    deadline=time.monotonic()+a.hours*3600
    with (root/'neighbors.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise SystemExit('Neighbor job already active')
        self_test()
        manifest,album_count,audio_count=verified_run(root)
        provenance={'snapshot_db':manifest['snapshot_db'],'snapshot_sha256':manifest['snapshot_sha256'], 'source_sha256':manifest['source_archive_sha256'],'audio_sha256':manifest['artifact_sha256']['recording_audio_index.npz'],'script_sha256':digest(Path(__file__).resolve()),'k':K,'seed':SEED,'modes':MODES,'album_count':album_count,'audio_count':audio_count,'album_neighbor_fields':['id','ranking_score','evidence_coverage','observed_strength'],'recording_neighbor_fields':['id','ranking_score','shared_features','bpm_delta']}
        print(f'RESEARCH SNAPSHOT VERIFIED: {manifest["snapshot_db"]}',flush=True)
        with init_store(path,provenance) as db:
            first=albums_job(db,deadline,album_count)
            second=recordings_job(db,root,deadline,audio_count) if first and time.monotonic()<deadline else False
            status(db)
            print('NEIGHBOR PRECOMPUTATION COMPLETE' if first and second else 'TIME BUDGET REACHED — CHECKPOINT SAVED',flush=True)
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')

if __name__=='__main__': main()
