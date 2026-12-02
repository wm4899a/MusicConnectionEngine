from data_pipeline.runners import enrich_exploration as m


def test_verified_article_requires_matching_identity():
    p = {'pageprops': {'wikibase_item': 'Q1'}, 'extract': 'Intro', 'lastrevid': 42, 'title': 'Example'}
    assert m.verified_article(p, 'Q1')
    assert not m.verified_article(p, 'Q2')
    p['pageprops']['disambiguation'] = ''
    assert not m.verified_article(p, 'Q1')


def test_missing_article_not_verified():
    assert not m.verified_article(None, 'Q1')
    assert not m.verified_article({'missing':True}, 'Q1')


def test_local_source_relationship_direction(monkeypatch, tmp_path):
    (tmp_path / 'TIMESTAMP').write_text('snapshot')
    (tmp_path / 'SCHEMA_SEQUENCE').write_text('31')
    null = r'\N'
    artist = ['1','mbid','Artist','Artist, The',null,null,null,null,null,null,'1','20',null,'','0','time','f','21',null]
    areas = [[str(i),f'mbid{i}',f'Area {i}','1','0','time',null,null,null,null,null,null,'f',''] for i in (20,21)]
    tables = {'artist':[artist], 'area':areas, 'area_type':[['1','City']], 'iso_3166_1':[],
              'artist_alias_type':[['1','Artist name']], 'artist_alias':[['5','1','Alias','en','0','time','1','Alias']],
              'link_type':[['7',null,'0',m.PART_OF,'area','area','part of','','parts','part of']],
              'l_area_area':[['12','10','20','21']],
              'link':[['10','7',null,null,null,null,null,null,'0','time','f']]}
    monkeypatch.setattr(m,'ROOT',tmp_path)
    monkeypatch.setattr(m,'rows',lambda name: iter(tables[name]))
    monkeypatch.setattr(m,'decode',lambda v:v)
    monkeypatch.setattr(m,'date_value',lambda *v:None)
    _, edges, metadata, associations, aliases = m.collect_local({'mbid':99})
    assert edges[0][:3] == (12,21,20)
    assert metadata == [(99,'Artist, The','snapshot')]
    assert associations == [(99,20,'associated_area','snapshot'),(99,21,'begin_area','snapshot')]
    assert aliases[0][:6] == (5,99,'Alias','Alias','en','Artist name')
