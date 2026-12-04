"""Explainable similarity between distinct historical contexts."""

import numpy as np

from ml.historical_condition_features import (
    build_historical_condition_features,
    get_condition_distances,
)


class ComparativeHistoricalModel:
    """Compare artists through shared historical conditions."""

    def __init__(
        self,
        historical_features,
        ontology,
        decay=0.5,
    ):
        self.historical = historical_features
        self.ontology = ontology

        self.conditions = build_historical_condition_features(
            historical_features,
            ontology,
            decay=decay,
        )

        self.matrix = self.conditions["matrix"]
        self.source = historical_features["matrix"].tocsr()
        self.artist_index = self.conditions["artist_index"]
        self.artist_ids = self.conditions["artist_ids"]

        self.context_ids = historical_features["context_ids"]
        self.context_labels = historical_features.get(
            "context_labels", {}
        )

        self.projections = self.conditions["context_projections"]
        self.decay = decay

        if np.any(self.source.data > 1):
            raise ValueError(
                "Historical evidence weights must not exceed one"
            )

    def context_profile(self, artist_id):
        """Return contexts with usable condition evidence."""

        index = self.artist_index[artist_id]
        row = self.source.getrow(index)

        return {
            self.context_ids[column]: float(weight)
            for column, weight in zip(row.indices, row.data)
            if weight > 0
            and self.projections.get(self.context_ids[column])
        }

    def supporting_assignments(self, context_id, condition):
        """Recover source assignments supporting a condition."""

        target_weight = self.projections[context_id][condition]
        evidence = []

        for record in self.ontology.get("provenance", []):

            if record["context_entity_id"] != context_id:
                continue

            distances = get_condition_distances(
                record["condition_key"],
                self.ontology["parents"],
            )

            if condition not in distances:
                continue

            distance = distances[condition]
            multiplier = self.decay ** distance

            if not np.isclose(
                multiplier, target_weight,
                rtol=1e-12, atol=0,
            ):
                continue

            evidence.append({
                **record,
                "hierarchical_distance": distance,
                "multiplier": multiplier,
            })

        return evidence

    def compare(self, left_artist_id, right_artist_id):
        """Return the strongest supported cross-context match."""

        if left_artist_id == right_artist_id:
            raise ValueError("Cannot compare an artist with itself")

        left = self.context_profile(left_artist_id)
        right = self.context_profile(right_artist_id)

        if not left or not right:
            return {
                "status": "insufficient_evidence",
                "score": None,
                "connection": None,
            }

        best = None

        for left_context in sorted(left):

            left_projection = self.projections[left_context]

            for right_context in sorted(right):

                # Exact contexts belong to the existing model.
                if left_context == right_context:
                    continue

                right_projection = self.projections[right_context]

                shared = (
                    left_projection.keys()
                    & right_projection.keys()
                )

                for condition in sorted(shared):

                    semantic = (
                        left_projection[condition]
                        * right_projection[condition]
                    )

                    support = min(
                        left[left_context],
                        right[right_context],
                    )

                    score = semantic * support

                    if score <= 0:
                        continue

                    if best is None or score > best["score"]:

                        best = {
                            "score": score,
                            "semantic_similarity": semantic,
                            "evidence_support": support,
                            "condition_key": condition,
                            "left_context_id": left_context,
                            "right_context_id": right_context,
                            "left_evidence_weight": left[left_context],
                            "right_evidence_weight": right[right_context],
                        }

        if best is None:
            return {
                "status": "no_shared_cross_context_condition",
                "score": 0.0,
                "connection": None,
            }

        condition = best["condition_key"]
        left_context = best["left_context_id"]
        right_context = best["right_context_id"]

        best.update({
            "condition_label": self.ontology["labels"][condition],

            "left_context_label": self.context_labels.get(
                left_context, str(left_context)
            ),

            "right_context_label": self.context_labels.get(
                right_context, str(right_context)
            ),

            "left_sources": self.supporting_assignments(
                left_context, condition
            ),

            "right_sources": self.supporting_assignments(
                right_context, condition
            ),

            "evidence_type": "comparative_historical_context",

            "individual_experience_established": False,
            "causal_influence_established": False,
            "historical_equivalence_established": False,
        })

        return {
            "status": "matched",
            "score": best["score"],
            "connection": best,
        }

    def recommend(self, artist_id, limit=10):
        """Retrieve sparse candidates and rank comparative matches."""

        if limit < 1:
            raise ValueError("Limit must be positive")

        index = self.artist_index[artist_id]

        if not self.conditions["available"][index]:
            return []

        overlaps = (
            self.matrix @ self.matrix.getrow(index).T
        ).tocoo()

        results = []

        for row, overlap in zip(overlaps.row, overlaps.data):

            candidate_id = self.artist_ids[row]

            if candidate_id == artist_id or overlap <= 0:
                continue

            comparison = self.compare(
                artist_id, candidate_id
            )

            if comparison["status"] != "matched":
                continue

            results.append({
                "artist_id": candidate_id,
                **comparison,
            })

        results.sort(
            key=lambda result: (
                -result["score"],
                result["artist_id"],
            )
        )

        return results[:limit]
