from data_pipeline.runners.expand_article_descriptions import replacement, save_checkpoint
import json


def page(qid='Q1', revision=12, text='A much longer description.', **props):
    return {'title':'Example','lastrevid':revision,'extract':text,
            'pageprops':{'wikibase_item':qid,**props}}


def test_longer_verified_intro():
    assert replacement(page(), 'Q1', 11, 'Short.') == ('Example',12,'A much longer description.')


def test_identity_and_disambiguation():
    assert replacement(page('Q2'),'Q1',11,'Short.') is None
    assert replacement(page(disambiguation=''),'Q1',11,'Short.') is None


def test_stale_and_shorter():
    assert replacement(page(revision=10),'Q1',11,'Short.') is None
    assert replacement(page(text='Short.'),'Q1',11,'Short.') is None
    assert replacement(None,'Q1',11,'Short.') is None


def test_checkpoint(tmp_path):
    path = tmp_path/'checkpoint.json'
    save_checkpoint(path, {'artist:1:Q1':12})
    save_checkpoint(path, {'artist:1:Q1':13})
    assert json.loads(path.read_text()) == {'artist:1:Q1':13}
    assert not path.with_suffix('.tmp').exists()
