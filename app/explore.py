"""Read-only, linked catalog pages for the Music Connection Engine."""

from functools import lru_cache
from urllib.parse import urlsplit

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from app import catalog_enrichment as enrichment

from database.connection import get_connection
from app.album_details import get_album_details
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
    arguments = {key: request.args[key] for key in ('q', 'country', 'initial', 'page', 'album_page', 'artist_page', 'descendants', 'view', 'role', 'area_page') if key in request.args}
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


@explore_bp.get('/explore/artists')
def artists():
    q, page = search_term(), page_number()
    country = request.args.get('country', '').strip().upper()
    initial = request.args.get('initial', '').strip().upper()
    if country and (len(country) != 2 or not country.isascii() or not country.isalpha()):
        abort(400, 'Invalid country code.')
    if initial and initial != '#' and (len(initial) != 1 or not initial.isascii() or not initial.isalpha()):
        abort(400, 'Invalid initial.')
    rows, total = catalog_page(f'''SELECT a.artist_id,a.name,a.artist_type,a.country,
        {enrichment.SORT_NAME} AS sort_name FROM artists a
        LEFT JOIN artist_catalog_metadata m USING (artist_id)
        WHERE {enrichment.ARTIST_FILTER} AND (%s = '' OR upper(a.country) = %s)''',
        (*enrichment.artist_filter_params(q, initial),country,country), 'lower(sort_name), artist_id', page)
    return render('artists', rows=rows, total=total, page=page, size=PAGE_SIZE,
                  q=q, country=country, initial=initial)


@explore_bp.get('/explore/albums')
def albums():
    q, page = search_term(), page_number()
    rows, total = catalog_page('''SELECT a.album_id, a.title, a.release_date, a.musicbrainz_id
        FROM albums a WHERE (%s = '' OR strpos(lower(a.title), lower(%s)) > 0
        OR EXISTS (SELECT 1 FROM artist_albums aa JOIN artists ar USING (artist_id)
            WHERE aa.album_id = a.album_id AND strpos(lower(ar.name), lower(%s)) > 0))''',
        (q, q, q), 'lower(title), album_id', page)
    if rows:
        credits = query_rows('''SELECT aa.album_id, string_agg(DISTINCT ar.name, ', ' ORDER BY ar.name) AS artist_names
            FROM artist_albums aa JOIN artists ar USING (artist_id)
            WHERE aa.album_id = ANY(%s::bigint[]) GROUP BY aa.album_id''',
            ([row['album_id'] for row in rows],))
        names = {row['album_id']: row['artist_names'] for row in credits}
        for row in rows:
            row['artist_names'] = names.get(row['album_id'])
            row['cover_art_url'] = artwork(row['musicbrainz_id'])
    return render('albums', rows=rows, total=total, page=page, size=PAGE_SIZE, q=q)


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


@explore_bp.get('/explore/geography')
def geography():
    country = request.args.get('country', '').strip().upper()
    if country:
        if len(country)!=2 or not country.isascii() or not country.isalpha():
            abort(400, 'Invalid country code.')
        areas = query_rows("""SELECT area_id,name,area_type FROM musicbrainz_areas
            WHERE country_code=%s AND area_type='Country' AND NOT ended ORDER BY name,area_id""", (country,))
        if len(areas)==1:
            return redirect(url_for('explore.area', area_id=areas[0]['area_id']))
        return render('geography', countries=[], country_choices=areas, selected_country=country)
    return render('geography', countries=get_country_statistics())


@explore_bp.get('/explore/geography/areas/<int:area_id>')
def area(area_id):
    role = request.args.get('role','all')
    initial = request.args.get('initial','').strip().upper()
    if role not in enrichment.AREA_ROLES or (initial and initial not in '#ABCDEFGHIJKLMNOPQRSTUVWXYZ') or len(initial)>1:
        abort(400, 'Invalid geographic filter.')
    q, page, area_page = search_term(), page_number(), page_number('area_page')
    detail, parents = enrichment.area_information(area_id)
    if detail is None:
        abort(404)
    rows, total = catalog_page(enrichment.REGIONAL_ARTISTS,
        enrichment.regional_artist_params(area_id,role,q,initial), 'lower(sort_name), artist_id',page)
    children, child_total = catalog_page(enrichment.REGIONAL_BRANCHES,
        (area_id,area_id,list(enrichment.AREA_ROLES[role])), 'artist_count DESC, lower(name), area_id',area_page)
    return render('area', area=detail, parents=parents, rows=rows,total=total,page=page,size=PAGE_SIZE,
        children=children,child_total=child_total,area_page=area_page,role=role,initial=initial,q=q,
        area_labels=enrichment.AREA_LABELS)


@explore_bp.get('/explore/search')
def search():
    q = search_term()
    results = {}
    if q:
        results['artists'] = query_rows(f'''SELECT a.artist_id,a.name,a.country,{enrichment.SORT_NAME} AS sort_name
            FROM artists a LEFT JOIN artist_catalog_metadata m USING (artist_id)
            WHERE {enrichment.ARTIST_FILTER} ORDER BY (lower(a.name)=lower(%s)) DESC,lower({enrichment.SORT_NAME}),a.artist_id LIMIT 12''',
            (*enrichment.artist_filter_params(q,''),q))
        results['albums'] = query_rows('''SELECT album_id,title,release_date,musicbrainz_id FROM albums
            WHERE strpos(lower(title),lower(%s))>0 ORDER BY (lower(title)=lower(%s)) DESC,lower(title),album_id LIMIT 12''',(q,q))
        for row in results['albums']:
            row['cover_art_url']=artwork(row['musicbrainz_id'])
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
    rows = profile['albums']
    info = enrichment.artist_information(artist_id)
    info['summary']['article_url'] = safe_reference(info['summary'].get('article_url'))
    return render('artist', profile=profile, info=info, area_labels=enrichment.AREA_LABELS,
                  rows=rows[(page-1)*10:page*10],total=len(rows), page=page, size=10)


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
            rr.track_title, rr.recording_id, f.bpm, f.key_key, f.key_scale
            FROM release_recordings rr LEFT JOIN recording_audio_features f USING (recording_id)
            WHERE rr.release_id = %s''', (release_id,),
            'medium_position, track_position, recording_id', page, 50)
    return profiles[0] if profiles else None, instruments, tracks, total, release_id


@explore_bp.get('/explore/albums/<int:album_id>')
def album(album_id):
    detail = get_album_details(album_id)
    if detail is None:
        abort(404)
    page = page_number()
    audio, instruments, tracks, total, release_id = album_extra(album_id, page)
    return render('album', album=detail, audio=audio, instruments=instruments,
                  rows=tracks, total=total, page=page, size=50, release_id=release_id,
                  personnel=enrichment.album_personnel(album_id))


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
                  artist_data=artist_data, ap=ap, rp=rp, descendants=descendants)
