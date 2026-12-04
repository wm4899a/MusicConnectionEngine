"""Exercise duplicate resolution across real synthetic ZIP partitions."""
import csv
from uuid import UUID
from zipfile import ZipFile

from data_pipeline.runners.audit_wasabi_identities import audit_core

A, B = (str(UUID(int=n)) for n in (1, 2))
S, T, U, V = (f'{n:024x}' for n in range(1, 5))


def block(song, uri=None, guid=None):
    fields = ['a wsb:Song']
    if uri is not None:
        fields.append(f'mo:musicbrainz <http://musicbrainz.org/recording/{uri}>')
    if guid is not None:
        fields.append(f'mo:musicbrainz_guid "{guid}"')
    return f'<http://ns.inria.fr/wasabi/song/{song}>\n  ' + ' ;\n  '.join(fields) + ' .\n\n'


def audit(tmp_path, shards):
    assert len(shards) == 4
    with ZipFile(tmp_path/'song_core.zip', 'w') as archive:
        for i, records in enumerate(shards):
            archive.writestr(f'song_nochords.ttl.{i}', ''.join(records))
    out = tmp_path/'out'
    out.mkdir()
    counts, multiplicity = audit_core(tmp_path, out, {A, B})
    def read(name):
        with (out/name).open(newline='') as f:
            return list(csv.DictReader(f))
    return counts, multiplicity, read('matched.csv'), read('review.csv'), read('duplicate_subjects.csv')


def test_consistent_duplicate_collapsed(tmp_path):
    counts, mult, matches, reviews, dup = audit(tmp_path, [[block(S,A,A)], [block(S,A,A)], [block(T)], [block(U)]])
    assert counts == {'matched': 1, 'no_identifier': 2}
    assert mult == {A: 1}
    assert len(matches) == 1 and matches[0]['wasabi_song_id'] == S
    assert not reviews
    assert len(dup) == 2 and {r['resolution'] for r in dup} == {'consistent_identity'}


def test_later_conflict_invalidates_first_match(tmp_path):
    counts, mult, matches, reviews, dup = audit(tmp_path, [[block(S,A,A)], [block(S,B,B)], [block(T,A,A)], [block(S,A,A)]])
    assert counts == {'duplicate_inconsistent_identity': 1, 'matched': 1}
    assert mult == {A: 1}
    assert [r['wasabi_song_id'] for r in matches] == [T]
    assert reviews[0]['status'] == 'duplicate_inconsistent_identity'
    assert len(dup) == 3 and {r['resolution'] for r in dup} == {'quarantined'}


def test_missing_and_present_not_merged(tmp_path):
    counts, mult, matches, reviews, dup = audit(tmp_path, [[block(S)], [block(S,A,A)], [block(T,A)], [block(T,None,A)]])
    assert counts == {'duplicate_inconsistent_identity': 2}
    assert not matches and not mult and len(reviews) == 2 and len(dup) == 4


def test_repeats_within_shard_and_distinct_song_multiplicity(tmp_path):
    counts, mult, matches, reviews, dup = audit(tmp_path, [[block(S,A,A),block(S,A,A)], [block(T,A,A)], [block(U,B,B)], [block(V)]])
    assert counts == {'matched': 3, 'no_identifier': 1}
    assert mult == {A: 2, B: 1}
    assert len(matches) == 3 and len(dup) == 2 and not reviews


def test_conflicting_uri_and_guid_never_accepted(tmp_path):
    counts, mult, matches, reviews, dup = audit(tmp_path, [[block(S,A,B)], [block(S,A,B)], [block(T)], [block(U)]])
    assert counts == {'conflicting_identifiers': 1, 'no_identifier': 2}
    assert not matches and not mult
    assert reviews[0]['status'] == 'conflicting_identifiers'
    assert len(dup) == 2
