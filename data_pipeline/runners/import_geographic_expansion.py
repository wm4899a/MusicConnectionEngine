"""Conservative, resumable geographic artist and album ingestion.
Run from repository root: python -m data_pipeline.runners.import_geographic_expansion
"""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from database.connection import get_connection
from data_pipeline.clients import musicbrainz_client as mb
from data_pipeline.artists.verify_artist_manifest import normalize_artist_name as norm
from data_pipeline.artists import import_artists as artists
from data_pipeline.albums import import_albums as albums

ROOT = Path(__file__).resolve().parents[1] / 'data'
FOLDER = ROOT / 'geographic_expansion'
CANDIDATES = FOLDER / 'artist_candidates.csv'
MANIFEST = ROOT / 'artists' / 'artist_manifest.csv'
STATE = FOLDER / 'geographic_checkpoint.json'


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path, fields, rows):
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def checkpoint(state):
    tmp = STATE.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(STATE)


def snapshot():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT musicbrainz_id, name FROM artists')
            rows = cur.fetchall()
            cur.execute('SELECT COUNT(*) FROM albums')
            album_count = cur.fetchone()[0]
            cur.execute("SELECT country, COUNT(*) FROM artists GROUP BY country ORDER BY COUNT(*) DESC")
            countries = cur.fetchall()
    return ({str(i) for i, _ in rows if i}, {norm(n) for _, n in rows if n},
            {'artists': len(rows), 'albums': album_count,
             'countries': {str(c): n for c, n in countries}})


def search(name):
    # Escape Lucene special characters inside the quoted search term.
    escaped = name.replace('\\', '\\\\').replace('"', '\\"')
    result = mb.make_request(mb.BASE_URL + 'artist/', {
        'query': f'artist:"{escaped}"', 'fmt': 'json', 'limit': 100, 'offset': 0})
    if result is None:
        raise RuntimeError('MusicBrainz search unavailable')
    if 'artists' not in result or 'count' not in result:
        raise RuntimeError('Unexpected search response')
    return result


def decide(name, country, result):
    hits = result['artists']
    if not hits:
        return 'no_match', None, 'No search results'
    if int(result['count']) > len(hits):
        return 'needs_review', None, 'Search results truncated; uniqueness not established'
    exact = {a['id']: a for a in hits if a.get('id') and norm(a.get('name') or '') == norm(name)}
    if len(exact) != 1:
        return ('ambiguous' if len(exact) > 1 else 'needs_review', None,
                'Multiple exact names' if len(exact) > 1 else 'No exact normalized canonical name')
    match = next(iter(exact.values()))
    if int(match.get('score') or 0) != 100 or match.get('country') != country:
        return 'needs_review', match, 'Search score or country did not match'
    for other in hits:
        if other.get('id') == match['id']:
            continue
        aliases = other.get('aliases') or []
        if any(norm(a.get('name') or '') == norm(name) for a in aliases):
            return 'ambiguous', match, 'Competing alias'
        if int(other.get('score') or 0) >= 95:
            return 'ambiguous', match, 'Competing high-score search result'
    return 'check_details', match, ''


def details_match(raw, record):
    return (raw.get('id') == record['musicbrainz_id'] and
            norm(raw.get('name') or '') == norm(record['original_name']) and
            raw.get('country') == record['country'] and
            raw.get('type') in {'Person', 'Group', 'Orchestra', 'Choir', 'Character', 'Other'})


def verify(row, ids, names, claimed):
    name, country = row['Artist candidate'].strip(), row['Code'].strip().upper()
    record = {'original_name': name, 'country': country, 'priority': row['Priority'],
              'matched_name': '', 'musicbrainz_id': '', 'score': '', 'status': '', 'reason': ''}
    if not name or len(country) != 2 or norm(name) in names:
        record.update(status='needs_review', reason='Existing normalized name or invalid candidate')
        return record
    status, match, reason = decide(name, country, search(name))
    if match:
        record.update(matched_name=match.get('name', ''), musicbrainz_id=match['id'], score=match.get('score', ''))
    if status != 'check_details':
        record.update(status=status, reason=reason)
        return record
    mid = str(UUID(match['id']))
    record['musicbrainz_id'] = mid
    if mid in ids or mid in claimed:
        record.update(status='duplicate', reason='MBID already in database, manifest, or approved batch')
        return record
    raw = mb.get_artist_details(mid)
    if raw is None:
        raise RuntimeError('MusicBrainz artist details unavailable')
    if not details_match(raw, record):
        record.update(status='needs_review', reason='Artist detail name, country, type or MBID mismatch')
        return record
    record.update(status='approved', reason='Unique exact name, score 100, country confirmed in search and detail; no competing high-score hit')
    return record


def export(state):
    records = list(state['verification'].values())
    fields = ['original_name', 'country', 'priority', 'matched_name', 'musicbrainz_id', 'score', 'status', 'reason']
    write_csv(FOLDER / 'verification_report.csv', fields, records)
    write_csv(FOLDER / 'approved_artists.csv', fields, [r for r in records if r['status'] == 'approved'])
    write_csv(FOLDER / 'deferred_artists.csv', fields, [r for r in records if r['status'] not in {'approved', 'duplicate'}])
    write_csv(FOLDER / 'duplicate_artists.csv', fields, [r for r in records if r['status'] == 'duplicate'])
    write_csv(FOLDER / 'import_report.csv', ['musicbrainz_id','original_name','status','albums_completed','error'],
              [{'musicbrainz_id': mid, 'original_name': p['name'], 'status': p['status'],
                'albums_completed': len(p['albums']), 'error': p.get('error','')}
               for mid,p in state['imports'].items()])
    write_csv(FOLDER / 'deferred_album_credits.csv', ['album_mbid','artist_mbid','name'], list(state['credits'].values()))


def append_manifest(approved):
    fields, rows = read_csv(MANIFEST)
    required = {'original_name','musicbrainz_id','status','matched_name','review_notes'}
    if not required.issubset(fields):
        raise RuntimeError('Unexpected manifest schema')
    existing = {r['musicbrainz_id'].strip() for r in rows if r['musicbrainz_id'].strip()}
    additions = [{'original_name': r['original_name'], 'musicbrainz_id': r['musicbrainz_id'],
                  'status': 'verified', 'matched_name': r['matched_name'],
                  'review_notes': 'Geographic expansion: ' + r['reason']} for r in approved if r['musicbrainz_id'] not in existing]
    if additions:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        shutil.copy2(MANIFEST, MANIFEST.with_name(f'artist_manifest.geographic.{stamp}.bak'))
        write_csv(MANIFEST, fields, rows + additions)
    print(f'Manifest additions: {len(additions)}', flush=True)


def import_identity(record):
    mid = record['musicbrainz_id']
    raw = mb.get_artist_details(mid)
    if raw is None or not details_match(raw, record):
        raise RuntimeError('Artist identity could not be reconfirmed before import')
    artist_id = albums.get_database_artist_id(mid)
    if artist_id is None:
        data = artists.enrich_artist_with_wikidata(artists.transform_artist(raw))
        artist_id = artists.load_artist(data)
        if data.get('wikidata_id'):
            wd = artists.get_entity_details(data['wikidata_id'])
            if wd:
                artists.save_artist_source(artist_id, 'Wikidata', data['wikidata_id'], wd)
    if artist_id is None:
        raise RuntimeError('Artist insert failed')
    artists.save_artist_source(artist_id, 'MusicBrainz', mid, raw)
    return artist_id


def existing_album_id(mid):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT album_id FROM albums WHERE musicbrainz_id = %s', (mid,))
            row = cur.fetchone()
    return row[0] if row else None


def import_one(record, state, album_limit):
    mid = record['musicbrainz_id']
    p = state['imports'].setdefault(mid, {'name': record['original_name'], 'status': 'in_progress', 'albums': []})
    if p['status'] == 'complete':
        return
    p.update(status='in_progress', error='')
    checkpoint(state)
    try:
        artist_id = import_identity(record)
        candidates = albums.filter_album_candidates(albums.extract_albums(mid), include_compilations=False)
        preferred_album = record.get("preferred_album_mbid")

        candidates.sort(
            key=lambda a: (
                a["id"] != preferred_album,
                a.get("first-release-date") or "9999",
                a["id"],
            )
        )
        if album_limit is not None:
            candidates = candidates[:album_limit]
        for album in candidates:
            aid = album['id']
            if aid in p['albums']:
                continue
            raw = mb.get_album_details(aid)
            if raw is None or raw.get('id') != aid:
                raise RuntimeError(f'Album detail unavailable or mismatched: {aid}')
            credits = albums.extract_artist_credits(raw)
            if not any(c['musicbrainz_id'] == mid for c in credits):
                state['credits'][f'{aid}:{mid}:missing'] = {'album_mbid': aid, 'artist_mbid': mid, 'name': 'Target not in release-group credits: ' + record['original_name']}
                checkpoint(state)
                continue
            db_album_id = existing_album_id(aid)
            if db_album_id is None:
                db_album_id = albums.load_album(albums.transform_album(album))
            # Reuse existing link and genre functions; never auto-import missing credited artists.
            for credit in credits:
                cmid = credit['musicbrainz_id']
                cid = albums.get_database_artist_id(cmid) if cmid else None
                if cid is None:
                    key = f'{aid}:{cmid}:{credit.get("name")}'
                    state['credits'][key] = {'album_mbid': aid, 'artist_mbid': cmid, 'name': credit.get('name')}
                    continue
                albums.link_artist_album(cid, db_album_id, artist_role='primary', credited_as=credit['credited_as'])
            albums.import_album_genres(db_album_id, raw)
            albums.save_album_source(db_album_id, 'MusicBrainz', aid, raw)
            p['albums'].append(aid)
            checkpoint(state)
            print(f'  Album: {album.get("title")}', flush=True)
        p['status'] = 'complete'
        checkpoint(state)
        print(f'Completed {record["original_name"]}: {len(p["albums"])} albums processed', flush=True)
    except Exception as exc:
        p.update(status='failed', error=str(exc))
        checkpoint(state)
        print(f'FAILED {record["original_name"]}: {exc}', flush=True)
        raise


def main(args):
    _, candidates = read_csv(CANDIDATES)
    fingerprint = hashlib.sha256(CANDIDATES.read_bytes()).hexdigest()
    fields, manifest = read_csv(MANIFEST)
    if not {'original_name','musicbrainz_id','status','matched_name','review_notes'}.issubset(fields):
        raise RuntimeError('Unexpected manifest schema')
    db_ids, db_names, before = snapshot()
    ids = db_ids | {r['musicbrainz_id'].strip() for r in manifest if r['musicbrainz_id'].strip()}
    names = db_names | {norm(r[k]) for r in manifest for k in ('original_name','matched_name') if r.get(k)}
    if STATE.exists():
        state = json.loads(STATE.read_text(encoding='utf-8'))
        if state['fingerprint'] != fingerprint or state['album_limit'] != args.album_limit:
            raise RuntimeError('Candidate CSV or album limit changed since checkpoint; refusing unsafe resume')
    else:
        state = {'fingerprint': fingerprint, 'album_limit': args.album_limit, 'before': before,
                 'verification': {}, 'imports': {}, 'credits': {}, 'pilot_passed': False}
        checkpoint(state)
    claimed = {r['musicbrainz_id'] for r in state['verification'].values() if r['status'] == 'approved'}
    consecutive_errors = 0
    verification_candidates = [] if args.retry_failed_only else candidates

    for i, row in enumerate(verification_candidates, 1):
        key = str(i)
        if key in state['verification'] and state['verification'][key]['status'] != 'api_error':
            continue
        try:
            record = verify(row, ids, names, claimed)
            consecutive_errors = 0
        except Exception as exc:
            record = {'original_name': row['Artist candidate'], 'country': row['Code'], 'priority': row['Priority'],
                      'status': 'api_error', 'reason': str(exc)}
            consecutive_errors += 1
        if record['status'] == 'approved':
            claimed.add(record['musicbrainz_id'])
        state['verification'][key] = record
        checkpoint(state)
        print(f'[{i}/{len(candidates)}] {record["original_name"]}: {record["status"]}', flush=True)
        if consecutive_errors >= 5:
            export(state)
            raise RuntimeError('Five consecutive verification errors; stopping before import')
    export(state)
    approved = [r for r in state['verification'].values() if r['status'] == 'approved']
    print('Verification:', dict(Counter(r['status'] for r in state['verification'].values())), flush=True)
    if args.verify_only or not approved:
        return
    # Recheck identities against database/manifest if they appeared after verification but before this run began.
    # Previously attempted records are allowed to resume; approved-only records already in DB are not imported.
    approved = [r for r in approved if r['musicbrainz_id'] not in db_ids or r['musicbrainz_id'] in state['imports']]
    if args.retry_failed_only:
        if not state['pilot_passed']:
            raise RuntimeError(
                'Cannot retry failed imports before pilot completion'
            )

        approved = [
            r for r in approved
            if state['imports'].get(
                r['musicbrainz_id'], {}
            ).get('status') == 'failed'
        ]

        print(f'Retrying {len(approved)} failed artists', flush=True)

        if not approved:
            print('No failed imports to retry.', flush=True)
            return
    append_manifest(approved)
    failures = 0
    pilot = approved[:5]
    if not state['pilot_passed']:
        for r in pilot:
            try:
                import_one(r, state, args.album_limit)
            finally:
                export(state)
        state['pilot_passed'] = True
        checkpoint(state)
    for r in approved:
        try:
            import_one(r, state, args.album_limit)
            failures = 0
        except Exception:
            failures += 1
            if failures >= 3:
                raise RuntimeError('Three consecutive import failures; stopping')
        finally:
            export(state)
    _, _, after = snapshot()
    (FOLDER / 'database_coverage.json').write_text(json.dumps({'before': state['before'], 'after': after}, indent=2), encoding='utf-8')
    if any(p['status'] != 'complete' for p in state['imports'].values()):
        raise RuntimeError('Some artist imports failed; review import_report.csv and rerun to resume')
    print('Geographic expansion complete. See CSV reports and database_coverage.json.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument(
        '--retry-failed-only',
        action='store_true',
        help='Skip candidate verification and retry failed imports only'
    )
    parser.add_argument('--album-limit', type=int, default=None, help='Maximum qualifying albums per artist; default all')
    args = parser.parse_args()
    if args.album_limit is not None and args.album_limit < 1:
        parser.error('--album-limit must be positive')
    FOLDER.mkdir(parents=True, exist_ok=True)
    with (FOLDER / '.geographic.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main(args)
