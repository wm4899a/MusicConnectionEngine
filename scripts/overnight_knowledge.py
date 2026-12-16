#!/usr/bin/env python3
"""Bounded Wikimedia knowledge enrichment after successful Wave 5; isolated clone only."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import time
from datetime import datetime, timezone

MARKER = 'DEPTH FOLLOWUP COMPLETE'
HOSTS = {'https://www.wikidata.org/w/api.php', 'https://en.wikipedia.org/w/api.php', 'https://query.wikidata.org/sparql'}

class BudgetReached(Exception):
    pass

class SourceStopped(Exception):
    pass

def utc(): return datetime.now(timezone.utc).isoformat()
def read(p): return json.loads(p.read_text())
def save(p, value):
    t=p.with_suffix('.tmp'); t.write_text(json.dumps(value,indent=2,allow_nan=False)); t.replace(p)
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def gate(state, log):
    return (state.get('status')=='complete' and state.get('staging_protected') is True
            and re.fullmatch(r'mce_depth_\d{8}_\d{6}_[0-9a-f]{6}',state.get('staging_database','')) is not None
            and MARKER in {line.strip() for line in log.splitlines()})

def contact_agent(existing, contact=None):
    if contact:
        if not re.fullmatch(r'[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+|https://[^\s<>]+',contact):
            raise ValueError('Provide a real contact email or HTTPS contact URL')
        return 'MusicalConnectionEngine/0.2 (contact: '+contact+')'
    if not isinstance(existing,str) or not re.search(r'[^\s()<>@]+@[^\s()<>@]+\.[^\s()<>@]+|https?://[^\s()<>]+',existing) or re.search(r'example\.(com|org|net)|your[_ -]?email|placeholder',existing,re.I):
        raise ValueError('Existing Wikimedia User-Agent lacks a real contact; set MCE_WIKIMEDIA_CONTACT')
    return existing

class RequestBudget:
    def __init__(self,limit,deadline,agent,update,interval=7):
        self.limit=limit; self.deadline=deadline; self.agent=agent; self.update=update; self.interval=interval
        self.count=0; self.stage_count=0; self.stage_limit=limit; self.last=None
    def request(self,session,url,params):
        if url not in HOSTS: raise SourceStopped('Unapproved endpoint')
        if self.count>=self.limit or self.stage_count>=self.stage_limit or time.monotonic()>=self.deadline:
            raise BudgetReached('Request/time budget reached')
        if self.last is not None: time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
        if time.monotonic()>=self.deadline: raise BudgetReached('Time budget reached')
        self.last=time.monotonic();self.count+=1;self.stage_count+=1;self.update(self.count)
        import requests
        try:
            r=session.get(url,params={**params, 'maxlag':5} if 'w/api.php' in url else {**params,'timeout':20},
                          headers={'User-Agent':self.agent},timeout=(10,45),allow_redirects=False)
        except requests.RequestException as e: raise SourceStopped('Connection failure: '+type(e).__name__) from e
        if r.status_code!=200: raise SourceStopped(f'HTTP {r.status_code}; Retry-After={r.headers.get("Retry-After","not supplied")}')
        try: data=r.json()
        except ValueError as e: raise SourceStopped('Non-JSON response') from e
        if not isinstance(data,dict) or 'error' in data: raise SourceStopped('API returned an error; no automatic retry')
        if url.endswith('/sparql'):
            if not isinstance(data.get('results',{}).get('bindings'),list): raise SourceStopped('Unexpected SPARQL response')
        elif params.get('action')=='wbgetentities':
            if not isinstance(data.get('entities'),dict): raise SourceStopped('Unexpected entity response')
        elif params.get('action')=='query':
            if not isinstance(data.get('query',{}).get('pages'),list): raise SourceStopped('Unexpected article response')
        return data

def self_test():
    state={'status':'complete','staging_protected':True,'staging_database':'mce_depth_20261205_000000_abcdef'}
    assert gate(state,MARKER+'\n')
    assert not gate({**state,'staging_protected':False},MARKER)
    assert not gate({**state,'staging_database':'music_connection_engine'},MARKER)
    assert not gate(state,'not '+MARKER)
    assert 'me@real-domain.edu' in contact_agent('', 'me@real-domain.edu')
    try: contact_agent('python-requests/2.0')
    except ValueError: pass
    else: raise AssertionError('Missing contact accepted')
    b=RequestBudget(0,time.monotonic()+10,'test',lambda n:None,interval=0)
    try:b.request(None,'https://www.wikidata.org/w/api.php',{})
    except BudgetReached:pass
    else:raise AssertionError('Budget did not stop request')
    try:b.request(None,'https://other.invalid/',{})
    except SourceStopped:pass
    else:raise AssertionError('Endpoint gate did not stop request')
    class Response:
        status_code=429
        headers={'Retry-After':'120'}
    class Session:
        calls=0
        def get(self,*args,**kwargs):
            self.calls+=1
            assert kwargs['allow_redirects'] is False
            return Response()
    fake=Session(); b=RequestBudget(10,time.monotonic()+10,'test',lambda n:None,interval=0)
    try:b.request(fake,'https://en.wikipedia.org/w/api.php',{'action':'query'})
    except SourceStopped as e:assert '429' in str(e) and '120' in str(e)
    else:raise AssertionError('Throttling not stopped')
    assert fake.calls==1
    print('PASS: successful handoff, database isolation, contact, endpoint, budget and throttling gates',flush=True)

def run(a):
    root=a.run_dir.expanduser().resolve();log=a.after_log.expanduser().resolve(); depth=root/'depth_followup'
    base=read(root/'manifest.json')
    if base.get('status')!='complete' or not base.get('snapshot_db','').startswith('mce_research_'): raise RuntimeError('Expected completed research snapshot')
    if digest(root/'source.tar')!=base['source_archive_sha256']: raise RuntimeError('Source archive mismatch')
    if not log.is_file():raise RuntimeError('Exact Wave 5 log is required')
    out=root/'knowledge_followup';out.mkdir(mode=0o700,exist_ok=True)
    with (out/'run.lock').open('a') as lk:
        fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=out/'manifest.json'
        if p.exists():raise RuntimeError('Existing Wave 6 run; inspect before retry')
        state={'status':'waiting','started_at':utc(),'stages':{},'requests':0,'request_limit':a.requests,'source_sha256':base['source_archive_sha256'],'implementation_sha256':digest(Path(__file__).resolve())}
        save(p,state)
        clone=None;admin=None;params=None
        def stage(name,fn):
            state['stages'][name]={'status':'running','started_at':utc()};save(p,state);print('START',name,flush=True)
            try: result=fn()
            except (BudgetReached,SourceStopped) as e:
                state['stages'][name].update(status='checkpoint',reason=str(e),ended_at=utc());save(p,state);raise
            except BaseException as e:
                state['stages'][name].update(status='failed',error=type(e).__name__,ended_at=utc());save(p,state);raise
            state['stages'][name].update(status='complete',ended_at=utc());save(p,state);print('COMPLETE',name,flush=True);return result
        try:
            # Capture exact worker from existing checkout only if absent from frozen archive.
            # This file is not executed until after isolation. Never modify project files.
            current_worker=Path.cwd()/'scripts/overnight_depth.py'
            worker_copy=out/'reference_worker.py'
            if current_worker.is_file():
                shutil.copyfile(current_worker,worker_copy);state['worker_sha256']=digest(worker_copy);save(p,state)
            def wait():
                end=time.monotonic()+a.wait_hours*3600
                while time.monotonic()<end:
                    if (depth/'run.lock').exists():
                        with (depth/'run.lock').open('a') as dl:
                            try:fcntl.flock(dl,fcntl.LOCK_EX|fcntl.LOCK_NB)
                            except BlockingIOError:pass
                            else:
                                if (depth/'manifest.json').exists():
                                    d=read(depth/'manifest.json')
                                    if gate(d,log.read_text(errors='replace')):return d
                                    if d.get('status')=='failed':raise RuntimeError('Wave 5 failed; inspect its manifest')
                    if 'Traceback (most recent call last)' in log.read_text(errors='replace'):raise RuntimeError('Wave 5 logged an unhandled failure')
                    print('WAITING for Wave 5 completion and database protection',flush=True);time.sleep(30)
                raise TimeoutError('Wave 5 wait budget exhausted')
            prev=stage('wait_for_depth',wait);state['status']='running';state['parent_database']=prev['staging_database'];save(p,state)
            if shutil.disk_usage(root).free<40*1024**3:raise RuntimeError('Require 40 GiB free for independent database')
            source=out/'source';source.mkdir(mode=0o700)
            with tarfile.open(root/'source.tar') as tar:tar.extractall(source,filter='data')
            sys.path.insert(0,str(source));os.chdir(source)
            os.environ['DB_NAME']=prev['staging_database']
            import database.connection as db
            import psycopg
            from psycopg import sql
            original=db.get_connection
            with original() as c,c.cursor() as q:
                q.execute("SELECT current_database(),current_setting('default_transaction_read_only')")
                if q.fetchone()!=(prev['staging_database'],'on'):raise RuntimeError('Wave 5 database not protected')
                host,port,user=c.info.host,c.info.port,c.info.user
                if host not in ('localhost','127.0.0.1','::1') and not host.startswith('/'):raise RuntimeError('Local PostgreSQL required')
                c.rollback()
            c.close()
            params={'host':host,'port':port,'user':user}
            if os.getenv('DB_PASSWORD'):params['password']=os.environ['DB_PASSWORD']
            # Validate contact before making database copies or external requests.
            from data_pipeline.clients.wikidata_client import HEADERS
            agent=contact_agent(HEADERS.get('User-Agent',HEADERS.get('user-agent','')),os.getenv('MCE_WIKIMEDIA_CONTACT'))
            admin=psycopg.connect(dbname='postgres',autocommit=True,**params)
            def create():
                nonlocal clone
                name='mce_knowledge_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+os.urandom(3).hex()
                with admin.cursor() as q:
                    q.execute(sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(name),sql.Identifier(prev['staging_database'])))
                    clone=name
                    q.execute(sql.SQL('REVOKE CONNECT ON DATABASE {} FROM PUBLIC').format(sql.Identifier(clone)))
                    q.execute(sql.SQL('ALTER DATABASE {} SET default_transaction_read_only=off').format(sql.Identifier(clone)))
                state['staging_database']=clone;save(p,state);print('KNOWLEDGE DATABASE:',clone,flush=True)
            stage('clone',create)
            os.environ.update(DB_NAME=clone,PGDATABASE=clone,PGHOST=host,PGPORT=str(port),PGUSER=user)
            def guarded(*args,**kwargs):
                c=original(*args,**kwargs)
                if c.info.dbname!=clone or not clone.startswith('mce_knowledge_'):
                    c.close();raise RuntimeError('Wrong knowledge database')
                return c
            db.get_connection=guarded
            # Import workers only after the guarded connection is installed.
            from data_pipeline.runners import enrich_exploration as enrich
            enrich.get_connection=guarded
            def counts():
                with guarded() as c,c.cursor() as q:
                    q.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    result={}
                    for t in ('artists','albums','recordings','music_credits','recording_lyrics','lyric_semantic_profiles'):
                        q.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier(t)));result[t]=q.fetchone()[0]
                    q.execute('SELECT COUNT(*) FROM artists WHERE wikidata_id IS NOT NULL');result['artist_wikidata_ids']=q.fetchone()[0]
                    for table in ('catalog_depth_references','entity_article_enrichment'):
                        q.execute(sql.SQL('SELECT entity_kind,status,COUNT(*) FROM {} GROUP BY 1,2 ORDER BY 1,2').format(sql.Identifier(table)))
                        result[table]={k+':'+s:n for k,s,n in q.fetchall()}
                    c.rollback();return result
            before=stage('baseline',counts);save(out/'before.json',before)
            def update(n):
                state['requests']=n;save(p,state);print(f'API request {n}/{a.requests}',flush=True)
            budget=RequestBudget(a.requests,time.monotonic()+a.hours*3600,agent,update)
            enrich.request_json=budget.request
            # Prefer the frozen worker; a separately copied existing worker is recorded if needed.
            worker=source/'scripts/overnight_depth.py'
            if not worker.is_file():worker=worker_copy
            ref=None
            if worker.is_file():
                spec=importlib.util.spec_from_file_location('mce_reference_worker',worker);ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
                if not callable(getattr(ref,'reference_worker',None)):raise RuntimeError('Unexpected reference worker interface')
                state['reference_worker_sha256']=digest(worker);save(p,state)
            tasks=[]
            if ref:tasks.append(('historical_references',lambda:ref.reference_worker('history'),80))
            tasks.append(('known_artist_articles',lambda:enrich.articles('artist',apply=True,limit=2000,retry_missing=False),200))
            tasks.append(('known_genre_articles',lambda:enrich.articles('genre',apply=True,limit=500,retry_missing=False),50))
            if ref:tasks.append(('new_artist_identities',lambda:ref.reference_worker('artist'),500))
            else:state['reference_worker_unavailable']=True;save(p,state)
            tasks.append(('newly_mapped_artist_articles',lambda:enrich.articles('artist',apply=True,limit=2000,retry_missing=False),200))
            if ref:tasks.append(('missing_album_references',lambda:ref.reference_worker('album'),100))
            outcome='complete'
            for name,fn,quota in tasks:
                budget.stage_count=0;budget.stage_limit=quota
                try:stage(name,fn)
                except BudgetReached as e:
                    outcome='budget_checkpoint';print('CHECKPOINT:',name,str(e),flush=True)
                    if budget.count>=budget.limit or time.monotonic()>=budget.deadline:break
                except SourceStopped as e:
                    outcome='source_checkpoint';state['source_stop']=str(e);print('SOURCE STOPPED:',str(e),flush=True);break
            after=stage('final_audit',counts);save(out/'after.json',after)
            if any(after[k]!=before[k] for k in ('artists','albums','recordings','music_credits','recording_lyrics','lyric_semantic_profiles')):raise RuntimeError('Unexpected fixed-catalog change')
            state['status']=outcome
        except BaseException as e:
            state['status']='failed';state['error']=type(e).__name__;raise
        finally:
            if clone and admin:
                try:
                    with admin.cursor() as q:q.execute(sql.SQL('ALTER DATABASE {} SET default_transaction_read_only=on').format(sql.Identifier(clone)))
                    with psycopg.connect(dbname=clone,**params) as c,c.cursor() as q:
                        q.execute("SELECT current_database(),current_setting('default_transaction_read_only')")
                        if q.fetchone()!=(clone,'on'):raise RuntimeError('Protection check failed')
                    state['staging_protected']=True
                except Exception:state['staging_protected']=False;state['status']='failed'
            if admin:admin.close()
            state['ended_at']=utc();save(p,state)
            print('KNOWLEDGE FOLLOWUP STATUS:',state['status'],flush=True)
            if state.get('staging_protected') is False:raise RuntimeError('Knowledge database protection failed')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['run','self-test','status']);p.add_argument('--run-dir',type=Path);p.add_argument('--after-log',type=Path);p.add_argument('--wait-hours',type=float,default=24);p.add_argument('--hours',type=float,default=6);p.add_argument('--requests',type=int,default=1000);a=p.parse_args()
    if a.command=='self-test':self_test();return
    if not a.run_dir:p.error('--run-dir required')
    if a.command=='status':print((a.run_dir.expanduser()/'knowledge_followup/manifest.json').read_text());return
    if not a.after_log or not 0<a.hours<=12 or not 0<a.wait_hours<=36 or not 0<a.requests<=1000:p.error('Invalid log or budgets')
    os.umask(0o077);self_test();run(a)
if __name__=='__main__':main()
