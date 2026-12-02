"""Expand previously verified Wikipedia leads; preserve curated descriptions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

CHECKPOINT = Path('logs/article_depth_checkpoint.json')
BATCH_SIZE = 20


def replacement(page, qid, old_revision, old_text):
    """Accept only identity-matched, non-stale, strictly longer introductions."""
    if not page or page.get('missing'):
        return None
    props = page.get('pageprops', {})
    if props.get('wikibase_item') != qid or 'disambiguation' in props:
        return None
    revision = page.get('lastrevid')
    title = page.get('title')
    text = (page.get('extract') or '').strip()
    if not isinstance(revision, int) or revision < old_revision or not title:
        return None
    if len(text) <= len(old_text):
        return None
    return title, revision, text


def save_checkpoint(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(state), encoding='utf-8')
    temp.replace(path)


IDENTITY = {
    'artist': 'EXISTS (SELECT 1 FROM artists x WHERE x.artist_id=e.entity_id AND x.wikidata_id=e.wikidata_id)',
    'genre': "EXISTS (SELECT 1 FROM genre_external_ids x WHERE x.genre_id=e.entity_id AND LOWER(x.source)='wikidata' AND x.external_id=e.wikidata_id)",
}


def load_targets(conn, kind):
    with conn.cursor() as cur:
        cur.execute(f'''SELECT entity_id,wikidata_id,article_title,article_revision,
                               article_extract,article_url
                        FROM entity_article_enrichment e
                        WHERE entity_kind=%s AND status='complete'
                          AND article_revision IS NOT NULL
                          AND NULLIF(TRIM(article_title),'') IS NOT NULL
                          AND NULLIF(TRIM(article_extract),'') IS NOT NULL
                          AND {IDENTITY[kind]} ORDER BY entity_id''', (kind,))
        rows = cur.fetchall()
    conn.rollback()
    return rows


def checkpoint_key(kind, row):
    return f'{kind}:{row[0]}:{row[1]}'


def expand(conn, session, kind, state, apply, limit, request_json):
    rows = [row for row in load_targets(conn, kind)
            if state.get(checkpoint_key(kind, row)) != row[3]]
    if limit is not None:
        rows = rows[:limit]
    print(f'{kind}: {len(rows):,} introductions queued', flush=True)
    if not apply:
        return
    totals = Counter()
    for offset in range(0, len(rows), BATCH_SIZE):
        batch = rows[offset:offset+BATCH_SIZE]
        payload = request_json(session, 'https://en.wikipedia.org/w/api.php', {
            'action': 'query', 'prop': 'extracts|pageprops|info',
            'exintro': 1, 'explaintext': 1, 'exlimit': 'max',
            'titles': '|'.join(dict.fromkeys(row[2] for row in batch)),
            'redirects': 1, 'format': 'json', 'formatversion': 2,
        })
        pages = {p.get('pageprops', {}).get('wikibase_item'): p
                 for p in payload['query']['pages']}
        checkpoint_updates = {}
        with conn.cursor() as cur:
            for row in batch:
                eid, qid, title, revision, text, url = row
                page = pages.get(qid)
                new = replacement(page, qid, revision, text)
                key = checkpoint_key(kind, row)
                if new is None:
                    # An identity or response failure is not a completed check.
                    if (page and not page.get('missing') and
                        page.get('pageprops', {}).get('wikibase_item') == qid and
                        'disambiguation' not in page.get('pageprops', {}) and
                        isinstance(page.get('lastrevid'), int) and
                        page['lastrevid'] >= revision and page.get('title') and
                        (page.get('extract') or '').strip()):
                        totals['not_longer'] += 1
                        checkpoint_updates[key] = revision
                    else:
                        totals['unverified_or_missing'] += 1
                    continue
                new_title, new_revision, new_text = new
                new_url = f'https://en.wikipedia.org/w/index.php?oldid={new_revision}'
                cur.execute(f'''UPDATE entity_article_enrichment e SET
                    article_title=%s,article_revision=%s,article_extract=%s,
                    article_url=%s,retrieved_at=NOW()
                    WHERE entity_kind=%s AND entity_id=%s AND wikidata_id=%s
                      AND status='complete' AND article_revision=%s
                      AND article_extract=%s AND {IDENTITY[kind]}''',
                    (new_title,new_revision,new_text,new_url,kind,eid,qid,revision,text))
                if cur.rowcount != 1:
                    totals['changed_since_selection'] += 1
                    continue
                totals['expanded'] += 1
                checkpoint_updates[key] = new_revision
                if kind == 'genre':
                    cur.execute('''UPDATE genres SET description=%s,description_source_url=%s
                        WHERE genre_id=%s AND description_source='Wikipedia'
                        AND description=%s AND description_source_url=%s
                        AND EXISTS (SELECT 1 FROM genre_external_ids x
                        WHERE x.genre_id=%s AND LOWER(x.source)='wikidata' AND x.external_id=%s)''',
                        (new_text,new_url,eid,text,url,eid,qid))
                    totals['genre_descriptions_expanded'] += cur.rowcount
        conn.commit()
        state.update(checkpoint_updates)
        save_checkpoint(CHECKPOINT, state)
        print(f'{kind}: {min(offset+BATCH_SIZE,len(rows)):,}/{len(rows):,} {dict(totals)}', flush=True)
        time.sleep(1.5)
    print(f'{kind} final: {dict(totals)}', flush=True)


def main():
    from database.connection import get_connection
    from data_pipeline.runners.enrich_exploration import request_json, HEADERS
    import requests
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--limit', type=int, help='Maximum targets per entity kind')
    p.add_argument('--refresh', action='store_true', help='Ignore previous checkpoint')
    args = p.parse_args()
    if args.limit is not None and args.limit < 1:
        p.error('--limit must be positive')
    state = json.loads(CHECKPOINT.read_text()) if CHECKPOINT.exists() and not args.refresh else {}
    with get_connection() as conn, requests.Session() as session:
        session.headers.update(HEADERS)
        for kind in ('genre', 'artist'):
            expand(conn, session, kind, state, args.apply, args.limit, request_json)
        if not args.apply:
            print('DRY RUN: no database changes or API requests')


if __name__ == '__main__':
    main()
