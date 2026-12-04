-- Store multilingual instrument aliases and historical
-- MusicBrainz identity redirects.

CREATE TABLE IF NOT EXISTS instrument_aliases (
    alias_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    instrument_id BIGINT NOT NULL
        REFERENCES instruments(instrument_id)
        ON DELETE CASCADE,

    name TEXT NOT NULL,
    sort_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,

    locale TEXT,
    alias_type VARCHAR(32),

    primary_for_locale BOOLEAN NOT NULL DEFAULT FALSE,
    ended BOOLEAN NOT NULL DEFAULT FALSE,

    begin_date_year SMALLINT,
    begin_date_month SMALLINT,
    begin_date_day SMALLINT,

    end_date_year SMALLINT,
    end_date_month SMALLINT,
    end_date_day SMALLINT,

    source_name VARCHAR(50) NOT NULL,
    source_alias_id BIGINT NOT NULL,
    source_url TEXT NOT NULL,
    source_last_updated TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT instrument_aliases_source_unique
        UNIQUE (source_name, source_alias_id),

    CONSTRAINT instrument_aliases_name_nonempty
        CHECK (LENGTH(TRIM(name)) > 0),

    CONSTRAINT instrument_aliases_sort_name_nonempty
        CHECK (LENGTH(TRIM(sort_name)) > 0),

    CONSTRAINT instrument_aliases_normalized_nonempty
        CHECK (LENGTH(TRIM(normalized_name)) > 0),

    CONSTRAINT instrument_aliases_valid_type
        CHECK (
            alias_type IN (
                'instrument_name',
                'search_hint',
                'brand_name'
            )
        ),

    CONSTRAINT instrument_aliases_begin_month_valid
        CHECK (begin_date_month BETWEEN 1 AND 12),

    CONSTRAINT instrument_aliases_begin_day_valid
        CHECK (begin_date_day BETWEEN 1 AND 31),

    CONSTRAINT instrument_aliases_end_month_valid
        CHECK (end_date_month BETWEEN 1 AND 12),

    CONSTRAINT instrument_aliases_end_day_valid
        CHECK (end_date_day BETWEEN 1 AND 31),

    CONSTRAINT instrument_aliases_end_date_consistent
        CHECK (
            ended
            OR (
                end_date_year IS NULL
                AND end_date_month IS NULL
                AND end_date_day IS NULL
            )
        )
);


CREATE INDEX IF NOT EXISTS
    idx_instrument_aliases_instrument
    ON instrument_aliases(instrument_id);

CREATE INDEX IF NOT EXISTS
    idx_instrument_aliases_normalized_name
    ON instrument_aliases(normalized_name);

CREATE INDEX IF NOT EXISTS
    idx_instrument_aliases_locale
    ON instrument_aliases(locale);


CREATE TABLE IF NOT EXISTS instrument_gid_redirects (
    old_musicbrainz_id UUID PRIMARY KEY,

    instrument_id BIGINT NOT NULL
        REFERENCES instruments(instrument_id)
        ON DELETE CASCADE,

    source_name VARCHAR(50) NOT NULL
        DEFAULT 'MusicBrainz',

    source_created_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE INDEX IF NOT EXISTS
    idx_instrument_gid_redirects_instrument
    ON instrument_gid_redirects(instrument_id);