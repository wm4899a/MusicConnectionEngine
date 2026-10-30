async function loadArtistGraph(artistName) {
    console.log("Music Connection Engine: graph.js loaded");

    const response = await fetch(
        `/api/artists/${encodeURIComponent(artistName)}/graph`
    );

    if (!response.ok) {
        throw new Error("Failed to retrieve artist connections");
    }

    const graphData = await response.json();

    console.log("Graph data:", graphData);

    return graphData;
}


function drawGraph(graphData) {
    const width = 900;
    const height = 600;

    console.log("Drawing graph:", graphData);
    console.log("Number of nodes:", graphData.nodes.length);
    console.log("Number of edges:", graphData.edges.length);

    // Clear any previously rendered graph.
    d3.select("#graph").selectAll("*").remove();

    // Create the SVG visualization.
    const svg = d3.select("#graph")
        .append("svg")
        .attr("viewBox", `0 0 ${width} ${height}`)
        .style("width", "100%")
        .style("max-width", `${width}px`);

    const centerX = width / 2;
    const centerY = height / 2;
    const radius = 220;

    // Identify the central artist.
    const centralNode = graphData.nodes.find(
        node => node.type === "central_artist"
    );

    // Identify the connected artists.
    const connectedNodes = graphData.nodes.filter(
        node => node.type === "connected_artist"
    );

    // Position the central artist.
    centralNode.x = centerX;
    centralNode.y = centerY;

    // Arrange connected artists in a circle.
    connectedNodes.forEach((node, index) => {
        const angle = (2 * Math.PI * index) / connectedNodes.length;

        node.x = centerX + radius * Math.cos(angle);
        node.y = centerY + radius * Math.sin(angle);
    });

    // Create a lookup for finding nodes by ID.
    const nodeLookup = new Map(
        graphData.nodes.map(node => [node.id, node])
    );

    // Draw the relationships between artists.
    const edges = svg.selectAll("line")
        .data(graphData.edges)
        .enter()
        .append("line")
        .attr("x1", edge => nodeLookup.get(edge.source).x)
        .attr("y1", edge => nodeLookup.get(edge.source).y)
        .attr("x2", edge => nodeLookup.get(edge.target).x)
        .attr("y2", edge => nodeLookup.get(edge.target).y)
        .attr("stroke", "#999")
        .attr("stroke-width", 8)
        .attr("stroke-opacity",0.5)
        .attr("pointer-events", "stroke")
        .style("cursor", "help");

    // Display relationship details on hover.
    edges
    .on("mouseover", function(event, edge) {
        const source = nodeLookup.get(edge.source).label;
        const target = nodeLookup.get(edge.target).label;

        d3.select(this)
            .attr("stroke", "#2563eb")
            .attr("stroke-opacity", 1);

        d3.select("#relationship-text")
            .text(`${source} → ${target} | ${edge.relationship} (${edge.direction})`);
    })
    .on("mouseout", function() {
        d3.select(this)
            .attr("stroke", "#999")
            .attr("stroke-opacity", 0.5);
    });

    // Draw the artist nodes.
    const nodes = svg.selectAll("circle")
        .data(graphData.nodes)
        .enter()
        .append("circle")
        .attr("cx", node => node.x)
        .attr("cy", node => node.y)
        .attr("r", node =>
            node.type === "central_artist" ? 24 : 12
        )
        .attr("fill", node =>
            node.type === "central_artist" ? "#2563eb" : "#64748b"
        )
        .style("cursor", "pointer");

    // Display artist information when a node is clicked.
    nodes.on("click", function(event, node) {

        const relationships = graphData.edges.filter(
            edge => edge.source === node.id || edge.target === node.id
        );

        const relationshipDescriptions = relationships.map(
            edge => edge.relationship
        );

        d3.select("#relationship-text")
            .text(
                `${node.label} | Relationships: ${
                    relationshipDescriptions.join(", ") || "None found"
                }`
            );
    });

    // Display artist names.
    svg.selectAll("text")
        .data(graphData.nodes)
        .enter()
        .append("text")
        .attr("x", node => node.x)
        .attr("y", node => node.y - 20)
        .attr("text-anchor", "middle")
        .attr("font-size", "12px")
        .attr("fill", "#222")
        .text(node => node.label);
}


// Handles artist searches
document.getElementById("artist-search-form")
    .addEventListener("submit", async function(event) {
        event.preventDefault();

        const artistName = document
            .getElementById("artist-search")
            .value.trim();

        if (!artistName) {
            return;
        }

        try {
            const graphData = await loadArtistGraph(artistName);

            drawGraph(graphData);

            d3.select("#relationship-text")
                .text("Select an artist or hover over a connection to explore its relationships.");
        } catch (error) {
            console.error("Artist search failed:", error);
            alert("Unable to retrieve artist connections.");
        }
    });

// Load Brian Eno when the application first opens.
loadArtistGraph("Brian Eno")
    .then(drawGraph)
    .catch(error => console.error("Graph error:", error));
