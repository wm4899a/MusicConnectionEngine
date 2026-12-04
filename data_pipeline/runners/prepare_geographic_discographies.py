"""Prepare additional releases for geographically targeted artists."""

from collections import Counter, defaultdict
from pathlib import Path

from data_pipeline.runners.import_bulk_discographies import (
    ROOT, rows, decode,
)

from data_pipeline.runners.import_historical_expansion import (
    read_jsonl, qualifying_release,
)

from data_pipeline.runners.prepare_historical_expansion import (
    valid_date, special_identity, write_jsonl,
)


FOLDER = Path.home() / "mce_datasets/geographic_discographies"


def main():
    assert (ROOT / "SCHEMA_SEQUENCE").read_text().strip() == "31"
    snapshot = (ROOT / "TIMESTAMP").read_text().strip()

    selections = read_jsonl(
        FOLDER / "balanced_artist_selections.jsonl"
    )

    wanted = defaultdict(list)

    for row in selections:
        wanted[row["source_group_id"]].append(row)

    types = {
        r[0]: decode(r[1])
        for r in rows("release_group_primary_type")
    }

    groups = {
        r[0]: {
            "musicbrainz_id": r[1],
            "title": decode(r[2]),
            "source_group_id": r[0],
            "source_artist_credit_id": r[3],
            "primary_type": types.get(r[4]),
            "secondary_types": [],
            "snapshot": snapshot,
        }
        for r in rows("release_group")
        if r[0] in wanted
    }

    assert set(groups) == set(wanted)

    credit_ids = {
        g["source_artist_credit_id"]
        for g in groups.values()
    }

    credits = defaultdict(list)
    required = set()

    for r in rows("artist_credit_name"):
        if r[0] not in credit_ids:
            continue

        credits[r[0]].append({
            "position": int(r[1]),
            "source_artist_id": r[2],
            "credited_as": decode(r[3]),
        })

        required.add(r[2])

    artist_types = {
        r[0]: decode(r[1]) for r in rows("artist_type")
    }

    countries = {
        r[0]: decode(r[1]) for r in rows("iso_3166_1")
    }

    areas = {
        r[0]: {"id": r[1], "name": decode(r[2])}
        for r in rows("area")
    }

    artists = {}

    for r in rows("artist"):
        if r[0] not in required:
            continue

        artists[r[0]] = {
            "id": r[1],
            "name": decode(r[2]),
            "sort-name": decode(r[3]),
            "type": artist_types.get(r[10]),
            "country": countries.get(r[11]),
            "area": areas.get(r[11]),
            "begin-area": areas.get(r[17]),
            "end-area": areas.get(r[18]),
            "disambiguation": decode(r[13]),
            "life-span": {
                "begin": valid_date(r[4:7]),
                "end": valid_date(r[7:10]),
                "ended": r[16] == "t",
            },
            "_snapshot_timestamp": snapshot,
            "_source": "MusicBrainz bulk export",
        }

    secondary = {
        r[0]: decode(r[1])
        for r in rows("release_group_secondary_type")
    }

    for r in rows("release_group_secondary_type_join"):
        if r[0] in groups:
            groups[r[0]]["secondary_types"].append(
                secondary[r[1]]
            )

    statuses = {
        r[0]: decode(r[1])
        for r in rows("release_status")
    }

    wanted_editions = {
        r["official_release_mbid"]: r["source_group_id"]
        for r in selections
    }

    editions = {}

    for r in rows("release"):
        if r[1] not in wanted_editions:
            continue

        assert r[4] == wanted_editions[r[1]]
        assert statuses.get(r[5]) == "Official"

        editions[r[0]] = r[1]

    dates = defaultdict(set)

    def register(rid, parts):
        if rid in editions:
            value = valid_date(parts)

            if value:
                dates[editions[rid]].add(value)

    for r in rows("release_country"):
        register(r[0], r[2:5])

    for r in rows("release_unknown_country"):
        register(r[0], r[1:4])

    prepared = []
    deferred = []
    used = {}

    for gid, group in groups.items():
        records = wanted[gid]
        resolved = []
        reason = None

        for record in records:
            assert record["release_group_mbid"] == group["musicbrainz_id"]
            assert record["source_artist_credit_id"] == group["source_artist_credit_id"]

            raw = artists.get(record["source_artist_id"])

            assert raw is not None
            assert raw["id"] == record["musicbrainz_id"]
            assert raw["country"] == record["country"]

        if not qualifying_release(group):
            reason = "unqualified_release"

        for credit in sorted(
            credits[group["source_artist_credit_id"]],
            key=lambda c: c["position"]
        ):
            raw = artists.get(credit["source_artist_id"])

            if raw is None:
                reason = "unresolved_artist"
                break

            if special_identity({
                "musicbrainz_id": raw["id"],
                "name": raw["name"],
            }):
                reason = "special_artist_identity"
                break

            resolved.append({
                **credit,
                "musicbrainz_id": raw["id"],
                "name": raw["name"],
            })

        selected = {
            r["musicbrainz_id"] for r in records
        }

        credited = {
            c["musicbrainz_id"] for c in resolved
        }

        if not selected <= credited:
            reason = reason or "missing_selected_artist"

        evidence = {
            (r["year"], r["official_release_mbid"])
            for r in records
        }

        if len(evidence) != 1:
            reason = "conflicting_edition_evidence"

        year, edition = min(evidence)

        valid = [
            d for d in dates[edition]
            if int(d[:4]) == year
        ]

        if not valid:
            reason = reason or "invalid_release_date"

        if reason:
            deferred.append({
                **group,
                "deferred_reason": reason,
                "selections": records,
            })
            continue

        group.update({
            "artist_credits": resolved,
            "official_release_mbid": edition,
            "official_release_date_raw": min(valid),
            "review_category": "official_edition",
            "selection_basis": "country_decade_balancing",
            "expansion_stage": "targeted_discographies",
            "selected_artist_mbids": sorted(selected),
            "secondary_types": sorted(set(
                group["secondary_types"]
            )),
        })

        prepared.append(group)

        for credit in resolved:
            raw = artists[credit["source_artist_id"]]
            used[raw["id"]] = raw

    assert len(prepared) + len(deferred) == len(groups)

    write_jsonl(FOLDER / "prepared_releases.jsonl", prepared)
    write_jsonl(FOLDER / "prepared_artists.jsonl", used.values())
    write_jsonl(FOLDER / "deferred_releases.jsonl", deferred)

    print("\nDISCOGRAPHY PREPARATION SUMMARY")
    print("=" * 65)
    print(f"Prepared releases: {len(prepared):,}")
    print(f"Required artists:  {len(used):,}")
    print(f"Deferred releases: {len(deferred):,}")

    for reason, count in Counter(
        r["deferred_reason"] for r in deferred
    ).most_common():
        print(f"{reason:<35} {count:>8,}")

    print("DATABASE MODIFICATIONS: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()
