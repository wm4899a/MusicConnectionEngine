"""Validate and import WASABI v2.0 derived observations; default is rollback.

Source song observations remain separate even when they refer to one recording.
No full lyrics, inferred theme labels, or changes to existing audio features.
"""
import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from uuid import UUID

from data_pipeline.runners.extract_wasabi_annotations import KINDS, read_matches

TOPIC_BLOCK = re.compile(r'(?m)^<http://ns\.inria\.fr/wasabi/topic/(\d+)>\s*\n')
STRING = r'"(?:[^"\\\r\n]|\\.)*"'
TERMS = re.compile(r'wsb:topic_terms\s+(' + STRING + r'(?:\s*,\s*' + STRING + r')*)\s*\.')
MEMBERS = {
    'topics': {f'song_topics_{i}.ttl' for i in range(1,19)},
    'emotion_nlp': {'song_emotion_nlp.ttl'},
    'emotion_tags': {'song_emotion_tags.ttl'},
    'social_tags': {'song_social_tags.ttl'},
}


def topic_definitions(path):
    text = path.read_text(encoding='utf-8')
    starts = list(TOPIC_BLOCK.finditer(text))
    topics = {}
    for i, match in enumerate(starts):
        key = str(int(match[1]))
        block = text[match.end():starts[i+1].start() if i+1<len(starts) else len(text)]
        fields = TERMS.findall(block)
        if key in topics or len(fields)!=1:
            raise ValueError(f'Invalid or duplicate topic definition: {key}')
        terms = [json.loads(s) for s in re.findall(STRING, fields[0])]
        if not terms or any(not t.strip() for t in terms):
            raise ValueError(f'Empty topic terms: {key}')
        topics[key] = terms
    if not topics:
        raise ValueError('No topic definitions found')
    return topics


def unique_object(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def finite_number(value):
    return type(value) in (int,float) and math.isfinite(value)


def validate_payload(kind, raw, topics):
    data = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(data,dict) or not data:
        raise ValueError('Empty or non-object payload')
    if kind == 'topics':
        if any(k not in topics or not finite_number(v) or not 0<=v<=1 for k,v in data.items()):
            raise ValueError('Unknown topic or invalid probability')
    elif kind == 'emotion_nlp':
        if set(data)!={'valence','arousal'} or not all(finite_number(v) for v in data.values()):
            raise ValueError('Invalid NLP emotion pair')
    elif kind in ('emotion_tags','social_tags'):
        if any(not k.strip() or type(v) is not int or v<0 for k,v in data.items()):
            raise ValueError('Invalid tag weight')
    else:
        raise ValueError('Unknown annotation kind')
    return data


def source_members(raw, allowed):
    parts = raw.split('|')
    if len(parts)!=len(set(parts)) or not set(parts)<=allowed:
        raise ValueError('Invalid source member provenance')
    return '|'.join(sorted(parts))


def load_report(report, audit):
    if not (report/'COMPLETE').is_file():
        raise ValueError('Annotation report is incomplete')
    matches = read_matches(audit)
    identity_members = {}
    with (audit/'matched.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            identity_members[row['wasabi_song_id']] = source_members(row['source_member'], {f'song_nochords.ttl.{i}' for i in range(4)})
    topics = topic_definitions(report/'topic_models.ttl')
    expected = {}
    with (report/'coverage.csv').open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            kind=row['kind']
            if kind in expected or kind not in KINDS:
                raise ValueError('Invalid coverage inventory')
            expected[kind]=(int(row['source_song_count']),int(row['distinct_recording_count']))
    counts=Counter(); coverage={k:set() for k in KINDS}; seen=set(); observations=[]
    with (report/'annotations.csv').open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            song,kind=row['wasabi_song_id'],row['kind']
            mbid=str(UUID(row['recording_mbid']))
            if matches.get(song)!=mbid or kind not in KINDS or (song,kind) in seen:
                raise ValueError('Annotation identity, kind, or uniqueness mismatch')
            seen.add((song,kind))
            members=source_members(row['source_members'],MEMBERS[kind])
            payload=validate_payload(kind,row['payload_json'],topics)
            observations.append((song,kind,members,payload))
            counts[kind]+=1; coverage[kind].add(mbid)
    actual={k:(counts[k],len(coverage[k])) for k in KINDS}
    if not observations or expected!=actual:
        raise ValueError('Annotation coverage disagrees with report')
    return topics, matches, identity_members, observations, actual


def run(report,audit,apply=False):
    from database.connection import get_connection
    from psycopg.types.json import Jsonb
    topics,matches,members,observations,coverage=load_report(report,audit)
    print('Validated topic definitions:',len(topics),flush=True)
    print('Validated song identities:',len(matches),flush=True)
    print('Validated source observations:',len(observations),flush=True)
    migration=Path(__file__).resolve().parents[2]/'database/migrations/020_wasabi_annotations.sql'
    with get_connection() as conn:
        conn.autocommit=False
        with conn.cursor() as cur:
            cur.execute(migration.read_text())
            cur.execute('CREATE TEMP TABLE wasabi_identity_stage(song text PRIMARY KEY, mbid uuid NOT NULL, members text NOT NULL) ON COMMIT DROP')
            cur.execute('CREATE TEMP TABLE wasabi_topic_stage(topic_id integer PRIMARY KEY, terms jsonb NOT NULL) ON COMMIT DROP')
            cur.execute('CREATE TEMP TABLE wasabi_annotation_stage(song text NOT NULL,kind text NOT NULL,members text NOT NULL,payload jsonb NOT NULL,PRIMARY KEY(song,kind)) ON COMMIT DROP')
            with cur.copy('COPY wasabi_identity_stage FROM STDIN') as cp:
                for song,mbid in matches.items():
                    cp.write_row((song,mbid,members[song]))
            with cur.copy('COPY wasabi_topic_stage FROM STDIN') as cp:
                for key,terms in topics.items():
                    cp.write_row((int(key),Jsonb(terms)))
            with cur.copy('COPY wasabi_annotation_stage FROM STDIN') as cp:
                for song,kind,source,payload in observations:
                    cp.write_row((song,kind,source,Jsonb(payload)))
            cur.execute('ANALYZE wasabi_identity_stage')
            cur.execute('SELECT count(*) FROM wasabi_identity_stage s LEFT JOIN recordings r ON r.musicbrainz_id=s.mbid WHERE r.recording_id IS NULL')
            if cur.fetchone()[0]:
                raise ValueError('Accepted recording no longer exists; rerun identity audit')
            cur.execute('''INSERT INTO wasabi_song_identities(wasabi_song_id,recording_id,identity_source_members)
                SELECT s.song,r.recording_id,s.members FROM wasabi_identity_stage s JOIN recordings r ON r.musicbrainz_id=s.mbid ON CONFLICT DO NOTHING''')
            print('New song identities:',cur.rowcount,flush=True)
            cur.execute('''INSERT INTO wasabi_topic_definitions(topic_id,terms)
                SELECT topic_id,terms FROM wasabi_topic_stage ON CONFLICT DO NOTHING''')
            print('New topic definitions:',cur.rowcount,flush=True)
            cur.execute('''INSERT INTO wasabi_song_annotations(wasabi_song_id,kind,source_members,payload)
                SELECT song,kind,members,payload FROM wasabi_annotation_stage ON CONFLICT DO NOTHING''')
            print('New observations:',cur.rowcount,flush=True)
            for query in ('''SELECT count(*) FROM wasabi_identity_stage s LEFT JOIN wasabi_song_identities t ON t.wasabi_song_id=s.song LEFT JOIN recordings r ON r.recording_id=t.recording_id WHERE (r.musicbrainz_id,t.identity_source_members) IS DISTINCT FROM (s.mbid,s.members)''',
                          '''SELECT count(*) FROM wasabi_topic_stage s LEFT JOIN wasabi_topic_definitions t USING(topic_id) WHERE t.terms IS DISTINCT FROM s.terms''',
                          '''SELECT count(*) FROM wasabi_annotation_stage s LEFT JOIN wasabi_song_annotations t ON t.wasabi_song_id=s.song AND t.kind=s.kind WHERE (t.source_members,t.payload) IS DISTINCT FROM (s.members,s.payload)'''):
                cur.execute(query)
                if cur.fetchone()[0]:
                    raise ValueError('Existing WASABI data differs; explicit reconciliation required')
            cur.execute('''SELECT a.kind,count(*),count(DISTINCT i.recording_id) FROM wasabi_song_annotations a JOIN wasabi_song_identities i USING(wasabi_song_id) GROUP BY a.kind ORDER BY a.kind''')
            for row in cur.fetchall():
                print(*row,sep=' | ')
            cur.execute('SELECT count(DISTINCT recording_id) FROM wasabi_song_identities i WHERE EXISTS(SELECT 1 FROM wasabi_song_annotations a WHERE a.wasabi_song_id=i.wasabi_song_id)')
            print('Distinct recordings with annotations:',cur.fetchone()[0],flush=True)
        if apply:
            conn.commit(); print('COMMITTED',flush=True)
        else:
            conn.rollback(); print('DRY RUN PASSED — all changes rolled back',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--audit',type=Path,required=True)
    p.add_argument('--apply',action='store_true')
    a=p.parse_args(); run(a.report,a.audit,a.apply)


if __name__=='__main__':
    main()
