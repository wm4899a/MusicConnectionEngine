import { fetchJSON } from './api.js';
import { renderConnection } from './album_connections.js';
import { initializePairComparison } from './album_comparison.js';

const DIMENSIONS = [
    'genre',
    'instrument',
    'audio',
    'personnel',
    'works',
    'geography',
    'history'
];

const LABELS = [
    'Genre',
    'Instrumentation',
    'Audio',
    'Personnel',
    'Composition',
    'Geography',
    'History'
];

const COLORS = [
    '#45634d',
    '#899b79',
    '#578799',
    '#bb9353',
    '#9b7860',
    '#807ba0',
    '#ac6572'
];

const PRESETS = {
    default: [30, 15, 25, 10, 10, 5, 5],
    sound:   [30, 25, 45, 0, 0, 0, 0],
    people:  [0, 0, 0, 60, 40, 0, 0],
    genre:   [100, 0, 0, 0, 0, 0, 0],
    history: [0, 0, 0, 0, 0, 30, 70]
};

const panel = document.getElementById('lab-experiment');

if (panel) {
    initializeLab(panel);
}

function initializeLab(panel) {
    const form = document.getElementById('lab-form');
    const sliders = DIMENSIONS.map(name =>
        document.getElementById(`lab-weight-${name}`)
    );

    const bar = document.getElementById('lab-weight-bar');
    const summary = document.getElementById('lab-weight-summary');
    const status = document.getElementById('lab-status');
    const applied = document.getElementById('lab-applied-weights');
    const results = document.getElementById('lab-results');
    const runButton = document.getElementById('lab-run');

    const mode = document.getElementById('lab-mode');
    const limit = document.getElementById('lab-limit');
    const other = document.getElementById('lab-other-artists');

    let generation = 0;
    let controller;

    function getWeights() {
        return sliders.map(input => Number(input.value));
    }

    const comparison = initializePairComparison(
        panel.dataset.albumPrefix,
        getWeights,
        DIMENSIONS
    );

    function updateWeights() {
        const weights = getWeights();
        const total = weights.reduce((a, b) => a + b, 0);

        bar.replaceChildren();

        weights.forEach((weight, index) => {
            const normalized = total
                ? 100 * weight / total
                : 0;

            const output = document.getElementById(
                `lab-value-${DIMENSIONS[index]}`
            );

            output.textContent = `${normalized.toFixed(1)}%`;

            if (normalized > 0) {
                const segment = document.createElement('span');

                segment.style.flexGrow = normalized;
                segment.style.backgroundColor = COLORS[index];
                segment.title =
                    `${LABELS[index]}: ${normalized.toFixed(1)}%`;

                bar.append(segment);
            }
        });

        runButton.disabled = total === 0;

        summary.textContent = total
            ? 'Normalized weights total 100%.'
            : 'Increase at least one connection weight.';

        for (const button of panel.querySelectorAll('[data-lab-preset]')) {
            const preset = PRESETS[button.dataset.labPreset];

            button.setAttribute(
                'aria-pressed',
                String(weights.every((value, i) => value === preset[i]))
            );
        }

        return total;
    }

    function invalidateResults() {
        comparison.invalidate();

        generation++;
        controller?.abort();

        results.replaceChildren();
        results.setAttribute('aria-busy', 'false');

        applied.textContent = '';

        status.textContent =
            'Settings changed. Run an experiment to see new results.';
    }

    function applyPreset(name) {
        const weights = PRESETS[name];

        sliders.forEach((input, index) => {
            input.value = weights[index];
        });

        updateWeights();
        invalidateResults();
    }

    for (const input of sliders) {
        input.addEventListener('input', () => {
            updateWeights();
            invalidateResults();
        });
    }

    for (const control of [mode, limit, other]) {
        control.addEventListener('change', invalidateResults);
    }

    for (const button of panel.querySelectorAll('[data-lab-preset]')) {
        button.addEventListener('click', () => {
            applyPreset(button.dataset.labPreset);
        });
    }

    document.getElementById('lab-reset')
        .addEventListener('click', () => {
            mode.value = '2';
            limit.value = '10';
            other.checked = true;

            applyPreset('default');
        });

    async function runExperiment(event) {
        event?.preventDefault();

        if (!updateWeights()) return;

        const current = ++generation;

        controller?.abort();
        controller = new AbortController();

        const query = new URLSearchParams({
            limit: limit.value,
            different_artist: other.checked ? '1' : '0'
        });

        if (mode.value) {
            query.set('max_per_artist', mode.value);
        }

        getWeights().forEach((value, index) => {
            query.set(`weight_${DIMENSIONS[index]}`, value);
        });

        results.replaceChildren();
        results.setAttribute('aria-busy', 'true');
        applied.textContent = '';
        status.textContent = 'Searching the album catalog…';

        try {
            const data = await fetchJSON(
                `${panel.dataset.url}?${query}`,
                { signal: controller.signal }
            );

            if (current !== generation) return;

            for (const item of data.recommendations) {
                const card = renderConnection(
                    item, panel.dataset.albumPrefix
                );

                const compareButton = document.createElement('button');
                compareButton.type = 'button';
                compareButton.textContent = 'Compare records';

                compareButton.addEventListener('click', () => {
                    comparison.select(item.album_id, item.title);
                });

                card.append(compareButton);
                results.append(card);
            }

            applied.textContent = 'Applied weights: ' +
                DIMENSIONS.map((name, index) =>
                    `${LABELS[index]} ${(data.weights[name] * 100).toFixed(1)}%`
                ).join(' · ');

            status.textContent = data.recommendations.length
                ? `${data.recommendations.length} connected records found.`
                : 'No positive connections found using these weights. Try another perspective.';

        } catch (error) {
            if (current !== generation) return;

            if (error.name !== 'AbortError') {
                results.replaceChildren();
                status.textContent =
                    'Experiment unavailable. Please try again.';
            }
        } finally {
            if (current === generation) {
                results.setAttribute('aria-busy', 'false');
            }
        }
    }

    form.addEventListener('submit', runExperiment);

    updateWeights();
    runExperiment();
}
