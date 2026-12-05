const panel = document.querySelector('#snapshot-discovery');

function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
}
function number(value, digits=2) {
    return Number.isFinite(value) ? value.toFixed(digits) : 'Unavailable';
}
function percent(value) {
    return Number.isFinite(value) ? `${(100*value).toFixed(1)}%` : 'Unavailable';
}
function section(title) {
    const el = node('section');
    el.append(node(panel.dataset.kind === 'album' ? 'h4' : 'h3', title));
    return el;
}
function record(data, id) {
    const meta = data.metadata[String(id)];
    if (!meta || !Number.isSafeInteger(id) || id < 1) throw new Error('Invalid identity');
    const row = node('div', undefined, 'catalog-row');
    const link = node('a', meta.title);
    link.href = `/explore/${data.kind === 'album' ? 'albums' : 'recordings'}/${id}`;
    row.append(link);
    if (data.kind === 'album') {
        const context = [...(meta.artists || []), meta.release_date, (meta.countries || []).join(', ')].filter(Boolean);
        if (context.length) row.append(node('small', context.join(' · ')));
    } else {
        if (meta.associated_album) row.append(node('small', `Appears on: ${meta.associated_album}`));
        if (Number.isInteger(meta.length_ms) && meta.length_ms >= 0) {
            const s = Math.floor(meta.length_ms/1000);
            row.append(node('small', `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`));
        }
    }
    return row;
}
function neighborList(data, items, empty) {
    const list = node('div', undefined, 'catalog-list');
    if (!items.length) list.append(node('p', empty, 'note'));
    for (const item of items) {
        const row = record(data, item[`${data.kind}_id`]);
        const detail = data.kind === 'album'
            ? `Score ${number(item.ranking_score,3)} · Evidence coverage ${percent(item.evidence_coverage)} · Observed strength ${number(item.observed_strength,3)}`
            : `Audio score ${number(item.ranking_score,3)} · ${item.shared_features}/5 comparable features · Tempo difference ${number(item.bpm_delta,1)} BPM`;
        row.append(node('small', detail));
        list.append(row);
    }
    return list;
}
function render(data) {
    if (data.snapshot?.scope !== 'frozen_catalog' || data.kind !== panel.dataset.kind) throw new Error('Invalid snapshot');
    const result = document.createDocumentFragment();
    const neighbors = section(data.kind === 'recording' ? 'Similar recordings' : 'Related albums');
    neighbors.append(neighborList(data, data.recommendations, 'No positive matches under this model in the snapshot.'));
    neighbors.append(node('p', data.kind === 'recording'
        ? 'Based on estimated tempo, danceability, onset rate, loudness and dynamic complexity. Not a guarantee of harmonic compatibility, beat alignment or listening quality.'
        : 'Excludes shared known credited artists. Scores are evidence-adjusted mathematical similarities, not probabilities.', 'note'));
    if (data.kind === 'recording') result.append(neighbors);
    if (data.kind === 'album') {
        const journeys = section('A listening journey across places and eras');
        if (data.journey === null) {
            journeys.append(node('p', 'No qualifying path was found by the bounded search. Other paths may exist.'));
        } else {
            const j = data.journey;
            journeys.append(node('p', `${j.path.length} records · ${j.endpoint_year_gap} years between endpoints · Path score ${number(j.geometric_mean_score,3)}`));
            const steps = node('ol');
            for (const [i,id] of j.path.entries()) {
                const li = node('li');
                if (i) {
                    const edge = j.transitions[i-1];
                    li.append(node('p', `Transition score ${number(edge.ranking_score,3)} · Evidence coverage ${percent(edge.evidence_coverage)}`, 'note'));
                }
                li.append(record(data,id)); steps.append(li);
            }
            journeys.append(steps);
        }
        journeys.append(node('p', 'Uses stored artist-country associations and release years. This is a computational discovery path, not a claim of historical influence.', 'note'));
        result.append(journeys);
        const communities = section('Musical neighborhoods');
        communities.append(node('p', 'Algorithmic groups from reciprocal top-20 album connections, not established genres or historical scenes.'));
        for (const group of data.communities) {
            const details = node('details');
            const label = {'0.5':'Broad','1.0':'Medium','2.0':'Fine'}[group.resolution] || group.resolution;
            details.append(node('summary', group.community_id === null ? `${label} grouping — not assigned` : `${label} grouping — ${group.size.toLocaleString()} records`));
            details.append(neighborList(data, group.neighbors, 'No matching albums among this record’s top-20 unified neighbors.'));
            details.append(node('p', 'Up to five nearby records in this group, not a complete membership list.', 'note'));
            communities.append(details);
        }
        result.append(communities);
    }
    result.append(node('p', `Research run: ${data.snapshot.run_id} · Frozen catalog metadata and scores; links verified against the live catalog.`, 'note'));
    return {result, neighbors};
}
if (panel) {
    const load = panel.querySelector('[data-snapshot-load]');
    const mode = panel.querySelector('[data-snapshot-mode]');
    const status = panel.querySelector('[data-snapshot-status]');
    const results = panel.querySelector('[data-snapshot-results]');
    const comparison = panel.querySelector('[data-snapshot-comparison]');
    const comparisonResults = panel.querySelector('[data-snapshot-neighbors]');
    let pending;
    let started = false;
    async function explore() {
        started = true;
        pending?.abort();
        const controller = new AbortController();
        pending = controller;
        load.disabled = true;
        status.textContent = 'Finding connections…';
        results.setAttribute('aria-busy', 'true');
        results.replaceChildren();
        comparisonResults?.replaceChildren();
        try {
            const url = new URL(panel.dataset.url, window.location.origin);
            if (mode) url.searchParams.set('mode', mode.value);
            const response = await fetch(url, {signal: controller.signal});
            if (controller.signal.aborted) return;
            if (response.status === 404) {
                if (comparison) comparison.hidden = true;
                status.textContent = 'This record is not in the frozen discovery index.';
                return;
            }
            if (response.status === 503) {
                const problem = await response.json();
                if (controller.signal.aborted) return;
                if (comparison) comparison.hidden = true;
                status.textContent = problem.error === 'Snapshot discovery is not configured.'
                    ? 'Research discovery is not configured. Live related records remain available on album pages.'
                    : 'Research discovery is temporarily unavailable.';
                return;
            }
            if (!response.ok) throw new Error('Unavailable');
            const data = await response.json();
            if (controller.signal.aborted) return;
            const view = render(data);
            results.replaceChildren(view.result);
            if (comparison) {
                comparisonResults.replaceChildren(view.neighbors);
                comparison.hidden = false;
            }
            status.textContent = 'Research connections from the frozen catalog.';
        } catch (error) {
            if (!controller.signal.aborted) {
                if (comparison) comparison.hidden = true;
                status.textContent = 'Research discovery is currently unavailable. Live catalog browsing remains available.';
            }
        } finally {
            if (pending === controller) {
                results.setAttribute('aria-busy', 'false');
                load.disabled = false;
                load.textContent = 'Refresh connections';
            }
        }
    }
    load.addEventListener('click', explore);
    mode?.addEventListener('change', () => { if (started) explore(); });
}
