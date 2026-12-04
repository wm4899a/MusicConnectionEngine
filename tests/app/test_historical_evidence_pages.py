"""Verify historical evidence presentation and provenance."""

from unittest.mock import patch

from flask import render_template_string

from app.main import app
from app.explore import safe_reference


def render_evidence(records):
    with app.test_request_context():
        return render_template_string(
            """
            {% from 'partials/historical_evidence.html'
                import render_evidence %}
            {{ render_evidence(records, safe_reference) }}
            """,
            records=records,
            safe_reference=safe_reference,
        )


def test_direct_evidence_provenance():
    html = render_evidence([{
        "direct_evidence": [{
            "relationship_type": "documented_participation",
            "reference_quality": "unreferenced",
            "independently_verified": True,
            "statement_evidence": {
                "property_name": "participant_in",
                "source_name": "Wikidata",
                "source_url": "https://www.wikidata.org/wiki/Q1",
                "wikidata_statement_id": "Q1$example",
            },
            "independent_review": {
                "source_name": "Independent documentation",
                "source_url": "https://example.org/documentation",
            },
        }],
    }])

    assert "Documented participation" in html
    assert "unreferenced" in html
    assert "Independently reviewed and verified" in html
    assert "Q1$example" in html
    assert "https://example.org/documentation" in html


def test_contextual_evidence_semantics():
    html = render_evidence([{
        "contextual_evidence": [{
            "evidence_level": "contextual",
            "matched_years": [1976],
            "evidence": [{
                "geographical_label": "Soweto",
                "matched_year": 1976,
                "location_property": "birthplace",
                "temporal_evidence_type": "observed_release",
                "geographical_match_type": "exact",
                "scope_evidence": {
                    "start_year": 1976,
                    "end_year": 1976,
                    "scope_source_name": "Historical source",
                    "scope_source_url": "https://example.org/history",
                },
            }],
        }],
    }])

    assert "Soweto" in html
    assert "birthplace" in html
    assert "observed release" in html
    assert "https://example.org/history" in html
    assert "does not establish" in html


def test_unsafe_source_link_rejected():
    html = render_evidence([{
        "direct_evidence": [{
            "statement_evidence": {
                "source_name": "Untrusted source",
                "source_url": "javascript:alert(1)",
            },
        }],
    }])

    assert 'href="javascript:' not in html


def test_historical_artist_page():
    result = {
        "artist_id": 1,
        "name": "Artist A",
        "recommendations": [{
            "artist_id": 2,
            "name": "Artist B",
            "historical_similarity": 0.25,
            "explanation": {
                "shared_contexts": [{
                    "context_label": "Example Movement",
                    "similarity_contribution": 0.25,
                    "source_evidence": [],
                    "target_evidence": [],
                }],
            },
        }],
    }

    model = {
        "artists": {1: "Artist A", 2: "Artist B"},
        "evidence_index": {},
    }

    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), patch(
        "app.historical_recommendations.recommend_historical_artists",
        return_value=result,
    ), app.test_client() as client:
        response = client.get("/explore/history/artists/1")

    assert response.status_code == 200
    assert b"Historically connected artists" in response.data
    assert b"Artist B" in response.data
    assert b"0.2500" in response.data
    assert b"Example Movement" in response.data


def test_unknown_historical_artist():
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value={
            "artists": {},
            "features": {},
            "evidence_index": {},
        },
    ), app.test_client() as client:
        response = client.get("/explore/history/artists/999")

    assert response.status_code == 404
