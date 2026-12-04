/**
 * Album detail retrieval, rendering, and request management.
 */

import { fetchJSON } from "./api.js";
import { loadAlbumRecommendations } from "./recommendations.js";

// --------------------------------------------------
// ALBUM DETAILS
// --------------------------------------------------

let activeAlbumRequest = 0;

export async function showAlbumDetails(albumId) {
    const requestId = ++activeAlbumRequest;

    const recommendationStatus = document.getElementById(
        "recommendation-status"
    );

    const recommendationResults = document.getElementById(
        "recommendation-results"
    );

    recommendationStatus.textContent = "Loading recommendations...";
    recommendationResults.replaceChildren();
    const albumSection = document.getElementById("album-details");
    const albumTitle = document.getElementById("album-title");
    const albumMetadata = document.getElementById("album-metadata");
    const albumArtists = document.getElementById("album-artists");
    const albumGenres = document.getElementById("album-genres");
        const albumCover = document.getElementById("album-cover");
    const coverPlaceholder = document.getElementById(
        "album-cover-placeholder"
    );
    const artworkSource = document.getElementById(
        "album-artwork-source"
    );

    albumCover.onload = null;
    albumCover.onerror = null;
    albumCover.hidden = true;
    albumCover.removeAttribute("src");

    coverPlaceholder.hidden = false;
    coverPlaceholder.textContent = "Loading artwork...";

    artworkSource.hidden = true;
    artworkSource.removeAttribute("href");

    albumSection.hidden = false;
    albumTitle.textContent = "Loading album...";
    albumMetadata.replaceChildren();
    albumArtists.replaceChildren();
    albumGenres.replaceChildren();

    try {
        const album = await fetchJSON(`/api/albums/${albumId}`);

        if (requestId !== activeAlbumRequest) return;

        loadAlbumRecommendations(albumId, {
            isCurrentRequest: () => requestId === activeAlbumRequest,
            onAlbumSelect: showAlbumDetails
        });

        albumTitle.textContent = album.title;

                if (album.cover_art_url) {
            albumCover.alt = `Cover artwork for ${album.title}`;

            albumCover.onload = () => {
                if (requestId !== activeAlbumRequest) return;

                albumCover.hidden = false;
                coverPlaceholder.hidden = true;
                artworkSource.hidden = false;
            };

            albumCover.onerror = () => {
                if (requestId !== activeAlbumRequest) return;

                albumCover.hidden = true;
                coverPlaceholder.hidden = false;
                coverPlaceholder.textContent = "Artwork unavailable";
                artworkSource.hidden = true;
            };

            artworkSource.href =
                `https://musicbrainz.org/release-group/` +
                `${album.musicbrainz_id}/cover-art`;

            albumCover.src = album.cover_art_url;

        } else {
            coverPlaceholder.textContent = "Artwork unavailable";
        }

        const details = [
            ["Release Date", album.release_date],
            ["Release Type", album.primary_type],
            ["Country", album.country],
            ["City or Scene", album.city_or_scene],
            ["Sonic Description", album.sonic_description],
            ["Notes", album.notes]
        ];

        details.forEach(([label, value]) => {
            if (!value) return;

            const paragraph = document.createElement("p");
            paragraph.textContent = `${label}: ${value}`;
            albumMetadata.appendChild(paragraph);
        });

        album.artists.forEach(artist => {
            const item = document.createElement("li");
            item.textContent = artist.name;
            albumArtists.appendChild(item);
        });

        album.genres.forEach(genre => {
            const item = document.createElement("li");
            item.textContent = genre.name;
            albumGenres.appendChild(item);
        });

        if (album.genres.length === 0) {
            const item = document.createElement("li");
            item.textContent = "No genres currently recorded.";
            albumGenres.appendChild(item);
        }

    } catch (error) {
        if (requestId !== activeAlbumRequest) return;

        coverPlaceholder.textContent = "Artwork unavailable";
        albumTitle.textContent = "Unable to load album";
        albumMetadata.textContent = error.message;
        recommendationStatus.textContent =
            "Recommendations are unavailable.";

        console.error(error);
    }
}

export function closeAlbumDetails() {
    activeAlbumRequest++;
    document.getElementById("album-details").hidden = true;
}