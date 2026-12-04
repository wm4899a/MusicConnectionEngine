"""Prepare historical release records from MusicBrainz schema 31."""

import json

from collections import Counter, defaultdict
from pathlib import Path

from app.posthumous_releases import date_bounds

from data_pipeline.runners.import_bulk_discographies import (
    ROOT,
    rows,
    decode,
    date_value,
)


FOLDER = Path.home() / "mce_datasets/historical_expansion"

VARIOUS_ARTISTS = "89ad4ac3-39f7-470e-963a-56509c546377"


def valid_date(parts):
    try:
        value = date_value(*parts)
        return value if date_bounds(value) else None
    except (ValueError, TypeError):
        return None


def special_identity(artist):
    name = artist["name"]

    return (
        artist["musicbrainz_id"] == VARIOUS_ARTISTS
        or (name.startswith("[") and name.endswith("]"))
    )


def write_jsonl(path, records):
    temporary = path.with_suffix(".tmp")

    with temporary.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    temporary.replace(path)


def main():
    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported snapshot schema")

    snapshot = (ROOT / "TIMESTAMP").read_text().strip()

    with (FOLDER / "resolved_release_candidates.jsonl").open(
        encoding="utf-8"
    ) as file:
        candidates = [json.loads(line) for line in file]

    eligible = []
    deferred = []

    for candidate in candidates:
        if candidate["snapshot"] != snapshot:
            raise RuntimeError("Candidate snapshot mismatch")

        reason = None

        if candidate["review_category"] != "official_edition":
            reason = "edition_review_required"

        elif candidate["artist_resolution"] == "unresolved_credits":
            reason = "unresolved_credits"

        elif any(
            special_identity(artist)
            for artist in candidate["artist_credits"]
        ):
            reason = "special_artist_identity"

        if reason:
            deferred.append({
                **candidate,
                "deferred_reason": reason,
            })
        else:
            eligible.append(candidate)

    required = {
        artist["source_artist_id"]
        for release in eligible
        for artist in release["artist_credits"]
    }

    artist_types = {
        row[0]: decode(row[1])
        for row in rows("artist_type")
    }

    countries = {
        row[0]: decode(row[1])
        for row in rows("iso_3166_1")
    }

    areas = {
        row[0]: {
            "id": row[1],
            "name": decode(row[2]),
        }
        for row in rows("area")
    }

    metadata = {}

    for row in rows("artist"):
        if row[0] not in required:
            continue

        if len(row) != 19:
            raise RuntimeError("Unexpected artist column count")

        metadata[row[0]] = {
            "id": row[1],
            "name": decode(row[2]),
            "sort-name": decode(row[3]),
            "type": artist_types.get(row[10]),
            "country": countries.get(row[11]),
            "area": areas.get(row[11]),
            "begin-area": areas.get(row[17]),
            "end-area": areas.get(row[18]),
            "disambiguation": decode(row[13]),
            "life-span": {
                "begin": valid_date(row[4:7]),
                "end": valid_date(row[7:10]),
                "ended": row[16] == "t",
            },
            "_snapshot_timestamp": snapshot,
            "_source": "MusicBrainz bulk export",
        }

    if required != metadata.keys():
        raise RuntimeError("Incomplete artist metadata")

    secondary_types = {
        row[0]: decode(row[1])
        for row in rows("release_group_secondary_type")
    }

    group_ids = {
        item["source_group_id"]
        for item in eligible
    }

    secondary = defaultdict(set)

    for row in rows("release_group_secondary_type_join"):
        if row[0] in group_ids:
            secondary[row[0]].add(secondary_types[row[1]])

    # Resolve the official edition selected by the previous audit.
    editions = {
        item["official_release_mbid"]: item
        for item in eligible
    }

    statuses = {
        row[0]: decode(row[1])
        for row in rows("release_status")
    }

    edition_ids = {}

    for row in rows("release"):
        candidate = editions.get(row[1])

        if candidate is None:
            continue

        if (
            row[4] != candidate["source_group_id"]
            or statuses.get(row[5]) != "Official"
        ):
            raise RuntimeError("Official edition mismatch")

        edition_ids[row[0]] = candidate["musicbrainz_id"]

    dates = defaultdict(set)

    def register_date(release_id, parts):
        group_id = edition_ids.get(release_id)

        if group_id is None:
            return

        value = valid_date(parts)

        if value:
            dates[group_id].add(value)

    for row in rows("release_country"):
        register_date(row[0], row[2:5])

    for row in rows("release_unknown_country"):
        register_date(row[0], row[1:4])

    prepared = []
    used_artists = {}
    periods = Counter()
    formats = Counter()
    classifications = Counter()

    for candidate in eligible:
        mid = candidate["musicbrainz_id"]
        year = candidate["earliest_official_year"]

        matching_dates = [
            value for value in dates[mid]
            if int(value[:4]) == year
        ]

        if not matching_dates:
            deferred.append({
                **candidate,
                "deferred_reason": "missing_valid_official_date",
            })
            continue

        release_date = min(matching_dates)

        for credit in candidate["artist_credits"]:
            artist = metadata[credit["source_artist_id"]]

            if artist["id"] != credit["musicbrainz_id"]:
                raise RuntimeError("Artist identity mismatch")

            if artist["name"] != credit["name"]:
                raise RuntimeError("Artist name mismatch")

            used_artists[artist["id"]] = artist

        kinds = sorted(
            secondary[candidate["source_group_id"]]
        )

        candidate["official_release_date_raw"] = release_date
        candidate["secondary_types"] = kinds

        prepared.append(candidate)

        period = (
            "1950-1954"
            if year >= 1950
            else f"{year // 10 * 10}s"
        )

        periods[period] += 1
        formats[candidate["primary_type"] or "Unclassified"] += 1
        classifications.update(kinds)

    assert len(prepared) + len(deferred) == len(candidates)

    write_jsonl(
        FOLDER / "prepared_releases.jsonl",
        prepared,
    )

    write_jsonl(
        FOLDER / "prepared_artists.jsonl",
        used_artists.values(),
    )

    write_jsonl(
        FOLDER / "deferred_releases.jsonl",
        deferred,
    )

    print("\nHISTORICAL IMPORT PREPARATION")
    print("=" * 70)
    print(f"Prepared releases: {len(prepared):,}")
    print(f"Required artists:  {len(used_artists):,}")
    print(f"Deferred releases: {len(deferred):,}")

    print("\nDEFERRED REASONS")

    for reason, count in Counter(
        r["deferred_reason"] for r in deferred
    ).most_common():
        print(f"{reason:<35} {count:>10,}")

    print("\nHISTORICAL PERIODS")

    for period, count in sorted(periods.items()):
        print(f"{period:<35} {count:>10,}")

    print("\nRELEASE FORMATS")

    for kind, count in formats.most_common():
        print(f"{kind:<35} {count:>10,}")

    print("\nSECONDARY CLASSIFICATIONS")

    for kind, count in classifications.most_common():
        print(f"{kind:<35} {count:>10,}")

    geography = Counter(
        artist["country"] or "Unknown"
        for artist in used_artists.values()
    )

    unknown = geography["Unknown"]
    total = len(used_artists)

    print("\nARTIST GEOGRAPHICAL COVERAGE")
    print("=" * 70)
    print(f"Known country: {total - unknown:,}")
    print(f"Unknown country: {unknown:,}")
    print(f"Country codes: {len(set(geography) - {'Unknown'}):,}")

    if total:
        print(f"Coverage: {100 * (total - unknown) / total:.2f}%")

    for country, count in geography.most_common(30):
        print(f"{country:<35} {count:>10,}")

    print("\nARTIST METADATA COVERAGE")

    for field in ("type", "sort-name", "area", "begin-area", "end-area"):
        count = sum(
            bool(artist[field])
            for artist in used_artists.values()
        )
        print(f"{field:<35} {count:>10,}")

    for field in ("begin", "end"):
        count = sum(
            bool(artist["life-span"][field])
            for artist in used_artists.values()
        )
        print(f"{field + ' date':<35} {count:>10,}")

    print(f"\nOUTPUT: {FOLDER}")
    print("DATABASE MODIFICATIONS: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()
