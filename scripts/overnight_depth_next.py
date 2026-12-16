#!/usr/bin/env python3
"""Local catalog gap recovery in a new staging DB, after discovery handoff."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import tarfile
from datetime import datetime, timezone
from collections import Counter, defaultdict

TABLES = ('artists','albums','album_releases','recordings','release_recordings',
          'album_genres','music_credits','music_credit_instruments','artist_relationships',
          'artist_work_relationships','recording_work_relationships','musical_works',
          'artist_area_associations','catalog_depth_references','entity_article_enrichment',
          'recording_lyrics','lyric_semantic_profiles')
JOBS = (
    ('personnel','data_pipeline.album_metadata.import_bulk_credits',('--apply','--allow-new-artists')),
    ('primary_credits','data_pipeline.runners.recover_catalog_evidence',('--apply','--credits-only')),
    ('relationships','data_pipeline.runners.import_bulk_relationships',('--apply',)),
    ('instruments','data_pipeline.runners.backfill_credit_instruments',('--apply',)),
    ('local_geography','data_pipeline.runners.enrich_exploration',('local','--apply')),
)


def utc(): return datetime.now(timezone.utc).isoformat()


def save(path,data):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(data,indent=2,allow_nan=False)); tmp.replace(path)


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def columns(schema,table):
    match=re.search(r'^CREATE TABLE (?:musicbrainz\.)?'+re.escape(table)+r'\s*\((.*?)^\);',schema,re.M|re.S)
    if not match: raise ValueError('Missing source schema: '+table)
    names=[]
    for line in match.group(1).splitlines():
        m=re.match(r'^\s*([a-z_][a-z_0-9]*)\s+\S',line)
        if m: names.append(m.group(1))
    if not names: raise ValueError('Empty source schema: '+table)
    return names


def handoff(text,state):
    lines={line.strip() for line in text.splitlines()}
    return ((state=='complete' and 'DISCOVERY FOLLOWUP COMPLETE' in lines) or
            (state=='budget_checkpoint' and 'TIME BUDGET REACHED; CHECKPOINT SAVED' in lines))


def self_test():
    assert columns('CREATE TABLE release (\n id integer,\n gid uuid,\n release_group integer\n);','release')==['id','gid','release_group']
    assert handoff('DISCOVERY FOLLOWUP COMPLETE\n','complete')
    assert handoff('TIME BUDGET REACHED; CHECKPOINT SAVED\n','budget_checkpoint')
    assert not handoff('DISCOVERY FOLLOWUP COMPLETE\n','failed')
    assert not handoff('not DISCOVERY FOLLOWUP COMPLETE\n','complete')
    print('PASS: schema parsing and successful/checkpointed handoff gates',flush=True)


def run(args):
    root=args.run_dir.expanduser().resolve(); log=args.after_log.expanduser().resolve()
    source=root/'source'; bulk=Path.home()/'MusicBrainzBulk'
    manifest=json.loads((root/'manifest.json').read_text())
    if manifest['status']!='complete' or not manifest['snapshot_db'].startswith('mce_research_'):
        raise RuntimeError('Expected completed isolated research run')
    if not log.is_file(): raise RuntimeError('Exact discovery log not found')
    if not (source/'database/connection.py').is_file(): raise RuntimeError('Missing frozen source')
    if digest(root/'source.tar')!=manifest['source_archive_sha256']: raise RuntimeError('Source archive mismatch')
    if (bulk/'SCHEMA_SEQUENCE').read_text().strip()!='31': raise RuntimeError('Expected MusicBrainz schema 31')
    if not (bulk/'CreateTables.sql').is_file(): raise RuntimeError('Missing bulk schema file')
    if shutil.disk_usage(root).free<40*1024**3: raise RuntimeError('At least 40 GiB free required')
    for _,module,_ in JOBS:
        if not (source/(module.replace('.','/')+'.py')).is_file(): raise RuntimeError('Missing frozen module '+module)
    out=root/'depth_followup'; out.mkdir(mode=0o700,exist_ok=True)
    with (out/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (out/'manifest.json').exists(): raise RuntimeError('Existing run; preserve it and inspect status before retry')
        state={'status':'waiting','started_at':utc(),'source_snapshot':manifest['snapshot_db'],'source_sha256':manifest['source_archive_sha256'],
               'implementation_sha256':digest(Path(__file__).resolve()),'stages':{}}
        status=out/'manifest.json';save(status,state)
        clone=None; admin=None; deadline=None
        def stage(name,fn):
            state['stages'][name]={'status':'running','started_at':utc()};save(status,state);print('START',name,flush=True)
            try: value=fn()
            except BaseException as e:
                state['stages'][name].update(status='failed',error=type(e).__name__,ended_at=utc());save(status,state);raise
            state['stages'][name].update(status='complete',ended_at=utc());save(status,state);print('COMPLETE',name,flush=True);return value
        def wait():
            follow=root/'discovery_followup'; end=time.monotonic()+args.wait_hours*3600
            while time.monotonic()<end:
                # Wait for the final job to release its actual flock, not just for a stale filename.
                if (follow/'run.lock').exists():
                    with (follow/'run.lock').open('a') as d:
                        try: fcntl.flock(d,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        except BlockingIOError: pass
                        else:
                            if (follow/'status.json').exists():
                                s=json.loads((follow/'status.json').read_text())['status']
                                if handoff(log.read_text(errors='replace'),s): return s
                            # If it has exited without a terminal marker, fail instead of importing.
                            if 'Traceback (most recent call last)' in log.read_text(errors='replace'):
                                raise RuntimeError('Discovery failed; inspect its log')
                print('WAITING for discovery completion/checkpoint',flush=True);time.sleep(30)
            raise TimeoutError('Discovery wait limit reached')
        try:
            state['discovery_handoff']=stage('wait_for_discovery',wait);state['status']='running';save(status,state)
            deadline=time.monotonic()+args.hours*3600
            # Use a fresh extraction so importers cannot write into the original frozen source tree.
            source=out/'source';source.mkdir(mode=0o700)
            with tarfile.open(root/'source.tar') as tar:tar.extractall(source,filter='data')
            sys.path.insert(0,str(source));os.chdir(source);os.environ['DB_NAME']=manifest['snapshot_db']
            from database.connection import get_connection
            import psycopg
            from psycopg import sql
            with get_connection() as conn,conn.cursor() as cur:
                cur.execute("SELECT current_database(),current_setting('default_transaction_read_only')")
                if cur.fetchone()!=(manifest['snapshot_db'],'on'):raise RuntimeError('Expected exact protected snapshot')
                host,port,user=conn.info.host,conn.info.port,conn.info.user
                if host not in ('localhost','127.0.0.1','::1') and not host.startswith('/'):raise RuntimeError('Local server required')
                conn.rollback()
            params={'host':host,'port':port,'user':user}
            if os.getenv('DB_PASSWORD'):params['password']=os.environ['DB_PASSWORD']
            admin=psycopg.connect(dbname='postgres',autocommit=True,**params)
            proposed='mce_depth_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+os.urandom(3).hex()
            with admin.cursor() as cur:
                cur.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template0').format(sql.Identifier(proposed)))
                clone=proposed
                cur.execute(sql.SQL('REVOKE CONNECT ON DATABASE {} FROM PUBLIC').format(sql.Identifier(clone)))
            state['staging_database']=clone;save(status,state);print('STAGING DATABASE:',clone,flush=True)
            env=dict(os.environ);env.update(DB_NAME=clone,PGDATABASE=clone,PGHOST=host,PGPORT=str(port),PGUSER=user,
                DB_HOST=host,DB_PORT=str(port),DB_USER=user,PYTHONPATH=str(source),PYTHONUNBUFFERED='1',
                HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
            if os.getenv('DB_PASSWORD'):env['PGPASSWORD']=os.environ['DB_PASSWORD']
            env.pop('PGOPTIONS',None)
            def command(name,cmd,max_seconds):
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError('Run budget exhausted')
                with (out/(name+'.log')).open('w') as f:
                    proc=subprocess.Popen(cmd,cwd=source,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
                    try: rc=proc.wait(timeout=min(remaining,max_seconds))
                    except BaseException:
                        if proc.poll() is None:
                            os.killpg(proc.pid,signal.SIGTERM)
                            try:proc.wait(timeout=15)
                            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                        raise
                if rc:raise RuntimeError(f'{name} exit {rc}; inspect {out/(name+".log")}')
            def restore():
                if digest(root/'catalog.dump')!=manifest['snapshot_sha256']:raise RuntimeError('Dump fingerprint mismatch')
                command('restore',['pg_restore','-w','--exit-on-error','--single-transaction','--no-owner','--no-privileges','-d',clone,str(root/'catalog.dump')],7200)
            stage('restore',restore)
            def connect():
                c=psycopg.connect(dbname=clone,**params)
                if c.info.dbname!=clone: c.close();raise RuntimeError('Wrong staging database')
                return c
            def counts():
                with connect() as c,c.cursor() as q:
                    q.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    result={}
                    for t in TABLES:
                        q.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier(t)));result[t]=q.fetchone()[0]
                    for name,query in {
                        'albums_with_genres':'SELECT COUNT(DISTINCT album_id) FROM album_genres',
                        'albums_with_tracks':'SELECT COUNT(DISTINCT ar.album_id) FROM album_releases ar JOIN release_recordings rr USING(release_id)',
                        'artists_with_country':"SELECT COUNT(*) FROM artists WHERE NULLIF(TRIM(country),'') IS NOT NULL",
                        'recordings_with_credits':'SELECT COUNT(DISTINCT recording_id) FROM music_credits',
                        'recordings_with_instrument_credits':'SELECT COUNT(DISTINCT mc.recording_id) FROM music_credits mc JOIN music_credit_instruments i USING(credit_id)',
                        'recordings_with_work_links':'SELECT COUNT(DISTINCT recording_id) FROM recording_work_relationships',
                    }.items():q.execute(query);result[name]=q.fetchone()[0]
                    c.rollback();return result
            before=stage('baseline',counts);save(out/'before.json',before)
            # Each existing importer receives a connection guard before its module is loaded.
            wrapper='''import os,sys,runpy
import database.connection as db
original=db.get_connection
expected=os.environ['DB_NAME']
assert expected.startswith('mce_depth_')
def guarded(*a,**k):
    c=original(*a,**k)
    if c.info.dbname!=expected:
        c.close();raise RuntimeError('Importer tried to connect to wrong database')
    return c
db.get_connection=guarded
m=sys.argv[1];sys.argv=sys.argv[1:];runpy.run_module(m,run_name='__main__')'''
            for name,module,opts in JOBS:
                options=list(opts)
                if name=='primary_credits':options+=['--out',str(out/'credit_review')]
                stage(name,lambda n=name,m=module,o=options:command(n,[sys.executable,'-u','-c',wrapper,m,*o],4*3600))
                save(out/(name+'_counts.json'),counts())
            def edition_plan():
                schema=(bulk/'CreateTables.sql').read_text(); tables=bulk/'mbdump'
                def raw(t,fields):
                    cols=columns(schema,t); pos=[cols.index(k) for k in fields]
                    with (tables/t).open(encoding='utf-8') as f:
                        for i,line in enumerate(f,1):
                            if i%1000000==0 and time.monotonic()>deadline:raise TimeoutError('Edition planning budget')
                            row=line.rstrip('\n').split('\t');yield tuple(row[p] for p in pos)
                with connect() as c,c.cursor() as q:
                    q.execute('SET TRANSACTION READ ONLY')
                    q.execute('SELECT musicbrainz_id::text,album_id FROM albums WHERE musicbrainz_id IS NOT NULL'); albums=dict(q.fetchall())
                    q.execute('SELECT musicbrainz_id::text,album_id FROM album_releases'); existing=dict(q.fetchall()); c.rollback()
                group={sid:albums[gid] for sid,gid in raw('release_group',('id','gid')) if gid in albums}
                official={sid for sid,name in raw('release_status',('id','name')) if name.lower()=='official'}
                if not official:raise RuntimeError('No official status found')
                covered=Counter(existing.values()); candidates=defaultdict(list); totals=Counter()
                for sid,gid,rg,status in raw('release',('id','gid','release_group','status')):
                    if rg not in group or status not in official or gid in existing:continue
                    aid=group[rg];totals[aid]+=1
                    # Deterministic capped shortlist; not a claim of original/earliest pressing.
                    bucket=candidates[aid];bucket.append((int(sid),gid));bucket.sort();del bucket[3:]
                with (out/'edition_candidates.csv').open('w',newline='') as f:
                    w=csv.writer(f);w.writerow(['album_id','release_mbid','source_release_id','existing_editions','available_unstored_official_editions','priority'])
                    for aid in sorted(candidates,key=lambda a:(covered[a]>0,covered[a],a)):
                        for sid,gid in candidates[aid]:w.writerow([aid,gid,sid,covered[aid],totals[aid],'missing_edition' if not covered[aid] else 'alternate_edition'])
                save(out/'edition_summary.json',{'albums_with_candidates':len(candidates),'missing_edition_albums':sum(not covered[a] for a in candidates),'unstored_official_editions':sum(totals.values()),'shortlisted':sum(map(len,candidates.values())),'selection':'up to three by source numeric ID; review before import'})
            stage('edition_candidates',edition_plan)
            after=stage('final_counts',counts);save(out/'after.json',after);save(out/'delta.json',{k:after[k]-before[k] for k in before})
            if any(after[k]!=before[k] for k in ('albums','recordings','recording_lyrics','lyric_semantic_profiles')):raise RuntimeError('Unexpected change to fixed catalog or lyrics')
            if any(after[k]<before[k] for k in ('artists','music_credits','music_credit_instruments','artist_relationships','artist_work_relationships','recording_work_relationships')):raise RuntimeError('Unexpected evidence count decrease')
            stage('lyric_plan',lambda:command('lyric_plan',[sys.executable,'-u','-c',wrapper,'data_pipeline.runners.plan_album_lyrics','--target','2000','--budget','12000','--output',str(out/'album_lyrical_plan.json')],1200))
            state['status']='complete'
        except BaseException as e:
            state['status']='failed';state['error']=type(e).__name__;raise
        finally:
            if clone and admin:
                try:
                    with admin.cursor() as q:q.execute(sql.SQL('ALTER DATABASE {} SET default_transaction_read_only = on').format(sql.Identifier(clone)))
                    with psycopg.connect(dbname=clone,**params) as c,c.cursor() as q:
                        q.execute("SELECT current_database(),current_setting('default_transaction_read_only')")
                        if q.fetchone()!=(clone,'on'):raise RuntimeError('Staging read-only verification failed')
                    state['staging_protected']=True
                except Exception:state['staging_protected']=False;state['status']='failed'
            if admin:admin.close()
            state['ended_at']=utc();save(status,state)
            if state['status']=='complete':print('DEPTH FOLLOWUP COMPLETE',flush=True)
            elif state.get('staging_protected') is False:raise RuntimeError('Staging protection failed; inspect manifest')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['self-test','run','status']);p.add_argument('--run-dir',type=Path);p.add_argument('--after-log',type=Path);p.add_argument('--hours',type=float,default=12);p.add_argument('--wait-hours',type=float,default=12);a=p.parse_args()
    if a.command=='self-test':self_test();return
    if not a.run_dir:p.error('--run-dir required')
    if a.command=='status':print((a.run_dir.expanduser()/'depth_followup/manifest.json').read_text());return
    if not a.after_log or not 0<a.hours<=24 or not 0<a.wait_hours<=24:p.error('valid --after-log and time budgets required')
    os.umask(0o077);self_test();run(a)

if __name__=='__main__':main()
