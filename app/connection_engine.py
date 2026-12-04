"""Bounded artist traversal over documented catalog evidence, not similarity edges."""
from collections import defaultdict, deque
from functools import lru_cache

from database.connection import get_connection

KINDS = ('relationship', 'album', 'release', 'recording', 'work')
EVENT_LIMIT = 50
NODE_LIMIT = 150
PATH_LIMIT = 1000


class ConnectionIndex:
    def __init__(self, artists, events):
        self.artists = artists
        self.events = {}
        self.by_artist = defaultdict(list)
        for kind, identity, label, members in events:
            members = tuple(sorted(set(members) & artists.keys()))
            if len(members) < 2:
                continue
            key = (kind, identity)
            self.events[key] = (label, members)
            for artist in members:
                self.by_artist[artist].append(key)
        for keys in self.by_artist.values():
            keys.sort(key=lambda key: (KINDS.index(key[0]), len(self.events[key][1]), key[1]))

    def evidence(self, a, b, kinds=KINDS):
        shared = set(self.by_artist.get(a, ())) & set(self.by_artist.get(b, ()))
        return [self.describe(key) for key in sorted(shared) if key[0] in kinds]

    def describe(self, key):
        label, members = self.events[key]
        return {'kind': key[0], 'id': key[1], 'label': label, 'participants': len(members)}

    def walk(self, start, depth=1, kinds=KINDS, limit=NODE_LIMIT, target=None):
        if start not in self.artists or (target is not None and target not in self.artists):
            raise ValueError('Unknown artist')
        if not 1 <= depth <= 6 or limit < 1:
            raise ValueError('Invalid traversal bounds')
        distances = {start: 0}
        predecessor = {}
        queue = deque([start])
        visited_events = set()
        skipped = set()
        truncated = False
        while queue:
            a = queue.popleft()
            if a == target:
                break
            if distances[a] >= depth:
                continue
            for key in self.by_artist.get(a, ()):
                if key[0] not in kinds or key in visited_events:
                    continue
                visited_events.add(key)
                _, members = self.events[key]
                if len(members) > EVENT_LIMIT:
                    skipped.add(key)
                    continue
                for b in members:
                    if b in distances:
                        continue
                    if len(distances) >= limit:
                        truncated = True
                        continue
                    distances[b] = distances[a] + 1
                    predecessor[b] = (a, key)
                    queue.append(b)
        nodes = [{'id': a, 'name': self.artists[a], 'depth': d} for a, d in distances.items()]
        edges = [{'source': a, 'target': b, 'evidence': self.describe(key)}
                 for b, (a, key) in predecessor.items()]
        path = None
        if target in distances:
            path = []
            current = target
            while current != start:
                a, key = predecessor[current]
                path.append({'source': a, 'target': current, 'evidence': self.describe(key)})
                current = a
            path.reverse()
        return {'nodes': nodes, 'edges': edges, 'path': path, 'truncated': truncated,
                'large_events_skipped': len(skipped), 'depth': depth, 'limit': limit}


@lru_cache(maxsize=1)
def load_connections():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT artist_id, name FROM artists')
            artists = dict(cur.fetchall())
            cur.execute('''SELECT 'relationship', relationship_id, relationship_type,
                ARRAY[source_artist_id, target_artist_id] FROM artist_relationships
                UNION ALL
                SELECT 'album', a.album_id, a.title, array_agg(DISTINCT aa.artist_id)
                FROM artist_albums aa JOIN albums a USING (album_id)
                GROUP BY a.album_id, a.title HAVING COUNT(DISTINCT aa.artist_id)>1
                UNION ALL
                SELECT 'release', ar.release_id, ar.title, array_agg(DISTINCT mc.artist_id)
                FROM music_credits mc JOIN album_releases ar USING (release_id)
                GROUP BY ar.release_id, ar.title HAVING COUNT(DISTINCT mc.artist_id)>1
                UNION ALL
                SELECT 'recording', r.recording_id, r.title, array_agg(DISTINCT mc.artist_id)
                FROM music_credits mc JOIN recordings r USING (recording_id)
                GROUP BY r.recording_id, r.title HAVING COUNT(DISTINCT mc.artist_id)>1
                UNION ALL
                SELECT 'work', w.work_id, w.title, array_agg(DISTINCT aw.artist_id)
                FROM artist_work_relationships aw JOIN musical_works w USING (work_id)
                GROUP BY w.work_id, w.title HAVING COUNT(DISTINCT aw.artist_id)>1''')
            events = cur.fetchall()
    return ConnectionIndex(artists, events)


def artist_features(artist_id):
    """Catalog-level evidence; instrument/personnel credits need not be the artist's own."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('''WITH catalog AS (SELECT DISTINCT album_id FROM artist_albums WHERE artist_id=%s),
                credits AS (
                    SELECT mc.credit_id, mc.artist_id, mc.role FROM catalog c
                    JOIN album_releases ar USING (album_id) JOIN music_credits mc USING (release_id)
                    UNION
                    SELECT mc.credit_id, mc.artist_id, mc.role FROM catalog c
                    JOIN album_releases ar USING (album_id) JOIN release_recordings rr USING (release_id)
                    JOIN music_credits mc USING (recording_id)
                )
                SELECT 'genres', g.genre_id, g.name FROM catalog c JOIN album_genres ag USING (album_id)
                    JOIN genres g USING (genre_id)
                UNION
                SELECT 'instruments', i.instrument_id, i.name FROM credits c
                    JOIN music_credit_instruments mci USING (credit_id) JOIN instruments i USING (instrument_id)
                UNION
                SELECT 'production', a.artist_id, a.name FROM credits c JOIN artists a USING (artist_id)
                    WHERE c.role IN ('producer','arranger','engineer','mix','mastering')
                UNION
                SELECT 'historical', e.entity_id, e.label FROM historical_statements hs
                    JOIN historical_entities e USING (entity_id)
                    WHERE hs.artist_id=%s AND hs.statement_rank <> 'deprecated' ''', (artist_id, artist_id))
            result = defaultdict(dict)
            for category, identity, name in cur.fetchall():
                result[category][identity] = name
            cur.execute('''SELECT COUNT(*), percentile_cont(0.5) WITHIN GROUP (ORDER BY p.median_bpm)
                FROM album_audio_profiles p WHERE p.bpm_coverage>=0.5 AND p.album_id IN
                (SELECT album_id FROM artist_albums WHERE artist_id=%s)''', (artist_id,))
            count, bpm = cur.fetchone()
            cur.execute('SELECT country FROM artists WHERE artist_id=%s', (artist_id,))
            country = cur.fetchone()[0]
    return result, count, bpm, country


def compare_features(a, b):
    left, count_a, bpm_a, country_a = a
    right, count_b, bpm_b, country_b = b
    groups = []
    for key in ('genres', 'instruments', 'production', 'historical'):
        x, y = left.get(key, {}), right.get(key, {})
        overlap = set(x) & set(y)
        groups.append({'kind': key, 'left_count': len(x), 'right_count': len(y),
                       'shared': sorted(x[i] for i in overlap),
                       'jaccard': len(overlap)/len(set(x)|set(y)) if x and y else None})
    return {'groups': groups, 'audio': {'left_albums': count_a, 'right_albums': count_b,
                'left_bpm': bpm_a, 'right_bpm': bpm_b}, 'countries': [country_a, country_b]}


def adjacent_genres(left, right):
    """Direct ontology links between each artist's catalog tags, in either direction."""
    if not left or not right:
        return []
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('''SELECT DISTINCT s.name, r.relationship_type, t.name
                FROM genre_relationships r JOIN genres s ON s.genre_id=r.source_genre_id
                JOIN genres t ON t.genre_id=r.target_genre_id
                WHERE (r.source_genre_id=ANY(%s::bigint[]) AND r.target_genre_id=ANY(%s::bigint[]))
                   OR (r.source_genre_id=ANY(%s::bigint[]) AND r.target_genre_id=ANY(%s::bigint[]))
                ORDER BY 1,2,3 LIMIT 51''', (list(left),list(right),list(right),list(left)))
            return cur.fetchall()
