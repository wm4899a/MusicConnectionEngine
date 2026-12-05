const panel = document.getElementById('recording-context');

if (panel) loadContext();

function node(tag, text, cls) {
    const element = document.createElement(tag);

    if (text !== undefined) element.textContent = text;
    if (cls) element.className = cls;

    return element;
}

function link(path, label) {
    const element = node('a', label);
    element.href = path;
    return element;
}

function section(title) {
    const container = node('section');
    container.append(node('h3', title));
    return container;
}

function evidenceDialog(title, content) {
    const trigger = node(
        'button', title, 'shop-button shop-button-outline'
    );

    trigger.type = 'button';
    trigger.setAttribute('aria-haspopup', 'dialog');

    trigger.addEventListener('click', () => {
        window.MCEDialog.open({
            heading: title,
            body: content.cloneNode(true),
            variant: 'drawer',
            trigger
        });
    });

    return trigger;
}

function renderAudio(data) {
    const container = section('Inside the sound');

    const measurements = [
        ['bpm', 'Estimated tempo', ' BPM'],
        ['danceability', 'Danceability estimate', ''],
        ['onset_rate', 'Onsets per second', ''],
        ['average_loudness', 'Loudness estimate', ''],
        ['dynamic_complexity', 'Dynamic complexity', '']
    ];

    const grid = node('div', undefined, 'archive-metrics');

    function metric(value, label) {
        const card = node('div', undefined, 'archive-metric');

        card.append(
            node('strong', value),
            node('span', label)
        );

        grid.append(card);
    }

    for (const [key, label, suffix] of measurements) {
        if (Number.isFinite(data[key])) {
            metric(`${data[key].toFixed(2)}${suffix}`, label);
        }
    }

    if (data.key_key) {
        metric(
            [data.key_key, data.key_scale]
                .filter(Boolean).join(' '),
            'Estimated musical key'
        );
    }

    if (grid.children.length) {
        container.append(grid);

        container.append(node(
            'p',
            `Source: ${data.source_name || 'Audio analysis'}` +
            (data.source_snapshot
                ? ` · ${data.source_snapshot}` : '') +
            '. Computational estimates, not definitive measurements.',
            'note'
        ));

    } else {
        container.append(node(
            'p', 'No audio measurements currently available.'
        ));
    }

    return container;
}

function renderCredits(data) {
    const container = section('The people behind the recording');

    if (!data.credits.length) {
        container.append(node(
            'p', 'No direct recording credits are currently stored.'
        ));

        return container;
    }

    const content = node('div', undefined, 'catalog-list');

    data.credits.forEach(credit => {
        const row = node('article', undefined, 'catalog-row');

        row.append(
            link(`/explore/artists/${credit.artist_id}`, credit.name),
            node('span', credit.role),
        );

        if (credit.credited_as) {
            row.append(node(
                'small', `Credited as: ${credit.credited_as}`
            ));
        }

        if (credit.instruments.length) {
            row.append(node('p', credit.instruments.join(', ')));
        }

        row.append(node(
            'small', `Source: ${credit.source_name || 'Catalog'}`
        ));

        content.append(row);
    });

    if (data.credits_truncated) {
        content.append(node(
            'p', 'Showing the first 50 credit records.', 'note'
        ));
    }

    container.append(
        node('p',
            `${data.credits.length}${data.credits_truncated ? '+' : ''}` +
            ' documented recording credit records.'),
        evidenceDialog('Explore recording credits', content),
        node(
            'p',
            'Only credits directly associated with this recording ' +
            'are included, not personnel inferred from its albums.',
            'note'
        )
    );

    return container;
}

function renderWorks(data) {
    const container = section('The composition behind the performance');

    if (!data.works.length) {
        container.append(node(
            'p', 'No underlying work relationships are currently stored.'
        ));

        return container;
    }

    const content = node('div', undefined, 'catalog-list');

    data.works.forEach(work => {
        const row = node('article', undefined, 'catalog-row');

        row.append(
            node('strong', work.title),
            node('p', `Relationship: ${work.relationship_type}`)
        );

        if (/^[a-f0-9-]{36}$/i.test(work.musicbrainz_id || '')) {
            row.append(link(
                `https://musicbrainz.org/work/${work.musicbrainz_id}`,
                'MusicBrainz work record →'
            ));
        }

        content.append(row);
    });

    container.append(
        node('p',
            `${data.works.length}${data.works_truncated ? '+' : ''}` +
            ' documented work relationships.'),
        evidenceDialog('Explore the musical works', content)
    );

    if (data.related_performances.length) {
        const related = node('div', undefined, 'catalog-list');

        data.related_performances.forEach(recording => {
            const row = node('article', undefined, 'catalog-row');

            row.append(
                link(
                    `/explore/recordings/${recording.recording_id}`,
                    recording.title
                ),
                node('small', `Shared work: ${recording.work_title}`)
            );

            related.append(row);
        });

        container.append(
            node('h3', 'Hear the composition differently'),
            node('p',
                'Other catalog recordings linked to the same work.'),
            evidenceDialog('Explore other performances', related),
            node('p',
                'Up to five other recordings per shared work. ' +
                'Shared composition does not imply identical sound.',
                'note')
        );
    }

    return container;
}

async function loadContext() {
    const status = document.getElementById('recording-context-status');
    const results = document.getElementById('recording-context-results');

    try {
        const response = await fetch(panel.dataset.url);

        if (!response.ok) throw new Error('Unavailable');

        const data = await response.json();

        results.replaceChildren(
            renderAudio(data.audio),
            renderCredits(data),
            renderWorks(data)
        );

        status.textContent =
            'Explore the musical evidence available for this recording.';

    } catch {
        status.textContent =
            'Additional recording evidence is currently unavailable.';
    }
}
