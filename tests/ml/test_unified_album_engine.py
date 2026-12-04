import numpy as np
import pytest
from scipy.sparse import csr_matrix

from ml.album_hybrid_similarity import AlbumSimilarityEngine
from ml.album_sonic_similarity import SonicAlbumEngine
from ml.musical_evidence import AlbumMusicalEvidence
from ml.geographical_features import AlbumGeographicalEvidence
from ml.album_historical_features import AlbumHistoricalEvidence
from ml.unified_album_engine import UnifiedAlbumEngine
from ml.connection_scoring import DIMENSIONS


def profile(features):
    return {
        "total_recordings": 10,
        "bpm_recordings": 10,
        "coverage": 1.0,
        "features": features,
    }


@pytest.fixture
def engine():
    baseline = AlbumSimilarityEngine(
        albums={
            1: "Reference",
            2: "Strong connection",
            3: "Disjoint evidence",
            4: "Geographical connection only",
            5: "No evidence",
        },
        genres={
            1: {100},
            2: {100},
            3: {200},
        },
        instruments={
            1: {300},
            2: {300},
            3: {400},
        },
        genre_parents={},
        instrument_parents={},
        artists={
            1: {10},
            2: {20},
            3: {30},
            4: {40},
        },
    )

    sonic = SonicAlbumEngine(
        baseline,
        {
            1: profile(
                (120, 1.0, 3.0, 0.5, 4.0, 0.6)
            ),
            2: profile(
                (120, 1.0, 3.0, 0.5, 4.0, None)
            ),
        },
    )

    musical = AlbumMusicalEvidence(
        baseline.album_ids,
        credits=[
            (1, 900, "producer"),
            (2, 900, "arranger"),
            (3, 901, "producer"),
        ],
        works=[
            (1, 1000),
            (2, 1000),
            (3, 2000),
        ],
    )

    geography = AlbumGeographicalEvidence(
        baseline.album_ids,
        baseline.artists,
        {
            10: "NG",
            20: "NG",
            30: "US",
            40: "NG",
        },
    )

    historical_model = {
        "artists": {
            10: "Artist A",
            20: "Artist B",
            30: "Artist C",
        },
        "features": {
            "matrix": csr_matrix([
                [0.5, 0.0],
                [0.5, 0.0],
                [0.0, 0.7],
            ]),
            "artist_index": {
                10: 0,
                20: 1,
                30: 2,
            },
            "context_ids": [500, 600],
            "context_labels": {
                500: "Context A",
                600: "Context B",
            },
        },
        "evidence_index": {},
    }

    history = AlbumHistoricalEvidence(
        baseline.album_ids,
        baseline.artists,
        historical_model,
    )

    return UnifiedAlbumEngine(
        baseline,
        sonic,
        musical,
        geography,
        history,
    )


def test_all_seven_dimensions(engine):
    result = engine.score_catalog(1)
    index = engine.indices[2]

    np.testing.assert_allclose(
        result["similarities"][index],
        [1, 1, 1, 1, 1, 1, 0.5],
        atol=1e-6,
    )

    np.testing.assert_allclose(
        result["evidence"][index],
        [1, 1, 5 / 6, 1, 1, 1, 1],
    )


def test_weighted_ranking_score(engine):
    result = engine.score_catalog(1)
    index = engine.indices[2]

    expected = (
        0.30
        + 0.15
        + 0.25 * (5 / 6)
        + 0.10
        + 0.10
        + 0.05
        + 0.05 * 0.5
    )

    assert result["ranking_score"][index] == pytest.approx(
        expected
    )


def test_partial_audio_not_penalized_twice(engine):
    result = engine.score_catalog(
        1, weights={"audio": 1}
    )

    index = engine.indices[2]

    assert result["observed_strength"][index] == pytest.approx(1)

    assert result["evidence_coverage"][index] == pytest.approx(
        5 / 6
    )

    assert result["ranking_score"][index] == pytest.approx(
        5 / 6
    )


def test_geography_only_connection(engine):
    result = engine.score_catalog(1)
    index = engine.indices[4]

    assert result["observed_strength"][index] == pytest.approx(1)

    assert result["evidence_coverage"][index] == pytest.approx(0.05)

    assert result["ranking_score"][index] == pytest.approx(0.05)


def test_missing_and_disjoint_evidence(engine):
    result = engine.score_catalog(1)

    disjoint = engine.indices[3]
    missing = engine.indices[5]

    assert result["observed_strength"][disjoint] == 0
    assert result["evidence_coverage"][disjoint] > 0

    assert np.isnan(
        result["observed_strength"][missing]
    )

    assert result["evidence_coverage"][missing] == 0
    assert result["ranking_score"][missing] == 0


def test_symmetry_across_catalog(engine):
    results = [
        engine.score_catalog(album_id)
        for album_id in engine.album_ids
    ]

    for field in (
        "observed_strength",
        "evidence_coverage",
        "ranking_score",
    ):
        matrix = np.stack([
            result[field] for result in results
        ])

        np.testing.assert_allclose(
            matrix,
            matrix.T,
            atol=1e-6,
            equal_nan=True,
        )


def test_contribution_reconstruction(engine):
    result = engine.score_catalog(1)

    np.testing.assert_allclose(
        result["dimension_contributions"].sum(axis=1),
        result["ranking_score"],
    )

    assert result["similarities"].shape == (
        len(engine.album_ids),
        len(DIMENSIONS),
    )


def test_geography_only_weights(engine):
    result = engine.score_catalog(
        1, weights={"geography": 1}
    )

    index = engine.indices[4]

    assert result["ranking_score"][index] == pytest.approx(1)

    assert result["evidence_coverage"][index] == pytest.approx(1)


def test_unknown_album(engine):
    with pytest.raises(ValueError, match="Unknown album"):
        engine.score_catalog(999)


def test_misaligned_catalog_rejected(engine):
    geography = AlbumGeographicalEvidence(
        [999], {}, {}
    )

    with pytest.raises(ValueError, match="album ordering"):
        UnifiedAlbumEngine(
            engine.baseline,
            engine.sonic,
            engine.musical,
            geography,
            engine.history,
        )


def test_recommendation_ranking(engine):
    rows = engine.recommend(1)

    assert [row["album_id"] for row in rows] == [2, 4]

    scores = [row["ranking_score"] for row in rows]

    assert scores == sorted(scores, reverse=True)
    assert all(score > 0 for score in scores)


def test_recommendation_limit(engine):
    rows = engine.recommend(1, limit=1)

    assert len(rows) == 1
    assert rows[0]["album_id"] == 2


def test_recommendation_artist_exclusion(engine):
    engine.baseline.artists[2] = {10}

    rows = engine.recommend(
        1, different_artist=True
    )

    assert [row["album_id"] for row in rows] == [4]


def test_recommendation_without_evidence(engine):
    assert engine.recommend(5) == []


def test_all_dimensions_explained(engine):
    row = engine.compare(1, 2)

    assert set(row["dimensions"]) == set(DIMENSIONS)

    for dimension in row["dimensions"].values():
        assert "similarity" in dimension
        assert "evidence_coverage" in dimension
        assert "ranking_contribution" in dimension
        assert "details" in dimension


def test_unified_explanation_reconstructs_ranking(engine):
    row = engine.compare(1, 2)

    assert sum(
        dimension["ranking_contribution"]
        for dimension in row["dimensions"].values()
    ) == pytest.approx(row["ranking_score"])

    assert (
        row["observed_strength"]
        * row["evidence_coverage"]
    ) == pytest.approx(row["ranking_score"])


def test_instrument_explanation_reconstructs_score(engine):
    result = engine.compare(1, 2)["dimensions"]["instrument"]

    contributions = result["details"]["instrument_contributions"]

    assert sum(
        item["similarity_contribution"]
        for item in contributions
    ) == pytest.approx(
        result["similarity"], abs=1e-6
    )


def test_audio_explanation_reconstructs_contributions(engine):
    result = engine.compare(1, 2)["dimensions"]["audio"]

    contributions = result["details"]["feature_contributions"]

    assert len(contributions) == 5

    assert sum(
        item["similarity_contribution"]
        for item in contributions
    ) == pytest.approx(result["similarity"])

    assert sum(
        item["ranking_contribution"]
        for item in contributions
    ) == pytest.approx(result["ranking_contribution"])


def test_pairwise_missing_evidence(engine):
    result = engine.compare(1, 5)

    assert result["observed_strength"] is None
    assert result["ranking_score"] == 0

    for dimension in result["dimensions"].values():
        assert dimension["similarity"] is None
        assert not dimension["available"]


def test_custom_recommendation_weights(engine):
    rows = engine.recommend(
        1, weights={"geography": 1}
    )

    assert [row["album_id"] for row in rows] == [2, 4]

    assert all(
        row["ranking_score"] == pytest.approx(1)
        for row in rows
    )


def test_disabled_dimension_contributions(engine):
    result = engine.compare(
        1, 2, weights={"works": 1}
    )

    assert result["dimensions"]["works"][
        "ranking_contribution"
    ] == pytest.approx(1)

    for name, dimension in result["dimensions"].items():
        if name != "works":
            assert dimension["ranking_contribution"] == 0


@pytest.mark.parametrize("limit", [0, -1, 1.5])
def test_invalid_recommendation_limit(engine, limit):
    with pytest.raises(ValueError):
        engine.recommend(1, limit=limit)


def test_unknown_comparison_candidate(engine):
    with pytest.raises(ValueError):
        engine.compare(1, 999)


def test_recommendation_json_serialization(engine):
    import json

    json.dumps(
        engine.recommend(1),
        allow_nan=False,
    )


def test_artist_diversity_constraint(engine):
    engine.baseline.artists[4] = {20}

    unrestricted = engine.recommend(1)

    restricted = engine.recommend(
        1, max_per_artist=1
    )

    assert [
        row["album_id"] for row in unrestricted
    ] == [2, 4]

    assert [
        row["album_id"] for row in restricted
    ] == [2]


def test_artist_diversity_preserves_scores(engine):
    unrestricted = engine.recommend(1)

    restricted = engine.recommend(
        1, max_per_artist=1
    )

    original = {
        row["album_id"]: row["ranking_score"]
        for row in unrestricted
    }

    for row in restricted:
        assert row["ranking_score"] == pytest.approx(
            original[row["album_id"]]
        )


def test_artist_diversity_multiple_credits(engine):
    engine.baseline.artists[2] = {20, 50}
    engine.baseline.artists[4] = {40, 50}

    rows = engine.recommend(
        1, max_per_artist=1
    )

    assert [row["album_id"] for row in rows] == [2]


def test_artist_diversity_default_unchanged(engine):
    assert engine.recommend(1) == engine.recommend(
        1, max_per_artist=None
    )


@pytest.mark.parametrize("maximum", [
    0, -1, 1.5, True
])
def test_invalid_artist_diversity_limit(engine, maximum):
    with pytest.raises(ValueError):
        engine.recommend(
            1, max_per_artist=maximum
        )


def test_human_readable_connection_labels(engine):
    engine.labels = {
        "artists": {
            10: "Reference artist",
            20: "Connected artist",
            900: "Shared producer",
        },
        "genres": {100: "Jazz"},
        "instruments": {300: "Piano"},
        "works": {1000: "Shared composition"},
        "countries": {"NG": "Nigeria"},
    }

    row = engine.compare(1, 2)
    dimensions = row["dimensions"]

    assert row["credited_artists"] == [{
        "artist_id": 20,
        "artist_name": "Connected artist",
    }]

    assert row["reference_credited_artists"] == [{
        "artist_id": 10,
        "artist_name": "Reference artist",
    }]

    assert dimensions["genre"]["details"][
        "genre_contributions"
    ][0]["genre_name"] == "Jazz"

    assert dimensions["instrument"]["details"][
        "instrument_contributions"
    ][0]["instrument_name"] == "Piano"

    assert dimensions["personnel"]["details"][
        "shared_personnel"
    ][0]["artist_name"] == "Shared producer"

    assert dimensions["works"]["details"][
        "shared_work_labels"
    ][0]["work_title"] == "Shared composition"

    assert dimensions["geography"]["details"][
        "shared_countries"
    ][0]["country_name"] == "Nigeria"


def test_missing_labels_preserve_identifiers(engine):
    row = engine.compare(1, 2)

    assert row["credited_artists"] == [{
        "artist_id": 20,
        "artist_name": None,
    }]

    genre = row["dimensions"]["genre"]["details"][
        "genre_contributions"
    ][0]

    assert genre["genre_id"] == 100
    assert genre["genre_name"] is None


def test_labels_do_not_change_connection_scores(engine):
    before = engine.compare(1, 2)

    engine.labels = {
        "genres": {100: "Jazz"},
        "instruments": {300: "Piano"},
    }

    after = engine.compare(1, 2)

    for field in (
        "observed_strength",
        "evidence_coverage",
        "ranking_score",
    ):
        assert before[field] == after[field]

    for name in DIMENSIONS:
        for field in (
            "similarity",
            "ranking_contribution",
            "evidence_coverage",
        ):
            assert (
                before["dimensions"][name][field]
                == after["dimensions"][name][field]
            )


def test_recommendation_artwork_metadata(engine):
    mbid = "12345678-1234-1234-1234-123456789abc"

    engine.labels = {
        "album_mbids": {2: mbid},
    }

    row = engine.compare(1, 2)

    assert row["cover_art_url"] == (
        f"https://coverartarchive.org/release-group/{mbid}/front-250"
    )

    engine.labels = {}

    row = engine.compare(1, 2)

    assert row["cover_art_url"] is None


PAIRWISE_WEIGHT_CONFIGURATIONS = [
    None,
    {name: 1 for name in DIMENSIONS},
    {
        name: index + 1
        for index, name in enumerate(DIMENSIONS)
    },
    *[{name: 1} for name in DIMENSIONS],
]


@pytest.mark.parametrize(
    "weights", PAIRWISE_WEIGHT_CONFIGURATIONS
)
def test_pairwise_catalog_equivalence(engine, weights):

    for left in engine.album_ids:

        catalog = engine.score_catalog(left, weights)

        for right in engine.album_ids:

            index = engine.indices[right]

            pair = engine.score_pair(
                left, right, weights
            )

            for field in (
                "similarities",
                "evidence",
                "observed_strength",
                "evidence_coverage",
                "ranking_score",
                "dimension_contributions",
                "weighted_evidence",
            ):
                np.testing.assert_allclose(
                    pair[field][0],
                    catalog[field][index],
                    atol=1e-7,
                    rtol=1e-6,
                    equal_nan=True,
                    err_msg=f"{left} -> {right}: {field}",
                )

            np.testing.assert_allclose(
                pair["normalized_weights"],
                catalog["normalized_weights"],
            )

            for field in (
                "similarity",
                "coverage",
                "adjusted_score",
                "shared_count",
                "feature_similarity",
            ):
                np.testing.assert_allclose(
                    pair["audio_evidence"][field][0],
                    catalog["audio_evidence"][field][index],
                    atol=1e-7,
                    equal_nan=True,
                )


def assert_equivalent_explanation(actual, expected):

    if isinstance(expected, dict):

        assert actual.keys() == expected.keys()

        for key in expected:
            assert_equivalent_explanation(
                actual[key], expected[key]
            )

    elif isinstance(expected, list):

        assert len(actual) == len(expected)

        for left, right in zip(actual, expected):
            assert_equivalent_explanation(left, right)

    elif isinstance(expected, (float, np.floating)):

        assert actual == pytest.approx(
            expected, abs=1e-7, rel=1e-6
        )

    else:
        assert actual == expected


@pytest.mark.parametrize(
    "weights", PAIRWISE_WEIGHT_CONFIGURATIONS
)
def test_pairwise_explanation_equivalence(engine, weights):

    for left in engine.album_ids:

        catalog = engine.score_catalog(left, weights)

        for right in engine.album_ids:

            original = engine.explain_candidate(
                left, right, catalog
            )

            optimized = engine.compare(
                left, right, weights
            )

            assert_equivalent_explanation(
                optimized, original
            )


def test_compare_never_scores_catalog(engine, monkeypatch):

    def forbidden(*args, **kwargs):
        pytest.fail("Pairwise comparison scored entire catalog")

    monkeypatch.setattr(
        engine, "score_catalog", forbidden
    )

    monkeypatch.setattr(
        engine.musical.personnel, "scores", forbidden
    )

    monkeypatch.setattr(
        engine.musical.works, "scores", forbidden
    )

    monkeypatch.setattr(
        engine.geography, "scores", forbidden
    )

    monkeypatch.setattr(
        engine.history, "scores", forbidden
    )

    result = engine.compare(1, 2)

    assert result["ranking_score"] > 0


def test_pairwise_audio_only_uses_two_rows(
    engine, monkeypatch
):
    import ml.unified_album_engine as unified

    original = unified.calculate_audio_evidence
    shapes = []

    def inspect(matrix, index, scales):

        shapes.append(matrix.shape)

        return original(matrix, index, scales)

    monkeypatch.setattr(
        unified, "calculate_audio_evidence", inspect
    )

    engine.compare(1, 2)

    assert len(shapes) == 1
    assert shapes[0][0] == 2


def test_pairwise_unknown_reference(engine):

    with pytest.raises(ValueError, match="Unknown album"):
        engine.compare(999, 1)


def test_pairwise_json_serialization(engine):

    import json

    for left in engine.album_ids:
        for right in engine.album_ids:

            json.dumps(
                engine.compare(left, right),
                allow_nan=False,
            )
