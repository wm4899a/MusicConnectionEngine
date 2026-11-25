import csv
from pathlib import Path
import re
import unicodedata
import json
import argparse
from collections import Counter

from data_pipeline.clients.musicbrainz_client import search_artist


MANIFEST_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "artists"
    / "artist_manifest.csv"
)


def read_artist_manifest():
    """Read the curated artist list from CSV."""
    with MANIFEST_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.DictReader(file)
        return list(reader)

def read_artist_candidates(file_path):
    """Read unverified artists from a candidate CSV."""

    path = Path(file_path)

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames or "original_name" not in reader.fieldnames:
            raise ValueError("Candidate CSV must contain 'original_name'.")

        return [
            {
                "original_name": row["original_name"].strip(),
                "matched_name": "",
                "musicbrainz_id": "",
                "status": "pending",
                "review_notes": ""
            }
            for row in reader
            if (row.get("original_name") or "").strip()
        ]

ARTIST_SEARCH_ALIASES = {
    "Cripsy + Co.": ["Crispy & Co."],
    "King Kurtis": ["King Curtis"],
    "Fairuz": ["فيروز"],
    "The Lijadu Sisters": ["Lijadu Sisters"],
    "Ice": ["Ice"],
    "1986 OMEGA TRIBE": ["Omega Tribe", "オメガトライブ"],
    "24 Carat Black": ["24-Carat Black", "The 24-Carat Black"],
}

def find_artist_candidates(artist_name):
    """Search MusicBrainz using original and alternative artist names."""

    search_names = [
        artist_name,
        *ARTIST_SEARCH_ALIASES.get(artist_name, [])
    ]

    candidates = []
    seen_ids = set()
    successful_search = False

    for search_name in dict.fromkeys(search_names):
        response = search_artist(search_name)

        if response is None:
            continue

        successful_search = True

        for artist in response.get("artists", [])[:10]:
            mbid = artist.get("id")

            if not mbid or mbid in seen_ids:
                continue

            seen_ids.add(mbid)

            candidates.append({
                "name": artist.get("name"),
                "musicbrainz_id": mbid,
                "artist_type": artist.get("type"),
                "country": artist.get("country"),
                "score": artist.get("score"),
                "search_name": search_name
            })

    if not successful_search:
        raise RuntimeError(
            f"MusicBrainz searches failed for artist: {artist_name}"
        )

    return candidates

def normalize_artist_name(name):
    """Normalize names for comparison without changing stored names."""

    name = unicodedata.normalize("NFKC", name)
    name = name.casefold().strip()

    name = name.replace("&", " and ")
    name = name.replace("’", "'")

    name = re.sub(r"[^\w\s]", " ", name)
    name = re.sub(r"\s+", " ", name)

    return name.strip()

def classify_artist_candidates(artist_name, candidates):
    """Classify candidates using normalized artist names."""

    if not candidates:
        return "no_match", None

    best = candidates[0]
    normalized_name = normalize_artist_name(artist_name)

    accepted_names = {
        normalize_artist_name(artist_name),
        *(
            normalize_artist_name(alias)
            for alias in ARTIST_SEARCH_ALIASES.get(artist_name, [])
        )
    }

    exact_matches = [
        candidate for candidate in candidates
        if normalize_artist_name(candidate.get("name") or "")
           in accepted_names
    ]

    if len(exact_matches) > 1:
        return "ambiguous", best

    if not exact_matches:
        return "needs_review", best

    match = exact_matches[0]
    score = match.get("score") or 0

    if score == 100:
        return "strong_candidate", match

    return "needs_review", match
from data_pipeline.clients.musicbrainz_client import get_artist_details


def inspect_artist_identity(candidate):
    """Retrieve additional MusicBrainz identity information."""

    if not candidate:
        return None

    details = get_artist_details(candidate["musicbrainz_id"])

    if details is None:
        return None

    return {
        "musicbrainz_id": details.get("id"),
        "name": details.get("name"),
        "artist_type": details.get("type"),
        "country": details.get("country"),
        "begin_date": details.get("life-span", {}).get("begin"),
        "end_date": details.get("life-span", {}).get("end"),
        "disambiguation": details.get("disambiguation")
    }

def inspect_strong_candidates(limit=5, candidate_file=None):
    """Inspect and cache identity details for strong candidates."""

    if candidate_file:
        candidate_path = Path(candidate_file)
        report_path = candidate_path.with_name("artist_candidates_verification.csv")
    else:
        report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    with report_path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        fieldnames = list(reader.fieldnames or [])
        records = list(reader)

    if "identity_details" not in fieldnames:
        fieldnames.append("identity_details")

    inspected = 0

    for record in records:
        if limit is not None and inspected >= limit:
            break

        if record["classification"] != "strong_candidate":
            continue

        # Skip artists whose identity details are already cached.
        if record.get("identity_details", "").strip():
            continue

        print(f"Inspecting: {record['searched_name']}", flush=True)

        candidate = {
            "musicbrainz_id": record["musicbrainz_id"]
        }

        details = inspect_artist_identity(candidate)

        if details is None:
            print("  Details unavailable. Will retry later.")
            continue

        # Save the identity information as JSON.
        record["identity_details"] = json.dumps(
            details, ensure_ascii=False
        )

        # Atomically replace the report after each successful lookup.
        temporary_path = report_path.with_suffix(".tmp")

        with temporary_path.open(
            "w", encoding="utf-8", newline=""
        ) as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)

        temporary_path.replace(report_path)

        inspected += 1
        print("  Identity details saved.")

    print(f"\nNew identities inspected: {inspected}")

def preview_pending_artists(limit=5):
    """Search and classify unresolved artists without modifying the CSV."""

    artists = read_artist_manifest()
    processed = 0

    for artist in artists:
        if processed >= limit:
            break

        if artist["musicbrainz_id"].strip():
            continue

        name = (
            artist["matched_name"].strip()
            or artist["original_name"].strip()
        )

        if not name:
            continue

        candidates = find_artist_candidates(name)

        classification, best_match = classify_artist_candidates(
            name, candidates
        )

        print(f"\nArtist: {name}")
        print(f"Classification: {classification}")

        if best_match:
            print(f"Best match: {best_match['name']}")
            print(f"Country: {best_match['country']}")
            print(f"Score: {best_match['score']}")
            print(f"MBID: {best_match['musicbrainz_id']}")
        else:
            print("No matching candidate found.")

        processed += 1

def generate_verification_report(limit=None, candidate_file=None):
    """Update the persistent verification report without duplicates."""

    if candidate_file:
        candidate_path = Path(candidate_file)
        report_path = candidate_path.with_name("artist_candidates_verification.csv")
    else:
        report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    fieldnames = [
        "original_name",
        "searched_name",
        "classification",
        "candidate_name",
        "musicbrainz_id",
        "country",
        "score",
        "review_status",
        "all_candidates",
        "identity_details"
    ]

    # Load existing report records, keyed by original artist name.
    records = {}

    if report_path.exists():
        with report_path.open("r", encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                records[row["original_name"]] = row

    artists = (
        read_artist_candidates(candidate_file)
        if candidate_file
        else read_artist_manifest()
    )
    processed = 0

    def save_report():
        """Write the current records using an atomic file replacement."""
        temporary_path = report_path.with_suffix(".tmp")

        with temporary_path.open(
            "w", encoding="utf-8", newline=""
        ) as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()

            for row in records.values():
                writer.writerow({
                    field: row.get(field, "")
                    for field in fieldnames
                })

        temporary_path.replace(report_path)

    for artist in artists:
        if artist["musicbrainz_id"].strip():
            continue

        original_name = artist["original_name"]
        searched_name = (
            artist["matched_name"].strip()
            or original_name.strip()
        )

        if not searched_name:
            continue

        existing = records.get(original_name)

        if existing:
            unchanged = existing.get("searched_name") == searched_name
            classification = existing.get("classification")

            completed = classification != "api_error"

            if unchanged and completed:
                continue

        if limit is not None and processed >= limit:
            break

        print(f"Searching: {searched_name}", flush=True)

        try:
            candidates = find_artist_candidates(searched_name)
            classification, match = classify_artist_candidates(
                searched_name, candidates
            )

        except RuntimeError as error:
            print(f"Lookup failed: {error}")
            candidates = []
            classification = "api_error"
            match = None

        # Only preserve a review decision when the candidate
        # and searched name have not changed.
        preserve_review = (
            existing is not None
            and existing.get("searched_name") == searched_name
            and existing.get("musicbrainz_id")
            == (match["musicbrainz_id"] if match else "")
        )

        review_status = (
            existing.get("review_status", "pending")
            if preserve_review
            else "pending"
        )

        records[original_name] = {
            "original_name": original_name,
            "searched_name": searched_name,
            "classification": classification,
            "candidate_name": match["name"] if match else "",
            "musicbrainz_id": match["musicbrainz_id"] if match else "",
            "country": match["country"] if match else "",
            "score": match["score"] if match else "",
            "review_status": review_status,
            "all_candidates": json.dumps(
                candidates, ensure_ascii=False
            ),
            "identity_details": (
                existing.get("identity_details", "")
                if preserve_review
                else ""
            )
        }

        save_report()
        processed += 1

    save_report()

    print(f"\nReport updated: {report_path}")
    print(f"Artists searched: {processed}")
    print(f"Total report records: {len(records)}")

    return report_path

def show_verification_summary():
    """Display the current artist verification progress."""

    report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    if not report_path.exists():
        print("No verification report found.")
        return

    with report_path.open("r", encoding="utf-8", newline="") as file:
        records = list(csv.DictReader(file))

    classifications = Counter(
        row["classification"] for row in records
    )

    cached = sum(
        bool(row.get("identity_details", "").strip())
        for row in records
    )

    print("\nMusicConnectionEngine Verification Summary")
    print("-" * 45)
    print(f"Artists in report: {len(records)}")

    for classification, count in classifications.most_common():
        print(f"{classification}: {count}")

    print(f"\nCached identities: {cached}")

def show_limited_identity_evidence():
    """List strong candidates with limited identity metadata."""

    report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    with report_path.open("r", encoding="utf-8", newline="") as file:
        records = list(csv.DictReader(file))

    print("\nArtists requiring additional identity evidence:")
    found = 0

    for record in records:
        if record["classification"] != "strong_candidate":
            continue

        raw = record.get("identity_details", "").strip()
        if not raw:
            continue

        details = json.loads(raw)

        if not any([
            details.get("country"),
            details.get("begin_date"),
            details.get("disambiguation")
        ]):
            print(f"  {record['searched_name']}")
            found += 1

    print(f"\nTotal: {found}")

def preview_approval_candidates():
    """Preview strong candidates with supporting identity metadata."""

    report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    with report_path.open("r", encoding="utf-8", newline="") as file:
        records = list(csv.DictReader(file))

    eligible = []

    for record in records:
        if record["classification"] != "strong_candidate":
            continue

        raw = record.get("identity_details", "").strip()
        if not raw:
            continue

        details = json.loads(raw)

        if details.get("musicbrainz_id") != record["musicbrainz_id"]:
            continue

        if normalize_artist_name(details.get("name") or "") != (
            normalize_artist_name(record["searched_name"])
        ):
            continue

        if not any([
            details.get("country"),
            details.get("begin_date"),
            details.get("disambiguation")
        ]):
            continue

        eligible.append(record["searched_name"])

    print("\nPreliminary approval candidates:")
    for name in eligible:
        print(f"  {name}")

    print(f"\nTotal eligible: {len(eligible)}")

def export_approval_candidates(candidate_file=None):
    """Export preliminary candidates for review without approving them."""

    if candidate_file:
        candidate_path = Path(candidate_file)
        report_path = candidate_path.with_name("artist_candidates_verification.csv")
        output_path = candidate_path.with_name("artist_candidates_approvals.csv")
    else:
        report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"
        output_path = MANIFEST_PATH.parent / "artist_approval_candidates.csv"

    with report_path.open("r", encoding="utf-8", newline="") as file:
        records = list(csv.DictReader(file))

    approved_for_review = []

    for record in records:
        if record["classification"] != "strong_candidate":
            continue

        raw = record.get("identity_details", "").strip()
        if not raw:
            continue

        details = json.loads(raw)

        if details.get("musicbrainz_id") != record["musicbrainz_id"]:
            continue

        if normalize_artist_name(details.get("name") or "") != (
            normalize_artist_name(record["searched_name"])
        ):
            continue

        if not any([
            details.get("country"),
            details.get("begin_date"),
            details.get("disambiguation")
        ]):
            continue

        approved_for_review.append({
            "original_name": record["original_name"],
            "matched_name": details["name"],
            "musicbrainz_id": details["musicbrainz_id"],
            "country": details.get("country") or "",
            "artist_type": details.get("artist_type") or "",
            "review_status": "pending"
        })

    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "original_name",
                "matched_name",
                "musicbrainz_id",
                "country",
                "artist_type",
                "review_status"
            ]
        )
        writer.writeheader()
        writer.writerows(approved_for_review)

    print(f"Approval candidates exported: {len(approved_for_review)}")
    print(f"File: {output_path}")

def auto_approve_candidates(preview=True):
    """Approve pending candidates that pass stored identity checks."""

    approval_path = MANIFEST_PATH.parent / "artist_approval_candidates.csv"
    report_path = MANIFEST_PATH.parent / "artist_verification_report.csv"

    with approval_path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames
        approvals = list(reader)

    with report_path.open("r", encoding="utf-8", newline="") as file:
        reports = {
            row["original_name"]: row
            for row in csv.DictReader(file)
        }

    with MANIFEST_PATH.open("r", encoding="utf-8", newline="") as file:
        manifest = list(csv.DictReader(file))

    manifest_ids = {
        row["musicbrainz_id"].strip()
        for row in manifest
        if row["musicbrainz_id"].strip()
    }

    eligible = []
    seen_ids = set()

    for row in approvals:
        if row["review_status"].strip().lower() != "pending":
            continue

        mbid = row["musicbrainz_id"].strip()
        report = reports.get(row["original_name"])

        if not report or report.get("classification") != "strong_candidate":
            continue

        if report.get("musicbrainz_id", "").strip() != mbid:
            continue

        try:
            details = json.loads(report.get("identity_details") or "{}")
        except json.JSONDecodeError:
            continue

        if details.get("musicbrainz_id") != mbid:
            continue

        if normalize_artist_name(details.get("name") or "") != (
            normalize_artist_name(row["original_name"])
        ):
            continue

        if not any([
            details.get("country"),
            details.get("begin_date"),
            details.get("disambiguation")
        ]):
            continue

        if mbid in manifest_ids or mbid in seen_ids:
            continue

        eligible.append(row)
        seen_ids.add(mbid)

    print("\nAutomatic Approval Candidates")
    print("-" * 50)

    for row in eligible:
        print(f"{row['original_name']} -> {row['matched_name']}")

    print(f"\nEligible for automatic approval: {len(eligible)}")

    if preview:
        print("Preview only. No files changed.")
        return

    for row in eligible:
        row["review_status"] = "approved"

    if eligible:
        temporary_path = approval_path.with_suffix(".tmp")

        with temporary_path.open(
            "w", encoding="utf-8", newline=""
        ) as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(approvals)

        temporary_path.replace(approval_path)

    print(f"Automatically approved: {len(eligible)}")
    print("Run --apply-approvals to update the artist manifest.")

def approve_candidate_batch(candidate_file):
    """Approve candidates whose saved identity evidence passes validation."""

    candidate_path = Path(candidate_file)
    approval_path = candidate_path.with_name("artist_candidates_approvals.csv")
    report_path = candidate_path.with_name("artist_candidates_verification.csv")

    with report_path.open("r", encoding="utf-8", newline="") as file:
        reports = {
            row["original_name"]: row
            for row in csv.DictReader(file)
        }

    with approval_path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames
        approvals = list(reader)

    eligible = 0

    for row in approvals:
        report = reports.get(row["original_name"])

        if not report or report["classification"] != "strong_candidate":
            continue

        details = json.loads(report.get("identity_details") or "{}")

        valid = (
            row["review_status"] == "pending"
            and details.get("musicbrainz_id") == row["musicbrainz_id"]
            and normalize_artist_name(details.get("name") or "")
            == normalize_artist_name(row["matched_name"])
            and any([
                details.get("country"),
                details.get("begin_date"),
                details.get("disambiguation")
            ])
        )

        if valid:
            row["review_status"] = "approved"
            eligible += 1

    temporary_path = approval_path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(approvals)

    temporary_path.replace(approval_path)

    print(f"Newly approved artists: {eligible}")
    print(f"Approval file updated: {approval_path}")

def apply_approved_artists():
    """Transfer approved MusicBrainz IDs into the artist manifest."""

    approval_path = MANIFEST_PATH.parent / "artist_approval_candidates.csv"

    with approval_path.open("r", encoding="utf-8", newline="") as file:
        approvals = list(csv.DictReader(file))

    approved = {
        row["original_name"]: row
        for row in approvals
        if row["review_status"].strip().lower() == "approved"
    }

    with MANIFEST_PATH.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames
        artists = list(reader)

    updated = 0

    for artist in artists:
        approval = approved.get(artist["original_name"])

        if not approval:
            continue

        # Never overwrite an existing MusicBrainz ID.
        if artist["musicbrainz_id"].strip():
            if artist["musicbrainz_id"].strip() != approval["musicbrainz_id"].strip():
                raise ValueError(
                    f"Conflicting MusicBrainz ID for {artist['original_name']}"
                )
            continue

        artist["musicbrainz_id"] = approval["musicbrainz_id"]
        artist["matched_name"] = approval["matched_name"]
        artist["status"] = "verified"
        artist["review_notes"] = (
            "Approved through MusicBrainz verification workflow."
        )

        updated += 1

    print(f"Approved records available: {len(approved)}")
    print(f"Manifest records to update: {updated}")

    if updated == 0:
        return

    temporary_path = MANIFEST_PATH.with_suffix(".tmp")

    with temporary_path.open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(artists)

    temporary_path.replace(MANIFEST_PATH)

    print("Artist manifest updated successfully.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MusicConnectionEngine artist verification"
    )

    parser.add_argument(
        "--report",
        action="store_true",
        help="Update the artist verification report"
    )

    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Inspect uncached strong artist candidates"
    )

    parser.add_argument(
        "--summary",
        action="store_true",
        help="Display artist verification progress"
    )

    parser.add_argument(
        "--limited",
        action="store_true",
        help="Show candidates with limited identity evidence"
    )

    parser.add_argument(
        "--approval-preview",
        action="store_true",
        help="Preview artist candidates eligible for approval"
    )

    parser.add_argument(
        "--export-approvals",
        action="store_true",
        help="Export preliminary artist matches for review"
    )

    parser.add_argument(
        "--apply-approvals",
        action="store_true",
        help="Transfer approved artist IDs into the manifest"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of artists to process"
    )

    parser.add_argument(
        "--auto-approve-preview",
        action="store_true",
        help="Preview pending artists eligible for automatic approval"
    )

    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Automatically approve high-confidence pending artists"
    )

    parser.add_argument(
        "--candidate-file",
        type=str,
        default=None,
        help="Optional CSV of unverified artist candidates"
    )

    args = parser.parse_args()

    if args.report:
        generate_verification_report(
            limit=args.limit,
            candidate_file=args.candidate_file
        )
    elif args.inspect:
        inspect_strong_candidates(
            limit=args.limit,
            candidate_file=args.candidate_file
        )
    elif args.summary:
        show_verification_summary()
    elif args.limited:
        show_limited_identity_evidence()
    elif args.approval_preview:
        preview_approval_candidates()
    elif args.export_approvals:
        export_approval_candidates(candidate_file=args.candidate_file)
    elif args.apply_approvals:
        apply_approved_artists()
    elif args.auto_approve_preview:
        auto_approve_candidates(preview=True)
    elif args.auto_approve:
        auto_approve_candidates(preview=False)
    else:
        parser.print_help()