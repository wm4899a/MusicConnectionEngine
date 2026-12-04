import { fetchJSON } from './api.js';
import { renderConnection } from './album_connections.js';

const LABELS = {
    genre: 'Genre',
    instrument: 'Instrumentation',
    audio: 'Audio',
    personnel: 'Personnel',
    works: 'Composition',
    geography: 'Geography',
    history: 'Historical context'
};

function element(tag, text, className) {
    const node = document.createElement(tag);

    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;

    return node;
}

function score(value) {
    return Number.isFinite(value)
        ? value.toFixed(4)
        : 'Unavailable';
}

function percent(value) {
    return Number.isFinite(value)
        ? `${(value * 100).toFixed(1)}%`
        : 'Unavailable';
}

function renderMathematics(item) {
    const container = element('div');

    const stats = element('div', undefined, 'catalog-stats');

    for (const [label, value] of [
        ['Observed strength', score(item.observed_strength)],
        ['Evidence coverage', percent(item.evidence_coverage)],
        ['Ranking score', score(item.ranking_score)]
    ]) {
        const metric = element('div');

        metric.append(
            element('strong', value),
            element('span', label)
        );

        stats.append(metric);
    }

    container.append(stats);

    if (item.observed_strength !== null) {
        container.append(element(
            'p',
            `${score(item.observed_strength)} × ` +
            `${score(item.evidence_coverage)} ≈ ` +
            `${score(item.ranking_score)}`
        ));
    } else {
        container.append(element(
            'p',
            'No enabled dimension has comparable evidence.',
            'note'
        ));
    }

    const wrapper = element(
        'div', undefined, 'catalog-table-wrap'
    );

    const table = element(
        'table', undefined, 'catalog-table'
    );

    const head = element('thead');
    const headings = element('tr');

    for (const title of [
        'Dimension',
        'Weight',
        'Similarity',
        'Evidence',
        'Contribution'
    ]) {
        const cell = element('th', title);
        cell.scope = 'col';
        headings.append(cell);
    }

    head.append(headings);
    table.append(head);

    const body = element('tbody');

    for (const [name, label] of Object.entries(LABELS)) {
        const dimension = item.dimensions[name];

        const row = element('tr');
        const heading = element('th', label);
        heading.scope = 'row';

        row.append(heading);

        for (const value of [
            percent(dimension.weight),
            score(dimension.similarity),
            percent(dimension.evidence_coverage),
            score(dimension.ranking_contribution)
        ]) {
            row.append(element('td', value));
        }

        body.append(row);
    }

    table.append(body);
    wrapper.append(table);
    container.append(wrapper);

    container.append(element(
        'p',
        'Displayed values are rounded. Contributions are calculated using full numerical precision.',
        'note'
    ));

    return container;
}

export function initializePairComparison(
    albumPrefix,
    getWeights,
    dimensions
) {
    const panel = document.getElementById('lab-comparison');
    const title = document.getElementById('lab-candidate-title');
    const button = document.getElementById('lab-compare-run');
    const status = document.getElementById('lab-compare-status');
    const results = document.getElementById('lab-comparison-result');

    let candidate = null;
    let generation = 0;
    let controller;

    function hasWeights() {
        return getWeights().some(value => value > 0);
    }

    function invalidate() {
        generation++;
        controller?.abort();

        results.replaceChildren();
        results.setAttribute('aria-busy', 'false');

        button.disabled = !candidate || !hasWeights();

        status.textContent = !candidate
            ? 'Choose a second record to begin.'
            : !hasWeights()
                ? 'Increase at least one connection weight.'
                : 'Ready to compare using the current weights.';
    }

    async function compare() {
        if (!candidate || !hasWeights()) return;

        const current = ++generation;

        controller?.abort();
        controller = new AbortController();

        const query = new URLSearchParams();

        getWeights().forEach((value, index) => {
            query.set(`weight_${dimensions[index]}`, value);
        });

        const url = panel.dataset.url.replace(
            /\/0$/,
            '/' + encodeURIComponent(candidate.id)
        );

        results.replaceChildren();
        results.setAttribute('aria-busy', 'true');
        status.textContent = 'Comparing records…';

        try {
            const data = await fetchJSON(
                `${url}?${query}`,
                { signal: controller.signal }
            );

            if (current !== generation) return;

            const item = data.comparison;

            results.append(
                renderMathematics(item),
                renderConnection(item, albumPrefix)
            );

            status.textContent = 'Comparison complete.';

        } catch (error) {
            if (current !== generation) return;

            if (error.name !== 'AbortError') {
                results.replaceChildren();
                status.textContent =
                    'Comparison unavailable. Please try again.';
            }
        } finally {
            if (current === generation) {
                results.setAttribute('aria-busy', 'false');
            }
        }
    }

    function select(id, name) {
        candidate = { id, name };
        title.textContent = name;

        invalidate();

        panel.scrollIntoView({ block: 'start' });

        if (hasWeights()) compare();
    }

    button.addEventListener('click', compare);

    for (const control of document.querySelectorAll(
        '[data-compare-album]'
    )) {
        control.addEventListener('click', () => {
            select(
                control.dataset.compareAlbum,
                control.dataset.compareTitle
            );
        });
    }

    invalidate();

    return { select, invalidate };
}
