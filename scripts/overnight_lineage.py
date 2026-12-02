#!/usr/bin/env python3
"""Read-only MusicBrainz lineage candidate reports. No network or DB writes."""
import argparse
import csv
import os
import subprocess
import tarfile
import shutil
from pathlib import Path
from collections import Counter
from datetime import datetime
from uuid import UUID

PAIRS = [('recording','recording'), ('recording','work'), ('work','work')]

def rows(path):
    with path.open(encoding='utf-8') as f:
        for line in f:
            yield line.rstrip('\n').split('\t')

def psql(sql):
    env = dict(os.environ)
    env['PGOPTIONS'] = env.get('PGOPTIONS','') + ' -c default_transaction_read_only=on'
    return subprocess.check_output(['psql','-X','-At','-v','ON_ERROR_STOP=1','-d','music_connection_engine','-c',sql],env=env,text=True).splitlines()

def local_ids(table, kind):
    cols = psql(f"SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='{table}'")
    options = ['musicbrainz_id', f'musicbrainz_{kind}_id', f'{kind}_musicbrainz_id', f'{kind}_mbid', 'musicbrainz_mbid','mbid']
    found = [c for c in options if c in cols]
    if len(found) != 1:
        raise RuntimeError(f'{table}: expected one MBID column; found {found}; available {cols}')
    col = found[0]
    result = {str(UUID(x)) for x in psql(f'SELECT DISTINCT "{col}"::text FROM public.{table} WHERE "{col}" IS NOT NULL')}
    if not result:
        raise RuntimeError(f'{table}: no MBIDs found')
    print(f'{table}: {len(result):,} local MBIDs via {col}', flush=True)
    return result

def get_files(bulk, archive, out, reuse_from=None):
    names = [f'l_{a}_{b}' for a,b in PAIRS]
    files = {n: bulk/n for n in names if (bulk/n).is_file()}
    if reuse_from is not None:
        for name in names:
            candidate = reuse_from/name
            if name not in files and candidate.is_file() and candidate.stat().st_size > 0:
                files[name] = candidate
                print(f'Reusing recovered file: {candidate}', flush=True)
    missing = set(names)-files.keys()
    if missing:
        print('Recovering missing files from local archive:', ', '.join(sorted(missing)), flush=True)
        if archive is None or not archive.is_file():
            raise RuntimeError('Local archive required for missing relationship files')
        with tarfile.open(archive,'r|bz2') as tar:
            for member in tar:
                name = Path(member.name).name
                if name not in missing or not member.isfile():
                    continue
                dest = out/name
                with tar.extractfile(member) as src, dest.open('wb') as dst:
                    shutil.copyfileobj(src,dst,1024*1024)
                if dest.stat().st_size != member.size:
                    raise RuntimeError(f'Incomplete extraction: {name}')
                files[name]=dest
                missing.remove(name)
                print(f'Extracted {name}: {member.size:,} bytes',flush=True)
                if not missing:
                    break
        if missing:
            raise RuntimeError(f'Archive missing {sorted(missing)}')
    return files

def scan_entities(bulk, kind, local_gids=None, wanted=None):
    result={}
    for i,r in enumerate(rows(bulk/kind),1):
        if (local_gids is not None and r[1] in local_gids) or (wanted is not None and r[0] in wanted):
            result[r[0]]=(r[1],r[2])
        if i%5_000_000==0:
            print(f'{kind}: {i:,} rows scanned; {len(result):,} matched',flush=True)
    return result

def extract(bulk, files, out, local):
    all_types={r[0]:r for r in rows(bulk/'link_type')}
    types={k:r for k,r in all_types.items() if tuple(r[4:6]) in PAIRS}
    links={r[0]:r[1] for r in rows(bulk/'link') if r[1] in types}
    print(f'{len(types):,} relationship types; {len(links):,} relevant link definitions',flush=True)
    needed={k:set() for k in local}
    counts=Counter()
    rejected=Counter()
    # Preserve rejected evidence separately; never reinterpret mismatched endpoint types.
    reject_path=out/'relationship_rejections.csv'
    with reject_path.open('w',newline='',encoding='utf-8') as f:
        csv.writer(f).writerow(['source_table','source_row_id','link_id','entity0_dump_id','entity1_dump_id','link_type_id','actual_entity0_type','actual_entity1_type','relationship_type','reason','source_row_tsv'])
    # First find recorded performances by local recordings, then use the resulting work IDs for work lineage.
    order=[('recording','work'),('recording','recording'),('work','work')]
    work_scope=set(local['work'])
    for a,b in order:
        name=f'l_{a}_{b}'
        with (out/f'{name}.raw.tsv').open('w',encoding='utf-8') as f, reject_path.open('a',newline='',encoding='utf-8') as rejects:
            reject_writer=csv.writer(rejects)
            for i,r in enumerate(rows(files[name]),1):
                if i%2_000_000==0:
                    print(f'{name}: {i:,} scanned',flush=True)
                rid,lid,x,y=r[:4]
                if a!=b:
                    relevant=x in local[a]
                elif a=='work':
                    relevant=x in work_scope or y in work_scope
                else:
                    relevant=x in local[a] or y in local[b]
                if not relevant:
                    continue
                tid=links.get(lid)
                if tid is None or tuple(types[tid][4:6])!=(a,b):
                    actual=all_types.get(tid, [])
                    reason='unresolved_or_out_of_scope_link' if tid is None else 'endpoint_type_mismatch'
                    reject_writer.writerow([name,rid,lid,x,y,tid or '',*(actual[4:7] if actual else ['', '', '']),reason,'\t'.join(r)])
                    rejected[(name,reason)]+=1
                    continue
                if a!=b:
                    work_scope.add(y)
                needed[a].add(x); needed[b].add(y)
                f.write('\t'.join([rid,lid,x,y,tid])+'\n')
                counts[(name,types[tid][6])]+=1
        print(f'{name}: {sum(v for (n,t),v in counts.items() if n==name):,} candidates',flush=True)
    resolved={}
    for kind in local:
        resolved[kind]=dict(local[kind])
        missing=needed[kind]-resolved[kind].keys()
        if missing:
            resolved[kind].update(scan_entities(bulk,kind,wanted=missing))
        if needed[kind]-resolved[kind].keys():
            raise RuntimeError(f'{kind}: unresolved endpoints in snapshot')
    with (out/'lineage_candidates.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['source_table','source_row_id','link_id','link_type_mbid','relationship_type','forward_phrase','reverse_phrase','entity0_type','entity0_mbid','entity0_name_dump','entity0_local','entity1_type','entity1_mbid','entity1_name_dump','entity1_local'])
        for a,b in order:
            name=f'l_{a}_{b}'
            for rid,lid,x,y,tid in rows(out/f'{name}.raw.tsv'):
                t=types[tid]; xgid,xname=resolved[a][x]; ygid,yname=resolved[b][y]
                writer.writerow([name,rid,lid,t[3],t[6],t[8],t[9],a,xgid,xname,int(x in local[a]),b,ygid,yname,int(y in local[b])])
    with (out/'relationship_counts.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.writer(f); writer.writerow(['source_table','relationship_type','candidate_rows'])
        for (name,t),n in counts.most_common():
            writer.writerow([name,t,n]); print(f'{name:24} {t:35} {n:>10,}',flush=True)
    print(f'TOTAL CANDIDATES: {sum(counts.values()):,}',flush=True)
    for (name,reason),n in sorted(rejected.items()):
        print(f'QUARANTINED {name}: {reason}: {n:,}',flush=True)
    print(f'TOTAL QUARANTINED: {sum(rejected.values()):,}',flush=True)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--bulk',type=Path,required=True); p.add_argument('--archive',type=Path); p.add_argument('--out',type=Path,required=True); p.add_argument('--reuse-from',type=Path); args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    print('START',datetime.now().isoformat(),flush=True)
    (args.out/'source.txt').write_text(f'bulk={args.bulk}\narchive={args.archive}\nreuse_from={args.reuse_from}\nstarted={datetime.now().isoformat()}\nScope: local recording performances; direct recording and work links touching catalog or derived work scope. Source direction retained. No relationship attributes resolved. Names retain PostgreSQL COPY escaping.\n',encoding='utf-8')
    local={}
    for kind,table in [('recording','recordings'),('work','musical_works')]:
        gids=local_ids(table,kind)
        local[kind]=scan_entities(args.bulk,kind,local_gids=gids)
        print(f'{kind}: {len(local[kind]):,}/{len(gids):,} MBIDs matched in snapshot',flush=True)
        if not local[kind]:
            raise RuntimeError(f'No {kind} matches in snapshot')
    files=get_files(args.bulk,args.archive,args.out,args.reuse_from)
    extract(args.bulk,files,args.out,local)
    (args.out/'COMPLETE').write_text(datetime.now().isoformat()+'\n')
    print('COMPLETE; database modifications: 0; network requests: 0',flush=True)

if __name__=='__main__':
    main()
