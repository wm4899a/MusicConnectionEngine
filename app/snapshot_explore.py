"""Presentation data for frozen discovery results, with live identity guards."""
import os

from app.precomputed_store import MODES, RESOLUTIONS, valid_id


ALBUM_SQL = """
SELECT al.album_id, al.musicbrainz_id, al.title,
       COALESCE(al.release_date_raw, al.release_date::text),
       ARRAY(SELECT DISTINCT ar.name FROM artist_albums aa
             JOIN artists ar USING (artist_id)
             WHERE aa.album_id = al.album_id ORDER BY ar.name LIMIT 5),
       ARRAY(SELECT DISTINCT UPPER(TRIM(ar.country)) FROM artist_albums aa
             JOIN artists ar USING (artist_id)
             WHERE aa.album_id = al.album_id AND NULLIF(TRIM(ar.country), '') IS NOT NULL
             ORDER BY UPPER(TRIM(ar.country)))
FROM albums al WHERE al.album_id = ANY(%s)
"""
RECORDING_SQL = """
SELECT r.recording_id, r.musicbrainz_id, r.title,
       r.length_ms,
       (SELECT al.title FROM release_recordings rr
        JOIN album_releases ar USING (release_id) JOIN albums al USING (album_id)
        WHERE rr.recording_id = r.recording_id ORDER BY al.album_id LIMIT 1)
FROM recordings r WHERE r.recording_id = ANY(%s)
"""
IDENTITY_SQL = {
    'album': 'SELECT album_id, musicbrainz_id FROM albums WHERE album_id = ANY(%s)',
    'recording': 'SELECT recording_id, musicbrainz_id FROM recordings WHERE recording_id = ANY(%s)',
}


def verify_identities(requested, frozen, current):
    """Reject missing, null or changed identifiers rather than link the wrong entity."""
    if set(requested) != set(frozen) or set(frozen) != set(current):
        raise ValueError('Missing snapshot or production identities')
    if any(value is None or current[key] != value for key, value in frozen.items()):
        raise ValueError('Snapshot identity mismatch')


def load_metadata(store, kind, ids):
    import psycopg
    from database.connection import get_connection

    ids = sorted(set(ids))
    if kind not in IDENTITY_SQL or not 1 <= len(ids) <= 50 or not all(map(valid_id, ids)):
        raise ValueError('Invalid metadata request')
    try:
        with get_connection() as production:
            production.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            if production.execute('SELECT current_database()').fetchone()[0] != 'music_connection_engine':
                raise ValueError('Unexpected production database')
            options = {'dbname': store.snapshot_db, 'connect_timeout': 5}
            if os.getenv('DB_PASSWORD'):
                options['password'] = os.environ['DB_PASSWORD']
            with psycopg.connect(production.info.dsn, **options) as frozen:
                frozen.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                if frozen.execute('SELECT current_database()').fetchone()[0] != store.snapshot_db:
                    raise ValueError('Unexpected snapshot database')
                frozen.execute("SET LOCAL statement_timeout = '5s'")
                production.execute("SET LOCAL statement_timeout = '5s'")
                rows = frozen.execute(ALBUM_SQL if kind == 'album' else RECORDING_SQL, (ids,)).fetchall()
                identities = {row[0]: row[1] for row in rows}
                current = dict(production.execute(IDENTITY_SQL[kind], (ids,)))
                verify_identities(ids, identities, current)
                result = {}
                for rid, _, title, *extra in rows:
                    if kind == 'album':
                        date, artists, countries = extra
                        result[rid] = {'title': title, 'release_date': date,
                                       'artists': artists, 'countries': countries}
                    else:
                        length, album = extra
                        result[rid] = {'title': title, 'length_ms': length,
                                       'associated_album': album}
                frozen.rollback()
            production.rollback()
        return result
    except psycopg.Error:
        raise ValueError('Snapshot metadata unavailable') from None


def community_groups(store, album_id, unified):
    """Local views of Louvain groups, not ranked lists of the entire community."""
    groups = []
    for resolution in RESOLUTIONS:
        membership = store.memberships[resolution]
        community = membership.get(str(album_id))
        if community is None:
            groups.append({'resolution': resolution, 'community_id': None,
                           'size': 0, 'neighbors': []})
            continue
        if type(community) is not int or community < 0:
            raise ValueError('Invalid community membership')
        size = sum(value == community for value in membership.values())
        neighbors = [r for r in unified['recommendations']
                     if membership.get(str(r['album_id'])) == community][:5]
        groups.append({'resolution': resolution, 'community_id': community,
                       'size': size, 'neighbors': neighbors})
    return groups


def build_exploration(store, kind, entity_id, mode, metadata_loader=load_metadata):
    if kind not in MODES or mode not in MODES[kind] or not valid_id(entity_id):
        raise ValueError('Invalid exploration request')
    data = store.neighbors(kind, entity_id, mode, 10)
    if data is None:
        return None
    key = f'{kind}_id'
    ids = {entity_id, *(item[key] for item in data['recommendations'])}
    journey = None
    groups = []
    if kind == 'album':
        journey_data = store.journey(entity_id)
        unified = store.neighbors('album', entity_id, 'unified', 20)
        if journey_data is None or unified is None:
            raise ValueError('Incomplete album artifacts')
        journey = journey_data['journey']
        if journey is not None:
            ids.update(journey['path'])
        groups = community_groups(store, entity_id, unified)
        ids.update(r['album_id'] for group in groups for r in group['neighbors'])
    metadata = metadata_loader(store, kind, ids)
    if set(metadata) != ids:
        raise ValueError('Incomplete metadata')
    result = {**data, 'metadata': {str(k): v for k,v in metadata.items()}}
    if kind == 'album':
        result.update(journey=journey, communities=groups)
    return result
