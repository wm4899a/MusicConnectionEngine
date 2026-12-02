import { fetchJSON } from './api.js';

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

const sonic = document.getElementById('sonic-catalog');
if (sonic) {
    const status = document.getElementById('sonic-status');
    const results = document.getElementById('sonic-results');
    const other = document.getElementById('other-artists');
    let generation = 0;
    let controller;
    async function recommend() {
        const current = ++generation;
        controller?.abort();
        controller = new AbortController();
        status.textContent = 'Loading recommendations…';
        results.replaceChildren();
        try {
            const query = new URLSearchParams({limit: '10', different_artist: other.checked ? '1' : '0'});
            const data = await fetchJSON(`${sonic.dataset.url}?${query}`, {signal: controller.signal});
            if (current !== generation) return;
            for (const item of data.recommendations) {
                const card = element('article', undefined, 'catalog-row');
                const title = element('a', item.title);
                title.href = sonic.dataset.albumPrefix + encodeURIComponent(item.album_id);
                card.append(title, element('span', item.artists.join(', ') || 'Artist unavailable'),
                    element('strong', `${(item.similarity * 100).toFixed(1)}% similarity`));
                const scores = `Genre ${(100 * item.genre_similarity).toFixed(1)}% · Instruments ${(100 * item.instrument_similarity).toFixed(1)}% · Audio ${(100 * item.audio_similarity).toFixed(1)}%`;
                card.append(element('small', scores));
                if (item.median_bpm != null) card.append(element('small', `${item.median_bpm.toFixed(1)} BPM · ${(100 * item.audio_coverage).toFixed(1)}% BPM coverage`));
                const details = element('details');
                details.append(element('summary', 'Why this album?'),
                    element('p', `Shared genres: ${item.shared_genres.join(', ') || 'None recorded'}`),
                    element('p', `Shared instruments: ${item.shared_instruments.join(', ') || 'None recorded'}`),
                    element('p', `Audio features compared: ${item.audio_features_compared.join(', ').replaceAll('_', ' ') || 'None'}`));
                card.append(details);
                results.append(card);
            }
            status.textContent = data.recommendations.length ? `${data.recommendations.length} related albums` : 'No recommendations with available evidence.';
        } catch (error) {
            if (current === generation && error.name !== 'AbortError') status.textContent = 'Recommendations unavailable. Try changing the filter or reloading.';
        }
    }
    other.addEventListener('change', recommend);
    recommend();
}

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
            if (!globalThis.d3) { status.textContent = 'Graph library unavailable; use the relationship lists below.'; return; }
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
            const zoom = d3.zoom().scaleExtent([0.15, 5]).on('zoom', event => layer.attr('transform', event.transform));
            svg.call(zoom);
            const simulation = d3.forceSimulation(nodes)
                .force('link', d3.forceLink(edges).id(node => node.id).distance(115))
                .force('charge', d3.forceManyBody().strength(-250))
                .force('center', d3.forceCenter(width/2, height/2))
                .force('collision', d3.forceCollide(45)).stop();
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
            links.append('text').attr('y', -17).attr('text-anchor', 'middle').attr('font-size', 11).attr('fill', '#222823').text(node => node.label.length > 24 ? node.label.slice(0, 23) + '…' : node.label);
            links.append('title').text(node => node.label);
            // Fit the computed layout so the initial view includes every displayed node.
            const bounds = layer.node().getBBox();
            const scale = Math.min(1, (width - 40) / Math.max(bounds.width, 1), (height - 40) / Math.max(bounds.height, 1));
            svg.call(zoom.transform, d3.zoomIdentity.translate(width/2 - scale*(bounds.x+bounds.width/2), height/2 - scale*(bounds.y+bounds.height/2)).scale(scale));
            status.textContent = `Showing ${nodes.length} of ${data.node_count} genres · ${edges.length} relationships. Scroll to zoom; click a genre to explore. ${data.node_count > nodes.length ? 'Graph display capped at 100 nodes; direct relationships are listed below.' : ''}`;
            const legend = element('p', undefined, 'note');
            for (const [kind, label] of Object.entries(labels)) {
                const entry = element('span', `● ${label}  `);
                entry.style.color = colors[kind];
                legend.append(entry);
            }
            graph.append(legend);
        } catch (error) {
            if (current === generation && error.name !== 'AbortError') status.textContent = 'Network unavailable; use the relationship lists below.';
        }
    }
    depth.addEventListener('change', draw);
    types.addEventListener('change', draw);
    draw();
}

if (document.getElementById("geography-map")) {
    import("./geography.js").then(({drawGeographyMap}) => drawGeographyMap(null, code => {
        location.href = `/explore/geography?${new URLSearchParams({country:code})}`;
    })).catch(() => { document.getElementById("map-status").textContent = "Map unavailable. Use the country directory below."; });
}
