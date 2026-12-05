"""Read-only catalog queries for migration 018, with explicit geographic evidence."""

from database.connection import get_connection

from app.artist_population import (
    POPULATION_CLASSIFICATION,
    population_predicate,
)


AREA_ROLES = {
    'all': ('associated_area', 'begin_area', 'end_area'),
    'associated_area': ('associated_area',),
    'begin_area': ('begin_area',),
    'end_area': ('end_area',),
}
AREA_LABELS = {
    'associated_area': 'Associated location',
    'begin_area': 'Birthplace / place of formation',
    'end_area': 'Death / dissolution location',
}
SORT_NAME = "COALESCE(NULLIF(TRIM(m.sort_name), ''), a.name)"
ARTIST_FILTER = f"""(%s = '' OR strpos(lower(a.name), lower(%s)) > 0
    OR strpos(lower({SORT_NAME}), lower(%s)) > 0
    OR EXISTS (SELECT 1 FROM artist_catalog_aliases alias
        WHERE alias.artist_id=a.artist_id AND strpos(lower(alias.name), lower(%s)) > 0))
    AND (%s = '' OR upper(left({SORT_NAME},1)) = %s
        OR (%s = '#' AND upper(left({SORT_NAME},1)) !~ '^[A-Z]$'))"""


def artist_filter_params(q, initial):
    return (q, q, q, q, initial, initial, initial)


def rows(sql, params=()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            columns = [col.name for col in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]


# Prefer verified entity enrichment; otherwise use verified depth references.
# Keep the selected article, its URL and license together.
ARTIST_ARTICLE_JOINS = """
    LEFT JOIN entity_article_enrichment e
      ON e.entity_kind = 'artist'
     AND e.entity_id = a.artist_id
     AND e.wikidata_id = a.wikidata_id
     AND e.status = 'complete'
    LEFT JOIN catalog_depth_references r
      ON r.entity_kind = 'artist'
     AND r.entity_id = a.artist_id
     AND r.musicbrainz_id = a.musicbrainz_id
     AND (a.wikidata_id IS NULL OR r.wikidata_id = a.wikidata_id)
     AND r.status = 'complete'
    LEFT JOIN LATERAL (
        SELECT title, extract, url, license
        FROM (VALUES
            (1, e.article_title, e.article_extract,
                e.article_url, e.article_license),
            (2, r.article_title, r.article_extract,
                r.article_url, r.article_license)
        ) candidate(priority, title, extract, url, license)
        WHERE NULLIF(TRIM(extract), '') IS NOT NULL
        ORDER BY priority
        LIMIT 1
    ) article ON TRUE
"""


def artist_information(artist_id):
    summary = rows(f"""SELECT m.sort_name, a.begin_date, a.end_date,
        article.title AS article_title,
        article.extract AS article_extract,
        article.url AS article_url,
        article.license AS article_license,
        COALESCE(e.wikidata_description, r.wikidata_description)
            AS wikidata_description
        FROM artists a LEFT JOIN artist_catalog_metadata m USING (artist_id)
        {ARTIST_ARTICLE_JOINS}
        WHERE a.artist_id=%s""", (artist_id,))
    aliases = rows('''SELECT DISTINCT name, locale, alias_type FROM artist_catalog_aliases
        WHERE artist_id=%s ORDER BY name, locale, alias_type LIMIT 51''', (artist_id,))
    locations = rows('''SELECT a.area_id,a.name,a.area_type,a.ended,aa.association_type
        FROM artist_area_associations aa JOIN musicbrainz_areas a USING (area_id)
        WHERE aa.artist_id=%s ORDER BY aa.association_type''', (artist_id,))
    genres = rows('''SELECT g.genre_id,g.name,COUNT(DISTINCT aa.album_id) AS album_count
        FROM artist_albums aa JOIN album_genres ag USING (album_id) JOIN genres g USING (genre_id)
        WHERE aa.artist_id=%s GROUP BY g.genre_id,g.name ORDER BY album_count DESC,g.name LIMIT 20''', (artist_id,))
    return {'summary': summary[0] if summary else {}, 'aliases': aliases[:50],
            'aliases_truncated': len(aliases)>50, 'locations': locations, 'genres': genres}


# Current containment, not an assertion about historical borders. Stop at nested
# countries; they are independently selectable. UNION deduplicates cycles.
ACTIVE_EDGE = """NOT p.ended AND NULLIF(p.end_date_raw,'') IS NULL
    AND NOT child.ended AND child.area_type IS DISTINCT FROM 'Country'"""
SCOPE = f'''WITH RECURSIVE scope(area_id) AS (
    SELECT area_id FROM musicbrainz_areas WHERE area_id=%s
    UNION
    SELECT p.child_area_id FROM scope s JOIN musicbrainz_area_parents p ON p.parent_area_id=s.area_id
    JOIN musicbrainz_areas child ON child.area_id=p.child_area_id WHERE {ACTIVE_EDGE}
)'''
def regional_artists_sql(population):
    predicate = population_predicate(population)

    return SCOPE + f'''
        SELECT
            a.artist_id,
            a.name,
            a.artist_type,
            a.country,
            {SORT_NAME} AS sort_name,
            {POPULATION_CLASSIFICATION} AS population_label,
            array_agg(
                DISTINCT aa.association_type
                ORDER BY aa.association_type
            ) AS area_roles
        FROM scope s
        JOIN artist_area_associations aa USING (area_id)
        JOIN artists a USING (artist_id)
        LEFT JOIN artist_catalog_metadata m USING (artist_id)
        WHERE aa.association_type = ANY(%s)
          AND ({predicate})
          AND {ARTIST_FILTER}
        GROUP BY
            a.artist_id, a.name, a.artist_type,
            a.country, m.sort_name
    '''


def regional_branches_sql(population):
    predicate = population_predicate(population)

    return f'''
        WITH RECURSIVE branches(branch_id, area_id) AS (
            SELECT p.child_area_id, p.child_area_id
            FROM musicbrainz_area_parents p
            JOIN musicbrainz_areas child
                ON child.area_id = p.child_area_id
            WHERE p.parent_area_id = %s
              AND {ACTIVE_EDGE}

            UNION

            SELECT b.branch_id, p.child_area_id
            FROM branches b
            JOIN musicbrainz_area_parents p
                ON p.parent_area_id = b.area_id
            JOIN musicbrainz_areas child
                ON child.area_id = p.child_area_id
            WHERE p.child_area_id <> %s
              AND {ACTIVE_EDGE}
        )
        SELECT
            place.area_id,
            place.name,
            place.area_type,
            COUNT(DISTINCT aa.artist_id) AS artist_count
        FROM branches b
        JOIN artist_area_associations aa
            ON aa.area_id = b.area_id
        JOIN musicbrainz_areas place
            ON place.area_id = b.branch_id
        JOIN artists a
            ON a.artist_id = aa.artist_id
        WHERE aa.association_type = ANY(%s)
          AND ({predicate})
        GROUP BY
            place.area_id, place.name, place.area_type
    '''


# Preserve existing callers until route integration.
REGIONAL_ARTISTS = regional_artists_sql("all")
REGIONAL_BRANCHES = regional_branches_sql("all")


def regional_artist_params(area_id, role, q, initial):
    return (area_id, list(AREA_ROLES[role]), *artist_filter_params(q, initial))


def area_information(area_id):
    area = rows('SELECT area_id,name,area_type,country_code,ended FROM musicbrainz_areas WHERE area_id=%s', (area_id,))
    if not area:
        return None, []
    parents = rows('''SELECT DISTINCT a.area_id,a.name,a.area_type FROM musicbrainz_area_parents p
        JOIN musicbrainz_areas a ON a.area_id=p.parent_area_id
        WHERE p.child_area_id=%s AND NOT p.ended AND NULLIF(p.end_date_raw,'') IS NULL AND NOT a.ended
        ORDER BY a.name,a.area_id''', (area_id,))
    return area[0], parents


def album_personnel(album_id):
    return rows('''WITH credits AS (
        SELECT mc.credit_id,mc.artist_id,mc.role FROM album_releases ar
        JOIN music_credits mc USING (release_id) WHERE ar.album_id=%s
        UNION
        SELECT mc.credit_id,mc.artist_id,mc.role FROM album_releases ar
        JOIN release_recordings rr USING (release_id) JOIN music_credits mc USING (recording_id)
        WHERE ar.album_id=%s
    ) SELECT a.artist_id,a.name,c.role,COUNT(*) AS credit_count
        FROM credits c JOIN artists a USING (artist_id)
        GROUP BY a.artist_id,a.name,c.role ORDER BY credit_count DESC,a.name,c.role LIMIT 101''', (album_id, album_id))
