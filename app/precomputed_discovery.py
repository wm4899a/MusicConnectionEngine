"""Opt-in experimental snapshot endpoints; existing live routes are unchanged."""
from functools import lru_cache
import sqlite3
from flask import Blueprint, current_app, jsonify, request
from app.discovery_config import configured_run_dir
from app.precomputed_store import SnapshotStore, MODES, valid_id

precomputed_discovery_bp = Blueprint('precomputed_discovery', __name__, url_prefix='/api/discovery/snapshot')


@lru_cache(maxsize=1)
def store_for(path):
    return SnapshotStore(path)


def response(operation):
    try:
        path = configured_run_dir(current_app.config)
        if not path:
            return jsonify(error='Snapshot discovery is not configured.'), 503
        result = operation(store_for(str(path)))
    except (OSError, ValueError, TypeError, KeyError, IndexError, sqlite3.Error) as exc:
        current_app.logger.warning('Snapshot discovery unavailable: %s', type(exc).__name__)
        return jsonify(error='Snapshot discovery is unavailable.'), 503
    if result is None:
        return jsonify(error='Reference is not in this snapshot index.'), 404
    return jsonify(result)


@precomputed_discovery_bp.get('/<kind>/<int:entity_id>/neighbors')
def neighbors(kind, entity_id):
    if kind not in MODES or not valid_id(entity_id):
        return jsonify(error='Invalid reference.'), 400
    mode = request.args.get('mode', MODES[kind][0])
    try:
        limit = int(request.args.get('limit','10'))
    except ValueError:
        return jsonify(error='Invalid limit.'), 400
    if mode not in MODES[kind] or not 1 <= limit <= 20:
        return jsonify(error='Invalid mode or limit.'), 400
    return response(lambda store:store.neighbors(kind,entity_id,mode,limit))


@precomputed_discovery_bp.get('/album/<int:album_id>/journey')
def journey(album_id):
    if not valid_id(album_id):
        return jsonify(error='Invalid album ID.'), 400
    return response(lambda store:store.journey(album_id))


@precomputed_discovery_bp.get('/album/<int:album_id>/communities')
def communities(album_id):
    if not valid_id(album_id):
        return jsonify(error='Invalid album ID.'), 400
    return response(lambda store:store.communities(album_id))


@precomputed_discovery_bp.get('/<kind>/<int:entity_id>/explore')
def explore_snapshot(kind, entity_id):
    from app.snapshot_explore import build_exploration

    if kind not in MODES or not valid_id(entity_id):
        return jsonify(error='Invalid reference.'), 400

    mode = request.args.get('mode', MODES[kind][0])

    if mode not in MODES[kind]:
        return jsonify(error='Invalid discovery mode.'), 400

    return response(
        lambda store: build_exploration(
            store, kind, entity_id, mode
        )
    )
