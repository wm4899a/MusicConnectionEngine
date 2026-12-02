"""Read-only WASABI v2 identity audit; no raw lyrics, no network, no DB writes.
Conservative format-specific reader for the observed pretty-printed Turtle dump.
Only agreeing recording URI and GUID are eligible; no fuzzy matches or redirects.
"""
import argparse
import csv
import re
from collections import Counter
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

SUBJECT = re.compile(rb'^<http://ns\.inria\.fr/wasabi/song/([0-9a-f]{24})>\s*$')
URI_FIELD = re.compile(rb'^[ \t]*mo:musicbrainz\s+', re.M)
GUID_FIELD = re.compile(rb'^[ \t]*mo:musicbrainz_guid\s+', re.M)
URI = re.compile(rb'^[ \t]*mo:musicbrainz\s+<https?://musicbrainz\.org/recording/([^>]+)>\s*[;.]', re.M)
GUID = re.compile(rb'^[ \t]*mo:musicbrainz_guid\s+"([^"]+)"\s*[;.]', re.M)


def blocks(source):
    song, lines = None, []
    for line in source:
        match = SUBJECT.match(line)
        if match:
            if song is not None:
                yield song, b''.join(lines)
            song, lines = match[1].decode('ascii'), []
        elif song is not None:
            lines.append(line)
    if song is not None:
        yield song, b''.join(lines)


def classify(block, local):
    uris, guids = URI.findall(block), GUID.findall(block)
    if len(uris) != len(URI_FIELD.findall(block)) or len(guids) != len(GUID_FIELD.findall(block)):
        return 'unrecognized_identifier_layout', '', ''
    if not uris and not guids:
        return 'no_identifier', '', ''
    try:
        a = {str(UUID(v.decode('ascii'))) for v in uris}
        b = {str(UUID(v.decode('ascii'))) for v in guids}
    except (ValueError, UnicodeDecodeError):
        return 'invalid_identifier', '', ''
    x, y = '|'.join(sorted(a)), '|'.join(sorted(b))
    if len(a) > 1 or len(b) > 1 or (a and b and a != b):
        return 'conflicting_identifiers', x, y
    if not a or not b:
        return 'one_identifier_only', x, y
    return ('matched' if x in local else 'not_in_catalog'), x, y


def audit_core(root, out, local):
    # Defer eligible-match output until every shard has been scanned: a later
    # duplicate can invalidate an otherwise valid first occurrence.
    first = {}
    duplicates = {}
    occurrences = 0
    with ZipFile(root/'song_core.zip') as z:
        members = sorted(n for n in z.namelist() if re.fullmatch(r'song_nochords\.ttl\.\d+', n))
        if len(members) != 4 or len(set(members)) != 4:
            raise ValueError(f'Expected four distinct core metadata shards: {members}')
        for member in members:
            print('Scanning', member, flush=True)
            before = occurrences
            with z.open(member) as source:
                for song, block in blocks(source):
                    observation = (*classify(block, local), member)
                    occurrences += 1
                    if song not in first:
                        first[song] = observation
                    else:
                        if song not in duplicates:
                            duplicates[song] = [first[song]]
                        duplicates[song].append(observation)
            print('Song occurrences:', occurrences-before,
                  '| unique subjects so far:', len(first),
                  '| repeated subjects so far:', len(duplicates), flush=True)
            if occurrences == before:
                raise ValueError(f'No subjects in {member}; unexpected layout')

    counts, recording_counts = Counter(), Counter()
    duplicate_counts = Counter()
    with (out/'matched.csv').open('w', newline='') as m, \
         (out/'review.csv').open('w', newline='') as r, \
         (out/'duplicate_subjects.csv').open('w', newline='') as d:
        matches, reviews, duplicate_report = csv.writer(m), csv.writer(r), csv.writer(d)
        matches.writerow(['wasabi_song_id','recording_mbid','source_member'])
        reviews.writerow(['wasabi_song_id','status','uri_mbid','guid_mbid','source_member'])
        duplicate_report.writerow(['wasabi_song_id','resolution','status','uri_mbid','guid_mbid','source_member'])
        for song, observation in first.items():
            status, x, y, member = observation
            repeated = duplicates.get(song)
            if repeated:
                # Same normalized identifier pair and classification can be
                # collapsed. Do not merge incomplete records or choose a winner.
                consistent = all(o[:3] == observation[:3] for o in repeated)
                resolution = 'consistent_identity' if consistent else 'quarantined'
                duplicate_counts[resolution] += 1
                for o in repeated:
                    duplicate_report.writerow([song, resolution, *o])
                if not consistent:
                    status = 'duplicate_inconsistent_identity'
            counts[status] += 1
            if status == 'matched':
                matches.writerow([song, x, member])
                recording_counts[x] += 1
            elif status not in ('no_identifier', 'not_in_catalog'):
                reviews.writerow([song, status, x, y, member])
    if sum(counts.values()) != len(first):
        raise ValueError('Unique subject counts disagree')
    if sum(recording_counts.values()) != counts['matched']:
        raise ValueError('Matched subject counts disagree')
    print('Total song occurrences:', f'{occurrences:,}')
    print('Unique song subjects:', f'{len(first):,}')
    print('Repeated song subjects:', f'{len(duplicates):,}')
    print('Consistent repeated identities:', f'{duplicate_counts["consistent_identity"]:,}')
    print('Quarantined inconsistent repeated identities:', f'{duplicate_counts["quarantined"]:,}')
    for status, n in counts.most_common():
        print(status, f'{n:,}', sep=' | ')
    print('Unique local recordings matched:', len(recording_counts), '/', len(local))
    print('Recordings with multiple WASABI songs:', sum(v > 1 for v in recording_counts.values()))
    with (out/'recording_multiplicity.csv').open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['recording_mbid','wasabi_song_count'])
        w.writerows((k,v) for k,v in recording_counts.items() if v > 1)
    with (out/'identity_counts.csv').open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['status','unique_song_count'])
        w.writerows(sorted(counts.items()))
    return counts, recording_counts


def run(root, out):
    from database.connection import get_connection
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('SELECT musicbrainz_id FROM recordings WHERE musicbrainz_id IS NOT NULL')
            local = {str(r[0]) for r in cur.fetchall()}
    out.mkdir(parents=True, exist_ok=False)
    audit_core(root, out, local)
    with ZipFile(root/'song_topics.zip') as z:
        print('Topic archive members:', *z.namelist(), sep='\n')
        with (out/'topic_archive_inventory.txt').open('w') as f:
            f.write('\n'.join(z.namelist())+'\n')
    (out/'source.txt').write_text('WASABI v2.0 | DOI 10.5281/zenodo.5603369\nIdentity audit only; no topic or lyric imports.\n')
    (out/'COMPLETE').write_text('Identity audit complete\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rdf',type=Path,default=Path.home()/'MusicResearchBulk/wasabi/inspection/rdf')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args(); run(args.rdf,args.out)


if __name__=='__main__':
    main()
