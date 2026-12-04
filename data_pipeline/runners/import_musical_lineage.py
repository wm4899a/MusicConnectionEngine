"""Validate a completed MusicBrainz report and import direct lineage transactionally.
Default: exercise all constraints then roll back, including migration DDL.
Recording-work evidence stays in its existing table; external endpoints remain
in a separate typed identity registry, not the catalog.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path
from uuid import UUID

PAIRS = {'l_recording_work': ('recording', 'work'),
         'l_recording_recording': ('recording', 'recording'),
         'l_work_work': ('work', 'work')}


def validate_row(row):
    table = row['source_table']
    if table not in PAIRS or PAIRS[table] != (row['entity0_type'], row['entity1_type']):
        raise ValueError('Unexpected relationship endpoint types')
    if table == 'l_recording_work' and row['relationship_type'] != 'performance':
        raise ValueError('Unexpected recording-work relationship')
    if not row['relationship_type'].strip():
        raise ValueError('Empty relationship type')
    if any(int(row[k]) <= 0 for k in ('source_row_id', 'link_id')):
        raise ValueError('Invalid source ID')
    for k in ('link_type_mbid', 'entity0_mbid', 'entity1_mbid'):
        UUID(row[k])
    flags = (row['entity0_local'], row['entity1_local'])
    if not all(x in ('0', '1') for x in flags) or '1' not in flags:
        raise ValueError('Invalid catalog membership in extraction report')
    if table == 'l_recording_work' and flags != ('1', '1'):
        raise ValueError('Recording-work endpoint outside existing scope')
    return row


def report_rows(report):
    with (report / 'lineage_candidates.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            yield validate_row(row)


def inventory(report):
    if not (report / 'COMPLETE').is_file():
        raise ValueError('Extraction has no completion marker')
    with (report / 'relationship_counts.csv').open(encoding='utf-8', newline='') as f:
        expected = Counter()
        for row in csv.DictReader(f):
            expected[(row['source_table'], row['relationship_type'])] += int(row['candidate_rows'])
    actual = Counter()
    link_ids = set()
    for row in report_rows(report):
        actual[(row['source_table'], row['relationship_type'])] += 1
        if row['source_table'] != 'l_recording_work':
            link_ids.add(row['link_id'])
    if not actual or actual != expected:
        raise ValueError('Candidate counts disagree with completed report')
    return actual, link_ids


def run(report, bulk, apply=False):
    from database.connection import get_connection
    from data_pipeline.album_metadata.import_bulk_metadata import decode, date_value
    from data_pipeline.musicbrainz.relationship_attributes import load_relationship_attributes
    from psycopg.types.json import Jsonb

    counts, link_ids = inventory(report)
    print('Validated report rows:', sum(counts.values()), flush=True)
    snapshot = (bulk.parent / 'TIMESTAMP').read_text().strip()
    if not snapshot:
        raise ValueError('Missing source snapshot')

    def rows(table):
        with (bulk / table).open(encoding='utf-8') as f:
            for line in f:
                yield line.rstrip('\n').split('\t')

    types = {r[0]: r for r in rows('link_type')}
    links = {r[0]: r for r in rows('link') if r[0] in link_ids}
    if links.keys() != link_ids:
        raise ValueError('Missing source link definitions')
    attributes = load_relationship_attributes(rows, link_ids, decode)
    print('Resolved source link definitions:', len(links), flush=True)
    migration = Path(__file__).resolve().parents[2] / 'database/migrations/019_musical_lineage.sql'
    with get_connection() as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute(migration.read_text())
            cur.execute('''CREATE TEMP TABLE lineage_stage (
                source_table text NOT NULL, source_row_id bigint NOT NULL,
                link_id bigint NOT NULL, type_id uuid NOT NULL, role text NOT NULL,
                forward_phrase text NOT NULL, reverse_phrase text NOT NULL,
                type0 text NOT NULL, mbid0 uuid NOT NULL, title0 text NOT NULL,
                type1 text NOT NULL, mbid1 uuid NOT NULL, title1 text NOT NULL,
                metadata jsonb NOT NULL, PRIMARY KEY(source_table, source_row_id)
            ) ON COMMIT DROP''')
            with cur.copy('COPY lineage_stage FROM STDIN') as copy:
                for row in report_rows(report):
                    table, lid = row['source_table'], row['link_id']
                    meta = {}
                    if table != 'l_recording_work':
                        link = links[lid]
                        typ = types[link[1]]
                        if (tuple(typ[4:6]) != PAIRS[table] or typ[3] != row['link_type_mbid']
                                or typ[6] != row['relationship_type'] or typ[8] != row['forward_phrase']
                                or typ[9] != row['reverse_phrase']):
                            raise ValueError(f'Link definition mismatch: {table}/{row["source_row_id"]}')
                        meta = {'source': 'MusicBrainz', 'snapshot': snapshot, 'link_id': lid,
                                'begin': date_value(*link[2:5]), 'end': date_value(*link[5:8]),
                                'ended': link[10] == 't', 'attributes': attributes.get(lid, [])}
                    copy.write_row((table, int(row['source_row_id']), int(lid), row['link_type_mbid'],
                                    row['relationship_type'], decode(row['forward_phrase']),
                                    decode(row['reverse_phrase']), row['entity0_type'], row['entity0_mbid'],
                                    decode(row['entity0_name_dump']), row['entity1_type'], row['entity1_mbid'],
                                    decode(row['entity1_name_dump']), Jsonb(meta)))
            cur.execute('ANALYZE lineage_stage')
            cur.execute('''SELECT count(*) FROM lineage_stage s
              LEFT JOIN recording_work_relationships r ON r.source_relationship_id=s.source_row_id
              LEFT JOIN recordings a ON a.recording_id=r.recording_id
              LEFT JOIN musical_works b ON b.work_id=r.work_id
              WHERE s.source_table='l_recording_work' AND
                (a.musicbrainz_id IS DISTINCT FROM s.mbid0 OR b.musicbrainz_id IS DISTINCT FROM s.mbid1
                 OR r.relationship_type_id IS DISTINCT FROM s.type_id OR r.relationship_type IS DISTINCT FROM s.role)''')
            mismatch = cur.fetchone()[0]
            print('Recording-work mismatches or missing rows:', mismatch, flush=True)
            if mismatch:
                raise ValueError('Existing recording-work relationships need reconciliation; no import committed')
            cur.execute('''CREATE TEMP TABLE lineage_nodes ON COMMIT DROP AS
                SELECT type0 AS kind, mbid0 AS mbid, title0 AS title FROM lineage_stage WHERE source_table <> 'l_recording_work'
                UNION
                SELECT type1, mbid1, title1 FROM lineage_stage WHERE source_table <> 'l_recording_work' ''')
            cur.execute('''SELECT count(*) FROM (SELECT kind,mbid FROM lineage_nodes GROUP BY kind,mbid HAVING count(*)>1) q''')
            if cur.fetchone()[0]:
                raise ValueError('Conflicting titles for the same typed identity in source report')
            cur.execute('''INSERT INTO musical_lineage_entities(entity_type,musicbrainz_id,source_title,source_snapshot)
                SELECT kind,mbid,title,%s FROM lineage_nodes ON CONFLICT DO NOTHING''', (snapshot,))
            print('New lineage identities:', cur.rowcount, flush=True)
            cur.execute('''INSERT INTO musical_lineage_relationships
                (source_table,source_relationship_id,link_id,relationship_type_id,relationship_type,
                 forward_phrase,reverse_phrase,entity_type,entity0_mbid,entity1_mbid,metadata)
                SELECT source_table,source_row_id,link_id,type_id,role,forward_phrase,reverse_phrase,type0,mbid0,mbid1,metadata
                FROM lineage_stage WHERE source_table <> 'l_recording_work' ON CONFLICT DO NOTHING''')
            print('New direct lineage relationships:', cur.rowcount, flush=True)
            cur.execute('''SELECT count(*) FROM lineage_stage s
                LEFT JOIN musical_lineage_relationships t ON t.source_table=s.source_table AND t.source_relationship_id=s.source_row_id
                WHERE s.source_table <> 'l_recording_work' AND
                  (t.link_id,t.relationship_type_id,t.relationship_type,t.forward_phrase,t.reverse_phrase,t.entity_type,t.entity0_mbid,t.entity1_mbid,t.metadata)
                  IS DISTINCT FROM (s.link_id,s.type_id,s.role,s.forward_phrase,s.reverse_phrase,s.type0,s.mbid0,s.mbid1,s.metadata)''')
            if cur.fetchone()[0]:
                raise ValueError('Stored lineage differs from current source; explicit reconciliation required')
            cur.execute('''SELECT source_table,relationship_type,count(*) FROM musical_lineage_relationships GROUP BY 1,2 ORDER BY 3 DESC''')
            for row in cur.fetchall():
                print(*row, sep=' | ')
        if apply:
            conn.commit()
            print('COMMITTED', flush=True)
        else:
            conn.rollback()
            print('DRY RUN PASSED — all changes rolled back', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--bulk', type=Path, default=Path.home()/'MusicBrainzBulk/mbdump')
    p.add_argument('--apply', action='store_true')
    args = p.parse_args()
    run(args.report, args.bulk, args.apply)


if __name__ == '__main__':
    main()
