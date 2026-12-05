"""Read-only, bounded musical discovery experiments on a research snapshot."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
from time import perf_counter

import numpy as np

SEED = 42
AUDIO_FIELDS = ('bpm', 'danceability', 'onset_rate', 'average_loudness', 'dynamic_complexity')


def write_json(path, data):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


def top_indices(scores, ids, eligible, k=10):
    scores, ids, eligible = np.asarray(scores), np.asarray(ids), np.asarray(eligible, dtype=bool)
    pos = np.flatnonzero(eligible & np.isfinite(scores) & (scores > 0))
    return pos[np.lexsort((ids[pos], -scores[pos]))[:k]]


def overlap(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else None


def avg(xs):
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def distribution(values):
    counts = Counter(values)
    total = sum(counts.values())
    return {str(k): {'count': v, 'share': v / total} for k, v in sorted(counts.items())}


def exposure(selected, eligible, groups):
    a, b = distribution(groups[selected]), distribution(groups[eligible])
    return {g: {'result_share': a.get(g, {}).get('share', 0.0),
                'eligible_share': b.get(g, {}).get('share', 0.0),
                'difference': a.get(g, {}).get('share', 0.0) - b.get(g, {}).get('share', 0.0)}
            for g in sorted(set(a) | set(b))} if len(selected) else {}


def rank_experiment(out, per_stratum):
    from ml.connection_scoring import DIMENSIONS, DEFAULT_WEIGHTS, calculate_connection_scores
    from ml.unified_album_engine import load_unified_engine
    from scripts.evaluate_unified_connections import load_catalog_metadata, historical_period, geographical_group
    engine, _, _, _ = load_unified_engine()
    ids = np.asarray(engine.album_ids, dtype=np.int64)
    meta = load_catalog_metadata()
    strata = defaultdict(list)
    for aid in ids:
        row = meta[int(aid)]
        strata[historical_period(row['year']), geographical_group(row['countries'])].append(int(aid))
    rng = random.Random(SEED)
    refs = [(aid, group) for group, members in sorted(strata.items())
            for aid in rng.sample(sorted(members), min(per_stratum, len(members)))]
    if not refs:
        raise RuntimeError('Empty reference sample')
    geo = np.array([geographical_group(meta[int(a)]['countries']) for a in ids])
    period = np.array([historical_period(meta[int(a)]['year']) for a in ids])
    artists = [set(engine.baseline.artists.get(int(a), ())) for a in ids]
    configs = {'default': DEFAULT_WEIGHTS, 'genre_only': {'genre': 1.0},
               'musical_hybrid': {d: DEFAULT_WEIGHTS[d] for d in ('genre','instrument','audio')}}
    for d in DIMENSIONS:
        for factor in (.75, 1.25):
            configs[f'{d}_{factor}'] = {k: v * (factor if k == d else 1) for k, v in DEFAULT_WEIGHTS.items()}
    results = defaultdict(list)
    digest = hashlib.sha256(ids.astype('<i8').tobytes())
    # Persist per-reference records, not a dense all-pairs matrix.
    for n, (aid, group) in enumerate(refs, 1):
        result = engine.score_catalog(aid)
        s, e = result['similarities'], result['evidence']
        base = result['ranking_score']
        ref_artists = set(engine.baseline.artists.get(aid, ()))
        eligible = np.array([int(a) != aid and not (ref_artists & x) for a, x in zip(ids, artists)])
        base_top = top_indices(base, ids, eligible)
        digest.update(np.array([aid], dtype='<i8').tobytes())
        digest.update(np.nan_to_num(s, nan=-1).astype('<f8').tobytes())
        digest.update(e.astype('<f8').tobytes())
        digest.update(eligible.tobytes())
        def evaluate(name, ss, ee, weights, trial=None, removed=None):
            r = calculate_connection_scores(ss, ee, weights=weights)
            idx = top_indices(r['ranking_score'], ids, eligible)
            denom = base[base_top].sum()
            rec = {'reference_id': aid, 'reference_group': list(group), 'trial': trial,
                   'count': len(idx), 'ids': ids[idx].tolist(), 'overlap': overlap(base_top, idx),
                   'retention': float(base[idx].sum()/denom) if denom > 0 else None,
                   'top_one_retained': bool(len(idx) and idx[0] == base_top[0]) if len(base_top) else None,
                   'mean_coverage': avg(r['evidence_coverage'][idx].tolist()),
                   'mean_strength': avg(r['observed_strength'][idx].tolist()),
                   'mean_shared_rank_displacement': avg([abs(i-j) for i,a in enumerate(base_top) for j,b in enumerate(idx) if a==b]),
                   'removed_fraction': removed, 'geo': exposure(idx, eligible, geo),
                   'period': exposure(idx, eligible, period)}
            results[name].append(rec)
        for name, w in configs.items():
            evaluate(name, s, e, w)
        for probability in (.10, .25, .50):
            for trial in range(3):
                mask = (np.random.default_rng([SEED, aid, trial]).random(e.shape) < probability) & (e > 0)
                ss, ee = s.copy(), e.copy()
                ss[mask], ee[mask] = np.nan, 0
                masked = calculate_connection_scores(ss, ee)['ranking_score']
                if np.any(masked > base + 1e-12):
                    raise RuntimeError('Evidence monotonicity violated')
                evaluate(f'missing_{probability:.2f}', ss, ee, DEFAULT_WEIGHTS, trial,
                         float(mask.sum()/np.count_nonzero(e)) if np.any(e > 0) else None)
        print(f'Ranking {n}/{len(refs)}: {aid}', flush=True)
    def summarize(rows):
        return {'experiments': len(rows), 'query_coverage': avg([r['count'] > 0 for r in rows]),
                **{key: avg([r[key] for r in rows]) for key in ('overlap','retention','top_one_retained','mean_coverage','mean_strength','mean_shared_rank_displacement','removed_fraction')},
                'distinct_results': len({a for r in rows for a in r['ids']}),
                **{kind: {g: avg([r[kind][g]['difference'] for r in rows if g in r[kind]])
                          for g in sorted({g for r in rows for g in r[kind]})} for kind in ('geo','period')}}
    report = {'catalog_size': len(ids), 'seed': SEED, 'per_stratum': per_stratum, 'top_k': 10,
              'reference_count': len(refs), 'stratum_populations': {str(k): len(v) for k,v in strata.items()},
              'input_fingerprint': digest.hexdigest(), 'weights': configs, 'catalog_geography': distribution(geo),
              'catalog_periods': distribution(period), 'summary': {k: summarize(v) for k,v in results.items()},
              'by_reference_group': {k: {str(g): summarize([r for r in v if tuple(r['reference_group']) == g])
                                         for g in sorted({tuple(r['reference_group']) for r in v})} for k,v in results.items()},
              'details': results, 'limitations': ['Stratified sample, not population representative',
                  'Missingness simulated per pair/dimension; not a real-world missingness mechanism',
                  'Exposure differences are relative to eligible albums, not a normative fairness target',
                  'Retention measures baseline mathematical utility, not human relevance']}
    write_json(out/'ranking.json', report)


def rows(query, params=()):
    from database.connection import get_connection
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        cur.execute(query, params)
        result = cur.fetchall()
        conn.rollback()
        return result


def add_credit_group(graph, members, cap=20):
    from itertools import combinations
    members = sorted(set(members))
    if not 2 <= len(members) <= cap:
        return False
    for a,b in combinations(members, 2):
        old = graph.get_edge_data(a,b,default={})
        graph.add_edge(a,b, weight=old.get('weight',0.0)+1/(len(members)-1),
                       shared_recordings=old.get('shared_recordings',0)+1)
    return True


def network_experiment(out, samples):
    import networkx as nx
    artists = {a: {'name': name, 'country': (country or '').strip().upper()}
               for a,name,country in rows('SELECT artist_id,name,country FROM artists ORDER BY artist_id')}
    direct = nx.Graph()
    direct.add_nodes_from(artists)
    for a,b,kind in rows('SELECT source_artist_id,target_artist_id,relationship_type FROM artist_relationships ORDER BY source_artist_id,target_artist_id,relationship_type'):
        if a == b: continue
        previous = direct.get_edge_data(a,b,default={})
        direct.add_edge(a,b,weight=1.0,types=sorted(set(previous.get('types',[]))|{kind}))
    credit = nx.Graph()
    credit.add_nodes_from(artists)
    roles = ['instrument','vocal','producer','conductor','performing orchestra','arranger','performer','mix','recording','engineer','programming','instrument arranger','vocal arranger','orchestrator','remixer','composer']
    groups = rows('''SELECT recording_id,array_agg(DISTINCT artist_id ORDER BY artist_id)
                     FROM music_credits WHERE recording_id IS NOT NULL AND role = ANY(%s)
                     GROUP BY recording_id ORDER BY recording_id''',(roles,))
    included = sum(add_credit_group(credit,members) for _,members in groups)
    report = {'projection': {'roles':roles,'max_contributors':20,'recording_groups':len(groups),
                             'included_groups':included,'skipped_groups':len(groups)-included,
                             'edge_weight':'sum of 1/(group_size-1) per shared recording'},'layers':{}}
    for name,g in [('documented',direct),('recording_co_credit',credit)]:
        active = g.subgraph([a for a in g if g.degree(a)>0]).copy()
        components = sorted(nx.connected_components(g),key=lambda c:(-len(c),min(c)))
        known = [(a,b) for a,b in active.edges if artists[a]['country'] and artists[b]['country']]
        cross = [(a,b) for a,b in known if artists[a]['country'] != artists[b]['country']]
        data = {'nodes':g.number_of_nodes(),'edges':g.number_of_edges(),'isolates':nx.number_of_isolates(g),
                'components':len(components),'largest_component':len(components[0]) if components else 0,
                'known_country_edges':len(known),'different_country_edges':len(cross),
                'different_country_share':len(cross)/len(known) if known else None}
        if active.number_of_edges():
            communities = nx.community.louvain_communities(active,weight='weight',seed=SEED)
            communities = sorted(communities,key=lambda c:(-len(c),min(c)))
            membership = {a:i for i,c in enumerate(communities) for a in c}
            k = min(samples,len(active))
            # Unweighted shortest paths; community detection uses edge weights.
            between = nx.betweenness_centrality(active,k=k,seed=SEED,weight=None)
            data.update(communities=len(communities),modularity=float(nx.community.modularity(active,communities,weight='weight')),
                        community_sizes=[len(c) for c in communities],betweenness_sample_size=k,
                        top_bridges=[{'artist_id':a,**artists[a],'betweenness':float(between[a]),'degree':g.degree(a),
                                      'community':membership[a]} for a in sorted(between,key=lambda a:(-between[a],a))[:50]],
                        cross_country_examples=[{'left':a,'right':b,'evidence':dict(g[a][b])}
                                                for a,b in sorted(cross,key=lambda p:(-g[p[0]][p[1]]['weight'],p))[:50]])
            write_json(out/f'network_{name}_membership.json',{str(a):i for a,i in membership.items()})
        report['layers'][name]=data
        print(f'Network {name}: {data["nodes"]} nodes, {data["edges"]} edges',flush=True)
    report['limitations']=['Edges are observed relationships or co-credits, not proven influence or friendship',
                           'Undirected projection ignores relationship direction and time; no causal or temporal evolution claim',
                           'Sampled unweighted betweenness is approximate; isolated artists omitted from community analysis',
                           'Country associations are not recording locations; unknown countries excluded from cross-country share']
    write_json(out/'network.json',report)


def audio_scores(matrix, reference, scales):
    shared = np.isfinite(matrix) & np.isfinite(reference)
    count = shared.sum(axis=1)
    distance = np.where(shared,np.abs(matrix-reference)/scales,0).sum(axis=1)
    strength = np.exp(-np.divide(distance,count,out=np.zeros(len(matrix)),where=count>0))
    eligible = shared[:,0] & (count >= 3)
    score = np.where(eligible,strength*count/matrix.shape[1],0)
    return score,count


def recording_experiment(out, samples):
    data=rows('''SELECT recording_id,bpm,danceability,onset_rate,average_loudness,dynamic_complexity,key_key,key_scale
                 FROM recording_audio_features ORDER BY recording_id''')
    if not data: raise RuntimeError('No audio data')
    ids=np.array([r[0] for r in data],dtype=np.int64)
    matrix=np.array([r[1:6] for r in data],dtype=float)
    matrix[~np.isfinite(matrix)]=np.nan
    matrix[(matrix[:,0]<20)|(matrix[:,0]>400),0]=np.nan
    scales=np.nanpercentile(matrix,75,axis=0)-np.nanpercentile(matrix,25,axis=0)
    scales=np.where(np.isfinite(scales)&(scales>0),scales,1.0)
    eligible=np.isfinite(matrix[:,0]) & (np.isfinite(matrix).sum(axis=1)>=3)
    positions=np.flatnonzero(eligible)
    if not len(positions): raise RuntimeError('No comparable recording profiles')
    refs=np.random.default_rng(SEED).choice(positions,size=min(samples,len(positions)),replace=False)
    details=[]
    for pos in refs:
        score,count=audio_scores(matrix,matrix[pos],scales)
        mask=eligible.copy(); mask[pos]=False
        idx=top_indices(score,ids,mask)
        tempo=np.exp(-np.abs(matrix[:,0]-matrix[pos,0])/scales[0])
        bpm_idx=top_indices(tempo,ids,mask)
        details.append({'reference_id':int(ids[pos]),'reference_bpm':float(matrix[pos,0]),
                        'bpm_baseline_overlap':overlap(idx,bpm_idx),
                        'neighbors':[{'recording_id':int(ids[i]),'score':float(score[i]),'shared_features':int(count[i]),
                                      'bpm_delta':float(abs(matrix[i,0]-matrix[pos,0])),
                                      'same_reported_key_and_scale':bool(data[pos][6] and data[pos][7] and data[pos][6:8]==data[i][6:8])
                                          if all(data[pos][6:8]) and all(data[i][6:8]) else None} for i in idx]})
    np.savez_compressed(out/'recording_audio_index.npz',ids=ids,matrix=matrix,scales=scales,eligible=eligible,
                        fields=np.array(AUDIO_FIELDS))
    write_json(out/'recordings.json',{'audio_rows':len(ids),'eligible_rows':int(eligible.sum()),'fields':AUDIO_FIELDS,
               'scales':scales.tolist(),'references':len(details),'field_coverage':np.isfinite(matrix).sum(axis=0).tolist(),
               'mean_bpm_baseline_overlap':avg([r['bpm_baseline_overlap'] for r in details]),
               'details':details,'limitations':['Heuristic audio score, not validated listener similarity or mixability',
                'BPM required, at least three comparable numeric features; key agreement is descriptive only',
                'No audio files, beat alignment, lyrics or instrumentation in this prototype; duplicate works may occur']})


def catalog_audit(out):
    tables = ('artists','albums','genres','album_genres','album_releases','recordings','release_recordings',
              'music_credits','music_credit_instruments','artist_relationships','musical_works','artist_work_relationships',
              'recording_work_relationships','recording_audio_features','historical_entities','historical_statements',
              'recording_lyrics','lyric_semantic_profiles','lyric_insights','catalog_depth_references','entity_article_enrichment')
    counts = {name: rows(f'SELECT COUNT(*) FROM {name}')[0][0] for name in tables}
    data = rows("""WITH dated AS (
        SELECT a.album_id, CASE WHEN a.release_date_raw ~ '^[0-9]{4}($|-)'
          THEN LEFT(a.release_date_raw,4)::int ELSE EXTRACT(YEAR FROM a.release_date)::int END AS year
        FROM albums a
    ), cohorts AS (
        SELECT album_id, CASE WHEN year BETWEEN 1000 AND 2100 THEN (year/10)*10 END AS decade FROM dated
    ), country AS (
        SELECT aa.album_id, bool_or(NULLIF(TRIM(ar.country),'') IS NOT NULL) AS known,
               bool_or(UPPER(TRIM(ar.country))='US') AS us
        FROM artist_albums aa JOIN artists ar USING(artist_id) GROUP BY aa.album_id
    ), genre AS (SELECT DISTINCT album_id FROM album_genres), audio AS (
        SELECT album_id, bpm_coverage FROM album_audio_profiles
    )
    SELECT c.decade, COUNT(*), COUNT(*) FILTER (WHERE co.known), COUNT(*) FILTER (WHERE co.us),
           COUNT(g.album_id), COUNT(*) FILTER (WHERE au.bpm_coverage >= .5)
    FROM cohorts c LEFT JOIN country co USING(album_id) LEFT JOIN genre g USING(album_id)
    LEFT JOIN audio au USING(album_id) GROUP BY c.decade ORDER BY c.decade NULLS LAST""")
    cohorts = [dict(zip(('decade','albums','known_country','us_associated','genre_covered','bpm_coverage_at_least_half'),r)) for r in data]
    if sum(r['albums'] for r in cohorts)!=counts['albums']:
        raise RuntimeError('Album cohort counts do not reconcile')
    write_json(out/'catalog_audit.json',{'table_counts':counts,'decades':cohorts,
              'article_status':{'depth':[list(r) for r in rows('SELECT entity_kind,status,COUNT(*) FROM catalog_depth_references GROUP BY 1,2 ORDER BY 1,2')],
                                'entity':[list(r) for r in rows('SELECT entity_kind,status,COUNT(*) FROM entity_article_enrichment GROUP BY 1,2 ORDER BY 1,2')]},
              'limitations':['Decades describe stored release dates and coverage, not historical population or causal musical evolution',
                             'US association means at least one credited artist with a stored US country code']})


def lyric_audit(out):
    data=rows('''SELECT p.model_name,p.model_revision,p.processor_version,p.max_tokens,
                       COUNT(*),COUNT(DISTINCT l.recording_id),MAX((SELECT MAX(n) FROM unnest(p.section_token_counts) n)),
                       COUNT(*) FILTER (WHERE p.max_tokens < ANY(p.section_token_counts))
                FROM lyric_semantic_profiles p JOIN recording_lyrics l USING(lyric_id)
                WHERE l.identity_status='approved' AND l.rights_status='verified' AND l.storage_permitted
                  AND l.analysis_permitted AND l.lyrics_text IS NOT NULL AND p.content_sha256=l.content_sha256
                GROUP BY 1,2,3,4 ORDER BY 1,2,3,4''')
    write_json(out/'lyric_profile_audit.json',{'configurations':[dict(zip(('model','revision','processor','token_budget','profiles','distinct_recordings','max_stored_section_tokens','over_budget_profiles'),r)) for r in data],
               'limitations':['Structural audit only; does not independently verify text hashes or actual prefixed inference token lengths',
                              'No lyrical text or embeddings exported by this audit; no new rights approval']})
    if any(r[-1] for r in data): raise RuntimeError('Stored section token budget exceeded')


def segmentation_probe(out):
    """Check actual encoder inputs with synthetic, non-lyrical multilingual text."""
    from ml.lyrical_semantics import LyricalSemanticProcessor, MODEL_ID, MODEL_REVISION
    from ml.lyrical_model_cache import get_lyrical_model
    model = get_lyrical_model(MODEL_ID, revision=MODEL_REVISION, device='cpu', local_files_only=True)
    class Guard:
        tokenizer = model.tokenizer
        max_seq_length = model.max_seq_length
        def encode(self, texts, **kwargs):
            lengths = [len(self.tokenizer.encode(t,add_special_tokens=True,truncation=False)) for t in texts]
            if any(n > min(256,self.max_seq_length) for n in lengths):
                raise RuntimeError('Oversized passage reached model inference')
            self.lengths = lengths
            return model.encode(texts,**kwargs)
    guard=Guard()
    processor=LyricalSemanticProcessor(guard,max_tokens=256)
    probes={'long_english': ('The museum opened a new exhibition about weather and architecture. '*150).strip(),
            'long_multilingual': ('La biblioteca conserva mapas históricos. 今日は図書館で歴史を研究します。 '*100).strip(),
            'long_no_spaces': '図書館で歴史を研究します。'*180}
    checks=[]
    for name,text in probes.items():
        sections=processor.split_sections(text)
        if ''.join(''.join(s.split()) for s in sections)!=''.join(text.split()):
            raise RuntimeError('Non-whitespace text lost during segmentation')
        profile=processor.analyze(text)
        if profile['section_count']!=len(sections) or len(guard.lengths)!=len(sections):
            raise RuntimeError('Section count mismatch')
        if not np.isclose(np.linalg.norm(profile['song_embedding']),1.0,atol=1e-5):
            raise RuntimeError('Song embedding norm mismatch')
        checks.append({'case':name,'sections':len(sections),'max_prefixed_inference_tokens':max(guard.lengths),
                       'embedding_dimensions':int(profile['embedding_dimensions'])})
    write_json(out/'segmentation_probe.json',{'model':MODEL_ID,'revision':MODEL_REVISION,'checks':checks,
              'limitations':['Synthetic probes verify current processing behavior, not every stored profile or semantic relevance']})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['catalog','ranking','network','recordings','lyrics','segmentation'])
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--snapshot-db',required=True)
    p.add_argument('--per-stratum',type=int,default=4)
    p.add_argument('--samples',type=int,default=128)
    a=p.parse_args()
    if not 1<=a.per_stratum<=10 or not 1<=a.samples<=512: p.error('Invalid sample size')
    if not a.snapshot_db.startswith('mce_research_'): p.error('Research clone required')
    if rows('SELECT current_database(), current_setting(\'default_transaction_read_only\')') != [(a.snapshot_db,'on')]:
        raise RuntimeError('Expected read-only research clone')
    a.output.mkdir(parents=True,exist_ok=True)
    start=perf_counter()
    if a.stage=='catalog':catalog_audit(a.output)
    elif a.stage=='ranking':rank_experiment(a.output,a.per_stratum)
    elif a.stage=='network':network_experiment(a.output,a.samples)
    elif a.stage=='recordings':recording_experiment(a.output,a.samples)
    elif a.stage=='lyrics':lyric_audit(a.output)
    else:segmentation_probe(a.output)
    print(f'{a.stage} COMPLETE in {perf_counter()-start:.2f}s',flush=True)


if __name__=='__main__':main()
