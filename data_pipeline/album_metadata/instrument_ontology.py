def extract_instrument(data):
    """Normalize a verified MusicBrainz instrument entity."""

    if not data.get("id") or not data.get("name"):
        raise ValueError("Incomplete instrument identity.")

    return {
        "musicbrainz_id": data["id"],
        "name": data["name"],
        "instrument_type": data.get("type") or None,
        "description": data.get("description") or None,
    }


def extract_instrument_relationships(data):
    """Normalize instrument relationships and their directions."""

    relationship_types = {
        "subtype": "subtype_of",
        "derivation": "derived_from",
        "related to": "related_to",
        "hybrid of": "hybrid_of",
        "parts": "part_of",
    }

    relationships = {}

    current_id = data["id"]

    for relation in data.get("relations") or []:

        target = relation.get("instrument") or {}
        target_id = target.get("id")

        kind = relation.get("type")
        direction = relation.get("direction")

        if not target_id or target_id == current_id:
            continue

        if kind not in relationship_types:
            continue

        if direction not in {"forward", "backward"}:
            continue

        if kind in {"subtype", "derivation"}:
            if direction == "forward":
                source_id, destination_id = target_id, current_id
            else:
                source_id, destination_id = current_id, target_id

        elif kind == "related to":
            source_id, destination_id = sorted(
                (current_id, target_id)
            )

        else:
            # Defer hybrid and parts relationships until
            # their semantic directions are verified.
            continue

        normalized_type = relationship_types[kind]

        key = (
            source_id,
            destination_id,
            normalized_type,
        )

        relationships[key] = {
            "source_musicbrainz_id": source_id,
            "target_musicbrainz_id": destination_id,
            "relationship_type": normalized_type,
            "source_name": "MusicBrainz",
            "source_url": (
                f"https://musicbrainz.org/instrument/{current_id}"
            ),
        }

    return list(relationships.values())