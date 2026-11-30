from collections import defaultdict
import csv
from pathlib import Path
from data_pipeline.historical.profile_repository import (
    fetch_dict_rows,
)


DIRECT_HISTORICAL_PROPERTIES = {
    "movement": "documented_movement_association",
    "participant_in": "documented_participation",
    "significant_event": "documented_biographical_event",
    "conflict": "documented_conflict_association",
}

DEFAULT_REVIEW_MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "historical"
    / "statement_reviews.csv"
)

VALID_REVIEW_STATUSES = {
    "verified",
    "questionable",
    "rejected",
}


def load_statement_reviews(path=DEFAULT_REVIEW_MANIFEST):
    """Load independently reviewed historical assertions."""

    reviews = {}

    with Path(path).open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        for row in csv.DictReader(file):

            statement_id = row["wikidata_statement_id"]
            status = row["review_status"]

            if not statement_id:
                raise ValueError("Missing statement identifier.")

            if statement_id in reviews:
                raise ValueError(
                    f"Duplicate statement review: {statement_id}"
                )

            if status not in VALID_REVIEW_STATUSES:
                raise ValueError(
                    f"Invalid review status: {status}"
                )

            if not all(
                row.get(field, "").strip()
                for field in (
                    "context_wikidata_id",
                    "source_name",
                    "source_url",
                    "rationale",
                )
            ):
                raise ValueError(
                    f"Incomplete review: {statement_id}"
                )

            reviews[statement_id] = row

    return reviews

def load_direct_historical_evidence(
    cur,
    approved_only=True,
):
    """Retrieve explicit artist-context historical statements."""

    cur.execute("""
        SELECT
            s.artist_id,
            s.statement_id,
            s.entity_id AS context_entity_id,
            e.wikidata_id AS context_wikidata_id,
            e.label AS context_label,
            r.context_type,
            r.review_status,
            r.rationale AS context_rationale,
            r.source_name AS context_source_name,
            r.source_url AS context_source_url,
            s.property_id,
            s.property_name,
            s.wikidata_statement_id,
            s.statement_rank,
            s.qualifiers,
            s.source_references,
            s.source_name,
            s.source_url
        FROM historical_statements s
        JOIN historical_context_registry r
            ON r.entity_id = s.entity_id
        JOIN historical_entities e
            ON e.entity_id = s.entity_id
        WHERE s.property_name = ANY(%s)
            AND s.statement_rank IN (
                'normal',
                'preferred'
            )
            AND (
                r.review_status = 'approved'
                OR (
                    %s = FALSE
                    AND r.review_status = 'pending'
                )
            )
        ORDER BY
            s.artist_id,
            s.entity_id,
            r.context_type,
            s.statement_id
    """, (
        sorted(DIRECT_HISTORICAL_PROPERTIES),
        approved_only,
    ))

    statements = fetch_dict_rows(cur)
    reviews = load_statement_reviews()

    for statement in statements:

        review = reviews.get(
            statement["wikidata_statement_id"]
        )

        if review is not None:

            if (
                    review["context_wikidata_id"]
                    != statement["context_wikidata_id"]
            ):
                raise ValueError(
                    "Historical review context mismatch."
                )

        statement["independent_review"] = review

    return statements

def classify_direct_reference_quality(references):
    """Classify source provenance without implying verification."""

    source_properties = set()

    for reference in references or []:

        for property_id, snaks in reference.get("snaks", {}).items():

            if any(
                snak.get("snaktype") == "value"
                and snak.get("datavalue") is not None
                for snak in snaks
            ):
                source_properties.add(property_id)

    if source_properties.intersection({"P248", "P854"}):
        return "source_identified"

    if "P143" in source_properties:
        return "import_only"

    if source_properties:
        return "other_reference"

    return "unreferenced"

def build_direct_historical_match(statement):
    """Classify explicit historical evidence without causal inference."""

    relationship_type = DIRECT_HISTORICAL_PROPERTIES.get(
        statement["property_name"]
    )

    if relationship_type is None:
        return None

    if statement["review_status"] != "approved":
        return None

    if statement["statement_rank"] not in {
        "normal",
        "preferred",
    }:
        return None

    has_references = bool(
        statement.get("source_references")
    )

    review = statement.get("independent_review")

    review_status = (
        review["review_status"]
        if review is not None
        else "unreviewed"
    )

    return {
        "artist_id": statement["artist_id"],
        "context_entity_id": statement["context_entity_id"],
        "context_wikidata_id": statement["context_wikidata_id"],
        "context_label": statement["context_label"],
        "context_type": statement["context_type"],
        "relationship_type": relationship_type,
        "evidence_type": "direct_statement",
        "reference_status": (
            "referenced"
            if has_references
            else "unreferenced"
        ),
        "has_source_references": has_references,
        "reference_quality": classify_direct_reference_quality(
            statement.get("source_references")
        ),
        "review_status": review_status,
        "independent_review": review,
        "independently_verified": review_status == "verified",
        "causal_influence_established": False,
        "statement_evidence": statement,
    }


def index_direct_historical_matches(statements):
    """Index approved direct historical evidence by artist."""

    index = defaultdict(list)

    for statement in statements:

        match = build_direct_historical_match(
            statement
        )

        if match is not None:

            index[match["artist_id"]].append(match)

    return dict(index)