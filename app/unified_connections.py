"""API for configurable, evidence-aware album connections."""

from functools import lru_cache
from threading import Lock

from flask import Blueprint, jsonify, request

from ml.connection_scoring import (
    DIMENSIONS,
    normalize_weights,
)


unified_connections_bp = Blueprint(
    "unified_connections",
    __name__,
    url_prefix="/api/connections/albums",
)


_model_lock = Lock()


@lru_cache(maxsize=1)
def _cached_unified_model():
    """Load and cache the unified connection engine."""

    from ml.unified_album_engine import load_unified_engine

    engine, _, _, _ = load_unified_engine()

    return engine


def unified_model():
    """Prevent duplicate concurrent engine initialization."""

    with _model_lock:
        return _cached_unified_model()


def clear_unified_model_cache():
    """Clear the unified engine cache safely."""

    with _model_lock:
        _cached_unified_model.cache_clear()


def parse_parameters(extra=()):
    """Validate parameters and normalize connection weights."""

    weight_fields = {
        f"weight_{name}"
        for name in DIMENSIONS
    }

    allowed = weight_fields | set(extra)

    unknown = set(request.args) - allowed

    if unknown:
        raise ValueError(
            f"Unknown parameters: {sorted(unknown)}"
        )

    for key in request.args:
        if len(request.args.getlist(key)) != 1:
            raise ValueError(
                f"Duplicate parameter: {key}"
            )

    weights = {}

    for name in DIMENSIONS:
        key = f"weight_{name}"

        if key in request.args:
            try:
                weights[name] = float(request.args[key])
            except ValueError:
                raise ValueError(
                    f"Invalid weight: {name}"
                ) from None

    weights = weights or None

    normalized = normalize_weights(weights)

    effective_weights = {
        name: float(value)
        for name, value in zip(
            DIMENSIONS, normalized
        )
    }

    return weights, effective_weights


@unified_connections_bp.get(
    "/<int:album_id>/recommendations"
)
def recommendations(album_id):
    try:
        weights, effective_weights = parse_parameters(
            extra=("limit", "different_artist", "max_per_artist")
        )

        limit = int(request.args.get("limit", "10"))

        if not 1 <= limit <= 20:
            raise ValueError(
                "Limit must be between 1 and 20"
            )

        max_per_artist = request.args.get("max_per_artist")

        if max_per_artist is not None:
            max_per_artist = int(max_per_artist)

            if not 1 <= max_per_artist <= 20:
                raise ValueError(
                    "Maximum per artist must be between 1 and 20"
                )

        different_artist = request.args.get(
            "different_artist", "1"
        )

        if different_artist not in {"0", "1"}:
            raise ValueError(
                "different_artist must be 0 or 1"
            )

    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    engine = unified_model()

    if album_id not in engine.indices:
        return jsonify(error="Album not found"), 404

    rows = engine.recommend(
        album_id,
        limit=limit,
        weights=weights,
        different_artist=different_artist == "1",
        max_per_artist=max_per_artist,
    )

    return jsonify(
        model="unified-album-connections",
        reference_album_id=album_id,
        weights=effective_weights,
        max_per_artist=max_per_artist,
        recommendation_count=len(rows),
        recommendations=rows,
    )


@unified_connections_bp.get(
    "/<int:album_id>/compare/<int:candidate_id>"
)
def compare(album_id, candidate_id):
    try:
        weights, effective_weights = parse_parameters()

    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    engine = unified_model()

    if album_id not in engine.indices:
        return jsonify(error="Reference album not found"), 404

    if candidate_id not in engine.indices:
        return jsonify(error="Candidate album not found"), 404

    result = engine.compare(
        album_id,
        candidate_id,
        weights=weights,
    )

    return jsonify(
        model="unified-album-connections",
        weights=effective_weights,
        comparison=result,
    )
