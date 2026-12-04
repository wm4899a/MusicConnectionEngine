import { fetchJSON } from './api.js';
import { createArtwork } from './artwork.js';

const DIMENSIONS = {
    genre: 'Genre',
    instrument: 'Instrumentation',
    audio: 'Sound',
    personnel: 'Personnel',
    works: 'Composition',
    geography: 'Geography',
    history: 'Historical context'
};

const AUDIO_LABELS = {
    median_bpm: 'Tempo',
    mean_danceability: 'Danceability',
    mean_onset_rate: 'Onset rate',
    mean_loudness: 'Loudness',
    mean_dynamic_complexity: 'Dynamic complexity',
    major_scale_fraction: 'Major-scale fraction'
};

function element(tag, text, className) {
    const node = document.createElement(tag);

    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;

    return node;
}

function score(value) {
    return Number.isFinite(value)
        ? value.toFixed(3)
        : 'Unavailable';
}

function percent(value) {
    return Number.isFinite(value)
        ? `${(value * 100).toFixed(1)}%`
        : 'Unavailable';
}

function summarize(items, limit = 6) {
    const values = [...new Set(items.filter(Boolean))];

    if (!values.length) return '';

    return values.slice(0, limit).join(', ')
        + (values.length > limit
            ? ` and ${values.length - limit} more`
            : '');
}

function evidenceText(name, dimension, limit = 6) {
    const details = dimension.details || {};
    const summarizeEvidence = items => summarize(items, limit);

    switch (name) {
        case 'genre':
            return [
                ['Shared genre tags', 'direct'],
                ['Genre hierarchy connections', 'hierarchical'],
                ['Genre influence associations', 'influence']
            ].map(([label, type]) => {
                const names = summarizeEvidence(
                    (details.genre_contributions || [])
                        .filter(item => item.connection_type === type)
                        .map(item => item.genre_name)
                );

                return names ? `${label}: ${names}` : '';
            }).filter(Boolean);

        case 'instrument':
            return [
                ['Shared credited instruments', 'direct'],
                ['Related instrument families', 'hierarchical']
            ].map(([label, type]) => {
                const names = summarizeEvidence(
                    (details.instrument_contributions || [])
                        .filter(item => item.connection_type === type)
                        .map(item => item.instrument_name)
                );

                return names ? `${label}: ${names}` : '';
            }).filter(Boolean);

        case 'audio': {
            const features = summarizeEvidence(
                (details.feature_contributions || [])
                    .map(item =>
                        AUDIO_LABELS[item.feature]
                        || item.feature.replaceAll('_', ' ')
                    )
            );

            return features
                ? [
                    `Compared characteristics: ${features}`,
                    `${details.compared_features} of ${details.total_features} audio features available for comparison.`
                ]
                : [];
        }

        case 'personnel': {
            const names = summarizeEvidence(
                (details.shared_personnel || [])
                    .map(item => item.artist_name)
            );

            return names
                ? [`Shared musical contributors: ${names}`]
                : [];
        }

        case 'works': {
            const titles = summarizeEvidence(
                (details.shared_work_labels || [])
                    .map(item => item.work_title)
            );

            return titles
                ? [`Shared compositions: ${titles}`]
                : [];
        }

        case 'geography': {
            const countries = summarizeEvidence(
                (details.shared_countries || [])
                    .map(item =>
                        item.country_name || item.country_code
                    )
            );

            return countries
                ? [
                    `Shared artist country associations: ${countries}`,
                    'This does not establish recording location or musical similarity.'
                ]
                : [];
        }

        case 'history':
            return (details.shared_contexts || []).flatMap(context => {
                const left = summarizeEvidence(
                    (context.left_supporting_artists || [])
                        .map(item => item.artist_name)
                );

                const right = summarizeEvidence(
                    (context.right_supporting_artists || [])
                        .map(item => item.artist_name)
                );

                return [
                    `Shared artist context: ${context.context_label}`,
                    `Associated artists: ${left || 'Unavailable'} / ${right || 'Unavailable'}`,
                    'An artist-level association, not proof of album participation or historical influence.'
                ];
            });

        default:
            return [];
    }
}

export function renderConnection(item, albumPrefix) {
    const card = element('article', undefined, 'catalog-row');

    const artwork = createArtwork(
        item.cover_art_url,
        item.title
    );

    artwork.classList.add('connection-artwork');
    card.append(artwork);

    const title = element('a', item.title);
    title.classList.add('connection-title');
    title.href = albumPrefix + encodeURIComponent(item.album_id);

    const artists = summarize(
        (item.credited_artists || [])
            .map(artist => artist.artist_name)
    );

    card.append(
        title,
        element('span', artists || 'Artist unavailable'),
        element('strong', `Connection score: ${score(item.ranking_score)}`),
        element('small', `Evidence coverage: ${percent(item.evidence_coverage)}`)
    );

    const ranked = Object.entries(item.dimensions)
        .sort((a, b) =>
            b[1].ranking_contribution - a[1].ranking_contribution
        );

    const positive = ranked.filter(
        ([, dimension]) => dimension.ranking_contribution > 0
    );

    if (positive.length === 1 && positive[0][0] === 'geography') {
        card.append(element(
            'p',
            'Geographical discovery — no positive musical or historical contribution to this ranking.',
            'note'
        ));
    } else {
        const reasons = positive.slice(0, 2)
            .flatMap(([name, dimension]) =>
                evidenceText(name, dimension, 3).slice(0, 1)
            );

        for (const reason of reasons) {
            card.append(element('small', reason));
        }
    }

    const explanation = element('details');

    explanation.append(
        element('summary', 'Why are these records connected?'),
        element(
            'p',
            `Observed connection strength: ${score(item.observed_strength)}`
        )
    );

    for (const [name, dimension] of ranked) {
        const section = element('div');

        section.append(element(
            'h4',
            DIMENSIONS[name] || name
        ));

        if (!dimension.available) {
            section.append(element(
                'p',
                'Not enough comparable evidence.',
                'note'
            ));
        } else {
            section.append(element(
                'p',
                `Similarity: ${score(dimension.similarity)}`
                + ` · Evidence: ${percent(dimension.evidence_coverage)}`
                + ` · Ranking contribution: ${score(dimension.ranking_contribution)}`
            ));

            for (const text of evidenceText(name, dimension)) {
                section.append(element('p', text));
            }
        }

        explanation.append(section);
    }

    card.append(explanation);

    return card;
}

export function initializeAlbumConnections(panel) {
    if (!panel) return;

    const status = panel.querySelector('#sonic-status');
    const results = panel.querySelector('#sonic-results');
    const mode = panel.querySelector('#connection-mode');
    const limit = panel.querySelector('#connection-limit');
    const other = panel.querySelector('#other-artists');

    const description = panel.querySelector(
        '#connection-mode-description'
    );

    const descriptions = {
        '': 'Follow the highest-scoring connections without an artist limit.',
        '2': 'Discover more artists, with up to two records per credited artist.',
        '1': 'Explore widely, with at most one record per credited artist.'
    };

    let generation = 0;
    let controller;

    async function recommend() {
        description.textContent = descriptions[mode.value];

        const current = ++generation;

        controller?.abort();
        controller = new AbortController();

        results.replaceChildren();
        results.setAttribute('aria-busy', 'true');

        status.textContent = 'Finding connected records…';

        try {
            const query = new URLSearchParams({
                limit: limit.value,
                different_artist: other.checked ? '1' : '0'
            });

            if (mode.value) {
                query.set('max_per_artist', mode.value);
            }

            const data = await fetchJSON(
                `${panel.dataset.url}?${query}`,
                { signal: controller.signal }
            );

            if (current !== generation) return;

            for (const item of data.recommendations) {
                results.append(renderConnection(
                    item,
                    panel.dataset.albumPrefix
                ));
            }

            status.textContent = data.recommendations.length
                ? `${data.recommendations.length} records to explore`
                : 'No positive connections found with the available evidence.';

        } catch (error) {
            if (current !== generation) return;

            if (error.name !== 'AbortError') {
                results.replaceChildren();
                status.textContent =
                    'Recommendations unavailable. Try changing the discovery options or reloading.';
            }
        } finally {
            if (current === generation) {
                results.setAttribute('aria-busy', 'false');
            }
        }
    }

    for (const control of [mode, limit, other]) {
        control.addEventListener('change', recommend);
    }

    recommend();
}
