"""Sparse album-level personnel and musical work evidence."""

from collections import defaultdict

import numpy as np
from scipy.sparse import csr_matrix

from database.connection import get_connection


MUSICAL_ROLES = frozenset({
    "instrument",
    "vocal",
    "producer",
    "conductor",
    "performing orchestra",
    "arranger",
    "performer",
    "mix",
    "engineer",
    "recording",
    "programming",
    "instrument arranger",
    "vocal arranger",
    "orchestrator",
    "remixer",
    "chorus master",
    "concertmaster",
    "composer",
    "mastering",
    "writer",
    "lyricist",
    "librettist",
})


class SparseOverlapIndex:
    """Calculate Jaccard similarity without all-pairs matrices."""

    def __init__(self, album_ids, features):
        self.album_ids = list(album_ids)

        self.indices = {
            album_id: index
            for index, album_id in enumerate(self.album_ids)
        }

        self.features = {
            album_id: set(features.get(album_id, ()))
            for album_id in self.album_ids
        }

        self.vocabulary = sorted({
            feature
            for values in self.features.values()
            for feature in values
        })

        columns = {
            feature: index
            for index, feature in enumerate(self.vocabulary)
        }

        rows = []
        cols = []

        for index, album_id in enumerate(self.album_ids):
            for feature in sorted(self.features[album_id]):
                rows.append(index)
                cols.append(columns[feature])

        self.matrix = csr_matrix(
            (
                np.ones(len(rows), dtype=np.int32),
                (rows, cols),
            ),
            shape=(
                len(self.album_ids),
                len(self.vocabulary),
            ),
        )

        self.counts = self.matrix.getnnz(axis=1)

    def scores(self, album_id):
        """Return similarity against every catalog album."""

        index = self.indices[album_id]

        overlap = (
            self.matrix @ self.matrix[index].T
        ).toarray().ravel()

        union = (
            self.counts
            + self.counts[index]
            - overlap
        )

        available = (
            (self.counts > 0)
            & (self.counts[index] > 0)
        )

        return np.divide(
            overlap,
            union,
            out=np.full(len(self.album_ids), np.nan),
            where=available & (union > 0),
        )

    def compare(self, left_id, right_id):
        left = self.features[left_id]
        right = self.features[right_id]

        shared = left & right
        union = left | right

        return {
            "similarity": (
                len(shared) / len(union)
                if left and right else None
            ),
            "available": bool(left and right),
            "left_count": len(left),
            "right_count": len(right),
            "shared_count": len(shared),
            "union_count": len(union),
            "shared": sorted(shared),
        }


class AlbumMusicalEvidence:
    """Keep personnel and shared compositions distinct."""

    def __init__(self, album_ids, credits, works):
        self.album_ids = sorted(set(album_ids))
        known = set(self.album_ids)

        self.roles = defaultdict(
            lambda: defaultdict(set)
        )

        personnel = defaultdict(set)
        compositions = defaultdict(set)

        for album_id, artist_id, role in credits:
            if album_id not in known:
                continue

            if role not in MUSICAL_ROLES:
                continue

            personnel[album_id].add(artist_id)
            self.roles[album_id][artist_id].add(role)

        for album_id, work_id in works:
            if album_id in known:
                compositions[album_id].add(work_id)

        self.personnel = SparseOverlapIndex(
            self.album_ids,
            personnel,
        )

        self.works = SparseOverlapIndex(
            self.album_ids,
            compositions,
        )

    def compare(self, left_id, right_id):
        personnel = self.personnel.compare(
            left_id, right_id
        )

        works = self.works.compare(
            left_id, right_id
        )

        personnel["shared_personnel"] = [
            {
                "artist_id": artist_id,
                "left_roles": sorted(
                    self.roles[left_id][artist_id]
                ),
                "right_roles": sorted(
                    self.roles[right_id][artist_id]
                ),
            }
            for artist_id in personnel["shared"]
        ]

        return {
            "personnel": personnel,
            "works": works,
        }


def load_musical_evidence():
    """Load musical evidence from the existing catalog."""

    roles = sorted(MUSICAL_ROLES)

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        cur.execute("""
            SELECT album_id
            FROM albums
            ORDER BY album_id
        """)

        album_ids = [
            row[0] for row in cur.fetchall()
        ]

        cur.execute("""
            SELECT ar.album_id, mc.artist_id, mc.role
            FROM album_releases ar
            JOIN music_credits mc USING (release_id)
            WHERE mc.role = ANY(%s)

            UNION

            SELECT ar.album_id, mc.artist_id, mc.role
            FROM album_releases ar
            JOIN release_recordings rr USING (release_id)
            JOIN music_credits mc USING (recording_id)
            WHERE mc.role = ANY(%s)
        """, (roles, roles))

        credits = cur.fetchall()

        cur.execute("""
            SELECT DISTINCT ar.album_id, rw.work_id
            FROM album_releases ar
            JOIN release_recordings rr USING (release_id)
            JOIN recording_work_relationships rw
                USING (recording_id)
            WHERE rw.relationship_type = 'performance'
        """)

        works = cur.fetchall()

        conn.rollback()

    return AlbumMusicalEvidence(
        album_ids, credits, works
    )
