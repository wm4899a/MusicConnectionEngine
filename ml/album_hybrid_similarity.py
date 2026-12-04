"""Explainable album-level hybrid similarity."""

import argparse
from collections import defaultdict

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.preprocessing import normalize

from database.connection import get_connection
from ml.genre_features import (
    build_sparse_genre_features,
    expand_genre_evidence,
)


GENRE_WEIGHT = 0.70
INSTRUMENT_WEIGHT = 0.30
PARENT_WEIGHT = 0.35


def group_pairs(rows):
    grouped = defaultdict(set)

    for source, target in rows:
        grouped[source].add(target)

    return dict(grouped)


def expand_features(features, parents):
    """Include direct features and discounted parent features."""
    expanded = {
        feature: 1.0
        for feature in features
    }

    for feature in features:
        for parent in parents.get(feature, set()):
            expanded[parent] = max(
                expanded.get(parent, 0),
                PARENT_WEIGHT,
            )

    return expanded


def build_matrix(album_ids, features, parents):
    expanded = [
        expand_features(
            features.get(album_id, set()),
            parents,
        )
        for album_id in album_ids
    ]

    vocabulary = sorted({
        feature
        for row in expanded
        for feature in row
    })

    columns = {
        feature: index
        for index, feature in enumerate(vocabulary)
    }

    row_indices = []
    column_indices = []
    values = []

    for index, row in enumerate(expanded):
        for feature, weight in row.items():
            row_indices.append(index)
            column_indices.append(columns[feature])
            values.append(weight)

    matrix = csr_matrix(
        (values, (row_indices, column_indices)),
        shape=(len(album_ids), len(vocabulary)),
        dtype=np.float32,
    )

    if vocabulary:
        matrix = normalize(matrix, norm="l2")

    return matrix


class AlbumSimilarityEngine:

    def __init__(
        self,
        albums,
        genres,
        instruments,
        genre_parents,
        instrument_parents,
        artists=None,
        genre_influences=None,
    ):
        self.albums = albums
        self.album_ids = sorted(albums)
        self.indices = {
            album_id: index
            for index, album_id in enumerate(self.album_ids)
        }

        self.genres = genres
        self.instruments = instruments
        self.genre_parents = genre_parents
        self.genre_influences = genre_influences or {}
        self.instrument_parents = instrument_parents
        self.artists = artists or {}

        self.genre_matrix, self.genre_vocabulary = (
            build_sparse_genre_features(
                self.album_ids,
                genres,
                genre_parents,
                self.genre_influences,
            )
        )

        self.instrument_matrix = build_matrix(
            self.album_ids,
            instruments,
            instrument_parents,
        )

    def genre_evidence(self, album_id):
        """Identify the strongest evidence for each genre feature."""

        evidence = {}
        priority = {
            "direct": 3,
            "hierarchical": 2,
            "influence": 1,
        }

        for genre in self.genres.get(album_id, ()):
            expanded = expand_genre_evidence(
                genre,
                self.genre_parents,
                self.genre_influences,
            )

            for feature, value in expanded.items():
                previous = evidence.get(feature)

                if previous is None or (
                    value[0], priority[value[1]]
                ) > (
                    previous[0], priority[previous[1]]
                ):
                    evidence[feature] = value

        return evidence

    def explain_genres(self, album_id, candidate_id):
        """Explain shared genre features and cosine contributions."""

        left = self.genre_matrix[self.indices[album_id]]
        right = self.genre_matrix[self.indices[candidate_id]]

        left_weights = dict(zip(left.indices, left.data))
        right_weights = dict(zip(right.indices, right.data))

        left_evidence = self.genre_evidence(album_id)
        right_evidence = self.genre_evidence(candidate_id)

        hierarchical = []
        influences = []
        contributions = []

        for column in sorted(
            left_weights.keys() & right_weights.keys()
        ):
            genre = self.genre_vocabulary[column]

            raw_a, kind_a = left_evidence[genre]
            raw_b, kind_b = right_evidence[genre]

            if kind_a == kind_b == "direct":
                kind = "direct"
            elif "influence" in (kind_a, kind_b):
                kind = "influence"
                influences.append(genre)
            else:
                kind = "hierarchical"
                hierarchical.append(genre)

            weight_a = float(left_weights[column])
            weight_b = float(right_weights[column])

            contributions.append({
                "genre_id": genre,
                "connection_type": kind,
                "left_source_type": kind_a,
                "right_source_type": kind_b,
                "left_raw_weight": raw_a,
                "right_raw_weight": raw_b,
                "left_normalized_weight": weight_a,
                "right_normalized_weight": weight_b,
                "cosine_contribution": weight_a * weight_b,
            })

        contributions.sort(
            key=lambda item: (
                -item["cosine_contribution"],
                item["genre_id"],
            )
        )

        return {
            "hierarchical_genre_overlap": sorted(hierarchical),
            "influence_genre_overlap": sorted(influences),
            "genre_contributions": contributions,
        }

    def recommend(
        self,
        album_id,
        limit=10,
        different_artist=False,
    ):
        if album_id not in self.indices:
            raise ValueError("Unknown album")

        if limit < 1:
            raise ValueError("Limit must be positive")

        index = self.indices[album_id]

        genre_scores = (
            self.genre_matrix
            @ self.genre_matrix[index].T
        ).toarray().ravel()

        instrument_scores = (
            self.instrument_matrix
            @ self.instrument_matrix[index].T
        ).toarray().ravel()

        has_genres = bool(self.genres.get(album_id))
        has_instruments = bool(
            self.instruments.get(album_id)
        )

        genre_weight = GENRE_WEIGHT if has_genres else 0
        instrument_weight = (
            INSTRUMENT_WEIGHT if has_instruments else 0
        )

        total_weight = genre_weight + instrument_weight

        if total_weight == 0:
            return []

        scores = (
            genre_weight * genre_scores
            + instrument_weight * instrument_scores
        ) / total_weight

        scores = np.clip(scores, 0, 1)

        ranked = np.argsort(-scores, kind="stable")

        results = []

        for candidate_index in ranked:
            candidate = self.album_ids[candidate_index]

            if candidate == album_id:
                continue

            if scores[candidate_index] <= 0:
                break

            shared_artists = (
                self.artists.get(album_id, set())
                & self.artists.get(candidate, set())
            )

            if different_artist and shared_artists:
                continue

            shared_genres = (
                self.genres.get(album_id, set())
                & self.genres.get(candidate, set())
            )

            shared_instruments = (
                self.instruments.get(album_id, set())
                & self.instruments.get(candidate, set())
            )

            genre_explanation = self.explain_genres(
                album_id, candidate
            )

            instrument_overlap = (
                set(expand_features(
                    self.instruments.get(album_id, set()),
                    self.instrument_parents,
                ))
                & set(expand_features(
                    self.instruments.get(candidate, set()),
                    self.instrument_parents,
                ))
            )

            results.append({
                "album_id": candidate,
                "title": self.albums[candidate],
                "similarity": float(scores[candidate_index]),
                "genre_similarity": float(
                    genre_scores[candidate_index]
                ),
                "instrument_similarity": float(
                    instrument_scores[candidate_index]
                ),
                "shared_genres": sorted(shared_genres),
                "shared_instruments": sorted(
                    shared_instruments
                ),
                **genre_explanation,
                "hierarchical_instrument_overlap": sorted(
                    instrument_overlap - shared_instruments
                ),
                "shared_artists": sorted(shared_artists),
                "candidate_has_genres": bool(
                    self.genres.get(candidate)
                ),
                "candidate_has_instruments": bool(
                    self.instruments.get(candidate)
                ),
            })

            if len(results) >= limit:
                break

        return results


def load_engine():
    """Build the model from the current PostgreSQL database."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            def fetch(query):
                cur.execute(query)
                return cur.fetchall()

            albums = dict(fetch("""
                SELECT album_id, title
                FROM albums
            """))

            genres = group_pairs(fetch("""
                SELECT album_id, genre_id
                FROM album_genres
            """))

            genre_parents = group_pairs(fetch("""
                SELECT source_genre_id, target_genre_id
                FROM genre_relationships
                WHERE relationship_type = 'subgenre_of'
            """))

            genre_influences = group_pairs(fetch("""
                SELECT source_genre_id, target_genre_id
                FROM genre_relationships
                WHERE relationship_type = 'influenced_by'
            """))

            instrument_parents = group_pairs(fetch("""
                SELECT source_instrument_id,
                       target_instrument_id
                FROM instrument_relationships
                WHERE relationship_type = 'subtype_of'
            """))

            instruments = group_pairs(fetch("""
                SELECT ar.album_id, mci.instrument_id
                FROM album_releases ar
                JOIN music_credits mc
                    ON mc.release_id = ar.release_id
                JOIN music_credit_instruments mci
                    ON mci.credit_id = mc.credit_id

                UNION

                SELECT ar.album_id, mci.instrument_id
                FROM album_releases ar
                JOIN release_recordings rr
                    ON rr.release_id = ar.release_id
                JOIN music_credits mc
                    ON mc.recording_id = rr.recording_id
                JOIN music_credit_instruments mci
                    ON mci.credit_id = mc.credit_id
            """))

            artists = group_pairs(fetch("""
                SELECT album_id, artist_id
                FROM artist_albums
            """))

            artist_names = dict(fetch("""
                SELECT artist_id, name
                FROM artists
            """))

            genre_names = dict(fetch("""
                SELECT genre_id, name
                FROM genres
            """))

            instrument_names = dict(fetch("""
                SELECT instrument_id, name
                FROM instruments
            """))

    engine = AlbumSimilarityEngine(
        albums,
        genres,
        instruments,
        genre_parents,
        instrument_parents,
        artists,
        genre_influences=genre_influences,
    )

    return engine, genre_names, instrument_names, artist_names


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--album-id", type=int)
    parser.add_argument("--title")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--different-artist",
        action="store_true",
    )

    args = parser.parse_args()

    engine, genres, instruments, artists = load_engine()

    print("HYBRID ALBUM SIMILARITY ENGINE")
    print("=" * 70)

    both = set(engine.genres) & set(engine.instruments)
    covered = set(engine.genres) | set(engine.instruments)

    print(f"Albums: {len(engine.albums):,}")
    print(f"Albums with genres: {len(engine.genres):,}")
    print(
        f"Albums with instruments: "
        f"{len(engine.instruments):,}"
    )
    print(f"Albums with both: {len(both):,}")
    print(f"Albums with usable features: {len(covered):,}")

    if args.album_id is not None:
        album_id = args.album_id

    elif args.title:
        matches = [
            key
            for key, title in engine.albums.items()
            if title.casefold() == args.title.casefold()
        ]

        if len(matches) != 1:
            print("\nMatching album IDs:")

            for key in matches[:30]:
                names = [
                    artists.get(a, str(a))
                    for a in engine.artists.get(key, set())
                ]

                print(key, engine.albums[key], names)

            print("Select an exact album using --album-id")
            return

        album_id = matches[0]

    else:
        eligible = both or covered

        if not eligible:
            print("No albums with usable features")
            return

        album_id = max(
            eligible,
            key=lambda key: (
                len(engine.genres.get(key, set()))
                + len(engine.instruments.get(key, set())),
                -key,
            ),
        )

    if album_id not in engine.albums:
        raise ValueError("Unknown album")

    def names(ids, lookup):
        return ", ".join(
            lookup.get(key, str(key))
            for key in sorted(ids)
        ) or "None"

    print("\nSELECTED ALBUM")
    print("=" * 70)
    print(f"ID: {album_id}")
    print(f"Title: {engine.albums[album_id]}")
    print(
        "Artists:",
        names(engine.artists.get(album_id, set()), artists)
    )
    print(
        "Genres:",
        names(engine.genres.get(album_id, set()), genres)
    )
    print(
        "Instruments:",
        names(
            engine.instruments.get(album_id, set()),
            instruments,
        )
    )

    results = engine.recommend(
        album_id,
        limit=args.limit,
        different_artist=args.different_artist,
    )

    print("\nRELATED ALBUMS")
    print("=" * 70)

    for rank, row in enumerate(results, start=1):
        print(
            f"\n{rank}. {row['title']} "
            f"(ID: {row['album_id']})"
        )
        print(
            "Artists:",
            names(
                engine.artists.get(row["album_id"], set()),
                artists,
            )
        )
        print(f"Similarity: {row['similarity']:.4f}")
        print(f"Genre similarity: {row['genre_similarity']:.4f}")
        print(
            f"Instrument similarity: "
            f"{row['instrument_similarity']:.4f}"
        )
        print(
            "Shared genres:",
            names(row["shared_genres"], genres)
        )
        print(
            "Shared instruments:",
            names(row["shared_instruments"], instruments)
        )
        print(
            "Hierarchical genre overlap:",
            names(row["hierarchical_genre_overlap"], genres)
        )
        print(
            "Hierarchical instrument overlap:",
            names(
                row["hierarchical_instrument_overlap"],
                instruments,
            )
        )
        print(
            "Instrument metadata available:",
            row["candidate_has_instruments"],
        )

    print("\nDATABASE MODIFICATIONS: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()