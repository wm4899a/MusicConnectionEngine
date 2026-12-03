"""Project existing artist historical evidence onto albums."""

import numpy as np
from scipy.sparse import csr_matrix


class AlbumHistoricalEvidence:
    """Compare inherited artist-level historical associations."""

    def __init__(
        self,
        album_ids,
        album_artists,
        historical_model,
    ):
        self.album_ids = sorted(set(album_ids))

        self.indices = {
            album_id: index
            for index, album_id in enumerate(self.album_ids)
        }

        self.album_artists = {
            album_id: set(album_artists.get(album_id, ()))
            for album_id in self.album_ids
        }

        self.model = historical_model
        self.features = historical_model["features"]

        self.artist_matrix = self.features["matrix"].tocsr()
        self.artist_index = self.features["artist_index"]
        self.context_ids = self.features["context_ids"]

        rows = []
        columns = []
        values = []

        for position, album_id in enumerate(self.album_ids):
            weights = {}

            for artist_id in self.album_artists[album_id]:
                if artist_id not in self.artist_index:
                    continue

                row = self.artist_matrix.getrow(
                    self.artist_index[artist_id]
                )

                for column, weight in zip(
                    row.indices, row.data
                ):
                    if weight > 0:
                        weights[column] = max(
                            weights.get(column, 0.0),
                            weight,
                        )

            for column, weight in sorted(weights.items()):
                rows.append(position)
                columns.append(column)
                values.append(weight)

        self.matrix = csr_matrix(
            (values, (rows, columns)),
            shape=(
                len(self.album_ids),
                len(self.context_ids),
            ),
            dtype=np.float64,
        )

        self.matrix.sort_indices()

        self.column_matrix = self.matrix.tocsc()

        self.available = (
            self.matrix.getnnz(axis=1) > 0
        )

        self.totals = np.asarray(
            self.matrix.sum(axis=1)
        ).ravel()

    def scores(self, album_id):
        """Calculate historical scores across the catalog."""

        index = self.indices[album_id]

        if not self.available[index]:
            return np.full(len(self.album_ids), np.nan)

        query = self.matrix.getrow(index)

        numerator = (
            self.matrix @ query.T
        ).toarray().ravel()

        minimum_totals = np.zeros(len(self.album_ids))

        for column, weight in zip(
            query.indices, query.data
        ):
            candidates = self.column_matrix[
                :, column
            ].toarray().ravel()

            minimum_totals += np.minimum(
                candidates, weight
            )

        denominator = (
            self.totals
            + self.totals[index]
            - minimum_totals
        )

        return np.divide(
            numerator,
            denominator,
            out=np.full(len(self.album_ids), np.nan),
            where=self.available & (denominator > 0),
        )

    def supporting_artists(self, album_id, column):
        """Retain the artist-level source of each association."""

        context_id = self.context_ids[column]

        result = []

        for artist_id in sorted(
            self.album_artists[album_id]
        ):
            if artist_id not in self.artist_index:
                continue

            weight = float(
                self.artist_matrix[
                    self.artist_index[artist_id],
                    column,
                ]
            )

            if weight <= 0:
                continue

            result.append({
                "artist_id": artist_id,
                "artist_name": self.model["artists"].get(
                    artist_id
                ),
                "historical_weight": weight,
                "evidence": self.model["evidence_index"].get(
                    (artist_id, context_id), []
                ),
            })

        return result

    def compare(self, left_id, right_id):
        """Explain a historical association between two albums."""

        left_row = self.matrix.getrow(self.indices[left_id])
        right_row = self.matrix.getrow(self.indices[right_id])

        left = dict(zip(left_row.indices, left_row.data))
        right = dict(zip(right_row.indices, right_row.data))

        shared = left.keys() & right.keys()
        union = left.keys() | right.keys()

        denominator = sum(
            max(left.get(column, 0), right.get(column, 0))
            for column in union
        )

        available = bool(left and right)
        contexts = []

        for column in sorted(shared):
            context_id = self.context_ids[column]

            contribution = float(
                left[column] * right[column] / denominator
            )

            contexts.append({
                "context_entity_id": context_id,
                "context_label": self.features[
                    "context_labels"
                ][context_id],
                "left_weight": float(left[column]),
                "right_weight": float(right[column]),
                "similarity_contribution": contribution,
                "left_supporting_artists": (
                    self.supporting_artists(left_id, column)
                ),
                "right_supporting_artists": (
                    self.supporting_artists(right_id, column)
                ),
            })

        contexts.sort(
            key=lambda item: (
                -item["similarity_contribution"],
                item["context_entity_id"],
            )
        )

        return {
            "similarity": (
                sum(
                    item["similarity_contribution"]
                    for item in contexts
                )
                if available else None
            ),
            "available": available,
            "shared_contexts": contexts,
            "left_context_count": len(left),
            "right_context_count": len(right),
            "evidence_type": "inherited_artist_historical_context",
            "album_participation_established": False,
            "causal_influence_established": False,
        }
