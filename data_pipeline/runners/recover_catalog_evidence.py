"""Bounded local recovery from the 2026-11-28 MusicBrainz schema-31 exports."""
import argparse
import csv
import hashlib
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.home() / 'MusicBrainzBulk'
SNAPSHOT = '20261128-002205'
DERIVED = ROOT / 'derived_20261128'
SHA256 = 'a28073fe83a0a8cb66060f55f9b0601d3a65a2b695e0eae90e04e55edcde99a3'
LICENSE = 'CC BY-NC-SA 3.0'
SOURCE = 'https://ftp.musicbrainz.org/pub/musicbrainz/data/fullexport/' + SNAPSHOT + '/mbdump-derived.tar.bz2'


def decode(value):
    if value == r'\N':
        return None
    escapes = {'t': '\t', 'n': '\n', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v'}
    return re.sub(r'\\(.)', lambda m: escapes.get(m[1], m[1]), value)


def schema_columns(sql, table):
    # SQL column definitions can contain multiline CHECK expressions, commas,
    # quoted strings and comments. Split only at the table's outermost level.
    tokens = re.compile(r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|[(),]", re.S)
    sql = tokens.sub(lambda m: ' ' if m[0].startswith(('--', '/*')) else m[0], sql)
    match = re.search(r'\bCREATE TABLE (?:musicbrainz\.)?' + re.escape(table) + r'\s*\(', sql, re.I)
    if not match:
        raise ValueError(f'Missing schema definition: {table}')
    columns = []
    depth = 1
    start = match.end()
    for token in tokens.finditer(sql, start):
        value = token[0]
        if value == '(':
            depth += 1
        elif value == ')':
            depth -= 1
        if (value == ',' and depth == 1) or (value == ')' and depth == 0):
            definition = sql[start:token.start()].strip()
            if definition:
                name = definition.split()[0].strip('"')
                if name.upper() not in {'CHECK', 'CONSTRAINT', 'PRIMARY', 'UNIQUE', 'FOREIGN', 'EXCLUDE'}:
                    columns.append(name)
            start = token.end()
            if depth == 0:
                return columns
    raise ValueError(f'Unclosed schema definition: {table}')


def rows(root, table, required):
    cols = schema_columns((ROOT / 'CreateTables.sql').read_text(), table)
    positions = [cols.index(c) for c in required]
    print('Scanning', table, flush=True)
    with (root / 'mbdump' / table).open(encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            values = line.rstrip('\n').split('\t')
            if len(values) != len(cols):
                raise ValueError(f'{table}:{n}: expected {len(cols)} fields, got {len(values)}')
            yield tuple(values[i] for i in positions)
            if n % 5_000_000 == 0:
                print(f'{table}: {n:,} rows', flush=True)


def canonical_genres(items):
    names = defaultdict(set)
    for gid, name in items:
        names[name.strip().casefold()].add(gid)
    return {k: next(iter(v)) for k, v in names.items() if len(v) == 1 and k}


def eligible_artist(name, kind):
    return bool(name and name.strip() and name.strip().casefold() not in {
        '[unknown]', '[anonymous]', '[no artist]', '[various artists]', '[data]'
    } and kind not in {'Character', 'Other'})


def preflight():
    if (ROOT / 'SCHEMA_SEQUENCE').read_text().strip() != '31':
        raise ValueError('Expected MusicBrainz schema 31')
    stamp = (ROOT / 'TIMESTAMP').read_text().strip()
    if not ('2026-11-28' in stamp or '20261128' in stamp):
        raise ValueError(f'Core timestamp is not the expected snapshot date: {stamp}')
    sql = (ROOT / 'CreateTables.sql').read_text()
    fields = {'release_group': ('id','gid'), 'tag': ('id','name'),
              'release_group_tag': ('release_group','tag','count'),
              'recording': ('id','gid','artist_credit'), 'artist': ('id','gid','name'),
              'artist_credit_name': ('artist_credit','artist','name')}
    for table, required in fields.items():
        cols = schema_columns(sql, table)
        if not set(required) <= set(cols):
            raise ValueError(f'Unexpected source schema: {table}: {cols}')
        path = (DERIVED if table in {'tag','release_group_tag'} else ROOT) / 'mbdump' / table
        if not path.is_file():
            if table in {'tag','release_group_tag'}:
                continue  # extracted later for a full run
            raise ValueError(f'Missing core table {table}')
        with path.open(encoding='utf-8') as f:
            first = f.readline()
        if not first or len(first.rstrip('\n').split('\t')) != len(cols):
            raise ValueError(f'Source row width mismatch: {table}: expected {len(cols)} fields')
    with (DERIVED/'mbdump-derived.tar.bz2').open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != SHA256:
            raise ValueError('Derived archive checksum mismatch')
    print('PASS: source schema, core date and derived checksum', flush=True)


def extract_tags():
    wanted = {'mbdump/tag', 'mbdump/release_group_tag'}
    found = set()
    (DERIVED/'mbdump').mkdir(exist_ok=True)
    with tarfile.open(DERIVED/'mbdump-derived.tar.bz2', 'r|bz2') as archive:
        for member in archive:
            name = member.name.removeprefix('./')
            if name not in wanted:
                continue
            if not member.isfile() or name in found:
                raise ValueError(f'Invalid archive member {name}')
            import shutil
            dest = DERIVED/name
            tmp = dest.with_suffix('.tmp')
            with archive.extractfile(member) as src, tmp.open('wb') as out:
                shutil.copyfileobj(src, out)
            tmp.replace(dest)
            found.add(name)
    if found != wanted:
        raise ValueError(f'Missing archive members: {wanted-found}')


def export_query(cur, path, query):
    cur.execute(query)
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([c.name for c in cur.description])
        writer.writerows(cur)
    print('Exported', path, flush=True)


def history(conn, out):
    with conn.cursor() as cur:
        export_query(cur, out/'historical_context_candidates.csv', '''
            SELECT e.wikidata_id,e.label,s.property_name,COUNT(*) AS statements,
                   COUNT(DISTINCT s.artist_id) AS artists,
                   COALESCE(string_agg(DISTINCT r.review_status, ';'), 'unregistered') AS registry_status
            FROM historical_statements s JOIN historical_entities e USING(entity_id)
            LEFT JOIN (SELECT entity_id,string_agg(DISTINCT review_status,';') AS review_status
                       FROM historical_context_registry GROUP BY entity_id) r USING(entity_id)
            WHERE s.statement_rank <> 'deprecated' AND s.property_name IN
            ('participant_in','movement','significant_event','conflict','time_period','affiliation')
            GROUP BY e.wikidata_id,e.label,s.property_name ORDER BY artists DESC,e.label''')
        export_query(cur, out/'historical_context_registry.csv', '''
            SELECT e.wikidata_id,e.label,r.context_type,r.review_status,r.rationale,r.source_name,r.source_url
            FROM historical_context_registry r JOIN historical_entities e USING(entity_id)
            ORDER BY r.review_status,e.label''')
    conn.rollback()


def genres(conn, out, apply):
    with conn.cursor() as cur:
        cur.execute('SELECT album_id,musicbrainz_id FROM albums WHERE musicbrainz_id IS NOT NULL')
        albums = {str(m): a for a,m in cur.fetchall()}
        cur.execute('SELECT genre_id,name FROM genres')
        names = canonical_genres(cur.fetchall())
    conn.rollback()
    groups = {src: albums[mbid] for src,mbid in rows(ROOT,'release_group',('id','gid')) if mbid in albums}
    tags = {}
    for tid,name in rows(DERIVED,'tag',('id','name')):
        label = decode(name)
        gid = names.get(label.strip().casefold()) if label else None
        if gid is not None:
            tags[tid] = (gid,label)
    print(f'Matched release groups: {len(groups):,}/{len(albums):,}; recognized tags: {len(tags):,}', flush=True)
    if not groups or not tags:
        raise ValueError('No usable genre source matches')
    with conn.cursor() as cur:
        cur.execute('CREATE TEMP TABLE recovered_tags (album_id bigint,genre_id bigint,tag_id bigint,tag_name text,votes integer) ON COMMIT DROP')
        count = 0
        with cur.copy('COPY recovered_tags FROM STDIN') as copy:
            for rg,tid,votes in rows(DERIVED,'release_group_tag',('release_group','tag','count')):
                if rg in groups and tid in tags and int(votes)>0:
                    gid,label = tags[tid]
                    copy.write_row((groups[rg],gid,int(tid),label,int(votes)))
                    count += 1
        if not count:
            raise ValueError('No matching positive genre tags')
        cur.execute('''SELECT COUNT(DISTINCT (t.album_id,t.genre_id)),COUNT(DISTINCT t.album_id)
            FROM recovered_tags t WHERE NOT EXISTS (SELECT 1 FROM album_genres a WHERE a.album_id=t.album_id AND a.genre_id=t.genre_id)''')
        print('New album-genre pairs and affected albums:', cur.fetchone(), flush=True)
        cur.execute('''SELECT COUNT(DISTINCT t.album_id) FROM recovered_tags t
            WHERE NOT EXISTS (SELECT 1 FROM album_genres a WHERE a.album_id=t.album_id)''')
        print('Previously unclassified albums gaining tags:', cur.fetchone()[0], flush=True)
        if apply:
            cur.execute('''CREATE TABLE IF NOT EXISTS album_genre_bulk_evidence (
                album_id bigint NOT NULL REFERENCES albums(album_id) ON DELETE CASCADE,
                genre_id bigint NOT NULL REFERENCES genres(genre_id) ON DELETE CASCADE,
                source_tag_id bigint NOT NULL, tag_name text NOT NULL, vote_count integer NOT NULL CHECK(vote_count>0),
                source_snapshot text NOT NULL, source_url text NOT NULL, source_license text NOT NULL,
                PRIMARY KEY(album_id,genre_id,source_tag_id,source_snapshot))''')
            cur.execute('''INSERT INTO album_genre_bulk_evidence
                SELECT DISTINCT album_id,genre_id,tag_id,tag_name,votes,%s,%s,%s FROM recovered_tags
                ON CONFLICT DO NOTHING''', (SNAPSHOT,SOURCE,LICENSE))
            print('New provenance rows:', cur.rowcount, flush=True)
            cur.execute('''INSERT INTO album_genres(album_id,genre_id,vote_count)
                SELECT album_id,genre_id,MAX(votes) FROM recovered_tags GROUP BY album_id,genre_id
                ON CONFLICT (album_id,genre_id) DO NOTHING''')
            print('Inserted album genre pairs:', cur.rowcount, flush=True)
    if apply:
        conn.commit()
    else:
        conn.rollback()


def credits(conn, out, apply):
    with conn.cursor() as cur:
        cur.execute('SELECT artist_id,musicbrainz_id,name,artist_type FROM artists WHERE musicbrainz_id IS NOT NULL')
        artists = {str(m): a for a,m,n,t in cur.fetchall() if eligible_artist(n,t)}
        cur.execute('SELECT recording_id,musicbrainz_id FROM recordings WHERE musicbrainz_id IS NOT NULL')
        recordings = {str(m): r for r,m in cur.fetchall()}
    conn.rollback()
    source_artists = {src: artists[mbid] for src,mbid,name in rows(ROOT,'artist',('id','gid','name')) if mbid in artists and eligible_artist(decode(name),None)}
    groups = defaultdict(list)
    for src,mbid,credit in rows(ROOT,'recording',('id','gid','artist_credit')):
        if mbid in recordings and credit != r'\N':
            groups[credit].append((recordings[mbid],mbid))
    print('Matched recordings:', sum(map(len,groups.values())), flush=True)
    if not source_artists or not groups:
        raise ValueError('No matching source artist or recording identities')
    missing = Counter()
    with conn.cursor() as cur:
        cur.execute('CREATE TEMP TABLE recovered_credits (recording_id bigint,recording_mbid uuid,artist_id bigint,credited_as text,source_credit_id bigint) ON COMMIT DROP')
        with cur.copy('COPY recovered_credits FROM STDIN') as copy:
            for credit,artist,credited_as in rows(ROOT,'artist_credit_name',('artist_credit','artist','name')):
                if credit not in groups:
                    continue
                if artist not in source_artists:
                    missing[artist] += len(groups[credit])
                    continue
                for rid,mbid in groups[credit]:
                    copy.write_row((rid,mbid,source_artists[artist],decode(credited_as),int(credit)))
        cur.execute('SELECT COUNT(DISTINCT (recording_id,artist_id)),COUNT(DISTINCT artist_id) FROM recovered_credits')
        print('Recovered recording-artist pairs and artists:', cur.fetchone(), flush=True)
        if apply:
            cur.execute('''INSERT INTO music_credits(artist_id,recording_id,role,credited_as,attributes,source_name,source_url,credit_fingerprint)
                SELECT DISTINCT ON (r.recording_id,r.artist_id) r.artist_id,r.recording_id,'primary recording artist',
                    CASE WHEN length(r.credited_as)<=255 THEN r.credited_as END,
                    jsonb_build_object('source_snapshot',%s::text,'artist_credit_id',r.source_credit_id,'credited_as',r.credited_as,'source_kind','recording_artist_credit'),
                    'MusicBrainz','https://musicbrainz.org/recording/'||r.recording_mbid::text,
                    'mb-primary-recording-v1:'||r.recording_mbid::text||':'||a.musicbrainz_id::text
                FROM recovered_credits r JOIN artists a USING(artist_id)
                WHERE NOT EXISTS (SELECT 1 FROM music_credits m WHERE m.recording_id=r.recording_id AND m.artist_id=r.artist_id AND m.role='primary recording artist')
                ORDER BY r.recording_id,r.artist_id,r.credited_as NULLS LAST,r.source_credit_id
                ON CONFLICT (credit_fingerprint) DO NOTHING''', (SNAPSHOT,))
            print('New primary recording credits:', cur.rowcount, flush=True)
    if apply:
        conn.commit()
    else:
        conn.rollback()
    with (out/'unmatched_primary_artist_candidates.csv').open('w',encoding='utf-8',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['source_artist_id','recording_credit_occurrences','musicbrainz_id','name'])
        for src,mbid,name in rows(ROOT,'artist',('id','gid','name')):
            if src in missing:
                writer.writerow([src,missing[src],mbid,decode(name)])
    print('Unmatched or excluded source artist identities:',len(missing), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--credits-only', action='store_true', help='Resume after committed genre recovery; skip extraction and genre import')
    parser.add_argument('--out',type=Path,default=Path('logs/catalog_recovery'))
    args = parser.parse_args()
    preflight()
    if args.check:
        return
    from database.connection import get_connection
    args.out.mkdir(parents=True,exist_ok=True)
    if not args.credits_only:
        extract_tags()
    with get_connection() as conn:
        history(conn,args.out)
        if not args.credits_only:
            genres(conn,args.out,args.apply)
        else:
            print('Resume mode: skipping committed genre recovery', flush=True)
        credits(conn,args.out,args.apply)
    print('CATALOG RECOVERY COMPLETE' if args.apply else 'DRY RUN COMPLETE: no persistent DB changes',flush=True)


if __name__ == '__main__':
    main()
