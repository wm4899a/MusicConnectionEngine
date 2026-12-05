import { fetchJSON } from './api.js';
import { initializeAlbumConnections } from './album_connections.js';

// Use textContent for source metadata, including arbitrary titles and names.
function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
}

for (const img of document.querySelectorAll('.catalog-cover img')) {
    const fallback = () => { img.hidden = true; };
    img.addEventListener('error', fallback);
    if (img.complete && !img.naturalWidth) fallback();
}

const regionNames = typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(['en'], {type: 'region', fallback: 'none'}) : null;
for (const node of document.querySelectorAll('[data-country]')) {
    const code = node.dataset.country;
    try {
        const name = regionNames?.of(code);
        if (name && name !== code && !['XW','XE','XC','SU','YU'].includes(code)) {
            node.textContent = `${name} (${code})`;
        }
    } catch { /* Keep the stored code. */ }
}

initializeAlbumConnections(document.getElementById('sonic-catalog'));

const network = document.getElementById('genre-network');
if (network) {
    const status = document.getElementById('genre-status');
    const graph = document.getElementById('genre-graph');
    const depth = document.getElementById('genre-depth');
    const types = document.getElementById('genre-types');
    const colors = {subgenre_of: '#475a48', influenced_by: '#9a622e', fusion_of: '#78528d', related_to: '#416d99'};
    const labels = {subgenre_of: 'Subgenre of', influenced_by: 'Influenced by', fusion_of: 'Fusion of', related_to: 'Related to'};
    let generation = 0;
    let controller;
    async function draw() {
        const current = ++generation;
        controller?.abort();
        controller = new AbortController();
        status.textContent = 'Loading network…';
        graph.replaceChildren();
        try {
            const query = new URLSearchParams({depth: depth.value});
            if (types.value) query.set('types', types.value);
            const data = await fetchJSON(`${network.dataset.url}?${query}`, {signal: controller.signal});
            if (current !== generation) return;
            if (!globalThis.d3) { status.textContent = 'Graph library unavailable; use the relationship lists above.'; return; }
            const d3 = globalThis.d3;
            const nodes = data.nodes.slice(0, 100).map(node => ({...node}));
            const ids = new Set(nodes.map(node => node.id));
            const edges = data.edges.filter(edge => ids.has(edge.source) && ids.has(edge.target)).map(edge => ({...edge}));
            const width = 960, height = nodes.length > 35 ? 680 : 480;
            const svg = d3.select(graph).append('svg').attr('viewBox', `0 0 ${width} ${height}`).attr('aria-label', 'Interactive genre relationship graph');
            const defs = svg.append('defs');
            for (const [kind, color] of Object.entries(colors)) {
                defs.append('marker').attr('id', `genre-arrow-${kind}`).attr('viewBox', '0 -5 10 10').attr('refX', 17).attr('refY', 0).attr('markerWidth', 6).attr('markerHeight', 6).attr('orient', 'auto').append('path').attr('d', 'M0,-5L10,0L0,5').attr('fill', color);
            }
            const layer = svg.append('g');
            const zoom = d3.zoom().scaleExtent([0.05, 5])
                .on('zoom', event => {
                    layer.attr('transform', event.transform);
                    svg.classed(
                        'genre-labels-dense',
                        nodes.length > 25 && event.transform.k < 1.2
                    );
                });
            svg.call(zoom);
            const simulation = d3.forceSimulation(nodes)
                .force('link', d3.forceLink(edges).id(node => node.id).distance(nodes.length > 35 ? 150 : 125))
                .force('charge', d3.forceManyBody().strength(-350))
                .force('center', d3.forceCenter(width/2, height/2))
                .force('collision', d3.forceCollide(node => node.depth === 0 ? 75 : 55)).stop();
            simulation.tick(250);
            const lines = layer.selectAll('line').data(edges).join('line')
                .attr('x1', edge => edge.source.x).attr('y1', edge => edge.source.y)
                .attr('x2', edge => edge.target.x).attr('y2', edge => edge.target.y)
                .attr('stroke', edge => colors[edge.relationship_type] || '#777')
                .attr('stroke-width', 1.6).attr('stroke-opacity', 0.65)
                .attr('marker-end', edge => edge.relationship_type === 'related_to' ? null : `url(#genre-arrow-${edge.relationship_type})`);
            lines.append('title').text(edge => `${edge.source.label} — ${labels[edge.relationship_type]} — ${edge.target.label}`);
            const links = layer.selectAll('a').data(nodes).join('a').attr('href', node => network.dataset.prefix + encodeURIComponent(node.id)).attr('aria-label', node => `Explore ${node.label}`).attr('transform', node => `translate(${node.x},${node.y})`);
            links.append('circle').attr('r', node => node.depth === 0 ? 15 : 8).attr('fill', node => node.depth === 0 ? '#475a48' : '#829680');
            links.append('text')
                .attr('class', 'genre-node-label')
                .classed('genre-root-label', node => node.depth === 0)
                .attr('y', -17).attr('text-anchor', 'middle').attr('font-size', 11).attr('fill', '#222823').text(node => node.label.length > 24 ? node.label.slice(0, 23) + '…' : node.label);
            links.append('title').text(node => node.label);
            // Fit the computed layout so the initial view includes every displayed node.
            const bounds = layer.node().getBBox();
            const scale = Math.min(1, (width - 40) / Math.max(bounds.width, 1), (height - 40) / Math.max(bounds.height, 1));
            const fitted = d3.zoomIdentity
                .translate(
                    width/2 - scale*(bounds.x+bounds.width/2),
                    height/2 - scale*(bounds.y+bounds.height/2)
                ).scale(scale);

            svg.call(zoom.transform, fitted);

            const controls = document.createElement('div');
            controls.className = 'genre-graph-controls';

            for (const [label, action] of [
                ['Zoom in', () => svg.call(zoom.scaleBy, 1.4)],
                ['Zoom out', () => svg.call(zoom.scaleBy, 1/1.4)],
                ['Reset view', () => svg.call(zoom.transform, fitted)]
            ]) {
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = label;
                button.addEventListener('click', action);
                controls.append(button);
            }

            graph.prepend(controls);
            status.textContent = `Showing ${nodes.length} of ${data.node_count} genres · ${edges.length} relationships. Zoom or hover to reveal labels; click a genre to explore. ${data.node_count > nodes.length ? 'Graph display capped at 100 nodes; direct relationships are listed above.' : ''}`;
            const legend = element('p', undefined, 'note');
            for (const [kind, label] of Object.entries(labels)) {
                const entry = element('span', `● ${label}  `);
                entry.style.color = colors[kind];
                legend.append(entry);
            }
            graph.append(legend);
        } catch (error) {
            if (current === generation && error.name !== 'AbortError') status.textContent = 'Network unavailable; use the relationship lists above.';
        }
    }
    depth.addEventListener('change', draw);
    types.addEventListener('change', draw);
    draw();
}

if (document.getElementById("geography-map")) {
    const population = document.getElementById("geography-map").dataset.population || "album";

    import("./geography.js").then(({drawGeographyMap}) => drawGeographyMap(null, code => {
        location.href = `/explore/geography?${new URLSearchParams({country:code, population})}`;
    }, population)).catch(() => { document.getElementById("map-status").textContent = "Map unavailable. Use the country directory below."; });
}
