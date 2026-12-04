import csv
import io
from uuid import uuid4
import pytest
from data_pipeline.runners.import_musical_lineage import validate_row, inventory
from data_pipeline.runners.audit_wasabi_identities import blocks, classify


def row():
    return dict(source_table='l_recording_recording', source_row_id='1', link_id='2',
                link_type_mbid=str(uuid4()), relationship_type='remix',
                entity0_type='recording',entity1_type='recording',
                entity0_mbid=str(uuid4()),entity1_mbid=str(uuid4()),
                entity0_local='1',entity1_local='0')


def test_valid_external_endpoint():
    r=row(); assert validate_row(r)==r


@pytest.mark.parametrize('changes',[{'entity1_type':'work'},{'entity0_local':'0'},
    {'link_id':'0'},{'entity1_mbid':'bad'},{'relationship_type':''}, {'source_table':'unknown'}])
def test_invalid_lineage(changes):
    r=row(); r.update(changes)
    with pytest.raises(ValueError): validate_row(r)


def test_inventory_requires_complete(tmp_path):
    with pytest.raises(ValueError): inventory(tmp_path)


def test_inventory_matches_counts(tmp_path):
    r=row(); (tmp_path/'COMPLETE').touch()
    with (tmp_path/'lineage_candidates.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(r)); w.writeheader(); w.writerow(r)
    (tmp_path/'relationship_counts.csv').write_text('source_table,relationship_type,candidate_rows\nl_recording_recording,remix,1\n')
    c,l=inventory(tmp_path); assert sum(c.values())==1 and l=={'2'}
    (tmp_path/'relationship_counts.csv').write_text('source_table,relationship_type,candidate_rows\nl_recording_recording,remix,2\n')
    with pytest.raises(ValueError): inventory(tmp_path)


def record(a,b):
    return f'  mo:musicbrainz <http://musicbrainz.org/recording/{a}> ;\n  mo:musicbrainz_guid "{b}" .\n'.encode()


def test_matching_identity():
    x=str(uuid4()); assert classify(record(x,x),{x})==('matched',x,x)


def test_conflict_even_if_both_local():
    x,y=str(uuid4()),str(uuid4()); assert classify(record(x,y),{x,y})[0]=='conflicting_identifiers'


def test_no_catalog_match():
    x=str(uuid4()); assert classify(record(x,x),set())[0]=='not_in_catalog'


def test_single_identifier():
    x=str(uuid4()); assert classify(f' mo:musicbrainz_guid "{x}" .'.encode(),{x})[0]=='one_identifier_only'


def test_invalid_identifier():
    x=str(uuid4()); assert classify(record('bad',x),{x})[0]=='invalid_identifier'


def test_missing_identifier():
    assert classify(b'  dcterms:title "something" .',set())[0]=='no_identifier'


def test_blocks_preserve_final_subject():
    s1='a'*24; s2='b'*24
    raw=f'@prefix mo: <http://example/> .\n<http://ns.inria.fr/wasabi/song/{s1}>\n a wsb:Song .\n\n<http://ns.inria.fr/wasabi/song/{s2}>\n a wsb:Song .\n'.encode()
    assert [s for s,_ in blocks(io.BytesIO(raw))]==[s1,s2]


def test_multivalue_identifier_is_not_silently_truncated():
    x,y=str(uuid4()),str(uuid4())
    raw=f' mo:musicbrainz <http://musicbrainz.org/recording/{x}>, <http://musicbrainz.org/recording/{y}> ;\n mo:musicbrainz_guid "{x}" .'.encode()
    assert classify(raw,{x})[0]=='unrecognized_identifier_layout'
