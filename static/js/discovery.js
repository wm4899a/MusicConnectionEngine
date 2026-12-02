const payload = document.getElementById('artist-network-data');
if (payload && window.d3) {
    const data = JSON.parse(payload.textContent);
    const width = 900, height = 520;
    const nodes = data.nodes.map(n => ({...n}));
    const edges = data.edges.map(e => ({...e}));
    const colors = ['#475a48','#829680','#b89158','#ac775f','#8b779e'];
    const svg = d3.select('#artist-discovery-graph').append('svg').attr('viewBox',`0 0 ${width} ${height}`)
        .attr('aria-label','Artist discovery graph; equivalent links are in the table below');
    const layer = svg.append('g');
    svg.call(d3.zoom().scaleExtent([.25,5]).on('zoom',e=>layer.attr('transform',e.transform)));
    const lines = layer.selectAll('line').data(edges).join('line').attr('stroke','#a6ada3').attr('stroke-width',1.3);
    lines.append('title').text(e=>`${e.evidence.kind}: ${e.evidence.label}`);
    const groups = layer.selectAll('g').data(nodes).join('g');
    const links = groups.append('a').attr('href',n=>`/explore/artists/${n.id}`);
    links.append('circle').attr('r',n=>n.depth===0?14:8).attr('fill',n=>colors[n.depth]||colors[4]);
    links.append('title').text(n=>`${n.name}, degree ${n.depth}`);
    links.append('text').attr('y',-12).attr('text-anchor','middle').attr('font-size',11).attr('fill','currentColor').text(n=>n.name);
    const simulation = d3.forceSimulation(nodes).force('link',d3.forceLink(edges).id(n=>n.id).distance(90))
        .force('charge',d3.forceManyBody().strength(-180)).force('center',d3.forceCenter(width/2,height/2))
        .force('collision',d3.forceCollide(27)).stop();
    simulation.tick(200);
    lines.attr('x1',e=>e.source.x).attr('y1',e=>e.source.y).attr('x2',e=>e.target.x).attr('y2',e=>e.target.y);
    groups.attr('transform',n=>`translate(${n.x},${n.y})`);
    const bounds = layer.node().getBBox();
    if (bounds.width && bounds.height) {
        const scale = Math.min(1.4,(width-60)/bounds.width,(height-60)/bounds.height);
        svg.call(d3.zoom().on('zoom',e=>layer.attr('transform',e.transform)).transform,
            d3.zoomIdentity.translate(width/2,height/2).scale(scale).translate(-bounds.x-bounds.width/2,-bounds.y-bounds.height/2));
    }
}
