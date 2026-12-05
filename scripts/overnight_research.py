"""Queue a private, isolated overnight research run behind successful enrichment."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
MARKER = 'OVERNIGHT FINAL ENRICHMENT COMPLETE'
FILES = ('scripts/overnight_research.py','scripts/research_analysis.py','tests/ml/test_overnight_research.py','docs/overnight_research.md')


def stamp():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def group_active(pgid):
    output = subprocess.check_output(['ps','-axo','pgid=,stat='], text=True)
    return any(int(parts[0]) == pgid and not parts[1].startswith('Z')
               for line in output.splitlines() if len(parts := line.split()) >= 2)


def completion_marker(log):
    return any(line.strip() == MARKER for line in log.read_text(errors='replace').splitlines())


def wait_for_enrichment(log, pgid, hours):
    if pgid == os.getpgrp():
        raise RuntimeError('Cannot wait on own process group')
    deadline = time.monotonic()+hours*3600
    while group_active(pgid):
        if time.monotonic() >= deadline:
            raise TimeoutError('Enrichment wait exceeded deadline')
        print(f'{stamp()} waiting for enrichment process group {pgid}',flush=True)
        time.sleep(60)
    if not completion_marker(log):
        raise RuntimeError('Enrichment group exited without final completion marker')
    print('Enrichment completion marker verified and process group exited',flush=True)


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def source_parameters():
    from database.connection import get_connection
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT current_database(), current_user, pg_database_size(current_database()), rolcreatedb OR rolsuper FROM pg_roles WHERE rolname=current_user')
        name,user,size,can_create=cur.fetchone()
        if name != 'music_connection_engine':
            raise RuntimeError('Expected original music_connection_engine database')
        if not can_create:
            raise RuntimeError('Current PostgreSQL role cannot create an isolated research database')
        host=conn.info.host
        port=str(conn.info.port)
        if host not in ('localhost','127.0.0.1','::1') and not host.startswith('/'):
            raise RuntimeError('Research controller requires a local PostgreSQL server')
        return {'database':name,'user':user,'host':host,'port':port,'bytes':size}


def preflight(parent):
    import numpy
    import networkx
    import psycopg
    if not hasattr(networkx.community,'louvain_communities'):
        raise RuntimeError('NetworkX Louvain community support required')
    for exe in ('git','pg_dump','pg_restore','ps'):
        if not shutil.which(exe): raise RuntimeError(f'Missing executable: {exe}')
    for path in (*FILES,'scripts/evaluate_unified_connections.py','data_pipeline/runners/plan_album_lyrics.py'):
        if not (ROOT/path).is_file(): raise RuntimeError(f'Missing {path}')
    params=source_parameters()
    parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Allow for compressed archive, restored DB, WAL/index creation, and artifacts.
    # The PostgreSQL volume is assumed local; the filesystem check is repeated on root.
    required=max(20*1024**3,5*params['bytes'])
    if min(shutil.disk_usage(parent).free,shutil.disk_usage(ROOT).free)<required:
        raise RuntimeError(f'Insufficient free space; require at least {required/1024**3:.1f} GiB')
    print(f'Preflight OK: Python {sys.version.split()[0]}, numpy {numpy.__version__}, networkx {networkx.__version__}, psycopg {psycopg.__version__}',flush=True)
    print(f'Source database: {params["database"]}; size {params["bytes"]/1024**3:.2f} GiB; available disk check passed',flush=True)
    return params


def env_for(params):
    env=dict(os.environ)
    # Keep credentials out of reports and command line arguments.
    env.update(PGHOST=params['host'],PGPORT=params['port'],PGUSER=params['user'],PGDATABASE=params['database'],
               PGCONNECT_TIMEOUT='10',DB_HOST=params['host'],DB_PORT=params['port'],DB_USER=params['user'],DB_NAME=params['database'],
               OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2',VECLIB_MAXIMUM_THREADS='2',
               HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PYTHONUNBUFFERED='1')
    if os.environ.get('DB_PASSWORD'):
        env['PGPASSWORD']=os.environ['DB_PASSWORD']
    env.pop('PYTHONPATH',None)
    env.pop('PGOPTIONS',None)
    return env


def run_process(args,cwd,env,log,timeout):
    with log.open('w',encoding='utf-8') as stream:
        p=subprocess.Popen(args,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            rc=p.wait(timeout=timeout)
        except BaseException:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM)
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL);p.wait()
            raise
        if rc: raise RuntimeError(f'Exit {rc}; inspect {log}')


def hash_file(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):digest.update(block)
    return digest.hexdigest()


def run(args):
    import psycopg
    from psycopg import sql
    from database.connection import get_connection
    parent=args.output.expanduser().resolve()
    params=preflight(parent)
    log=args.after_log.resolve()
    if not log.is_file():raise RuntimeError('Exact enrichment log required')
    if args.pgid<=1:raise RuntimeError('Invalid enrichment process group')
    # Freeze only committed code, never silently use changing working-tree files.
    head=git('rev-parse','HEAD')
    for path in FILES:
        git('cat-file','-e',f'{head}:{path}')
        if git('status','--porcelain','--',path):raise RuntimeError(f'Commit {path} before queueing')
    run_id=datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
    dest=parent/run_id;dest.mkdir(mode=0o700)
    print('RUN DIRECTORY:',dest,flush=True)
    state={'run_id':run_id,'started_at':stamp(),'git_head':head,'source_database':params['database'],
           'enrichment_log':str(log),'enrichment_pgid':args.pgid,'status':'waiting','stages':{},'snapshot_db':None}
    manifest=dest/'manifest.json'
    atomic_json(manifest,state)
    base=env_for(params)
    frozen=dest/'source';frozen.mkdir()
    py=[sys.executable,'-u']
    def stage(name,fn):
        state['stages'][name]={'status':'running','started_at':stamp()};atomic_json(manifest,state)
        print(f'{stamp()} START {name}',flush=True)
        try:fn()
        except BaseException as exc:
            state['stages'][name].update(status='failed',ended_at=stamp(),error=type(exc).__name__)
            atomic_json(manifest,state);raise
        state['stages'][name].update(status='complete',ended_at=stamp());atomic_json(manifest,state)
        print(f'{stamp()} COMPLETE {name}',flush=True)
    def command(name,cmd,env=base,timeout=3600):
        stage(name,lambda:run_process(cmd,frozen,env,dest/f'{name}.log',timeout))
    shared=ROOT/'logs/.overnight_enrichment.lock'
    locked=False
    try:
        with (parent/'.research.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            def freeze():
                archive=dest/'source.tar'
                with archive.open('wb') as f:subprocess.run(['git','archive','--format=tar',head],cwd=ROOT,stdout=f,check=True)
                with tarfile.open(archive) as tf:tf.extractall(frozen,filter='data')
                state['source_archive_sha256']=hash_file(archive)
            stage('freeze_code',freeze)
            command('synthetic_tests',py+['-m','pytest','tests/ml/test_overnight_research.py','-q'],timeout=120)
            command('environment',py+['-m','pip','freeze'],timeout=120)
            stage('wait_for_enrichment',lambda:wait_for_enrichment(log,args.pgid,args.wait_hours))
            # Coordinate with existing jobs. Never remove another process's lock.
            shared.mkdir();locked=True
            state['status']='running';atomic_json(manifest,state)
            params=source_parameters()
            dump=dest/'catalog.dump'
            command('snapshot_dump',['pg_dump','-w','-Fc','--no-owner','--no-privileges','-d',params['database'],'-f',str(dump)],timeout=3600)
            command('snapshot_archive_listing',['pg_restore','-l',str(dump)],timeout=300)
            state['snapshot_sha256']=hash_file(dump);state['snapshot_bytes']=dump.stat().st_size;atomic_json(manifest,state)
            clone='mce_research_'+run_id
            def create_clone():
                with get_connection() as conn:
                    conn.autocommit=True
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template0').format(sql.Identifier(clone)))
                        state['snapshot_db']=clone;atomic_json(manifest,state)
                        cur.execute(sql.SQL('REVOKE CONNECT ON DATABASE {} FROM PUBLIC').format(sql.Identifier(clone)))
            stage('create_isolated_database',create_clone)
            command('restore_snapshot',['pg_restore','-w','--exit-on-error','--no-owner','--no-privileges','--single-transaction','-d',clone,str(dump)],timeout=7200)
            def protect_clone():
                with get_connection() as conn:
                    conn.autocommit=True
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL('ALTER DATABASE {} SET default_transaction_read_only = on').format(sql.Identifier(clone)))
                # Fresh connection proves the default protection is effective.
                with psycopg.connect(dbname=clone,host=params['host'],port=params['port'],user=params['user'],password=os.getenv('DB_PASSWORD')) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT current_database(), current_setting('default_transaction_read_only')")
                        if cur.fetchone()!=(clone,'on'):raise RuntimeError('Clone protection verification failed')
            stage('protect_snapshot',protect_clone)
            # No production catalog connection from child jobs via the repository connector.
            research_env={**base,'DB_NAME':clone,'PGDATABASE':clone,'PGOPTIONS':'-c default_transaction_read_only=on'}
            # Run existing benchmark unchanged for comparison against older baseline.
            command('unified_benchmark',py+['-m','scripts.evaluate_unified_connections','--output',str(dest/'unified_enriched.json')],research_env,3600)
            for name,timeout in [('catalog',1800),('ranking',3600),('network',7200),('recordings',3600),('lyrics',600)]:
                command(name,py+['-m','scripts.research_analysis',name,'--output',str(dest),'--snapshot-db',clone,
                                  '--per-stratum',str(args.per_stratum),'--samples',str(args.samples)],research_env,timeout)
            command('album_lyrical_plan',py+['-m','data_pipeline.runners.plan_album_lyrics','--target','500','--budget','3000','--output',str(dest/'album_lyrical_plan.json')],research_env,1800)
            command('segmentation',py+['-m','scripts.research_analysis','segmentation','--output',str(dest),'--snapshot-db',clone],research_env,900)
            # Verify every required artifact before declaring success.
            expected=['catalog_audit.json','unified_enriched.json','ranking.json','network.json','recordings.json','recording_audio_index.npz','lyric_profile_audit.json','album_lyrical_plan.json','segmentation_probe.json']
            def verify_outputs():
                for name in expected:
                    path=dest/name
                    if not path.is_file() or not path.stat().st_size:raise RuntimeError(f'Missing artifact {name}')
                    if path.suffix=='.json':json.loads(path.read_text())
                state['artifact_sha256']={name:hash_file(dest/name) for name in expected}
            stage('verify_outputs',verify_outputs)
            state['status']='complete';state['ended_at']=stamp();atomic_json(manifest,state)
            print('OVERNIGHT RESEARCH COMPLETE',flush=True)
    except BaseException:
        state['status']='failed';state['ended_at']=stamp();atomic_json(manifest,state);raise
    finally:
        if locked:shared.rmdir()


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('check','run','status'):
        a=sub.add_parser(name)
        a.add_argument('--output',type=Path,default=Path.home()/'mce_datasets'/'overnight_research')
        if name=='run':
            a.add_argument('--after-log',required=True,type=Path)
            a.add_argument('--pgid',required=True,type=int)
            a.add_argument('--wait-hours',type=float,default=8)
            a.add_argument('--per-stratum',type=int,default=4)
            a.add_argument('--samples',type=int,default=128)
    a=p.parse_args()
    if a.command=='check':preflight(a.output.expanduser().resolve())
    elif a.command=='status':
        manifests=sorted(a.output.expanduser().glob('*/manifest.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        if not manifests:raise SystemExit('No research run found')
        print('RUN DIRECTORY:',manifests[0].parent)
        print(manifests[0].read_text())
    else:
        if not 0<a.wait_hours<=24 or not 1<=a.per_stratum<=10 or not 1<=a.samples<=512:p.error('Invalid run bounds')
        run(a)


if __name__=='__main__':
    # SIGTERM follows the same cleanup path as Ctrl-C.
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    main()
