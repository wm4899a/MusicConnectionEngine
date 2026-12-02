"""Shared extraction of MusicBrainz relationship attributes."""

from collections import defaultdict


def load_relationship_attributes(rows, link_ids, decode):
    """Load relationship attributes for selected MusicBrainz links.

    Args:
        rows: Callable that yields rows from a bulk source table.
        link_ids: MusicBrainz link identifiers to inspect.
        decode: Callable that decodes MusicBrainz field values.

    Returns:
        Dictionary mapping link IDs to structured attributes.
    """
    targets = {str(link_id) for link_id in link_ids}

    if not targets:
        return {}

    attribute_types = {
        row[0]: {
            "id": row[4],
            "name": decode(row[5]),
        }
        for row in rows("link_attribute_type")
    }

    attributes = defaultdict(dict)

    for table in (
        "link_attribute",
        "link_attribute_credit",
        "link_attribute_text_value",
    ):
        for row in rows(table):
            link_id, type_id = row[:2]

            if link_id not in targets:
                continue

            definition = attribute_types.get(type_id)

            if definition is None:
                continue

            attribute = attributes[link_id].setdefault(
                type_id,
                {
                    **definition,
                    "credit": None,
                    "value": None,
                },
            )

            if table == "link_attribute_credit":
                attribute["credit"] = decode(row[2])

            elif table == "link_attribute_text_value":
                attribute["value"] = decode(row[2])

    return {
        link_id: sorted(
            values.values(),
            key=lambda item: (item["name"], item["id"]),
        )
        for link_id, values in sorted(attributes.items())
    }

def to_credit_attributes(attributes):
    """Convert shared attributes into the personnel credit format."""
    return {
        "attributes": [
            attribute["name"]
            for attribute in attributes
        ],
        "attribute-ids": {
            attribute["name"]: attribute["id"]
            for attribute in attributes
        },
        "attribute-credits": {
            attribute["name"]: attribute["credit"]
            for attribute in attributes
            if attribute["credit"] is not None
        },
        "attribute-values": {
            attribute["name"]: attribute["value"]
            for attribute in attributes
            if attribute["value"] is not None
        },
    }