/**
 * Artist profile retrieval and discography rendering.
 */

import { fetchJSON } from "./api.js";
import { createArtwork } from "./artwork.js";

// --------------------------------------------------
// ARTIST PROFILES
// --------------------------------------------------

export async function showArtistProfile(
    artistName,
    { onAlbumSelect, onProfileOpen }
) {
    const profileSection = document.getElementById("artist-profile");
    const profileName = document.getElementById("profile-name");
    const profileDetails = document.getElementById("profile-details");
    const profileAlbums = document.getElementById("profile-albums");

    onProfileOpen?.();

    profileSection.hidden = false;
    profileName.textContent = artistName;
    profileDetails.textContent = "Loading artist information...";
    profileAlbums.replaceChildren();

    try {
        const profile = await fetchJSON(
            `/api/artists/${encodeURIComponent(artistName)}/profile`
        );

        profileName.textContent = profile.name;
        profileDetails.replaceChildren();
        const detailLink = document.createElement("a");
        detailLink.href = `/explore/artists/${encodeURIComponent(profile.artist_id)}`;
        detailLink.textContent = "Open full artist page →";
        profileDetails.appendChild(detailLink);

        const details = [
            ["Type", profile.artist_type],
            ["Country", profile.country],
            ["Region", profile.region],
            ["Begin Date", profile.begin_date],
            ["End Date", profile.end_date],
            ["Description", profile.description]
        ];

        details.forEach(([label, value]) => {
            if (!value) return;

            const paragraph = document.createElement("p");
            paragraph.textContent = `${label}: ${value}`;
            profileDetails.appendChild(paragraph);
        });

        profile.albums.forEach(album => {
            const item = document.createElement("li");
            item.className = "album-card";

            const artwork = createArtwork(
                album.cover_art_url,
                album.title
            );

            const content = document.createElement("div");
            content.className = "album-card-content";

            const button = document.createElement("button");
            button.type = "button";
            button.className = "album-link album-card-title";
            button.textContent = album.title;

            button.addEventListener("click", () => {
                onAlbumSelect?.(album.album_id);
            });

            const metadata = document.createElement("p");
            metadata.className = "album-card-metadata";

            metadata.textContent = album.release_date
                ? album.release_date.slice(0, 4)
                : "Release date unknown";

            content.appendChild(button);
            content.appendChild(metadata);

            item.appendChild(artwork);
            item.appendChild(content);

            profileAlbums.appendChild(item);
        });

        if (profile.albums.length === 0) {
            const item = document.createElement("li");
            item.textContent = "No albums currently recorded.";
            profileAlbums.appendChild(item);
        }

    } catch (error) {
        profileDetails.textContent = error.message;
        console.error(error);
    }
}