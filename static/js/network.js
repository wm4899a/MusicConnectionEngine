/**
 * Artist network retrieval and connection path exploration.
 */

import { fetchJSON } from "./api.js";
import { drawGraph } from "./graph.js";
import { getCurrentMode } from "./navigation.js";

const graphContainer = d3.select("#graph");
const statusText = d3.select("#status");
const relationshipText = d3.select("#relationship-text");

let activeNetworkRequest = 0;

export function invalidateNetworkRequest() {
    activeNetworkRequest++;
}

export async function showArtistNetwork(
    artistName,
    onArtistSelect
) {
    const requestId = ++activeNetworkRequest;

    statusText.text(`Loading network for ${artistName}...`);

    try {
        const data = await fetchJSON(
            `/api/artists/${encodeURIComponent(artistName)}/graph`
        );

        if (
            requestId !== activeNetworkRequest ||
            getCurrentMode() !== "network"
        ) {
            return;
        }

        drawGraph(data, "network", onArtistSelect);

        document.getElementById("graph-title").textContent =
            `Artist Network: ${artistName}`;

        statusText.text(
            `${data.nodes.length} nodes, ` +
            `${data.edges.length} documented connections`
        );

        relationshipText.text(
            "Click an artist or hover over a connection."
        );

    } catch (error) {
        if (
            requestId !== activeNetworkRequest ||
            getCurrentMode() !== "network"
        ) {
            return;
        }

        graphContainer.selectAll("*").remove();
        statusText.text(error.message);
        relationshipText.text("No relationship data displayed.");
        console.error(error);
    }
}

export async function showConnectionPath(
    start,
    target,
    onArtistSelect
) {
    const requestId = ++activeNetworkRequest;

    statusText.text("Searching for a connection...");

    try {
        const params = new URLSearchParams({
            start,
            target
        });

        const result = await fetchJSON(
            `/api/connections/path?${params}`
        );

        if (
            requestId !== activeNetworkRequest ||
            getCurrentMode() !== "path"
        ) {
            return;
        }

        if (!result.found) {
            graphContainer.selectAll("*").remove();
            statusText.text(result.message);
            relationshipText.text(
                "Try another artist pair or expand the database."
            );
            return;
        }

        const nodes = result.artists.map((name, index) => ({
            id: name,
            label: name,
            type: index === 0
                ? "central_artist"
                : index === result.artists.length - 1
                    ? "destination_artist"
                    : "connected_artist"
        }));

        const edges = result.relationships.map(
            relationship => ({
                source: relationship.source,
                target: relationship.target,
                relationship: relationship.relationship,
                direction: relationship.direction
            })
        );

        drawGraph({ nodes, edges }, "path", onArtistSelect);

        document.getElementById("graph-title").textContent =
            "Discovered Connection Path";

        statusText.text(
            `Connection found: ${result.hops} hops`
        );

        relationshipText.text(
            result.artists.join(" → ")
        );

    } catch (error) {
        if (
            requestId !== activeNetworkRequest ||
            getCurrentMode() !== "path"
        ) {
            return;
        }

        graphContainer.selectAll("*").remove();
        statusText.text(error.message);
        relationshipText.text("No connection displayed.");
        console.error(error);
    }
}