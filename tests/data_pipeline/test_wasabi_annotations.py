import csv
import io
from zipfile import ZipFile
from uuid import uuid4

import pytest
from data_pipeline.runners.extract_wasabi_annotations import parse, scan, read_matches

SONG = 'a' * 24

def topic(value='0.06973326', id=44):
    return f' wsb:topic_probability\n [ wsb:probability "{value}"^^xsd:integer ; wsb:topic <http://ns.inria.fr/wasabi/topic/{id}> ] ;\n'.encode()


def test_decimal_despite_integer_datatype():
    assert parse('topics', topic()) == {'44': 0.06973326}


@pytest.mark.parametrize('value', ['NaN', 'inf', '1.01', '-0.1', 'invalid'])
def test_invalid_probability(value):
    with pytest.raises(ValueError):
        parse('topics', topic(value))


def test_duplicate_topic_rejected():
    with pytest.raises(ValueError):
        parse('topics', topic() + topic())


def test_incomplete_topic_layout_rejected():
    with pytest.raises(ValueError):
        parse('topics', topic() + b' wsb:topic_probability [ unexpected ] .')


def test_nlp_negative_values():
    assert parse('emotion_nlp', b' wsb:valence "-0.2"^^xsd:float ;\n wsb:arousal "-0.1"^^xsd:float .') == {'valence': -.2, 'arousal': -.1}


def test_missing_nlp_values():
    assert parse('emotion_nlp', b' a wsb:Song .') is None


def test_incomplete_nlp_values():
    with pytest.raises(ValueError):
        parse('emotion_nlp', b' wsb:valence "0.1"^^xsd:float .')


def test_tag_values_preserved():
    assert parse('social_tags', b' wsb:social_tags\n [ rdfs:label "calm" ; wsb:tag_count 66 ] ;\n wsb:social_tags [ rdfs:label "synth" ; wsb:tag_count 0 ] .') == {'calm': 66, 'synth': 0}


def test_tag_layout_rejected():
    with pytest.raises(ValueError):
        parse('emotion_tags', b' wsb:emotion_tags [ rdfs:label "calm" ; wsb:tag_count -1 ] .')


def test_scan_duplicate_quarantine(tmp_path):
    subject = f'<http://ns.inria.fr/wasabi/song/{SONG}>\n'.encode()
    path = tmp_path / 'test.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('a', subject + topic())
        z.writestr('b', subject + topic())
        z.writestr('c', subject + topic('0.5'))
    accepted, rejected = {}, set()
    review = csv.writer(io.StringIO())
    with ZipFile(path) as z:
        for m in ('a', 'b', 'c'):
            scan(z, m, 'topics', {SONG: str(uuid4())}, accepted, rejected, review)
    assert rejected == {(SONG, 'topics')}
    assert len(accepted) == 1


def test_audit_count_validation(tmp_path):
    (tmp_path / 'COMPLETE').touch()
    mbid = str(uuid4())
    (tmp_path / 'matched.csv').write_text(f'wasabi_song_id,recording_mbid,source_member\n{SONG},{mbid},a\n')
    (tmp_path / 'identity_counts.csv').write_text('status,unique_song_count\nmatched,1\n')
    assert read_matches(tmp_path) == {SONG: mbid}
    (tmp_path / 'identity_counts.csv').write_text('status,unique_song_count\nmatched,2\n')
    with pytest.raises(ValueError):
        read_matches(tmp_path)
