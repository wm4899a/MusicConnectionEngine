CREATE TABLE artists (
    artist_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    wikidata_id VARCHAR(20) UNIQUE,
    name VARCHAR(255) NOT NULL,
    artist_type VARCHAR(50),
    country VARCHAR(100),
    region VARCHAR(100),
    begin_date DATE,
    end_date DATE,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE albums (
    album_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    title VARCHAR(255) NOT NULL,
    primary_type VARCHAR(50),
    secondary_types TEXT[],
    release_date DATE,
    release_date_raw VARCHAR(20),
    release_date_precision VARCHAR(10),
    country VARCHAR(100),
    city_or_scene VARCHAR(150),
    sonic_description TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE artist_albums (
    artist_id BIGINT NOT NULL,
    album_id BIGINT NOT NULL,
    artist_role VARCHAR(50) DEFAULT 'primary',
    credited_as VARCHAR(255),

    PRIMARY KEY (artist_id, album_id),

    FOREIGN KEY (artist_id)
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE
);



CREATE TABLE genres (
    genre_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    name VARCHAR(255) NOT NULL UNIQUE,
    parent_genre_id BIGINT,
    description TEXT,

    FOREIGN KEY (parent_genre_id)
        REFERENCES genres(genre_id)
        ON DELETE SET NULL
);


CREATE TABLE album_genres (
    album_id BIGINT NOT NULL,
    genre_id BIGINT NOT NULL,
    vote_count INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (album_id, genre_id),

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE,

    FOREIGN KEY (genre_id)
        REFERENCES genres(genre_id)
        ON DELETE CASCADE
);

CREATE TABLE artist_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    artist_id BIGINT NOT NULL,
    source_name VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    raw_data JSONB NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (artist_id)
        REFERENCES artists(artist_id)
        ON DELETE CASCADE
);

CREATE TABLE album_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    album_id BIGINT NOT NULL,
    source_name VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    raw_data JSONB NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE
);
