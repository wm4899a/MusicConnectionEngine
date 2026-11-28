/**
 * Music Connection Engine application entry point.
 * Coordinates navigation, explorer modules, and user interactions.
 */

import { setMode, getCurrentMode } from "./navigation.js";
import { showArtistProfile } from "./artists.js";
import { showAlbumDetails, closeAlbumDetails } from "./albums.js";
import { drawGeographyMap } from "./geography.js";
import { initializeHistory } from "./history.js";

import {
    showArtistNetwork,
    showConnectionPath,
    invalidateNetworkRequest
} from "./network.js";

const graphContainer = d3.select("#graph");
const statusText = d3.select("#status");
const relationshipText = d3.select("#relationship-text");

const artistInput = document.getElementById("artist-search");

// --------------------------------------------------
// ARTIST SELECTION
// --------------------------------------------------

function selectArtist(artistName) {
    return showArtistProfile(artistName, {
        onAlbumSelect: showAlbumDetails,
        onProfileOpen: closeAlbumDetails
    });
}

function closeArtistProfile() {
    document.getElementById("artist-profile").hidden = true;
    closeAlbumDetails();
}

// --------------------------------------------------
// EXPLORER NAVIGATION
// --------------------------------------------------

function navigateTo(mode) {
    invalidateNetworkRequest();
    closeArtistProfile();
    setMode(mode);

    switch (mode) {
        case "network": {
            const artistName = artistInput.value.trim();

            if (artistName) {
                showArtistNetwork(artistName, selectArtist);
            }

            break;
        }

        case "path":
            graphContainer.selectAll("*").remove();

            document.getElementById("graph-title").textContent =
                "Find a Connection";

            statusText.text(
                "Enter two artists and select Find Connection."
            );

            relationshipText.text(
                "The shortest documented path will appear here."
            );

            break;

        case "geography":
            statusText.text("Viewing Musical Geography.");

            drawGeographyMap(artistName => {
                artistInput.value = artistName;
                navigateTo("network");
            }).catch(error => {
                console.error("Map rendering error:", error);

                if (getCurrentMode() === "geography") {
                    statusText.text(
                        "Unable to display Musical Geography."
                    );
                }
            });

            break;

        case "history":
            statusText.text("Viewing Historical Explorer.");
            break;
    }
}

// --------------------------------------------------
// APPLICATION INITIALIZATION
// --------------------------------------------------

function initializeApplication() {
    const modes = [
        "network",
        "path",
        "geography",
        "history"
    ];

    for (const mode of modes) {
        document
            .getElementById(`${mode}-mode`)
            .addEventListener("click", () => navigateTo(mode));
    }

    document
        .getElementById("artist-search-form")
        .addEventListener("submit", event => {
            event.preventDefault();

            const artistName = artistInput.value.trim();

            if (artistName) {
                closeArtistProfile();
                showArtistNetwork(artistName, selectArtist);
            }
        });

    document
        .getElementById("path-search-form")
        .addEventListener("submit", event => {
            event.preventDefault();

            const start = document
                .getElementById("start-artist")
                .value.trim();

            const target = document
                .getElementById("target-artist")
                .value.trim();

            if (start && target) {
                closeArtistProfile();
                showConnectionPath(start, target, selectArtist);
            }
        });

    initializeHistory();
    navigateTo("network");
}

initializeApplication();