-- Reconcile historical and runtime-created catalog definitions.
-- Preserve compatibility with existing populated databases.

CREATE TABLE IF NOT EXISTS album_genre_bulk_evidence (
    album_id BIGINT NOT NULL
        REFERENCES albums(album_id) ON DELETE CASCADE,

    genre_id BIGINT NOT NULL
        REFERENCES genres(genre_id) ON DELETE CASCADE,

    source_tag_id BIGINT NOT NULL,
    tag_name TEXT NOT NULL,

    vote_count INTEGER NOT NULL
        CHECK (vote_count > 0),

    source_snapshot TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_license TEXT NOT NULL,

    PRIMARY KEY (
        album_id,
        genre_id,
        source_tag_id,
        source_snapshot
    )
);


CREATE TABLE IF NOT EXISTS artist_aliases (
    alias_id BIGSERIAL PRIMARY KEY,

    artist_id INTEGER NOT NULL
        REFERENCES artists(artist_id) ON DELETE CASCADE,

    alias_name TEXT NOT NULL,
    source_name TEXT NOT NULL DEFAULT 'MusicBrainz',

    UNIQUE (artist_id, alias_name)
);


CREATE TABLE IF NOT EXISTS catalog_depth_references (
    entity_kind TEXT NOT NULL
        CHECK (entity_kind IN ('album', 'artist', 'history')),

    entity_id BIGINT NOT NULL,
    musicbrainz_id UUID,
    wikidata_id TEXT,

    status TEXT NOT NULL
        CHECK (
            status IN (
                'complete',
                'no_article',
                'no_match',
                'ambiguous',
                'unverified'
            )
        ),

    wikidata_description TEXT,
    wikidata_claims JSONB NOT NULL DEFAULT '{}',

    article_title TEXT,
    article_revision BIGINT,
    article_extract TEXT,
    article_url TEXT,
    article_license TEXT,

    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (entity_kind, entity_id)
);


ALTER TABLE genres
    ADD COLUMN IF NOT EXISTS description_source VARCHAR(150),
    ADD COLUMN IF NOT EXISTS description_source_url TEXT;
