"""Recover source-identified geography, catalog aliases and article introductions."""
import argparse
from collections import Counter
from pathlib import Path
import re
import time

import requests
from psycopg.types.json import Jsonb
from database.connection import get_connection
from data_pipeline.album_metadata.import_bulk_metadata import decode, date_value
from data_pipeline.clients.wikidata_client import HEADERS

ROOT = Path.home() / 'MusicBrainzBulk'
PART_OF = 'de7cc874-8b1b-3a05-8272-f3834c968fb7'
QID = re.compile(r'Q[1-9][0-9]*\Z')


def rows(table):
    print('Scanning', table, flush=True)
    with (ROOT / 'mbdump' / table).open(encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            yield line.rstrip('\n').split('\t')
            if n % 5_000_000 == 0:
                print(f'{table}: {n:,} rows', flush=True)


def nullable(value):
    return None if value == r'\N' else decode(value)


def collect_local(artists):
    """Use schema 31 positions, matching artists by MBID, never by name."""
    snapshot = (ROOT / 'TIMESTAMP').read_text().strip()
    if (ROOT / 'SCHEMA_SEQUENCE').read_text().strip() != '31':
        raise ValueError('Unsupported dump schema')
    types = {r[0]: decode(r[1]) for r in rows('area_type')}
    codes = {r[0]: decode(r[1]) for r in rows('iso_3166_1')}
    areas = {r[0]: (int(r[0]), r[1], decode(r[2]), types.get(r[3]),
                    codes.get(r[0]), r[12] == 't', snapshot) for r in rows('area')}
    matches = {}
    metadata, associations = [], []
    for r in rows('artist'):
        if r[1] not in artists:
            continue
        aid = artists[r[1]]
        matches[r[0]] = aid
        metadata.append((aid, decode(r[3]), snapshot))
        for index, kind in [(11, 'associated_area'), (17, 'begin_area'), (18, 'end_area')]:
            if r[index] in areas:
                associations.append((aid, int(r[index]), kind, snapshot))
    alias_types = {r[0]: decode(r[1]) for r in rows('artist_alias_type')}
    aliases = [(int(r[0]), matches[r[1]], decode(r[2]), decode(r[7]),
                nullable(r[3]), alias_types.get(r[6]), snapshot)
               for r in rows('artist_alias') if r[1] in matches]
    relation_types = [r for r in rows('link_type') if r[3] == PART_OF]
    if len(relation_types) != 1 or relation_types[0][4:6] != ['area','area']:
        raise ValueError('Expected MusicBrainz area containment relationship not found')
    if relation_types[0][8] != 'parts' or 'part of' not in relation_types[0][9]:
        raise ValueError('Unexpected area containment direction')
    # Source direction: entity0 contains entity1. Preserve historical edges separately.
    relevant = [r for r in rows('l_area_area') if r[2] in areas and r[3] in areas and r[2] != r[3]]
    wanted = {r[1] for r in relevant}
    links = {r[0]: (date_value(*r[2:5]), date_value(*r[5:8]), r[10] == 't')
             for r in rows('link') if r[1] == relation_types[0][0] and r[0] in wanted}
    edges = [(int(r[0]), int(r[3]), int(r[2]), *links[r[1]], snapshot)
             for r in relevant if r[1] in links]
    if not areas or not edges or not metadata:
        raise ValueError('Unexpected empty source geography or artist matches')
    return list(areas.values()), edges, metadata, associations, aliases


def local(apply=False, limit=None):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT musicbrainz_id, artist_id FROM artists WHERE musicbrainz_id IS NOT NULL ORDER BY artist_id LIMIT %s', (limit,))
            artists = {str(m): a for m, a in cur.fetchall()}
        conn.rollback()
        data = collect_local(artists)
        names = ('areas','area relationships','artist sort names','artist area associations','artist aliases')
        for name, values in zip(names, data):
            print(f'{name}: {len(values):,}', flush=True)
        print('Artist matches:', len(data[2]), '/', len(artists), flush=True)
        print('Distinct artists with area evidence:', len({a[0] for a in data[3]}), flush=True)
        if not apply:
            print('DRY RUN: no database changes')
            return
        queries = [
            'INSERT INTO musicbrainz_areas VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (area_id) DO NOTHING',
            'INSERT INTO musicbrainz_area_parents VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_relationship_id) DO NOTHING',
            'INSERT INTO artist_catalog_metadata VALUES (%s,%s,%s) ON CONFLICT (artist_id) DO NOTHING',
            'INSERT INTO artist_area_associations VALUES (%s,%s,%s,%s) ON CONFLICT (artist_id,association_type) DO NOTHING',
            'INSERT INTO artist_catalog_aliases VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_alias_id) DO NOTHING',
        ]
        with conn.cursor() as cur:
            for name, query, values in zip(names, queries, data):
                cur.executemany(query, values)
                print(f'{name}: {cur.rowcount:,} inserted', flush=True)
        conn.commit()


def request_json(session, url, params):
    for attempt in range(5):
        try:
            r = session.get(url, params={**params, 'maxlag': 5}, timeout=60)
            if r.status_code in (429, 500, 502, 503, 504):
                if attempt == 4:
                    r.raise_for_status()
                retry = r.headers.get('Retry-After', '')
                time.sleep(max(2 ** attempt, int(retry) if retry.isdigit() else 0))
                continue
            r.raise_for_status()
            data = r.json()
            if 'error' in data:
                if data['error'].get('code') in ('maxlag','ratelimited') and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(str(data['error']))
            return data
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError('API retry limit reached')


def verified_article(page, qid):
    return bool(page and not page.get('missing') and
                page.get('pageprops', {}).get('wikibase_item') == qid and
                'disambiguation' not in page.get('pageprops', {}) and
                (page.get('extract') or '').strip() and page.get('lastrevid') and page.get('title'))


def articles(kind, apply=False, limit=None, retry_missing=False):
    if kind == 'artist':
        select = 'SELECT artist_id, wikidata_id FROM artists WHERE wikidata_id IS NOT NULL'
    else:
        select = "SELECT genre_id, external_id FROM genre_external_ids WHERE LOWER(source) = 'wikidata'"
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f'''SELECT e.id,e.qid FROM ({select}) AS e(id,qid)
                WHERE NOT EXISTS (SELECT 1 FROM entity_article_enrichment a
                    WHERE a.entity_kind=%s AND a.entity_id=e.id AND a.wikidata_id=e.qid
                    AND (a.status='complete' OR NOT %s)) ORDER BY e.id LIMIT %s''',
                        (kind, retry_missing, limit))
            targets = [(i, q) for i,q in cur.fetchall() if QID.fullmatch(q)]
        conn.rollback()
        print(f'{kind}: {len(targets):,} queued', flush=True)
        if not apply:
            print('DRY RUN: no API calls or database changes')
            return
        totals = Counter()
        with requests.Session() as session:
            session.headers.update(HEADERS)
            for offset in range(0, len(targets), 20):
                batch = targets[offset:offset+20]
                ids = list(dict.fromkeys(q for _, q in batch))
                entities = request_json(session, 'https://www.wikidata.org/w/api.php', {
                    'action':'wbgetentities','ids':'|'.join(ids),'props':'descriptions|claims|sitelinks',
                    'languages':'en','sitefilter':'enwiki','format':'json'})['entities']
                titles = list(dict.fromkeys(e['sitelinks']['enwiki']['title'] for q,e in entities.items()
                    if q in ids and e.get('sitelinks',{}).get('enwiki',{}).get('title')))
                pages = {}
                if titles:
                    time.sleep(1)
                    payload = request_json(session, 'https://en.wikipedia.org/w/api.php', {
                        'action':'query','prop':'extracts|pageprops|info','exintro':1,'explaintext':1,
                        'exlimit':'max','exsentences':3,'titles':'|'.join(titles),'redirects':1,
                        'format':'json','formatversion':2})
                    pages = {p.get('pageprops',{}).get('wikibase_item'):p for p in payload['query']['pages']}
                with conn.cursor() as cur:
                    for eid,qid in batch:
                        e = entities.get(qid,{})
                        p = pages.get(qid)
                        title = e.get('sitelinks',{}).get('enwiki',{}).get('title')
                        ok = verified_article(p,qid) and bool(title)
                        status = 'complete' if ok else ('unverified' if title or not e or 'missing' in e else 'no_article')
                        desc = e.get('descriptions',{}).get('en',{}).get('value')
                        # Preserve source claims for later review; no new inferred assertions.
                        props = ('P495','P571','P136','P737','P19','P20','P551','P1303','P106','P18','P434','P279','P8052')
                        claims = {k:v for k,v in e.get('claims',{}).items() if k in props}
                        url = 'https://en.wikipedia.org/w/index.php?oldid='+str(p['lastrevid']) if ok else None
                        cur.execute('''INSERT INTO entity_article_enrichment
                          (entity_kind,entity_id,wikidata_id,status,wikidata_description,wikidata_claims,
                           article_title,article_url,article_revision,article_extract,article_license)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                          ON CONFLICT (entity_kind,entity_id,wikidata_id) DO UPDATE SET
                          status=EXCLUDED.status,wikidata_description=EXCLUDED.wikidata_description,
                          wikidata_claims=EXCLUDED.wikidata_claims,article_title=EXCLUDED.article_title,
                          article_url=EXCLUDED.article_url,article_revision=EXCLUDED.article_revision,
                          article_extract=EXCLUDED.article_extract,article_license=EXCLUDED.article_license,retrieved_at=NOW()''',
                          (kind,eid,qid,status,desc,Jsonb(claims),p['title'] if ok else title,url,
                           p['lastrevid'] if ok else None,p['extract'].strip() if ok else None,
                           'CC BY-SA 4.0; see article history and licensing' if ok else None))
                        if ok and kind == 'genre':
                            cur.execute('''UPDATE genres SET description=%s,description_source='Wikipedia',description_source_url=%s
                              WHERE genre_id=%s AND NULLIF(TRIM(description),'') IS NULL
                              AND EXISTS (SELECT 1 FROM genre_external_ids WHERE genre_id=%s AND LOWER(source)='wikidata' AND external_id=%s)''',
                              (p['extract'].strip(),url,eid,eid,qid))
                        totals[status] += 1
                conn.commit()
                print(f'{kind}: {min(offset+20,len(targets)):,}/{len(targets):,} {dict(totals)}', flush=True)
                time.sleep(1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['local','artist','genre'])
    p.add_argument('--apply',action='store_true')
    p.add_argument('--limit',type=int)
    p.add_argument('--retry-missing',action='store_true')
    a = p.parse_args()
    if a.limit is not None and a.limit < 1:
        p.error('--limit must be positive')
    if a.stage == 'local':
        local(a.apply,a.limit)
    else:
        articles(a.stage,a.apply,a.limit,a.retry_missing)


if __name__ == '__main__':
    main()
