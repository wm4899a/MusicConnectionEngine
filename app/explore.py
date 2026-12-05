"""Read-only, linked catalog pages for the Music Connection Engine."""

from functools import lru_cache
from urllib.parse import urlsplit

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from app import catalog_enrichment as enrichment

from database.connection import get_connection
from app.artist_credits import get_artist_credits
from app.artist_population import (
    ALBUM_ASSOCIATED,
    DEFAULT_POPULATION,
    POPULATION_CLASSIFICATION,
    POPULATION_LABELS,
    population_predicate,
)
from app.album_details import get_album_details
from app.archive_context import album_archive, artist_archive
from app.artist_profiles import get_artist_profile
from app.geography import get_country_statistics
from app.genres.graph import load_genre_graph
from app.genres.associations import get_genre_albums, get_genre_artists

explore_bp = Blueprint('explore', __name__)
PAGE_SIZE = 20


def page_number(name='page'):
    try:
        value = int(request.args.get(name, '1'))
    except ValueError:
        abort(400, 'Invalid page number.')
    if not 1 <= value <= 100000:
        abort(400, 'Invalid page number.')
    return value


def page_size(default=PAGE_SIZE):
    try:
        value = int(request.args.get('size', str(default)))
    except ValueError:
        abort(400, 'Invalid page size.')

    if value not in (5, 10, 20):
        abort(400, 'Page size must be 5, 10 or 20.')

    return value


def search_term():
    value = request.args.get('q', '').strip()
    if len(value) > 255:
        abort(400, 'Search query is too long.')
    return value


def query_rows(sql, params=()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            columns = [col.name for col in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]


def catalog_page(sql, params, order, page, size=PAGE_SIZE):
    # SQL fragments are fixed application strings, never user input.
    total = query_rows(f'SELECT COUNT(*) AS total FROM ({sql}) AS catalog', params)[0]['total']
    rows = query_rows(f'SELECT * FROM ({sql}) AS catalog ORDER BY {order} LIMIT %s OFFSET %s',
                      (*params, size, (page - 1) * size))
    return rows, total


def artwork(mbid):
    return f'https://coverartarchive.org/release-group/{mbid}/front-250' if mbid else None


def safe_reference(value):
    if not value:
        return None
    try:
        parts = urlsplit(value)
        return value if parts.scheme in ('https', 'http') and parts.hostname else None
    except ValueError:
        return None


def page_url(param, page):
    arguments = {key: request.args[key] for key in ('q', 'country', 'initial', 'page', 'album_page', 'artist_page', 'descendants', 'view', 'role', 'area_page', 'size', 'population', 'credit_page') if key in request.args}
    arguments.update(request.view_args or {})
    arguments[param] = page
    return url_for(request.endpoint, **arguments)


def render(page_type, **context):
    context['page_url'] = page_url
    return render_template('explore.html', page_type=page_type, **context)


@explore_bp.get('/')
@explore_bp.get('/explore')
def home():
    counts = query_rows('''SELECT
        (SELECT COUNT(*) FROM artists) AS artists,
        (SELECT COUNT(*) FROM albums) AS albums,
        (SELECT COUNT(*) FROM genres) AS genres,
        (SELECT COUNT(*) FROM recording_audio_features) AS audio,
        (SELECT COUNT(DISTINCT country) FROM artists WHERE TRIM(country) <> '') AS countries''')[0]
    return render('home', counts=counts)


def decorate_albums(rows):
    if rows:
        credits = query_rows('''SELECT aa.album_id, string_agg(DISTINCT ar.name, ', ' ORDER BY ar.name) AS artist_names
            FROM artist_albums aa JOIN artists ar USING (artist_id)
            WHERE aa.album_id = ANY(%s::bigint[]) GROUP BY aa.album_id''',
            ([row['album_id'] for row in rows],))
        names = {row['album_id']: row['artist_names'] for row in credits}
        for row in rows:
            row['artist_names'] = names.get(row['album_id'])
            row['cover_art_url'] = artwork(row['musicbrainz_id'])
    return rows


@explore_bp.get('/explore/surprise')
def surprise():
    rows = query_rows("SELECT album_id FROM albums WHERE musicbrainz_id IS NOT NULL ORDER BY random() LIMIT 1")
    return redirect(url_for('explore.album', album_id=rows[0]['album_id']) if rows else url_for('explore.albums'))


@explore_bp.get('/explore/atlas')
def atlas():
    try:
        start = int(request.args.get('start', '1970'))
        end = int(request.args.get('end', '1979'))
    except ValueError:
        abort(400, 'Invalid year range.')
    if not 1000 <= start <= end <= 2100 or end-start > 100:
        abort(400, 'Choose a year range of at most 101 years between 1000 and 2100.')
    page = page_number()

    release_year = """
        CASE
            WHEN release_date IS NOT NULL
                THEN EXTRACT(YEAR FROM release_date)::integer
            WHEN release_date_raw ~
                '^[0-9]{4}(-[0-9]{2}){0,2}$'
                THEN LEFT(release_date_raw, 4)::integer
            ELSE NULL
        END
    """

    dated_albums = f"""
        SELECT
            album_id,
            title,
            release_date,
            release_date_raw,
            release_date_precision,
            musicbrainz_id,
            {release_year} AS release_year
        FROM albums
    """

    rows, total = catalog_page(
        f"""
        SELECT *
        FROM ({dated_albums}) AS dated
        WHERE release_year BETWEEN %s AND %s
        """,
        (start, end),
        'release_year, release_date_raw NULLS LAST, album_id',
        page,
        20,
    )

    years = query_rows(
        f"""
        SELECT release_year AS year, COUNT(*) AS total
        FROM ({dated_albums}) AS dated
        WHERE release_year BETWEEN %s AND %s
        GROUP BY release_year
        ORDER BY release_year
        """,
        (start, end),
    )

    return render_template(
        'shop_tools.html',
        page_type='atlas',
        rows=decorate_albums(rows),
        start=start,
        end=end,
        total=total,
        page=page,
        years=years,
    )


@explore_bp.get('/explore/themes')
def themes():
    return render_template('shop_tools.html', page_type='themes')


@explore_bp.get('/explore/crates')
def crates():
    return render_template('shop_tools.html', page_type='crates')


@explore_bp.get('/explore/lab')
def lab():
    q = search_term()
    reference = None
    matches = []

    raw_id = request.args.get('album_id')

    if raw_id is not None:
        try:
            album_id = int(raw_id)
        except ValueError:
            abort(400, 'Invalid album identifier.')

        if not 1 <= album_id <= 9223372036854775807:
            abort(400, 'Invalid album identifier.')

        rows = query_rows("""
            SELECT album_id, title, release_date, musicbrainz_id
            FROM albums
            WHERE album_id = %s
        """, (album_id,))

        if not rows:
            abort(404)

        reference = decorate_albums(rows)[0]

    if q:
        matches = query_rows("""
            SELECT a.album_id, a.title,
                   a.release_date, a.musicbrainz_id
            FROM albums a
            WHERE strpos(lower(a.title), lower(%s)) > 0
               OR EXISTS (
                   SELECT 1
                   FROM artist_albums aa
                   JOIN artists ar USING (artist_id)
                   WHERE aa.album_id = a.album_id
                     AND strpos(lower(ar.name), lower(%s)) > 0
               )
            ORDER BY
                CASE WHEN lower(a.title) = lower(%s)
                     THEN 0 ELSE 1 END,
                lower(a.title),
                a.album_id
            LIMIT 20
        """, (q, q, q))

        matches = decorate_albums(matches)

    return render_template(
        'shop_tools.html',
        page_type='lab',
        q=q,
        reference=reference,
        matches=matches,
    )


@explore_bp.get('/explore/history')
def history():
    artist = request.args.get('artist', '').strip()

    if len(artist) > 255:
        abort(400, 'Artist name too long.')

    return render_template(
        'shop_tools.html',
        page_type='history',
        history_artist=artist,
    )


@explore_bp.get('/explore/history/contexts')
def history_contexts():
    from app.historical_recommendations import (
        load_historical_model,
        browse_historical_contexts,
    )

    type_labels = {
        'historical_event': 'Historical events',
        'historical_period': 'Historical periods',
        'social_movement': 'Social movements',
        'political_movement': 'Political movements',
        'cultural_movement': 'Cultural movements',
        'migration': 'Migration',
        'musical_event': 'Concerts and musical events',
        'musical_movement': 'Musical movements',
        'historical_process': 'Historical processes',
    }

    selected_types = list(dict.fromkeys(
        request.args.getlist('context_type')
    ))

    if any(kind not in type_labels for kind in selected_types):
        abort(400, 'Invalid historical context type.')

    raw_id = request.args.get('context_id')
    context_id = None

    if raw_id is not None:
        try:
            context_id = int(raw_id)
        except ValueError:
            abort(400, 'Invalid historical context identifier.')

        if not 1 <= context_id <= 9223372036854775807:
            abort(400, 'Invalid historical context identifier.')

    contexts = browse_historical_contexts(
        load_historical_model()
    )

    types_by_context = {}

    if contexts:
        classifications = query_rows("""
            SELECT entity_id, context_type
            FROM historical_context_registry
            WHERE review_status = 'approved'
              AND entity_id = ANY(%s::bigint[])
        """, ([c['context_entity_id'] for c in contexts],))

        for row in classifications:
            types_by_context.setdefault(
                row['entity_id'], set()
            ).add(row['context_type'])

    for context in contexts:
        context['context_types'] = sorted(
            types_by_context.get(
                context['context_entity_id'], set()
            )
        )

    context_type_options = [
        {
            'key': kind,
            'label': label,
            'count': sum(
                kind in context['context_types']
                for context in contexts
            ),
        }
        for kind, label in type_labels.items()
    ]

    if selected_types:
        contexts = [
            context for context in contexts
            if set(selected_types).intersection(
                context['context_types']
            )
        ]

    selected = None

    if context_id is not None:
        selected = next(
            (context for context in contexts
             if context['context_entity_id'] == context_id),
            None,
        )

        if selected is None:
            abort(404)

    return render_template(
        'shop_tools.html',
        page_type='history',
        contexts=contexts,
        context_type_options=context_type_options,
        selected_types=selected_types,
        context_type_labels=type_labels,
        selected_context=selected,
        safe_reference=safe_reference,
    )


@explore_bp.get('/explore/history/artists/<int:artist_id>')
def history_artist(artist_id):
    from app.historical_recommendations import (
        load_historical_model,
        recommend_historical_artists,
    )

    if not 1 <= artist_id <= 9223372036854775807:
        abort(404)

    model = load_historical_model()

    result = recommend_historical_artists(
        model, artist_id, top_n=10
    )

    if result is None:
        abort(404)

    evidence = [
        record
        for (source_id, context_id), records
        in model['evidence_index'].items()
        if source_id == artist_id
        for record in records
    ]

    return render_template(
        'shop_tools.html',
        page_type='history',
        historical_result=result,
        artist_evidence=evidence,
        history_artist=result['name'],
        safe_reference=safe_reference,
    )


@explore_bp.get('/explore/about')
def about():
    return render_template('shop_tools.html', page_type='about')


@explore_bp.get('/explore/artists')
def artists():
    q, page = search_term(), page_number()
    size = page_size()

    population = request.args.get(
        'population', DEFAULT_POPULATION
    )

    try:
        predicate = population_predicate(population)
    except ValueError:
        abort(400, 'Invalid artist population.')
    country = request.args.get('country', '').strip().upper()
    initial = request.args.get('initial', '').strip().upper()
    if country and (len(country) != 2 or not country.isascii() or not country.isalpha()):
        abort(400, 'Invalid country code.')
    if initial and initial != '#' and (len(initial) != 1 or not initial.isascii() or not initial.isalpha()):
        abort(400, 'Invalid initial.')
    rows, total = catalog_page(f'''SELECT a.artist_id,a.name,a.artist_type,a.country,
        {enrichment.SORT_NAME} AS sort_name,
        {POPULATION_CLASSIFICATION} AS population_label
        FROM artists a
        LEFT JOIN artist_catalog_metadata m USING (artist_id)
        WHERE ({predicate})
          AND {enrichment.ARTIST_FILTER}
          AND (%s = '' OR upper(a.country) = %s)''',
        (*enrichment.artist_filter_params(q, initial),country,country), 'lower(sort_name), artist_id', page, size)
    return render('artists', rows=rows, total=total, page=page, size=size,
                  q=q, country=country, initial=initial,
                  population=population,
                  population_labels=POPULATION_LABELS)


@explore_bp.get('/explore/albums')
def albums():
    q, page = search_term(), page_number()
    size = page_size()
    rows, total = catalog_page('''SELECT a.album_id, a.title, a.release_date, a.musicbrainz_id
        FROM albums a WHERE (%s = '' OR strpos(lower(a.title), lower(%s)) > 0
        OR EXISTS (SELECT 1 FROM artist_albums aa JOIN artists ar USING (artist_id)
            WHERE aa.album_id = a.album_id AND strpos(lower(ar.name), lower(%s)) > 0))''',
        (q, q, q), 'lower(title), album_id', page, size)
    decorate_albums(rows)
    return render('albums', rows=rows, total=total, page=page, size=size, q=q)


@explore_bp.get('/explore/genres')
def genres():
    q, page = search_term(), page_number()
    families = not q and request.args.get('view') != 'all'
    if families:
        rows, total = catalog_page('''SELECT g.genre_id, g.name, g.description,
            (SELECT COUNT(*) FROM genre_relationships r WHERE r.target_genre_id=g.genre_id AND r.relationship_type='subgenre_of') AS children
            FROM genres g WHERE EXISTS (SELECT 1 FROM genre_relationships r WHERE r.target_genre_id=g.genre_id AND r.relationship_type='subgenre_of')
            AND NOT EXISTS (SELECT 1 FROM genre_relationships r WHERE r.source_genre_id=g.genre_id AND r.relationship_type='subgenre_of')''',
            (), 'children DESC, lower(name), genre_id', page)
        return render('genres', rows=rows, total=total, page=page, size=PAGE_SIZE, q=q, families=True)
    rows, total = catalog_page('''SELECT genre_id, name, description FROM genres
        WHERE (%s = '' OR strpos(lower(name), lower(%s)) > 0)''',
        (q, q), 'lower(name), genre_id', page)
    return render('genres', rows=rows, total=total, page=page, size=PAGE_SIZE, q=q)


def geographic_population():
    population = request.args.get(
        'population', DEFAULT_POPULATION
    )

    try:
        population_predicate(population)
    except ValueError:
        abort(400, 'Invalid artist population.')

    return population


@explore_bp.get('/explore/geography')
def geography():
    population = geographic_population()
    country = request.args.get('country', '').strip().upper()
    if country:
        if len(country)!=2 or not country.isascii() or not country.isalpha():
            abort(400, 'Invalid country code.')
        areas = query_rows("""SELECT area_id,name,area_type FROM musicbrainz_areas
            WHERE country_code=%s AND area_type='Country' AND NOT ended ORDER BY name,area_id""", (country,))
        if len(areas)==1:
            return redirect(url_for(
                'explore.area',
                area_id=areas[0]['area_id'],
                population=population
            ))
        return render('geography', countries=[], country_choices=areas, selected_country=country,
                      population=population,
                      population_labels=POPULATION_LABELS)
    return render(
        'geography',
        countries=get_country_statistics(population),
        population=population,
        population_labels=POPULATION_LABELS,
    )


@explore_bp.get('/explore/geography/areas/<int:area_id>')
def area(area_id):
    population = geographic_population()
    role = request.args.get('role','all')
    initial = request.args.get('initial','').strip().upper()
    if role not in enrichment.AREA_ROLES or (initial and initial not in '#ABCDEFGHIJKLMNOPQRSTUVWXYZ') or len(initial)>1:
        abort(400, 'Invalid geographic filter.')
    q, page, area_page = search_term(), page_number(), page_number('area_page')
    detail, parents = enrichment.area_information(area_id)
    if detail is None:
        abort(404)
    rows, total = catalog_page(enrichment.regional_artists_sql(population),
        enrichment.regional_artist_params(area_id,role,q,initial), 'lower(sort_name), artist_id',page)
    children, child_total = catalog_page(enrichment.regional_branches_sql(population),
        (area_id,area_id,list(enrichment.AREA_ROLES[role])), 'artist_count DESC, lower(name), area_id',area_page)
    return render('area', area=detail, parents=parents, rows=rows,total=total,page=page,size=PAGE_SIZE,
        children=children,child_total=child_total,area_page=area_page,role=role,initial=initial,q=q,
        area_labels=enrichment.AREA_LABELS,
        population=population,
        population_labels=POPULATION_LABELS)


@explore_bp.get('/explore/search')
def search():
    q = search_term()
    results = {}
    if q:
        results['artists'] = query_rows(f'''SELECT a.artist_id, a.name, a.country, a.artist_type,
            {enrichment.SORT_NAME} AS sort_name,
            {POPULATION_CLASSIFICATION} AS population_label
            FROM artists a
            LEFT JOIN artist_catalog_metadata m USING (artist_id)
            WHERE {enrichment.ARTIST_FILTER}
            ORDER BY (lower(a.name)=lower(%s)) DESC,
                     ({ALBUM_ASSOCIATED}) DESC,
                     lower({enrichment.SORT_NAME}),
                     a.artist_id
            LIMIT 12''',
            (*enrichment.artist_filter_params(q,''),q))
        results['albums'] = decorate_albums(query_rows('''SELECT a.album_id,a.title,a.release_date,a.musicbrainz_id FROM albums a
            WHERE strpos(lower(a.title),lower(%s))>0 OR EXISTS (SELECT 1 FROM artist_albums aa
                JOIN artists ar USING (artist_id) WHERE aa.album_id=a.album_id AND strpos(lower(ar.name),lower(%s))>0)
            ORDER BY (lower(a.title)=lower(%s)) DESC,lower(a.title),a.album_id LIMIT 12''',(q,q,q)))
        results['genres'] = query_rows('''SELECT genre_id,name,description FROM genres
            WHERE strpos(lower(name),lower(%s))>0 ORDER BY (lower(name)=lower(%s)) DESC,lower(name),genre_id LIMIT 12''',(q,q))
        results['areas'] = query_rows('''SELECT area_id,name,area_type,country_code FROM musicbrainz_areas
            WHERE NOT ended AND (strpos(lower(name),lower(%s))>0 OR upper(country_code)=upper(%s))
            ORDER BY (lower(name)=lower(%s)) DESC,(area_type='Country') DESC NULLS LAST,lower(name),area_id LIMIT 12''',(q,q,q))
    return render('search',q=q,results=results)


@explore_bp.get('/explore/artists/<int:artist_id>')
def artist(artist_id):
    profile = get_artist_profile(None, artist_id=artist_id)
    if profile is None:
        abort(404)
    page = page_number()
    size = page_size(default=10)
    rows = profile['albums']
    contributions = get_artist_credits(
        artist_id,
        page_number('credit_page'),
        query_rows,
    )
    info = enrichment.artist_information(artist_id)
    info['summary']['article_url'] = safe_reference(info['summary'].get('article_url'))
    return render('artist', profile=profile, info=info, area_labels=enrichment.AREA_LABELS,
                  rows=rows[(page-1)*size:page*size],total=len(rows), page=page, size=size,
                  archive=artist_archive(profile, info),
                  contributions=contributions)


def album_extra(album_id, page):
    profiles = query_rows('SELECT * FROM album_audio_profiles WHERE album_id = %s', (album_id,))
    instruments = query_rows('''SELECT DISTINCT i.instrument_id, i.name FROM instruments i
        JOIN (
            SELECT mci.instrument_id FROM album_releases ar
            JOIN music_credits mc ON mc.release_id = ar.release_id
            JOIN music_credit_instruments mci USING (credit_id)
            WHERE ar.album_id = %s
            UNION
            SELECT mci.instrument_id FROM album_releases ar
            JOIN release_recordings rr USING (release_id)
            JOIN music_credits mc ON mc.recording_id = rr.recording_id
            JOIN music_credit_instruments mci USING (credit_id)
            WHERE ar.album_id = %s
        ) credited USING (instrument_id)
        ORDER BY i.name, i.instrument_id''', (album_id, album_id))
    releases = query_rows('SELECT release_id FROM album_releases WHERE album_id = %s ORDER BY release_id LIMIT 1', (album_id,))
    tracks, total, release_id = [], 0, None
    if releases:
        release_id = releases[0]['release_id']
        tracks, total = catalog_page('''SELECT rr.medium_position, rr.track_position,
            rr.track_title, rr.recording_id, r.length_ms, f.bpm, f.key_key, f.key_scale
            FROM release_recordings rr JOIN recordings r USING (recording_id) LEFT JOIN recording_audio_features f USING (recording_id)
            WHERE rr.release_id = %s''', (release_id,),
            'medium_position, track_position, recording_id', page, 50)
    return profiles[0] if profiles else None, instruments, tracks, total, release_id


def album_story(album_id):
    # Overnight enrichment may not have been run on a fresh installation.
    if not query_rows("SELECT to_regclass('public.catalog_depth_references') AS present")[0]['present']:
        return None
    matches = query_rows('''SELECT r.article_title,r.article_extract,r.article_url,r.article_license
        FROM catalog_depth_references r JOIN albums a ON r.entity_id=a.album_id AND r.musicbrainz_id=a.musicbrainz_id
        WHERE r.entity_kind='album' AND r.status='complete' AND a.album_id=%s''', (album_id,))
    if not matches:
        return None
    story = matches[0]
    story['article_url'] = safe_reference(story['article_url'])
    return story


def album_lineage(album_id):
    from app.musical_lineage import get_album_lineage

    return get_album_lineage(album_id, query_rows)



@explore_bp.get('/explore/albums/<int:album_id>')
def album(album_id):
    detail = get_album_details(album_id)
    if detail is None:
        abort(404)
    page = page_number()
    audio, instruments, tracks, total, release_id = album_extra(album_id, page)
    personnel = enrichment.album_personnel(album_id)
    story = album_story(album_id)

    return render('album', album=detail, audio=audio, instruments=instruments,
                  rows=tracks, total=total, page=page, size=50, release_id=release_id,
                  personnel=personnel, story=story,
                  lineage=album_lineage(album_id),
                  archive=album_archive(
                      detail, audio, instruments, personnel,
                      total, release_id, story
                  ))


@lru_cache(maxsize=1)
def sonic_model():
    from ml.album_hybrid_similarity import load_engine
    from ml.album_sonic_similarity import SonicAlbumEngine, load_audio_profiles
    baseline, genre_names, instrument_names, artist_names = load_engine()
    return SonicAlbumEngine(baseline, load_audio_profiles()), genre_names, instrument_names, artist_names


@explore_bp.get('/api/explore/albums/<int:album_id>/similar')
def sonic_recommendations(album_id):
    try:
        limit = int(request.args.get('limit', '10'))
    except ValueError:
        return jsonify(error='Invalid limit.'), 400
    if not 1 <= limit <= 20:
        return jsonify(error='Limit must be between 1 and 20.'), 400
    model, genres, instruments, artists = sonic_model()
    if album_id not in model.baseline.indices:
        return jsonify(error='Album not found.'), 404
    rows = model.recommend(album_id, limit=limit, different_artist=request.args.get('different_artist') == '1')
    for row in rows:
        row['shared_genres'] = [genres.get(key, str(key)) for key in row['shared_genres']]
        row['shared_instruments'] = [instruments.get(key, str(key)) for key in row['shared_instruments']]
        row['artists'] = [artists.get(key, str(key)) for key in sorted(model.baseline.artists.get(row['album_id'], set()))]
        row['median_bpm'] = float(row['median_bpm']) if row['median_bpm'] is not None else None
    return jsonify(recommendations=rows, model='genre-instrument-audio', minimum_audio_coverage=0.5)


@explore_bp.get('/explore/genres/<int:genre_id>')
def genre(genre_id):
    from app.genres.family_tree import build_family_tree

    graph = load_genre_graph()
    detail = graph.get_genre(genre_id)
    if detail is None:
        abort(404)
    groups = {}
    labels = {
        'subgenre_of': ('Parent genres', 'Subgenres'),
        'influenced_by': ('Influenced by', 'Has influenced'),
        'fusion_of': ('Fusion of', 'Used in fusions'),
        'related_to': ('Related genres', 'Related genres'),
    }
    for reverse, edges in ((False, graph.get_outgoing(genre_id)), (True, graph.get_incoming(genre_id))):
        for edge in edges:
            kind = edge['relationship_type']
            if kind not in labels:
                continue
            label = labels[kind][int(reverse)]
            other = graph.get_genre(edge['source_genre_id' if reverse else 'target_genre_id'])
            groups.setdefault(label, []).append({**other, 'source_name': edge['source_name'],
                                                 'source_url': safe_reference(edge['source_url'])})
    for values in groups.values():
        values.sort(key=lambda item: (item['name'].casefold(), item['genre_id']))
    ap, rp = page_number('album_page'), page_number('artist_page')
    descendants = request.args.get('descendants') == '1'
    album_data = get_genre_albums(graph, genre_id, include_descendants=descendants, max_depth=3, limit=10, offset=(ap-1)*10)
    artist_data = get_genre_artists(graph, genre_id, include_descendants=descendants, max_depth=3, limit=20, offset=(rp-1)*20)
    source = query_rows('SELECT description_source,description_source_url FROM genres WHERE genre_id=%s',(genre_id,))
    source = source[0] if source else {}
    source['description_source_url'] = safe_reference(source.get('description_source_url'))
    return render('genre', genre=detail, description_source=source, groups=groups, album_data=album_data,
                  artist_data=artist_data, ap=ap, rp=rp, descendants=descendants,
                  parent_tree=build_family_tree(graph, genre_id, direction='parents'),
                  subgenre_tree=build_family_tree(graph, genre_id, direction='children'))
