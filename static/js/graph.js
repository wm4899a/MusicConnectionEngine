/**
 * D3 artist network and connection path visualization.
 */

const graphContainer = d3.select("#graph");
const statusText = d3.select("#status");
const relationshipText = d3.select("#relationship-text");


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

    const radius = 145;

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

export function drawGraph(graphData, layout = "network", onArtistSelect) {
    const width = 800;
    const height = 400;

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
        .attr("stroke", "var(--color-graph-edge)")
        .attr("stroke-width", 3)
        .attr("stroke-opacity", 0.5)
        .attr("pointer-events", "stroke")
        .style("cursor", "pointer");

    // Inspect connections on hover.
    lines
        .on("mouseover", function(event, edge) {
            d3.select(this)
                .attr("stroke", "var(--color-primary)")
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
                .attr("stroke", "var(--color-graph-edge)")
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
                return "var(--color-primary)";
            }

            if (node.type === "destination_artist") {
                return "var(--color-graph-destination)";
            }

            return "var(--color-graph-node)";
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

        onArtistSelect?.(node.label);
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
        .attr("font-size", "14px")
        .attr("fill", "var(--color-text)")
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
