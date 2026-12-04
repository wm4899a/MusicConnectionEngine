#!/usr/bin/env python3
"""Bounded, resumable local research queue. Run from repository root via .venv Python.
Reference articles are stored separately; no historical approvals or inferred genres.
"""
import csv
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from uuid import UUID

ROOT = Path.cwd()
SELF = Path(__file__).resolve()
QID = re.compile(r'Q[1-9][0-9]*\Z')
DDL = '''CREATE TABLE IF NOT EXISTS catalog_depth_references (
 entity_kind text NOT NULL CHECK (entity_kind IN ('album','artist','history')),
 entity_id bigint NOT NULL, musicbrainz_id uuid, wikidata_id text,
 status text NOT NULL CHECK (status IN ('complete','no_article','no_match','ambiguous','unverified')),
 wikidata_description text, wikidata_claims jsonb NOT NULL DEFAULT '{}',
 article_title text, article_revision bigint, article_extract text, article_url text,
 article_license text, retrieved_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (entity_kind,entity_id)
)'''
UPSERT = '''INSERT INTO catalog_depth_references
(entity_kind,entity_id,musicbrainz_id,wikidata_id,status,wikidata_description,wikidata_claims,
 article_title,article_revision,article_extract,article_url,article_license)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT (entity_kind,entity_id) DO UPDATE SET musicbrainz_id=excluded.musicbrainz_id,
 wikidata_id=excluded.wikidata_id,status=excluded.status,wikidata_description=excluded.wikidata_description,
 wikidata_claims=excluded.wikidata_claims,article_title=excluded.article_title,
 article_revision=excluded.article_revision,article_extract=excluded.article_extract,
 article_url=excluded.article_url,article_license=excluded.article_license,retrieved_at=now()
WHERE catalog_depth_references.status <> 'complete' '''


def chunks(values,n):
    for i in range(0,len(values),n):
        yield values[i:i+n]


def claim_ids(entity,prop):
    return {s['mainsnak']['datavalue']['value'].lower()
            for s in entity.get('claims',{}).get(prop,[])
            if s.get('rank') != 'deprecated'
            and isinstance(s.get('mainsnak',{}).get('datavalue',{}).get('value'),str)}


def matching_qids(payload,mbids):
    matches = {m:set() for m in mbids}
    for row in payload['results']['bindings']:
        m = row['mbid']['value'].lower()
        q = row['item']['value'].rsplit('/',1)[-1]
        if m in matches and QID.fullmatch(q):
            matches[m].add(q)
    return matches


def reference_worker(kind):
    import requests
    from psycopg.types.json import Jsonb
    from database.connection import get_connection
    from data_pipeline.runners.enrich_exploration import request_json, verified_article, HEADERS
    # Read only current IDs. No name matching. Checkpoint successful and negative results.
    targets_sql = {
        'album': '''SELECT a.album_id,a.musicbrainz_id::text FROM albums a
          WHERE a.musicbrainz_id IS NOT NULL AND NOT EXISTS
          (SELECT 1 FROM catalog_depth_references r WHERE r.entity_kind='album' AND r.entity_id=a.album_id
          AND r.musicbrainz_id=a.musicbrainz_id)
          ORDER BY CASE WHEN lower(a.primary_type)='album' THEN 0 ELSE 1 END,a.album_id''',
        'artist': '''SELECT a.artist_id,a.musicbrainz_id::text FROM artists a
          WHERE a.musicbrainz_id IS NOT NULL AND a.wikidata_id IS NULL AND NOT EXISTS
          (SELECT 1 FROM catalog_depth_references r WHERE r.entity_kind='artist' AND r.entity_id=a.artist_id
          AND r.musicbrainz_id=a.musicbrainz_id)
          ORDER BY a.artist_id''',
        'history': '''WITH candidates AS (
          SELECT entity_id, 100000 AS priority FROM historical_context_registry
          UNION ALL SELECT entity_id,COUNT(DISTINCT artist_id)::integer FROM historical_statements
          WHERE statement_rank <> 'deprecated' AND property_name IN
          ('participant_in','movement','significant_event','conflict','time_period','affiliation') GROUP BY entity_id
          ), ranked AS (SELECT entity_id,MAX(priority) AS priority FROM candidates GROUP BY entity_id)
          SELECT e.entity_id,e.wikidata_id FROM ranked c JOIN historical_entities e USING(entity_id)
          WHERE NOT EXISTS (SELECT 1 FROM catalog_depth_references r WHERE r.entity_kind='history'
          AND r.entity_id=e.entity_id AND r.wikidata_id=e.wikidata_id)
          ORDER BY c.priority DESC,e.entity_id LIMIT 300'''
    }
    prop = {'album':'P436','artist':'P434'}.get(kind)
    with get_connection() as conn, requests.Session() as session:
        session.headers.update(HEADERS)
        with conn.cursor() as cur:
            cur.execute(targets_sql[kind]); targets = cur.fetchall()
        conn.rollback()
        print(f'{kind}: {len(targets):,} targets queued',flush=True)
        def store(cur,eid,mbid,qid,status,e=None,p=None):
            e=e or {}; p=p or {}; ok=status=='complete'
            cur.execute(UPSERT,(kind,eid,mbid,qid,status,e.get('descriptions',{}).get('en',{}).get('value'),
                Jsonb(e.get('claims',{})),p.get('title') if ok else None,p.get('lastrevid') if ok else None,
                p['extract'].strip() if ok else None,'https://en.wikipedia.org/w/index.php?oldid='+str(p['lastrevid']) if ok else None,
                'CC BY-SA 4.0; see article history and licensing' if ok else None))
        for batch in chunks(targets,100 if prop else 20):
            if prop:
                ids=[str(UUID(m)) for _,m in batch]
                query='SELECT ?mbid ?item WHERE { VALUES ?mbid { '+ ' '.join('"'+m+'"' for m in ids)+' } ?item wdt:'+prop+' ?mbid . }'
                # Only exact external-ID matches, never title/name search.
                result=request_json(session,'https://query.wikidata.org/sparql',{'query':query,'format':'json'})
                matches=matching_qids(result,ids)
                time.sleep(2)
            else:
                matches={q:{q} for _,q in batch if q and QID.fullmatch(q)}
            verified=[]; unresolved=[]
            for eid,key in batch:
                options=matches.get(key,set())
                if len(options)!=1:
                    unresolved.append((eid,key if prop else None,None,'ambiguous' if options else 'no_match'))
                else:
                    verified.append((eid,key if prop else None,next(iter(options))))
            with conn.cursor() as cur:
                for row in unresolved: store(cur,*row)
            conn.commit()
            for group in chunks(verified,15):
                qids=list(dict.fromkeys(q for _,_,q in group))
                entities=request_json(session,'https://www.wikidata.org/w/api.php',{
                    'action':'wbgetentities','ids':'|'.join(qids),'props':'descriptions|claims|sitelinks',
                    'languages':'en','sitefilter':'enwiki','format':'json'})['entities']
                time.sleep(1.5)
                eligible={q:e for q,e in entities.items() if q in qids and 'missing' not in e}
                titles=list(dict.fromkeys(e['sitelinks']['enwiki']['title'] for e in eligible.values()
                    if e.get('sitelinks',{}).get('enwiki',{}).get('title')))
                pages={}
                if titles:
                    data=request_json(session,'https://en.wikipedia.org/w/api.php',{
                        'action':'query','prop':'extracts|pageprops|info','exintro':1,'explaintext':1,
                        'exlimit':'max','titles':'|'.join(titles),'redirects':1,'format':'json','formatversion':2})
                    pages={p.get('pageprops',{}).get('wikibase_item'):p for p in data['query']['pages']}
                    time.sleep(1.5)
                with conn.cursor() as cur:
                    for eid,mbid,q in group:
                        e=eligible.get(q); p=pages.get(q)
                        if not e or (prop and claim_ids(e,prop)!={mbid}):
                            store(cur,eid,mbid,q,'unverified'); continue
                        if kind=='artist':
                            # Only previously unmapped artists, no duplicate Wikidata IDs.
                            cur.execute('''UPDATE artists SET wikidata_id=%s WHERE artist_id=%s AND musicbrainz_id=%s
                                AND wikidata_id IS NULL AND NOT EXISTS (SELECT 1 FROM artists WHERE wikidata_id=%s)''',(q,eid,mbid,q))
                            if cur.rowcount!=1:
                                store(cur,eid,mbid,q,'unverified'); continue
                        if kind=='album':
                            cur.execute('SELECT 1 FROM albums WHERE album_id=%s AND musicbrainz_id=%s',(eid,mbid))
                            if not cur.fetchone(): continue
                        ok=verified_article(p,q)
                        status='complete' if ok else ('unverified' if e.get('sitelinks',{}).get('enwiki') else 'no_article')
                        store(cur,eid,mbid,q,status,e,p)
                conn.commit()
            print(f'{kind}: processed batch of {len(batch)} ({len(verified)} identity candidates)',flush=True)


def summary():
    from database.connection import get_connection
    queries=[('artists','SELECT COUNT(*) FROM artists'),('album genre coverage','SELECT COUNT(DISTINCT album_id) FROM album_genres'),
        ('musical credits','SELECT COUNT(*) FROM music_credits'),('artists with Wikidata ID','SELECT COUNT(wikidata_id) FROM artists'),
        ('instrument links','SELECT COUNT(*) FROM music_credit_instruments'),('article coverage', 'SELECT entity_kind,status,COUNT(*) FROM entity_article_enrichment GROUP BY 1,2 ORDER BY 1,2'),
        ('new reference coverage','SELECT entity_kind,status,COUNT(*) FROM catalog_depth_references GROUP BY 1,2 ORDER BY 1,2')]
    with get_connection() as conn, conn.cursor() as cur:
        for label,sql in queries:
            cur.execute(sql); print(label,cur.fetchall(),flush=True)
        conn.rollback()


def controller():
    from database.connection import get_connection
    from psycopg.types.json import Jsonb
    if not (ROOT/'app/main.py').is_file() or not (ROOT/'tests').is_dir():
        raise SystemExit('Run from the MusicConnectionEngine repository root')
    (ROOT/'logs').mkdir(exist_ok=True); (ROOT/'backups').mkdir(exist_ok=True)
    lock=ROOT/'logs/.overnight_enrichment.lock'
    try: lock.mkdir()
    except FileExistsError: raise SystemExit('Another overnight job holds the shared lock. Inspect before removing.')
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    out=ROOT/'logs'/('depth_'+stamp); out.mkdir()
    results=[]
    def stage(label,args,minutes):
        print(f'\nSTART {label}',flush=True)
        with (out/(label+'.log')).open('w') as f:
            # Inherit no stdin. Kill entire child process group on timeout/interruption.
            p=subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True,env={**os.environ,'PYTHONPATH':str(ROOT)})
            try:
                deadline=time.monotonic()+minutes*60
                while True:
                    remaining=deadline-time.monotonic()
                    if remaining<=0: raise subprocess.TimeoutExpired(args,minutes*60)
                    try:
                        rc=p.wait(timeout=min(60,remaining)); break
                    except subprocess.TimeoutExpired:
                        print(f'{label}: still running; details in {out/(label+".log")}',flush=True)
            except (subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
                os.killpg(p.pid,signal.SIGTERM)
                try: p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL); p.wait()
                rc=124
                if isinstance(exc,KeyboardInterrupt): raise
        results.append((label,rc)); print(f'END {label}: exit {rc}; log {out/(label+".log")}',flush=True)
        with (out/'stage_results.csv').open('w',newline='') as f:
            writer=csv.writer(f); writer.writerow(['stage','exit_code']); writer.writerows(results)
        return rc
    py=[sys.executable,'-u']
    module=lambda m,*args:py+['-m',m,*args]
    try:
        # The lock coordinates this project’s scheduled jobs; also look for manual importers.
        active=subprocess.run(['pgrep','-f','[p]ython.*data_pipeline\\.(runners\\.|album_metadata\\.import_|historical\\.acquire_metadata)'],capture_output=True,text=True)
        if active.returncode==0: raise RuntimeError('Another importer is active: '+active.stdout.strip())
        if stage('preflight_tests',module('pytest','tests','-q'),10): raise RuntimeError('Preflight tests failed')
        backup=ROOT/'backups'/('pre_depth_'+stamp+'.dump')
        if stage('backup',['pg_dump','-Fc','-d','music_connection_engine','-f',str(backup)],20): raise RuntimeError('Backup failed')
        if stage('backup_listing',['pg_restore','-l',str(backup)],5): raise RuntimeError('Backup listing failed')
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(DDL)
            cur.execute('EXPLAIN '+UPSERT,('album',0,None,None,'no_match',None,Jsonb({}),None,None,None,None,None))
            conn.commit()
        summary()
        # Sequential writers; fixed budgets keep this queue below roughly eight hours.
        stage('history_references',py+[str(SELF),'--worker','history'],35)
        stage('album_descriptions',py+[str(SELF),'--worker','album'],150)
        # Limit refers to the first N stored recordings AND releases, not number of new artists.
        stage('personnel',module('data_pipeline.album_metadata.import_bulk_credits','--apply','--allow-new-artists','--limit','2000'),55)
        stage('refresh_primary_credits',module('data_pipeline.runners.recover_catalog_evidence','--apply','--credits-only','--out',str(out/'credit_review')),15)
        stage('instrument_backfill',module('data_pipeline.runners.backfill_credit_instruments','--apply'),25)
        stage('artist_identities',py+[str(SELF),'--worker','artist'],65)
        stage('artist_biographies',module('data_pipeline.runners.enrich_exploration','artist','--apply'),35)
        stage('historical_metadata',module('data_pipeline.historical.acquire_metadata','--max-batches','30','--delay','2'),20)
        stage('final_tests',module('pytest','tests','-q'),10)
        stage('analytical_coverage',py+['-c', '''import numpy as np
from app.connection_engine import load_connections
from app.explore import sonic_model
from app.historical_recommendations import load_historical_model
n=load_connections(); print('Network artists:',len(n.by_artist),'/',len(n.artists))
s,*_=sonic_model(); b=s.baseline; ids=b.album_ids
g={a for a in ids if b.genres.get(a)}; i={a for a in ids if b.instruments.get(a)}
a={aid for j,aid in enumerate(ids) if np.isfinite(s.audio_matrix[j]).any()}
print('Album genre/instrument/audio/any/all:',len(g),len(i),len(a),len(g|i|a),len(g&i&a),'/',len(ids))
h=load_historical_model(); print('Historical coverage:',int(np.count_nonzero(h['features']['available'])),'/',len(h['artists']))
'''],5)
        summary()
        failed=[name for name,rc in results if rc]
        print('OVERNIGHT DEPTH QUEUE FINISHED',flush=True)
        print('Incomplete stages:',failed or 'none',flush=True)
        print('Reports:',out,flush=True)
        return 1 if failed else 0
    finally:
        lock.rmdir()


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    if len(sys.argv)==3 and sys.argv[1]=='--worker' and sys.argv[2] in ('album','artist','history'):
        reference_worker(sys.argv[2])
    elif len(sys.argv)==1:
        raise SystemExit(controller())
    else: raise SystemExit('Usage: python scripts/overnight_depth.py')
