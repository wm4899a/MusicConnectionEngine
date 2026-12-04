#!/usr/bin/env python3
"""Read-only candidate reports for recording and artist MusicBrainz genre tags."""
import csv
import shutil
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

project = Path.cwd()
sys.path.insert(0, str(project))
from database.connection import get_connection
from data_pipeline.runners.recover_catalog_evidence import (
    ROOT, DERIVED, SNAPSHOT, SOURCE, LICENSE, rows, decode,
    canonical_genres, preflight,
)


def report(path, header, records):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([*header, 'source_snapshot', 'source_url', 'source_license'])
        for record in records:
            writer.writerow([*record, SNAPSHOT, SOURCE, LICENSE])
    tmp.replace(path)
    print('Report:', path, flush=True)


def main():
    preflight()
    out = project / 'logs' / ('extra_genre_candidates_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    out.mkdir(parents=True)
    rec_albums = defaultdict(set)
    album_totals = Counter()
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        cur.execute('SELECT genre_id,name FROM genres')
        names = canonical_genres(cur.fetchall())
        cur.execute('SELECT artist_id,musicbrainz_id::text FROM artists WHERE musicbrainz_id IS NOT NULL')
        artists = {mbid: aid for aid, mbid in cur.fetchall()}
        cur.execute('''SELECT DISTINCT ar.album_id,r.recording_id,r.musicbrainz_id::text
            FROM album_releases ar JOIN release_recordings rr USING(release_id)
            JOIN recordings r USING(recording_id)
            WHERE NOT EXISTS (SELECT 1 FROM album_genres ag WHERE ag.album_id=ar.album_id)''')
        for aid, rid, mbid in cur:
            album_totals[aid] += 1
            if mbid is not None:
                rec_albums[mbid].add(aid)
        conn.rollback()
    print(f'Unclassified albums with stored recordings: {len(album_totals):,}', flush=True)
    with tempfile.TemporaryDirectory(prefix='genre_source_', dir=out) as tmp:
        root = Path(tmp)
        (root / 'mbdump').mkdir()
        wanted = {'mbdump/tag','mbdump/recording_tag','mbdump/artist_tag'}
        found = set()
        with tarfile.open(DERIVED / 'mbdump-derived.tar.bz2', 'r|bz2') as archive:
            for member in archive:
                name = member.name.removeprefix('./')
                if name not in wanted:
                    continue
                if not member.isfile() or name in found:
                    raise ValueError(f'Unexpected archive member: {name}')
                with archive.extractfile(member) as src, (root / name).open('wb') as dest:
                    shutil.copyfileobj(src, dest)
                found.add(name)
                print('Extracted', name, flush=True)
        if found != wanted:
            raise ValueError(f'Missing source tables: {wanted - found}')
        tags = {}
        for tid, raw in rows(root, 'tag', ('id','name')):
            name = decode(raw)
            gid = names.get(name.strip().casefold()) if name else None
            if gid is not None:
                tags[tid] = gid
        source_recordings = {src: mbid for src, mbid in rows(ROOT, 'recording', ('id','gid')) if mbid in rec_albums}
        recording_genres = defaultdict(set)
        for src, tid, votes in rows(root, 'recording_tag', ('recording','tag','count')):
            if src in source_recordings and tid in tags and int(votes) > 0:
                recording_genres[source_recordings[src]].add(tags[tid])
        support = Counter()
        for mbid, gids in recording_genres.items():
            for aid in rec_albums[mbid]:
                for gid in gids:
                    support[aid, gid] += 1
        report(out / 'album_recording_genre_candidates.csv',
               ['album_id','genre_id','distinct_tagged_recordings','stored_recordings','recording_support_fraction'],
               ((aid,gid,count,album_totals[aid],round(count/album_totals[aid],6))
                for (aid,gid),count in support.most_common()))
        source_artists = {src: artists[mbid] for src,mbid in rows(ROOT,'artist',('id','gid')) if mbid in artists}
        artist_genres = {}
        for src,tid,votes in rows(root,'artist_tag',('artist','tag','count')):
            if src in source_artists and tid in tags and int(votes)>0:
                key = (source_artists[src],tags[tid])
                artist_genres[key] = max(int(votes), artist_genres.get(key,0))
        report(out / 'artist_genre_candidates.csv', ['artist_id','genre_id','max_positive_tag_votes'],
               ((aid,gid,votes) for (aid,gid),votes in sorted(artist_genres.items())))
    print('Album candidate pairs:',len(support), flush=True)
    print('Albums with candidate evidence:',len({aid for aid,gid in support}), flush=True)
    print('Artist candidate pairs:',len(artist_genres), flush=True)
    print('Artists with candidate evidence:',len({aid for aid,gid in artist_genres}), flush=True)
    print('Database modifications: 0', flush=True)
    print('GENRE CANDIDATE REPORTS COMPLETE', flush=True)


if __name__ == '__main__':
    main()
