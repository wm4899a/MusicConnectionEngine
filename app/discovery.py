"""Linked network and multi-dimensional comparison pages."""
from flask import Blueprint, abort, render_template, request
from app.connection_engine import KINDS, PATH_LIMIT, load_connections, artist_features, compare_features, adjacent_genres
from app.explore import query_rows

bp = Blueprint('discovery', __name__)


def resolve(name, raw_id):
    if raw_id:
        if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id)>18:
            abort(400, 'Invalid artist ID')
        rows = query_rows('SELECT artist_id, name, country FROM artists WHERE artist_id=%s', (int(raw_id),))
    elif name:
        rows = query_rows('''SELECT artist_id, name, country FROM artists
            WHERE strpos(lower(name),lower(%s))>0
            ORDER BY (lower(name)=lower(%s)) DESC, lower(name), artist_id LIMIT 25''', (name,name))
        exact = [r for r in rows if r['name'].lower()==name.lower()]
        if exact:
            rows = exact
    else:
        return None, []
    return (rows[0], []) if len(rows)==1 else (None, rows)


def selected_artist_id(key, name):
    """Preserve a resolved identity unless the search name changes."""

    artist_id = request.args.get(f'{key}_id')
    selected_name = request.args.get(f'{key}_selected_name')

    if selected_name is not None and name != selected_name.strip():
        return None

    return artist_id


@bp.get('/explore/networks')
@bp.get('/explore/connections')
def connections():
    compare = request.path.endswith('/connections')
    page_type = 'compare' if compare else 'network'
    names = [request.args.get(key,'').strip() for key in ('a','b')]
    if any(len(n)>255 for n in names):
        abort(400, 'Artist name too long')
    try:
        depth = int(request.args.get('depth', '4' if compare else '1'))
    except ValueError:
        abort(400, 'Invalid depth')
    if not 1<=depth<=(6 if compare else 4):
        abort(400, 'Invalid depth')
    kinds = request.args.getlist('kind') if 'filter' in request.args else list(KINDS)
    if not set(kinds)<=set(KINDS):
        abort(400, 'Invalid relationship filter')
    left, choices_a = resolve(names[0], selected_artist_id('a', names[0]))
    right, choices_b = resolve(names[1], selected_artist_id('b', names[1])) if compare else (None, [])
    result = report = None
    if left and (right or not compare):
        model = load_connections()
        if left['artist_id'] not in model.artists or (right and right['artist_id'] not in model.artists):
            # Catalog may have changed since cache creation.
            load_connections.cache_clear()
            model = load_connections()
        result = model.walk(left['artist_id'], depth, kinds, limit=PATH_LIMIT if compare else 150,
                            target=right['artist_id'] if right else None)
        if compare:
            left_features = artist_features(left['artist_id'])
            right_features = artist_features(right['artist_id'])
            report = compare_features(left_features, right_features)
            report['genre_links'] = adjacent_genres(left_features[0].get('genres', {}), right_features[0].get('genres', {}))
            report['direct'] = model.evidence(left['artist_id'], right['artist_id'], kinds) if left['artist_id'] != right['artist_id'] else []
        result['names'] = {n['id']: n['name'] for n in result['nodes']}
    return render_template('discovery.html', page_type=page_type, compare=compare, left=left, right=right,
        names=names, choices_a=choices_a, choices_b=choices_b, result=result, report=report,
        kinds=kinds, all_kinds=KINDS, depth=depth, submitted=bool(names[0] or request.args.get('a_id')))
