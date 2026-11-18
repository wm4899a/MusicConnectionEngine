const graphContainer = d3.select("#graph");
const statusText = d3.select("#status");
const relationshipText = d3.select("#relationship-text");

const networkForm = document.getElementById("artist-search-form");
const pathForm = document.getElementById("path-search-form");

const networkButton = document.getElementById("network-mode");
const pathButton = document.getElementById("path-mode");
const geographyButton = document.getElementById("geography-mode");
const geographySection = document.getElementById("geography-container");
const artistGraphSection = document.querySelector(
    "#graph"
).closest(".graph-container");
const relationshipSection = document.querySelector(".info-panel");

let currentMode = "network";


// --------------------------------------------------
// API REQUESTS
// --------------------------------------------------

async function fetchJSON(url) {
    const response = await fetch(url);
    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.error || "Request failed.");
    }

    return data;
}


async function loadArtistGraph(artistName) {
    const url =
        `/api/artists/${encodeURIComponent(artistName)}/graph`;

    return fetchJSON(url);
}


async function loadConnectionPath(start, target) {
    const params = new URLSearchParams({
        start: start,
        target: target
    });

    return fetchJSON(`/api/connections/path?${params}`);
}

// --------------------------------------------------
// ARTIST PROFILES
// --------------------------------------------------

async function showArtistProfile(artistName) {
    const profileSection = document.getElementById("artist-profile");
    const profileName = document.getElementById("profile-name");
    const profileDetails = document.getElementById("profile-details");
    const profileAlbums = document.getElementById("profile-albums");

    document.getElementById("album-details").hidden = true;
    profileName.textContent = artistName;
    profileDetails.textContent = "Loading artist information...";
    profileAlbums.replaceChildren();

    try {
        const profile = await fetchJSON(
            `/api/artists/${encodeURIComponent(artistName)}/profile`
        );

        profileName.textContent = profile.name;
        profileDetails.replaceChildren();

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
            const button = document.createElement("button");

            button.type = "button";
            button.className = "album-link";

            button.textContent = album.release_date
                ? `${album.title} (${album.release_date.slice(0, 4)})`
                : album.title;

            button.addEventListener("click", () => {
                showAlbumDetails(album.album_id);
            });

            item.appendChild(button);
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

// --------------------------------------------------
// ALBUM DETAILS
// --------------------------------------------------

async function showAlbumDetails(albumId) {
    const albumSection = document.getElementById("album-details");
    const albumTitle = document.getElementById("album-title");
    const albumMetadata = document.getElementById("album-metadata");
    const albumArtists = document.getElementById("album-artists");
    const albumGenres = document.getElementById("album-genres");

    albumSection.hidden = false;
    albumTitle.textContent = "Loading album...";
    albumMetadata.replaceChildren();
    albumArtists.replaceChildren();
    albumGenres.replaceChildren();

    try {
        const album = await fetchJSON(`/api/albums/${albumId}`);

        albumTitle.textContent = album.title;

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
        albumTitle.textContent = "Unable to load album";
        albumMetadata.textContent = error.message;
        console.error(error);
    }
}

// --------------------------------------------------
// GRAPH LAYOUT
// --------------------------------------------------

function positionNetworkNodes(nodes, width, height) {
    const centralNode = nodes.find(
        node => node.type === "central_artist"
    );

    if (!centralNode) {
        throw new Error("No central artist found in graph data.");
    }

    const connectedNodes = nodes.filter(
        node => node !== centralNode
    );

    centralNode.x = width / 2;
    centralNode.y = height / 2;

    const radius = 220;

    connectedNodes.forEach((node, index) => {
        const angle =
            (2 * Math.PI * index) / connectedNodes.length;

        node.x = width / 2 + radius * Math.cos(angle);
        node.y = height / 2 + radius * Math.sin(angle);
    });
}


function positionPathNodes(nodes, width, height) {
    const margin = 100;
    const spacing =
        nodes.length > 1
            ? (width - 2 * margin) / (nodes.length - 1)
            : 0;

    nodes.forEach((node, index) => {
        node.x = nodes.length === 1
            ? width / 2
            : margin + index * spacing;

        node.y = height / 2;
    });
}


// --------------------------------------------------
// GRAPH RENDERING
// --------------------------------------------------

function drawGraph(graphData, layout = "network") {
    const width = 900;
    const height = 600;

    graphContainer.selectAll("*").remove();

    const nodes = graphData.nodes.map(node => ({ ...node }));
    const edges = graphData.edges.map(edge => ({ ...edge }));

    if (nodes.length === 0) {
        statusText.text("No graph nodes available.");
        return;
    }

    if (layout === "path") {
        positionPathNodes(nodes, width, height);
    } else {
        positionNetworkNodes(nodes, width, height);
    }

    const nodeLookup = new Map(
        nodes.map(node => [node.id, node])
    );

    const svg = graphContainer
        .append("svg")
        .attr("viewBox", `0 0 ${width} ${height}`)
        .style("width", "100%")
        .style("max-width", `${width}px`);

    // Draw relationships.
    const lines = svg.selectAll("line")
        .data(edges)
        .enter()
        .append("line")
        .attr("x1", edge => nodeLookup.get(edge.source).x)
        .attr("y1", edge => nodeLookup.get(edge.source).y)
        .attr("x2", edge => nodeLookup.get(edge.target).x)
        .attr("y2", edge => nodeLookup.get(edge.target).y)
        .attr("stroke", "#999")
        .attr("stroke-width", 8)
        .attr("stroke-opacity", 0.5)
        .attr("pointer-events", "stroke")
        .style("cursor", "pointer");

    // Inspect connections on hover.
    lines
        .on("mouseover", function(event, edge) {
            d3.select(this)
                .attr("stroke", "#2563eb")
                .attr("stroke-opacity", 1);

            const source = nodeLookup.get(edge.source);
            const target = nodeLookup.get(edge.target);

            relationshipText.text(
                `${source.label} → ${target.label} | ` +
                `${edge.relationship} (${edge.direction})`
            );
        })
        .on("mouseout", function() {
            d3.select(this)
                .attr("stroke", "#999")
                .attr("stroke-opacity", 0.5);
        });

    // Draw artist nodes.
    const circles = svg.selectAll("circle")
        .data(nodes)
        .enter()
        .append("circle")
        .attr("cx", node => node.x)
        .attr("cy", node => node.y)
        .attr("r", node =>
            node.type === "central_artist" ? 23 : 14
        )
        .attr("fill", node => {
            if (node.type === "central_artist") {
                return "#2563eb";
            }

            if (node.type === "destination_artist") {
                return "#0d9488";
            }

            return "#64748b";
        })
        .style("cursor", "pointer");

    // Click to inspect artist relationships.
    circles.on("click", function(event, node) {
        const relationships = edges.filter(
            edge =>
                edge.source === node.id ||
                edge.target === node.id
        );

        const descriptions = relationships.map(
            edge => edge.relationship
        );

        relationshipText.text(
            `${node.label} | Relationships: ` +
            (descriptions.join(", ") || "None recorded")
        );

        showArtistProfile(node.label);
    });

    // Draw artist labels.
    svg.selectAll("text.artist-label")
        .data(nodes)
        .enter()
        .append("text")
        .attr("class", "artist-label")
        .attr("x", node => node.x)
        .attr("y", node =>
            layout === "path" ? node.y - 45 : node.y - 28
        )
        .attr("text-anchor", "middle")
        .attr("font-size", "12px")
        .attr("fill", "#222")
        .text(node => node.label)
        .each(function(node) {
            // Wrap long labels into multiple SVG lines.
            const label = d3.select(this);
            const words = node.label.split(/\s+/);

            if (node.label.length <= 18) {
                return;
            }

            label.text("");

            let line = "";
            let lineNumber = 0;

            words.forEach(word => {
                const candidate = line
                    ? `${line} ${word}`
                    : word;

                if (candidate.length > 18 && line) {
                    label.append("tspan")
                        .attr("x", node.x)
                        .attr("dy", lineNumber === 0 ? 0 : "1.2em")
                        .text(line);

                    line = word;
                    lineNumber++;
                } else {
                    line = candidate;
                }
            });

            if (line) {
                label.append("tspan")
                    .attr("x", node.x)
                    .attr("dy", lineNumber === 0 ? 0 : "1.2em")
                    .text(line);
            }
        });

    console.log(
        `Rendered ${nodes.length} nodes and ${edges.length} edges`
    );
}


// --------------------------------------------------
// NETWORK MODE
// --------------------------------------------------

async function showArtistNetwork(artistName) {
    statusText.text(`Loading network for ${artistName}...`);

    try {
        const data = await loadArtistGraph(artistName);

        // Ignore results if the user switched modes.
        if (currentMode !== "network") {
            return;
        }

        drawGraph(data, "network");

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
        graphContainer.selectAll("*").remove();
        statusText.text(error.message);
        relationshipText.text("No relationship data displayed.");
        console.error(error);
    }
}


// --------------------------------------------------
// PATHFINDING MODE
// --------------------------------------------------

async function showConnectionPath(start, target) {
    statusText.text("Searching for a connection...");

    try {
        const result = await loadConnectionPath(start, target);

        if (currentMode !== "path") {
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

        drawGraph({ nodes, edges }, "path");

        document.getElementById("graph-title").textContent =
            "Discovered Connection Path";

        statusText.text(
            `Connection found: ${result.hops} hops`
        );

        relationshipText.text(
            result.artists.join(" → ")
        );

    } catch (error) {
        graphContainer.selectAll("*").remove();
        statusText.text(error.message);
        relationshipText.text("No connection displayed.");
        console.error(error);
    }
}


// --------------------------------------------------
// USER INTERFACE EVENTS
// --------------------------------------------------

networkButton.addEventListener("click", function() {
    currentMode = "network";

    networkForm.hidden = false;
    pathForm.hidden = true;

    geographySection.hidden = true;
    artistGraphSection.hidden = false;
    relationshipSection.hidden = false;

    networkButton.classList.add("active");
    pathButton.classList.remove("active");
    geographyButton.classList.remove("active");

    showArtistNetwork(
        document.getElementById("artist-search").value.trim()
    );
});


pathButton.addEventListener("click", function() {
    currentMode = "path";

    networkForm.hidden = true;
    pathForm.hidden = false;

    geographySection.hidden = true;
    artistGraphSection.hidden = false;
    relationshipSection.hidden = false;

    pathButton.classList.add("active");
    networkButton.classList.remove("active");
    geographyButton.classList.remove("active");

    graphContainer.selectAll("*").remove();

    document.getElementById("graph-title").textContent =
        "Find a Connection";

    statusText.text(
        "Enter two artists and select Find Connection."
    );

    relationshipText.text(
        "The shortest documented path will appear here."
    );
});


geographyButton.addEventListener("click", function() {
    currentMode = "geography";

    networkForm.hidden = true;
    pathForm.hidden = true;

    artistGraphSection.hidden = true;
    relationshipSection.hidden = true;
    geographySection.hidden = false;

    geographyButton.classList.add("active");
    networkButton.classList.remove("active");
    pathButton.classList.remove("active");

    statusText.text("Viewing Musical Geography.");

    drawGeographyMap().catch(error => {
    console.error("Map rendering error:", error);
    statusText.text("Unable to display Musical Geography.");
});
});


networkForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const artistName = document
        .getElementById("artist-search")
        .value.trim();

    if (artistName) {
        await showArtistNetwork(artistName);
    }
});


pathForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const start = document
        .getElementById("start-artist")
        .value.trim();

    const target = document
        .getElementById("target-artist")
        .value.trim();

    if (start && target) {
        await showConnectionPath(start, target);
    }
});


// --------------------------------------------------
// INITIAL APPLICATION LOAD
// --------------------------------------------------

showArtistNetwork("Brian Eno");
