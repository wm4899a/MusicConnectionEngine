import pytest
from data_pipeline.runners.recover_catalog_evidence import (
    canonical_genres, decode, eligible_artist, schema_columns,
)


def test_genre_mapping_rejects_ambiguous_names():
    assert canonical_genres([(1,' Jazz '),(2,'Rock'),(3,'ROCK'),(4,'soul')]) == {'jazz':1,'soul':4}


def test_copy_decoding():
    assert decode(r'abc\tdef') == 'abc\tdef'
    assert decode(r'\N') is None
    assert decode(r'one\\two') == r'one\two'


@pytest.mark.parametrize('name,kind,expected', [('[various artists]',None,False),('A','Character',False),(' ',None,False),('A','Person',True)])
def test_artist_eligibility(name,kind,expected):
    assert eligible_artist(name,kind) is expected


def test_source_columns():
    sql = '''CREATE TABLE release_group_tag ( -- replicate
    release_group INTEGER NOT NULL, -- FK
    tag INTEGER NOT NULL,
    count INTEGER NOT NULL,
    last_updated TIMESTAMP WITH TIME ZONE
    );'''
    assert schema_columns(sql,'release_group_tag') == ['release_group','tag','count','last_updated']
    with pytest.raises(ValueError):
        schema_columns(sql,'recording')


def test_actual_artist_schema_multiline_check():
    sql = "CREATE TABLE artist ( -- replicate (verbose)\n    id                  SERIAL,\n    gid                 UUID NOT NULL,\n    name                VARCHAR NOT NULL,\n    sort_name           VARCHAR NOT NULL,\n    begin_date_year     SMALLINT,\n    begin_date_month    SMALLINT,\n    begin_date_day      SMALLINT,\n    end_date_year       SMALLINT,\n    end_date_month      SMALLINT,\n    end_date_day        SMALLINT,\n    type                INTEGER, -- references artist_type.id\n    area                INTEGER, -- references area.id\n    gender              INTEGER, -- references gender.id\n    comment             VARCHAR(255) NOT NULL DEFAULT '',\n    edits_pending       INTEGER NOT NULL DEFAULT 0 CHECK (edits_pending >= 0),\n    last_updated        TIMESTAMP WITH TIME ZONE DEFAULT NOW(),\n    ended               BOOLEAN NOT NULL DEFAULT FALSE\n      CONSTRAINT artist_ended_check CHECK (\n        (\n          -- If any end date fields are not null, then ended must be true\n          (end_date_year IS NOT NULL OR\n           end_date_month IS NOT NULL OR\n           end_date_day IS NOT NULL) AND\n          ended = TRUE\n        ) OR (\n          -- Otherwise, all end date fields must be null\n          (end_date_year IS NULL AND\n           end_date_month IS NULL AND\n           end_date_day IS NULL)\n        )\n      ),\n    begin_area          INTEGER, -- references area.id\n    end_area            INTEGER -- references area.id\n);\n"
    assert schema_columns(sql, "artist") == ['id', 'gid', 'name', 'sort_name', 'begin_date_year', 'begin_date_month', 'begin_date_day', 'end_date_year', 'end_date_month', 'end_date_day', 'type', 'area', 'gender', 'comment', 'edits_pending', 'last_updated', 'ended', 'begin_area', 'end_area']


def test_schema_nested_constraints_and_quoted_commas():
    sql = """CREATE TABLE sample (
        id INTEGER,
        label VARCHAR(255) DEFAULT 'a,b) -- literal',
        amount NUMERIC(10, 2),
        CONSTRAINT valid CHECK (amount IN (1, 2)),
        UNIQUE (id, label)
    );"""
    assert schema_columns(sql, 'sample') == ['id', 'label', 'amount']
