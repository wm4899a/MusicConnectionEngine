import csv
import json
from uuid import uuid4

import pytest

from data_pipeline.runners.import_wasabi_annotations import (
    load_report, source_members, topic_definitions, validate_payload,
)

TOPICS={'36':['love','touch']}
SONG='a'*24

@pytest.mark.parametrize('kind,raw', [
    ('topics','{"36":0.23}'),
    ('emotion_nlp','{"valence":-0.2,"arousal":0.4}'),
    ('emotion_tags','{"romantic":1}'),
    ('social_tags','{"synth":66}'),
])
def test_valid_payload(kind,raw):
    assert validate_payload(kind,raw,TOPICS)==json.loads(raw)

@pytest.mark.parametrize('kind,raw', [
    ('topics','{"99":0.1}'),('topics','{"36":1.1}'),
    ('topics','{"36":NaN}'),('topics','{"36":true}'),
    ('topics','{"36":0.3,"36":0.4}'),
    ('emotion_nlp','{"valence":0.3}'),
    ('emotion_nlp','{"valence":0.3,"arousal":Infinity}'),
    ('emotion_tags','{"romantic":-1}'),('social_tags','{"synth":1.5}'),
    ('social_tags','{}'),
])
def test_invalid_payload(kind,raw):
    with pytest.raises(ValueError):
        validate_payload(kind,raw,TOPICS)


def test_topic_definition(tmp_path):
    path=tmp_path/'topics.ttl'
    path.write_text('<http://ns.inria.fr/wasabi/topic/36>\n a wsb:Topic ;\n wsb:topic_terms "love" , "touch" .\n')
    assert topic_definitions(path)==TOPICS
    path.write_text(path.read_text()*2)
    with pytest.raises(ValueError): topic_definitions(path)


def test_source_members():
    assert source_members('b|a',{'a','b'})=='a|b'
    for raw in ('a|a','c',''):
        with pytest.raises(ValueError): source_members(raw,{'a','b'})


def write_csv(path, header, rows):
    with path.open('w',newline='') as f:
        w=csv.writer(f); w.writerow(header); w.writerows(rows)


def fixture_report(tmp_path):
    audit=tmp_path/'audit'; audit.mkdir(); report=tmp_path/'report'; report.mkdir()
    mbid=str(uuid4()); song2='b'*24
    for d in (audit,report): (d/'COMPLETE').touch()
    write_csv(audit/'matched.csv',['wasabi_song_id','recording_mbid','source_member'],[(SONG,mbid,'song_nochords.ttl.0'),(song2,mbid,'song_nochords.ttl.1')])
    write_csv(audit/'identity_counts.csv',['status','unique_song_count'],[('matched',2)])
    (report/'topic_models.ttl').write_text('<http://ns.inria.fr/wasabi/topic/36>\n a wsb:Topic ;\n wsb:topic_terms "love", "touch" .\n')
    write_csv(report/'coverage.csv',['kind','source_song_count','distinct_recording_count'],[('topics',2,1),('emotion_nlp',0,0),('emotion_tags',0,0),('social_tags',0,0)])
    write_csv(report/'annotations.csv',['wasabi_song_id','recording_mbid','kind','source_members','payload_json'],[(SONG,mbid,'topics','song_topics_1.ttl','{"36":0.2}'),(song2,mbid,'topics','song_topics_2.ttl','{"36":0.4}')])
    return report,audit


def test_report_preserves_multiple_source_songs(tmp_path):
    report,audit=fixture_report(tmp_path)
    topics,matches,members,obs,coverage=load_report(report,audit)
    assert topics==TOPICS and len(matches)==2 and len(obs)==2
    assert coverage['topics']==(2,1)


def test_report_rejects_mismatched_coverage(tmp_path):
    report,audit=fixture_report(tmp_path)
    path=report/'coverage.csv'; path.write_text(path.read_text().replace('topics,2,1','topics,2,2'))
    with pytest.raises(ValueError,match='coverage'): load_report(report,audit)


def test_report_rejects_mismatched_identity(tmp_path):
    report,audit=fixture_report(tmp_path)
    path=report/'annotations.csv'; text=path.read_text(); old=text.splitlines()[1].split(',')[1]
    path.write_text(text.replace(old,str(uuid4())))
    with pytest.raises(ValueError,match='identity'): load_report(report,audit)


def test_report_requires_completion(tmp_path):
    report,audit=fixture_report(tmp_path); (report/'COMPLETE').unlink()
    with pytest.raises(ValueError,match='incomplete'): load_report(report,audit)
