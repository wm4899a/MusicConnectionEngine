"""Evaluate historical album coverage across all evidence layers."""

import argparse

from collections import Counter
from time import perf_counter

from database.connection import get_connection

from data_pipeline.historical.profile_repository import (
    load_artist_profiles,
)
from data_pipeline.historical.context_repository import (
    load_approved_context_scopes,
    index_context_scopes,
)
from data_pipeline.historical.geographical_matching import (
    load_geographical_matching_index,
)
from data_pipeline.historical.context_matching import (
    match_artist_contexts_hierarchical,
)
from data_pipeline.historical.catalog_context import (
    index_country_scopes,
    match_catalog_album_contexts,
)
from data_pipeline.historical.album_context import (
    match_album_contexts,
)
from data_pipeline.historical.release_market_context import (
    match_release_market_contexts,
)

from ml.album_catalog_history import (
    build_album_catalog_features,
)
from ml.historical_condition_features import (
    load_condition_ontology,
)
from ml.historical_condition_similarity import (
    ComparativeHistoricalModel,
)


def evaluate(recover_temporal_conflicts=False):

    start = perf_counter()

    print("TEMPORAL RECOVERY:", recover_temporal_conflicts)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT artist_id, country
                FROM artists
            """)

            artists = dict(cur.fetchall())

            profiles = load_artist_profiles(
                cur, list(artists)
            )

            scopes = load_approved_context_scopes(cur)
            geography = load_geographical_matching_index(cur)
            ontology = load_condition_ontology(cur)

            cur.execute("""
                SELECT album_id, title
                FROM albums
            """)

            albums = dict(cur.fetchall())

            cur.execute("""
                SELECT
                    release_id,
                    album_id,
                    musicbrainz_id,
                    title,
                    country,
                    release_date_raw,
                    status
                FROM album_releases
            """)

            columns = [
                column.name
                for column in cur.description
            ]

            releases = [
                dict(zip(columns, row))
                for row in cur.fetchall()
            ]

        conn.rollback()

    scope_index = index_context_scopes(scopes)
    country_scopes = index_country_scopes(scopes)

    catalog_records = []
    contextual_records = []

    for aid, profile in profiles.items():

        catalog_records.extend(
            match_catalog_album_contexts(
                profile,
                artists[aid],
                country_scopes,
                recover_temporal_conflicts=recover_temporal_conflicts,
            )
        )

        matches = match_artist_contexts_hierarchical(
            profile,
            scope_index,
            geography,
            max_depth=5,
            include_career_intervals=True,
            recover_temporal_conflicts=recover_temporal_conflicts,
        )

        contextual_records.extend(
            match_album_contexts(
                profile,
                matches,
                recover_temporal_conflicts=recover_temporal_conflicts,
            )
        )

    market_records = match_release_market_contexts(
        releases,
        country_scopes,
    )

    models = {
        "Catalog only": build_album_catalog_features(
            albums.keys(),
            catalog_records,
        ),
        "Catalog and contextual": build_album_catalog_features(
            albums.keys(),
            catalog_records,
            contextual_records=contextual_records,
        ),
        "All evidence layers": build_album_catalog_features(
            albums.keys(),
            catalog_records,
            contextual_records=contextual_records,
            release_market_records=market_records,
        ),
    }

    print("\nHISTORICAL EVIDENCE SOURCES")
    print("=" * 80)

    for label, records in (
        ("Catalog", catalog_records),
        ("Contextual", contextual_records),
        ("Release market", market_records),
    ):
        distinct = len({
            record["album_id"]
            for record in records
        })

        print(
            f"{label:<25}"
            f"Records: {len(records):>7,}"
            f" | Albums: {distinct:>7,}"
        )

    print("\nHISTORICAL MODEL COMPARISON")
    print("=" * 90)

    print(
        f"{'Model':<30}"
        f"{'Albums':>10}"
        f"{'Contexts':>10}"
        f"{'Pairs':>10}"
        f"{'Comparative':>15}"
        f"{'Coverage':>12}"
    )

    for label, model in models.items():

        features = model["features"]

        comparative = ComparativeHistoricalModel(
            features,
            ontology,
            decay=0.5,
        )

        count = int(features["available"].sum())

        print(
            f"{label:<30}"
            f"{count:>10,}"
            f"{features['matrix'].shape[1]:>10,}"
            f"{features['matrix'].nnz:>10,}"
            f"{int(comparative.conditions['available'].sum()):>15,}"
            f"{100 * count / len(albums):>11.2f}%"
        )

    combined = models["All evidence layers"]
    features = combined["features"]

    comparative = ComparativeHistoricalModel(
        features,
        ontology,
        decay=0.5,
    )

    expected = {
        record["album_id"]
        for record in (
            catalog_records
            + contextual_records
            + market_records
        )
    }

    represented = {
        album_id
        for album_id, available in zip(
            features["artist_ids"],
            features["available"],
        )
        if available
    }

    assert expected == represented

    print("\nHISTORICAL CONTEXT COVERAGE")
    print("=" * 80)

    for column, context_id in enumerate(
        features["context_ids"]
    ):
        print(
            f"{features['context_labels'][context_id]:<60}"
            f"{features['matrix'].getcol(column).nnz:>8,}"
        )

    print("\nEVIDENCE PROVENANCE DISTRIBUTION")
    print("=" * 80)

    evidence_counts = Counter(
        record["evidence_type"]
        for records in combined["evidence_index"].values()
        for record in records
    )

    for kind, count in evidence_counts.items():
        print(f"{kind:<50} {count:>8,}")

    print("\nCOMPARATIVE ALBUM DISCOVERY")
    print("=" * 80)

    targets = {
        "Miriam Makeba",
        "Singin’ the Blues",
        "Blood Sugar Sex Magik",
        "Bridge Over Troubled Water",
        "Sol-e 1 (Live)",
        "À Queima Roupa",
    }

    for album_id, title in albums.items():

        if title not in targets:
            continue

        if album_id not in represented:
            continue

        print(f"\nSOURCE: {title} | Album ID: {album_id}")

        for result in comparative.recommend(
            album_id, limit=3
        ):

            candidate = result["artist_id"]
            connection = result["connection"]

            print(
                f"  {albums[candidate]}"
                f" | Score: {result['score']:.6f}"
            )

            print(
                "    ",
                connection["left_context_label"],
                "<->",
                connection["right_context_label"],
            )

            print(
                "     Shared condition:",
                connection["condition_label"],
            )

    print("\nTEMPORAL RECOVERY CONTRIBUTION")
    print("=" * 80)

    recovered_records = [
        record
        for records in combined["evidence_index"].values()
        for record in records
        if record.get("chronology_evidence", {}).get(
            "recovery_method"
        ) == "universal_boundary_compatibility"
    ]

    recovered_albums = {
        record["album_id"]
        for record in recovered_records
    }

    recovered_artists = {
        record["artist_id"]
        for record in recovered_records
    }

    recovered_pairs = {
        (record["album_id"], record["context_entity_id"])
        for record in recovered_records
    }

    other_pairs = {
        (record["album_id"], record["context_entity_id"])
        for records in combined["evidence_index"].values()
        for record in records
        if not record.get("chronology_evidence", {}).get(
            "recovery_method"
        )
    }

    print("Recovered historical evidence records:",
          len(recovered_records))
    print("Albums benefiting from temporal recovery:",
          len(recovered_albums))
    print("Artists benefiting from temporal recovery:",
          len(recovered_artists))
    print("Pairs supported exclusively by recovered chronology:",
          len(recovered_pairs - other_pairs))

    assert all(
        record["chronology_evidence"]["original_activity_status"]
        == "uncertain_boundaries"
        for record in recovered_records
    )

    assert all(
        not record["chronology_evidence"]["boundary_conflicts_resolved"]
        for record in recovered_records
    )

    print("PASS: Temporal recovery provenance preserved")

    print("\nFINAL VERIFICATION")
    print("=" * 80)

    print("Total albums:", len(albums))
    print("Historical albums:", len(represented))
    print("Comparative condition features:",
          comparative.matrix.nnz)

    print("PASS: All represented albums have supporting evidence")

    print(f"Execution time: {perf_counter()-start:.3f}s")
    print("DATABASE MODIFICATIONS: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--recover-temporal-conflicts",
        action="store_true",
        help="Enable conservative temporal uncertainty recovery",
    )

    args = parser.parse_args()

    evaluate(
        recover_temporal_conflicts=args.recover_temporal_conflicts
    )
