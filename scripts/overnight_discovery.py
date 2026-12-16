#!/usr/bin/env python3
"""Private, post-neighbor research: mutual graphs, listening paths, full catalog stress tests."""
import argparse
from collections import Counter, defaultdict
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sqlite3
import time

import numpy as np
from scipy.sparse import csr_matrix
import networkx as nx

SEED = 42
MODES = ('genre', 'musical', 'unified')


def save(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, allow_nan=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def checked_neighbors(raw, rid, valid, audio=False):
    data = json.loads(raw)
    if not isinstance(data, list) or len(data) > 20:
        raise ValueError('Invalid neighbor list')
    seen = set()
    last = None
    for row in data:
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError('Invalid neighbor fields')
        other, score, third, fourth = row
        if (not isinstance(other, int) or other == rid or other not in valid or other in seen
            or not all(math.isfinite(x) for x in (score, third, fourth)) or not 0 < score <= 1.00000001):
            raise ValueError(f'Invalid neighbor for {rid}: {row}')
        if audio:
            if third not in (3, 4, 5) or fourth < 0 or score > third/5 + 1e-8:
                raise ValueError('Invalid audio evidence')
        elif not (0 < third <= 1.00000001 and 0 <= fourth <= 1.00000001 and abs(score-third*fourth)<1e-8):
            raise ValueError('Invalid album evidence')
        key = (-score, other)
        if last is not None and key < last:
            raise ValueError('Ranking order violation')
        last = key
        seen.add(other)
    return data


def reciprocal_graph(ids, adj):
    pos = {aid:i for i,aid in enumerate(ids)}
    rr, cc, ww = [], [], []
    for a, edges in adj.items():
        for b,s,_,_ in edges:
            rr.append(pos[a]); cc.append(pos[b]); ww.append(s)
    mat = csr_matrix((ww,(rr,cc)),shape=(len(ids),len(ids)))
    mutual = mat.minimum(mat.T).tocsr()
    mutual.eliminate_zeros()
    return nx.relabel_nodes(nx.from_scipy_sparse_array(mutual),dict(enumerate(ids)))


def path_for(anchor, adj, meta, artists, depth=4, width=6):
    year = meta[anchor]['year']; countries = meta[anchor]['countries']
    if not year or not countries:
        return None
    # State: accumulated log score, path, credited artist union, transition evidence.
    beam = [(0., (anchor,), artists[anchor], ())]
    best = None
    for step in range(1, depth+1):
        nxt = []
        for total, path, used, evidence in beam:
            for b, score, coverage, strength in adj[path[-1]]:
                if b in path or used & artists[b] or coverage < .15 or score < .08:
                    continue
                logscore = total + math.log(min(1.,score))
                newpath = path + (b,)
                ev = evidence + ((score,coverage,strength),)
                state = (logscore,newpath,used|artists[b],ev)
                nxt.append(state)
                target = meta[b]
                if step >= 2 and target['year'] and target['countries'] and not countries & target['countries'] and abs(year-target['year']) >= 20:
                    # Compare geometric means across different path lengths.
                    quality = logscore/step
                    key = (-quality,step,newpath)
                    if best is None or key < best[0]:
                        best = (key, {'anchor':anchor,'path':list(newpath),'geometric_mean_score':math.exp(quality),
                                     'transitions':[list(e) for e in ev], 'endpoint_year_gap':abs(year-target['year'])})
        if not nxt: break
        beam = sorted(nxt,key=lambda s:(-s[0],s[1]))[:width]
    return best[1] if best else None


def self_test():
    valid = {1,2,3,4}
    row = [[2,.4,.5,.8],[3,.3,.5,.6]]
    assert checked_neighbors(json.dumps(row),1,valid)==row
    for bad in ([[1,.4,.5,.8]], [[2,.4,.5,.8],[2,.3,.5,.6]], [[2,.4,.5,.5]]):
        try: checked_neighbors(json.dumps(bad),1,valid)
        except ValueError: pass
        else: raise AssertionError('Bad list accepted')
    adj={1:[[2,.4,.5,.8]],2:[[1,.4,.5,.8],[3,.3,.5,.6]],3:[[4,.4,.5,.8]],4:[]}
    g=reciprocal_graph(sorted(valid),adj)
    assert set(g.edges)=={(1,2)}
    meta={a:{'year':1960+20*a,'countries':{str(a)}} for a in valid}
    artists={a:{a} for a in valid}
    p=path_for(1,adj,meta,artists)
    assert p and p['path']==[1,2,3,4]
    artists[3]={1}; artists[4]={1}
    assert path_for(1,adj,meta,artists) is None
    print('PASS: index validation, reciprocity, path constraints',flush=True)


def audit(db, root, ids, audio_ids, artists):
    valid=set(ids); adj={m:{} for m in MODES}; counts=Counter(); edges=Counter(); empty=Counter()
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise RuntimeError('SQLite integrity check failed')
    audio_seen=set()
    for kind,rid,mode,raw in db.execute('SELECT kind,reference_id,mode,neighbors FROM results ORDER BY kind,reference_id,mode'):
        key=f'{kind}/{mode}'
        if kind=='album' and mode in MODES and rid in valid:
            neighbors=checked_neighbors(raw,rid,valid)
            if any(artists[rid] & artists[r[0]] for r in neighbors): raise ValueError('Shared artist exclusion violated')
            adj[mode][rid]=neighbors
        elif kind=='recording' and mode=='audio' and rid in audio_ids:
            neighbors=checked_neighbors(raw,rid,audio_ids,True)
            audio_seen.add(rid)
        else: raise ValueError(f'Unexpected reference {kind}/{mode}/{rid}')
        counts[key]+=1; edges[key]+=len(neighbors); empty[key]+=not neighbors
    if any(set(adj[m])!=valid for m in MODES) or audio_seen!=audio_ids:
        raise RuntimeError('Neighbor catalog is incomplete')
    comparisons={}
    for m in ('genre','musical'):
        overlaps=[]
        for a in ids:
            left={r[0] for r in adj['unified'][a]}; right={r[0] for r in adj[m][a]}
            if left|right: overlaps.append(len(left&right)/len(left|right))
        comparisons[m]={'mean_jaccard':float(np.mean(overlaps)) if overlaps else None,'nonempty_union_references':len(overlaps)}
    save(root/'index_audit.json',{'references':dict(counts),'neighbor_entries':dict(edges),'empty_lists':dict(empty),
        'full_catalog_overlap':comparisons,'limitations':['Structural and constraint validation, not exhaustive exact-score recomputation.']})
    return adj['unified']


def communities(root, ids, adj, meta):
    g=reciprocal_graph(ids,adj)
    active=g.subgraph([a for a in g if g.degree(a)]).copy()
    components=sorted((len(c) for c in nx.connected_components(g)),reverse=True)
    bridges=[]; known=cross=long=both=0
    for a,b,data in active.edges(data=True):
        x,y=meta[a],meta[b]; c1,c2=x['countries'],y['countries']
        is_cross=bool(c1 and c2 and not c1&c2)
        known+=bool(c1 and c2); cross+=is_cross
        gap=abs(x['year']-y['year']) if x['year'] and y['year'] else None
        long+=gap is not None and gap>=20
        if is_cross and gap is not None and gap>=20:
            both+=1; bridges.append((float(data['weight']),min(a,b),max(a,b),gap))
    report={'nodes':g.number_of_nodes(),'mutual_edges':g.number_of_edges(),'isolates':len(g)-len(active),
            'components':len(components),'largest_components':components[:20],'known_country_pairs':known,
            'disjoint_country_pairs':cross,'year_gap_at_least_20':long,'both_constraints':both,
            'strongest_cross_country_cross_era_edges':sorted(bridges,key=lambda r:(-r[0],r[1],r[2]))[:200], 'partitions':{},
            'limitations':['Mutual top-20 graph, not the full similarity graph. Country sets refer to credited artists, not recording locations. Communities are model-derived, not verified cultural scenes.']}
    for res in (.5,1.,2.):
        if not len(active): break
        groups=nx.community.louvain_communities(active,weight='weight',resolution=res,seed=SEED)
        groups=sorted((sorted(c) for c in groups),key=lambda c:(-len(c),c[0]))
        membership={str(a):i for i,group in enumerate(groups) for a in group}
        summaries=[]
        for group in groups[:100]:
            country=Counter(c for a in group for c in meta[a]['countries'])
            decades=Counter(meta[a]['year']//10*10 for a in group if meta[a]['year'])
            summaries.append({'size':len(group),'top_country_associations':country.most_common(8),'top_decades':decades.most_common(8)})
        report['partitions'][str(res)]={'communities':len(groups),'modularity':nx.community.modularity(active,groups,weight='weight',resolution=res),'largest_communities':summaries}
        save(root/f'community_membership_{res}.json',membership)
        print(f'COMMUNITIES resolution={res}: {len(groups):,}',flush=True)
    save(root/'communities.json',report)


def journeys(root, ids, adj, meta, artists, deadline):
    # Every source gets an explicit result, including no feasible path found.
    path=root/'listening_journeys.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS journeys(anchor INTEGER PRIMARY KEY, result TEXT NOT NULL)')
        done={a for a, in db.execute('SELECT anchor FROM journeys')}
        n=len(done)
        for a in ids:
            if a in done: continue
            if time.monotonic()>=deadline: break
            result=path_for(a,adj,meta,artists)
            db.execute('INSERT INTO journeys VALUES (?,?)',(a,json.dumps(result,allow_nan=False)))
            n+=1
            if n%500==0: db.commit()
            if n%5000==0: print(f'JOURNEYS {n:,}/{len(ids):,}',flush=True)
        db.commit()
        count,successful=db.execute("SELECT COUNT(*),COUNT(*) FILTER (WHERE result!='null') FROM journeys").fetchone()
    save(root/'journey_summary.json',{'references':count,'successful':successful,'catalog':len(ids),'complete':count==len(ids),'width':6,'max_transitions':4,'min_transitions':2,'minimum_score':.08,'minimum_evidence_coverage':.15,'endpoint_min_year_gap':20,'limitations':['Bounded beam search; absent path does not prove no path exists. No repeated known credited artists; unknown artists cannot be excluded. Not a listening quality or historical influence judgment.']})
    return count==len(ids)


def stress(root, ids, adj, artists, deadline):
    from ml.unified_album_engine import load_unified_engine
    from ml.connection_scoring import calculate_connection_scores, DEFAULT_WEIGHTS, DIMENSIONS
    from overnight_neighbors import top
    engine,*_=load_unified_engine()
    arr=np.array(engine.album_ids,dtype=np.int64)
    if set(arr.tolist())!=set(ids): raise RuntimeError('Engine identity mismatch')
    by_artist=defaultdict(list)
    for i,a in enumerate(arr):
        for ar in artists[int(a)]: by_artist[ar].append(i)
    configs={'equal':dict.fromkeys(DIMENSIONS,1.),'no_geo_history':{k:v for k,v in DEFAULT_WEIGHTS.items() if k not in ('geography','history')},'audio_emphasis':{k:v*(2 if k=='audio' else 1) for k,v in DEFAULT_WEIGHTS.items()}}
    order=list(range(len(arr))); random.Random(SEED).shuffle(order)
    path=root/'full_catalog_stress.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS stress(anchor INTEGER PRIMARY KEY, result TEXT NOT NULL)')
        done={a for a, in db.execute('SELECT anchor FROM stress')}; n=len(done)
        for i in order:
            aid=int(arr[i])
            if aid in done: continue
            if time.monotonic()>=deadline: break
            base=engine.score_catalog(aid)
            eligible=np.ones(len(arr),dtype=bool); eligible[i]=False
            for ar in artists[aid]: eligible[by_artist[ar]]=False
            baseline=top(base['ranking_score'],arr,eligible)
            # Verify the previously persisted exact ranking for every reference.
            expected=[r[0] for r in adj[aid]]
            if arr[baseline].tolist()!=expected or not np.allclose(base['ranking_score'][baseline],[r[1] for r in adj[aid]],rtol=1e-8,atol=1e-10):
                raise RuntimeError(f'Baseline index mismatch for {aid}')
            original=base['ranking_score']; s,e=base['similarities'],base['evidence']
            results={}; left=set(baseline.tolist()); denom=original[baseline].sum()
            def evaluate(name,ss,ee,weights,removed=None):
                r=calculate_connection_scores(ss,ee,weights=weights); idx=top(r['ranking_score'],arr,eligible)
                right=set(idx.tolist()); union=left|right
                results[name]={'ids':arr[idx].tolist(),'jaccard':len(left&right)/len(union) if union else None,'baseline_retention':float(original[idx].sum()/denom) if denom>0 else None,'coverage':float(r['evidence_coverage'][idx].mean()) if len(idx) else None,'removed_fraction':removed}
                return r['ranking_score']
            for name,w in configs.items(): evaluate(name,s,e,w)
            mask=(np.random.default_rng([SEED,aid]).random(e.shape)<.25)&(e>0)
            ss=s.copy(); ee=e.copy(); ss[mask]=np.nan; ee[mask]=0
            masked=evaluate('missing_25',ss,ee,DEFAULT_WEIGHTS,float(mask.sum()/np.count_nonzero(e)) if np.any(e>0) else None)
            if np.any(masked>original+1e-12): raise RuntimeError('Monotonicity failed')
            db.execute('INSERT INTO stress VALUES (?,?)',(aid,json.dumps(results,allow_nan=False,separators=(',',':'))))
            n+=1
            if n%100==0: db.commit()
            if n%1000==0: print(f'STRESS {n:,}/{len(arr):,}',flush=True)
        db.commit()
        sums=defaultdict(Counter); counts=defaultdict(Counter)
        for raw, in db.execute('SELECT result FROM stress'):
            for mode,r in json.loads(raw).items():
                for metric in ('jaccard','baseline_retention','coverage','removed_fraction'):
                    if r[metric] is not None: sums[mode][metric]+=r[metric]; counts[mode][metric]+=1
        n=db.execute('SELECT COUNT(*) FROM stress').fetchone()[0]
    save(root/'stress_summary.json',{'references':n,'catalog':len(ids),'complete':n==len(ids),'seed':SEED,'weights':configs,'summary':{m:{k:sums[m][k]/v for k,v in c.items()} for m,c in counts.items()},'limitations':['One seeded pair-dimension missingness trial per reference. Score retention is not human relevance. Stress subset, if incomplete, is seeded random order.']})
    return n==len(ids)


def run(args):
    from overnight_neighbors import verified_run,digest
    root=args.run_dir.expanduser().resolve(); log=args.after_log.expanduser().resolve()
    out=root/'discovery_followup'; out.mkdir(mode=0o700,exist_ok=True)
    # Preserve only one writer for all derived artifacts; hold neighbor lock to exclude a new precompute.
    with (out/'run.lock').open('a') as own, (root/'neighbors.lock').open('a') as lock:
        fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
        wait_end=time.monotonic()+2*3600
        while True:
            try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB); break
            except BlockingIOError:
                if time.monotonic()>wait_end: raise RuntimeError('Neighbor wait limit exceeded')
                print('WAITING for neighbor job',flush=True); time.sleep(30)
        if 'NEIGHBOR PRECOMPUTATION COMPLETE' not in log.read_text(): raise RuntimeError('No successful neighbor completion marker')
        manifest,album_count,audio_count=verified_run(root)
        from scripts.research_analysis import rows
        from scripts.evaluate_unified_connections import load_catalog_metadata
        meta=load_catalog_metadata(); ids=sorted(meta)
        if len(ids)!=album_count: raise RuntimeError('Catalog count mismatch')
        for r in meta.values(): r['countries']=set(c.strip().upper() for c in r['countries'] if c and c.strip())
        artists={a:set() for a in ids}
        for a,b in rows('SELECT album_id,artist_id FROM artist_albums'): artists[a].add(b)
        with np.load(root/'recording_audio_index.npz',allow_pickle=False) as data:
            audio_ids=set(data['ids'][data['eligible']].tolist())
        with sqlite3.connect((root/'neighbors.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
            prov=json.loads(db.execute("SELECT value FROM metadata WHERE key='provenance'").fetchone()[0])
            for key,value in {'snapshot_db':manifest['snapshot_db'],'snapshot_sha256':manifest['snapshot_sha256'],'source_sha256':manifest['source_archive_sha256'],'audio_sha256':manifest['artifact_sha256']['recording_audio_index.npz'],'k':20,'album_count':album_count,'audio_count':audio_count}.items():
                if prov.get(key)!=value: raise RuntimeError(f'Neighbor provenance mismatch: {key}')
            # Exact input fingerprint also guards resuming derived databases.
            identity={'neighbor_provenance':prov,'neighbor_db_sha256':digest(root/'neighbors.sqlite3'),'script_sha256':digest(Path(__file__).resolve())}
            p=out/'provenance.json'
            if p.exists() and json.loads(p.read_text())!=identity: raise RuntimeError('Derived checkpoint inputs changed')
            save(p,identity)
            deadline=time.monotonic()+args.hours*3600
            print('START index audit',flush=True)
            adj=audit(db,out,ids,audio_ids,artists)
        print('COMPLETE index audit',flush=True)
        print('START communities',flush=True); communities(out,ids,adj,meta); print('COMPLETE communities',flush=True)
        print('START listening journeys',flush=True); j=journeys(out,ids,adj,meta,artists,deadline); print(f'JOURNEYS complete={j}',flush=True)
        s=False
        if j and time.monotonic()<deadline:
            print('START full catalog stress',flush=True); s=stress(out,ids,adj,artists,deadline)
        save(out/'status.json',{'status':'complete' if j and s else 'budget_checkpoint','journeys_complete':j,'stress_complete':s})
        print('DISCOVERY FOLLOWUP COMPLETE' if j and s else 'TIME BUDGET REACHED; CHECKPOINT SAVED',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('command',choices=['run','self-test','status']); p.add_argument('--run-dir',type=Path); p.add_argument('--after-log',type=Path); p.add_argument('--hours',type=float,default=6); a=p.parse_args()
    if a.command=='self-test': self_test(); return
    if a.run_dir is None: p.error('--run-dir required')
    if a.command=='status':
        out=a.run_dir.expanduser()/'discovery_followup'
        for name in ('index_audit.json','journey_summary.json','stress_summary.json','status.json'):
            if (out/name).exists(): print(name, (out/name).read_text())
        for filename,table in [('listening_journeys.sqlite3','journeys'),('full_catalog_stress.sqlite3','stress')]:
            if (out/filename).exists():
                with sqlite3.connect((out/filename).resolve().as_uri()+'?mode=ro',uri=True,timeout=2) as db:
                    print(f'{table}: {db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:,} committed references')
        return
    if a.after_log is None or not 0<a.hours<=12: p.error('--after-log and 0 < --hours <= 12 required')
    os.umask(0o077); self_test(); run(a)

if __name__=='__main__': main()
