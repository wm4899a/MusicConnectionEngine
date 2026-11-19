from data_pipeline.clients.wikidata_client import extract_entity_ids

def make_claim(entity_id, rank="normal"):
    return {
        "rank": rank,
        "mainsnak": {
            "snaktype": "value",
            "datavalue": {
                "value": {"id": entity_id}
            }
        }
    }


def test_extract_entity_ids():
    entity = {
        "claims": {
            "P136": [
                make_claim("Q1"),
                make_claim("Q2"),
            ]
        }
    }

    assert extract_entity_ids(entity, "P136") == ["Q1", "Q2"]


def test_excludes_deprecated_claims():
    entity = {
        "claims": {
            "P136": [
                make_claim("Q1"),
                make_claim("Q2", rank="deprecated"),
            ]
        }
    }

    assert extract_entity_ids(entity, "P136") == ["Q1"]


def test_removes_duplicate_entities():
    entity = {
        "claims": {
            "P136": [
                make_claim("Q1"),
                make_claim("Q1"),
            ]
        }
    }

    assert extract_entity_ids(entity, "P136") == ["Q1"]


def test_missing_property_returns_empty():
    assert extract_entity_ids({"claims": {}}, "P136") == []