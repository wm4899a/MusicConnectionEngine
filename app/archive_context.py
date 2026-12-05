"""Deterministic, evidence-based catalog storytelling."""

import re


def release_year(value):
    """Extract a usable year without inventing date precision."""
    match = re.fullmatch(
        r"([0-9]{4})(?:-[0-9]{2}){0,2}",
        str(value or "")
    )

    if match:
        year = int(match.group(1))
        if 1000 <= year <= 2100:
            return year

    return None


def metric(label, value, explanation):
    return {
        "label": label,
        "value": value,
        "explanation": explanation,
    }


def thread(kind, identity, label):
    return {
        "kind": kind,
        "id": identity,
        "label": label,
    }


def names(items, limit=3):
    return list(dict.fromkeys(
        item["name"]
        for item in items
        if item.get("name")
    ))[:limit]


def album_archive(album, audio, instruments, personnel,
                  track_count, release_id, story):
    """Describe available album evidence without causal inference."""

    artists = album.get("artists") or []
    genres = album.get("genres") or []
    instruments = instruments or []
    personnel = personnel or []

    year = (
        release_year(album.get("release_date_raw"))
        or release_year(album.get("release_date"))
    )

    sentences = []
    threads = []

    artist_names = names(artists)

    if artist_names:
        sentences.append(
            "The catalog associates this record with "
            + ", ".join(artist_names) + "."
        )

    if year:
        sentences.append(
            f"Its recorded release year is {year}."
        )

        threads.append(thread(
            "year", year, f"Explore music released in {year}"
        ))

    genre_names = names(genres)

    if genre_names:
        sentences.append(
            "Its stored genre associations include "
            + ", ".join(genre_names) + "."
        )

    instrument_names = names(instruments)

    if instrument_names:
        sentences.append(
            "Documented instrument credits include "
            + ", ".join(instrument_names) + "."
        )

    for genre in genres[:3]:
        if genre.get("genre_id") and genre.get("name"):
            threads.append(thread(
                "genre", genre["genre_id"],
                f"Explore {genre['name']}"
            ))

    for artist in artists[:3]:
        if artist.get("artist_id") and artist.get("name"):
            threads.append(thread(
                "artist", artist["artist_id"],
                f"Discover {artist['name']}"
            ))

    measured = (audio or {}).get("bpm_recordings")
    denominator = (audio or {}).get("total_recordings")

    coverage = "Unavailable"

    if (
        measured is not None
        and denominator
        and 0 <= measured <= denominator
    ):
        coverage = f"{measured / denominator:.0%}"

    metrics = [
        metric(
            "Genre associations", len(genres),
            "Stored catalog tags"
        ),
        metric(
            "Track listing",
            track_count if release_id is not None else "Unavailable",
            "Selected stored release"
        ),
        metric(
            "BPM coverage", coverage,
            "Distinct recordings across stored releases"
        ),
        metric(
            "Credited instruments", len(instruments),
            "Distinct documented instruments"
        ),
        metric(
            "Personnel",
            "100+" if len(personnel) > 100 else len(personnel),
            "Stored artist-role combinations"
        ),
    ]

    return {
        "introduction": " ".join(sentences) or (
            "This record has limited supporting metadata. "
            "Additional musical context may become available "
            "as the archive grows."
        ),
        "article_available": bool(
            (story or {}).get("article_extract")
        ),
        "metrics": metrics,
        "threads": threads,
        "sections": [
            ("record-tracks", "Explore the recordings"),
            ("record-sound", "Inside the sound"),
            ("record-personnel", "People behind the music"),
            ("record-lineage", "Follow the musical lineage"),
            ("sonic-catalog", "Discover connected records"),
        ],
    }


def artist_archive(profile, info):
    """Describe an artist's documented catalog, not their entire career."""

    albums = profile.get("albums") or []
    genres = info.get("genres") or []
    locations = info.get("locations") or []
    summary = info.get("summary") or {}

    unique_albums = {
        album["album_id"]: album
        for album in albums
        if album.get("album_id") is not None
    }

    years = [
        year
        for album in unique_albums.values()
        if (year := release_year(album.get("release_date")))
        is not None
    ]

    sentences = []
    threads = []

    total = len(unique_albums)

    if total:
        sentences.append(
            f"The local archive links this artist to {total:,} "
            f"{'record' if total == 1 else 'records'}."
        )
    else:
        sentences.append(
            "No linked records are currently stored for this artist."
        )

    if years:
        first, last = min(years), max(years)
        span = str(first) if first == last else f"{first}–{last}"

        sentences.append(
            f"The dated portion of this catalog spans {span}."
        )
    else:
        span = "Unavailable"

    genre_names = names(genres)

    if genre_names:
        sentences.append(
            "Genres represented in linked records include "
            + ", ".join(genre_names) + "."
        )

    for genre in genres[:3]:
        if genre.get("genre_id") and genre.get("name"):
            threads.append(thread(
                "genre", genre["genre_id"],
                f"Explore {genre['name']}"
            ))

    seen_areas = set()

    for area in locations:
        area_id = area.get("area_id")

        if not area_id or area_id in seen_areas:
            continue

        if area.get("name"):
            threads.append(thread(
                "area", area_id,
                f"Explore {area['name']}"
            ))
            seen_areas.add(area_id)

        if len(seen_areas) == 3:
            break

    return {
        "introduction": " ".join(sentences),
        "article_available": bool(summary.get("article_extract")),
        "metrics": [
            metric(
                "Linked records", total,
                "Distinct records in the local catalog"
            ),
            metric(
                "Dated records", len(years),
                "Records with a usable stored release date"
            ),
            metric(
                "Catalog period", span,
                "Not necessarily the artist's active years"
            ),
            metric(
                "Genre associations",
                f"{len(genres)}+" if len(genres) == 20 else len(genres),
                "Genres in the retrieved catalog summary"
            ),
            metric(
                "Geographic associations", len(locations),
                "Recorded location and association types"
            ),
        ],
        "threads": threads,
        "sections": [
            ("artist-story", "Biography and geographic evidence"),
            ("artist-discography", "Explore the discography"),
        ],
    }
