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
    const zoom=d3.zoom().scaleExtent([.08,5]).on('zoom',e=>layer.attr('transform',e.transform));
    svg.call(zoom);
    const lines = layer.selectAll('line').data(edges).join('line').attr('stroke',e=>({relationship:'#405c43',album:'#a47a34',release:'#906855',recording:'#6b7f99',work:'#826892'}[e.evidence.kind]||'#a6ada3')).attr('stroke-width',1.3);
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
    let fit = d3.zoomIdentity;
    if (bounds.width && bounds.height) {
        const scale = Math.min(1.4,(width-60)/bounds.width,(height-60)/bounds.height);
        fit=d3.zoomIdentity.translate(width/2,height/2).scale(Math.max(.08,scale)).translate(-bounds.x-bounds.width/2,-bounds.y-bounds.height/2);
        svg.call(zoom.transform,fit);
    }
    const graph=document.getElementById('artist-discovery-graph');
    const tools=document.createElement('div');tools.className='shop-network-tools';
    const control=(text,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.addEventListener('click',fn);tools.append(b);};
    control('Fit network',()=>svg.call(zoom.transform,fit));control('Zoom +',()=>svg.call(zoom.scaleBy,1.3));control('Zoom −',()=>svg.call(zoom.scaleBy,1/1.3));
    let labels=true;control('Toggle labels',()=>{labels=!labels;links.selectAll('text').attr('display',labels?null:'none');});
    const legend=document.createElement('p');legend.className='shop-network-legend';
    for(const [name,color] of Object.entries({'Artist relationship':'#405c43','Album':'#a47a34','Release':'#906855','Recording':'#6b7f99','Work':'#826892'})){const span=document.createElement('span');span.textContent=`● ${name}`;span.style.color=color;legend.append(span);}
    graph.before(tools,legend);
}

// Keep navigation available without depending on scroll-to-zoom.
