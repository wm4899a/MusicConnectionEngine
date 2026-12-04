"""Construct hierarchical comparative historical features."""

from collections import defaultdict, deque
from graphlib import TopologicalSorter

import numpy as np
from scipy.sparse import csr_matrix


def load_condition_ontology(cur):
    """Load historical conditions and approved assignments."""

    cur.execute("""
        SELECT condition_key, label
        FROM historical_conditions
        ORDER BY condition_key
    """)

    labels = dict(cur.fetchall())

    cur.execute("""
        SELECT child_condition_key, parent_condition_key
        FROM historical_condition_relationships
        WHERE relationship_type = 'is_a'
    """)

    parents = defaultdict(set)

    for child, parent in cur.fetchall():
        parents[child].add(parent)

    cur.execute("""
        SELECT
            a.context_entity_id,
            a.context_type,
            a.condition_key,
            a.rationale,
            a.source_name,
            a.source_url
        FROM historical_context_conditions a
        JOIN historical_context_registry r
          ON r.entity_id = a.context_entity_id
         AND r.context_type = a.context_type
        WHERE a.review_status = 'approved'
          AND r.review_status = 'approved'
          AND NOT EXISTS (
              SELECT 1
              FROM historical_context_registry other
              WHERE other.entity_id = r.entity_id
                AND other.context_type <> r.context_type
                AND other.review_status = 'approved'
          )
    """)

    assignments = defaultdict(set)
    provenance = []

    for row in cur.fetchall():
        entity_id, context_type, key, rationale, name, url = row

        assignments[entity_id].add(key)

        provenance.append({
            "context_entity_id": entity_id,
            "context_type": context_type,
            "condition_key": key,
            "rationale": rationale,
            "source_name": name,
            "source_url": url,
        })

    return {
        "labels": labels,
        "parents": dict(parents),
        "assignments": dict(assignments),
        "provenance": provenance,
    }


def get_condition_distances(condition, parents):
    """Return shortest distances to a condition and its ancestors."""

    distances = {condition: 0}
    pending = deque([condition])

    while pending:
        current = pending.popleft()

        for parent in sorted(parents.get(current, ())):

            if parent in distances:
                continue

            distances[parent] = distances[current] + 1
            pending.append(parent)

    return distances


def build_context_projections(ontology, decay=0.5):
    """Project specific contexts onto historical conditions."""

    if not np.isfinite(decay) or not 0 <= decay <= 1:
        raise ValueError("Decay must be between zero and one")

    labels = ontology["labels"]
    parents = ontology["parents"]
    assignments = ontology["assignments"]

    graph = {key: set() for key in labels}

    for child, ancestors in parents.items():
        if child not in labels or not set(ancestors) <= labels.keys():
            raise ValueError("Unknown condition hierarchy endpoint")

        graph[child].update(ancestors)

    # Reject cyclic condition hierarchies.
    list(TopologicalSorter(graph).static_order())

    projections = {}

    for context_id, conditions in assignments.items():

        weights = {}

        for condition in conditions:

            if condition not in labels:
                raise ValueError("Unknown assigned condition")

            distances = get_condition_distances(
                condition, parents
            )

            for key, distance in distances.items():

                weight = decay ** distance

                if weight > 0:
                    weights[key] = max(
                        weights.get(key, 0.0),
                        weight,
                    )

        projections[context_id] = weights

    return projections


def build_historical_condition_features(
    historical_features,
    ontology,
    decay=0.5,
):
    """Transform artist-context evidence into condition features."""

    source = historical_features["matrix"].tocsr()

    artist_ids = list(historical_features["artist_ids"])
    context_ids = list(historical_features["context_ids"])

    if source.shape != (len(artist_ids), len(context_ids)):
        raise ValueError("Historical feature dimensions differ")

    if not np.all(np.isfinite(source.data)):
        raise ValueError("Nonfinite historical evidence weight")

    if np.any(source.data < 0):
        raise ValueError("Negative historical evidence weight")

    condition_keys = sorted(ontology["labels"])

    condition_index = {
        key: index
        for index, key in enumerate(condition_keys)
    }

    projections = build_context_projections(
        ontology, decay
    )

    row_indices = []
    column_indices = []
    values = []

    for row_index in range(source.shape[0]):

        weights = {}

        start = source.indptr[row_index]
        end = source.indptr[row_index + 1]

        for position in range(start, end):

            context_id = context_ids[
                source.indices[position]
            ]

            evidence_weight = source.data[position]

            for key, multiplier in projections.get(
                context_id, {}
            ).items():

                weight = evidence_weight * multiplier

                if weight > 0:
                    weights[key] = max(
                        weights.get(key, 0.0),
                        weight,
                    )

        for key, weight in weights.items():

            row_indices.append(row_index)
            column_indices.append(condition_index[key])
            values.append(weight)

    matrix = csr_matrix(
        (values, (row_indices, column_indices)),
        shape=(len(artist_ids), len(condition_keys)),
        dtype=np.float64,
    )

    return {
        "matrix": matrix,
        "artist_ids": artist_ids,
        "artist_index": {
            artist_id: index
            for index, artist_id in enumerate(artist_ids)
        },
        "condition_keys": condition_keys,
        "condition_index": condition_index,
        "condition_labels": dict(ontology["labels"]),
        "available": np.diff(matrix.indptr) > 0,
        "context_projections": projections,
        "provenance": ontology.get("provenance", []),
        "decay": decay,
    }
