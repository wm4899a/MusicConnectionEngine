import csv
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

manifest_path = BASE / "data" / "artists" / "artist_manifest.csv"
approvals_path = BASE / "data" / "artists" / "incoming" / "artist_candidates_approvals.csv"

with manifest_path.open(encoding="utf-8", newline="") as file:
    reader = csv.DictReader(file)
    fieldnames = reader.fieldnames
    manifest = list(reader)

with approvals_path.open(encoding="utf-8", newline="") as file:
    approvals = list(csv.DictReader(file))

existing_ids = {
    row["musicbrainz_id"]
    for row in manifest
    if row["musicbrainz_id"]
}

new_artists = []

for artist in approvals:
    if artist["review_status"] != "approved":
        continue

    mbid = artist["musicbrainz_id"]

    if not mbid or mbid in existing_ids:
        continue

    new_artists.append({
        "original_name": artist["original_name"],
        "musicbrainz_id": mbid,
        "status": "verified",
        "matched_name": artist["matched_name"],
        "review_notes": "Automatically approved using MusicBrainz identity evidence."
    })

    existing_ids.add(mbid)

print(f"Existing manifest artists: {len(manifest)}")
print(f"New approved artists: {len(new_artists)}")
print(f"Projected total: {len(manifest) + len(new_artists)}")

if new_artists:
    backup_path = manifest_path.with_suffix(".csv.bak")
    backup_path.write_bytes(manifest_path.read_bytes())

    temporary_path = manifest_path.with_suffix(".csv.tmp")

    with temporary_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(manifest + new_artists)

    temporary_path.replace(manifest_path)

    print(f"Manifest updated: {manifest_path}")
    print(f"Backup saved: {backup_path}")
else:
    print("No new artists to add.")