"""Extract matched WASABI v2 source annotations without database writes.

Keep observations keyed by source song and annotation kind, not recording alone.
The reader is specific to the inspected WASABI pretty-printed Turtle files;
unsupported layouts and inconsistent duplicate payloads are quarantined.
"""
import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

from data_pipeline.runners.audit_wasabi_identities import blocks

ROOT = Path.home() / 'MusicResearchBulk/wasabi/inspection/rdf'
KINDS = ('topics', 'emotion_nlp', 'emotion_tags', 'social_tags')
TOPIC = re.compile(rb'\[\s*wsb:probability\s+"([^"\r\n]+)"(?:\^\^xsd:\w+)?\s*;\s*wsb:topic\s+<http://ns\.inria\.fr/wasabi/topic/(\d+)>\s*\]')
TAG = re.compile(rb'\[\s*rdfs:label\s+("(?:[^"\\\r\n]|\\.)*")\s*;\s*wsb:tag_count\s+(\d+)\s*\]')


def numeric(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError('Nonfinite numeric value')
    return value


def field_count(block, predicate):
    return len(re.findall(rb'(?m)^\s*wsb:' + predicate + rb'\s+', block))


def parse(kind, block):
    if kind == 'topics':
        pairs = TOPIC.findall(block)
        expected = field_count(block, b'topic_probability')
        if not expected or len(pairs) != expected:
            raise ValueError('Unexpected topic layout')
        values = {}
        for raw, topic in pairs:
            key = str(int(topic))
            value = numeric(raw)
            if not 0 <= value <= 1 or key in values:
                raise ValueError('Invalid or duplicate topic')
            values[key] = value
        return values
    if kind == 'emotion_nlp':
        values = {}
        for field in (b'valence', b'arousal'):
            matches = re.findall(rb'(?m)^\s*wsb:' + field + rb'\s+"([^"\r\n]+)"(?:\^\^xsd:\w+)?\s*[;.]', block)
            count = field_count(block, field)
            if len(matches) != count or count > 1:
                raise ValueError('Unexpected NLP emotion layout')
            if matches:
                values[field.decode()] = numeric(matches[0])
        if not values:
            return None
        if len(values) != 2:
            raise ValueError('Incomplete NLP emotion pair')
        return values
    if kind not in ('emotion_tags', 'social_tags'):
        raise ValueError('Unknown annotation kind')
    pairs = TAG.findall(block)
    expected = field_count(block, kind.encode())
    if not expected or len(pairs) != expected:
        raise ValueError('Unexpected tag layout')
    values = {}
    for label, count in pairs:
        key = json.loads(label.decode('utf-8'))
        if not key.strip() or key in values:
            raise ValueError('Empty or repeated tag')
        values[key] = int(count)
    return values


def read_matches(audit):
    if not (audit / 'COMPLETE').is_file():
        raise ValueError('Identity audit is incomplete')
    matches = {}
    with (audit / 'matched.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            song = row['wasabi_song_id']
            if not re.fullmatch('[0-9a-f]{24}', song) or song in matches:
                raise ValueError('Invalid or repeated accepted song identity')
            matches[song] = str(UUID(row['recording_mbid']))
    with (audit / 'identity_counts.csv').open(encoding='utf-8', newline='') as f:
        counts = {r['status']: int(r['unique_song_count']) for r in csv.DictReader(f)}
    if not matches or counts.get('matched') != len(matches):
        raise ValueError('Accepted identity counts disagree')
    return matches


def scan(z, member, kind, matches, accepted, rejected, review):
    count = Counter()
    with z.open(member) as source:
        for song, block in blocks(source):
            count['subjects'] += 1
            if song not in matches:
                continue
            count['matched_occurrences'] += 1
            key = (song, kind)
            try:
                data = parse(kind, block)
                if data is None:
                    count['no_values'] += 1
                    continue
                payload = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False)
            except (ValueError, UnicodeError, OverflowError) as exc:
                rejected.add(key)
                review.writerow([song, kind, member, 'invalid_payload', str(exc)])
                count['invalid_payload'] += 1
                continue
            if key in accepted:
                previous, members = accepted[key]
                if previous != payload:
                    rejected.add(key)
                    review.writerow([song, kind, member, 'conflicting_duplicate', '|'.join(sorted(members))])
                    count['conflicting_duplicate'] += 1
                else:
                    count['consistent_duplicate'] += 1
                members.add(member)
            else:
                accepted[key] = (payload, {member})
    if not count['subjects']:
        raise ValueError(f'No recognized song subjects in {member}')
    print(member, dict(count), flush=True)
    return count


def run(root, audit, out):
    matches = read_matches(audit)
    out.mkdir(parents=True, exist_ok=False)
    accepted, rejected = {}, set()
    stats = Counter()
    with (out / 'annotation_rejections.csv').open('w', encoding='utf-8', newline='') as f:
        review = csv.writer(f)
        review.writerow(['wasabi_song_id', 'kind', 'source_member', 'reason', 'detail'])
        with ZipFile(root / 'song_topics.zip') as z:
            names = [f'song_topics_{i}.ttl' for i in range(1, 19)]
            if set(z.namelist()) != set(names + ['topic_models.ttl']):
                raise ValueError('Unexpected topic archive inventory')
            # Retain the published topic definitions verbatim for semantic review.
            with z.open('topic_models.ttl') as src, (out / 'topic_models.ttl').open('wb') as dst:
                import shutil
                shutil.copyfileobj(src, dst)
            for name in names:
                stats.update(scan(z, name, 'topics', matches, accepted, rejected, review))
        with ZipFile(root / 'song_tags_and_emotions.zip') as z:
            for kind, member in [('emotion_nlp', 'song_emotion_nlp.ttl'), ('emotion_tags', 'song_emotion_tags.ttl'), ('social_tags', 'song_social_tags.ttl')]:
                stats.update(scan(z, member, kind, matches, accepted, rejected, review))
    coverage = {k: set() for k in KINDS}
    source_counts = Counter()
    with (out / 'annotations.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['wasabi_song_id', 'recording_mbid', 'kind', 'source_members', 'payload_json'])
        for (song, kind), (payload, members) in sorted(accepted.items()):
            if (song, kind) in rejected:
                continue
            writer.writerow([song, matches[song], kind, '|'.join(sorted(members)), payload])
            source_counts[kind] += 1
            coverage[kind].add(matches[song])
    with (out / 'coverage.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['kind', 'source_song_count', 'distinct_recording_count'])
        for kind in KINDS:
            row = [kind, source_counts[kind], len(coverage[kind])]
            writer.writerow(row)
            print(*row, sep=' | ')
    print('Distinct recordings with any annotation:', len(set().union(*coverage.values())))
    print('Quarantined song/kind pairs:', len(rejected))
    print('Total retained observations:', sum(source_counts.values()))
    print('Scan totals:', dict(stats))
    (out / 'source.txt').write_text(f'WASABI v2.0 | DOI 10.5281/zenodo.5603369\nIdentity audit: {audit.resolve()}\nDerived annotations only; no database writes. Topic meanings not inferred.\n')
    (out / 'COMPLETE').write_text('Annotation extraction complete\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rdf', type=Path, default=ROOT)
    p.add_argument('--audit', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    run(a.rdf, a.audit, a.out)


if __name__ == '__main__':
    main()
