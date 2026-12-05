const trigger = document.getElementById('release-editions-button');

function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
}

function sourceLink(kind, id, label) {
    const link = node('a', label);
    link.href = `https://musicbrainz.org/${kind}/${encodeURIComponent(id)}`;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
}

trigger?.addEventListener('click', async () => {
    const body = node('div', undefined, 'content-stack');

    const status = node('p', 'Loading stored editions…');
    status.setAttribute('role', 'status');
    body.append(status);

    const opened = window.MCEDialog.open({
        heading: 'Release editions',
        body,
        variant: 'drawer',
        trigger
    });

    if (!opened) return;

    const controller = new AbortController();

    document.getElementById('shared-dialog').addEventListener(
        'close', () => controller.abort(), {once: true}
    );

    try {
        const response = await fetch(trigger.dataset.url, {
            signal: controller.signal
        });

        if (!response.ok) throw new Error('Unavailable');

        const data = await response.json();

        if (!body.isConnected) return;

        status.textContent = data.total
            ? `${data.total.toLocaleString()} stored editions.`
            : 'No release editions are currently available.';

        for (const edition of data.editions) {

            const card = node('article', undefined, 'catalog-row');

            card.append(
                node('h3', edition.title),
                node('p', [
                    edition.release_date_raw || 'Date unknown',
                    edition.country || 'Market unknown',
                    edition.status || 'Status unknown'
                ].join(' · '))
            );

            if (edition.track_count !== null) {
                card.append(node(
                    'p', `${edition.track_count} recorded tracks`
                ));
            }

            if (edition.labels.length) {
                const list = node('ul');

                for (const label of edition.labels) {
                    const item = node('li');

                    item.append(sourceLink(
                        'label',
                        label.musicbrainz_id,
                        label.name
                    ));

                    if (label.catalogue_number) {
                        item.append(` · ${label.catalogue_number}`);
                    }

                    list.append(item);
                }

                card.append(node('strong', 'Record labels'), list);

            } else {
                card.append(node('p', 'No label information stored.'));
            }

            card.append(sourceLink(
                'release',
                edition.musicbrainz_id,
                'View MusicBrainz release →'
            ));

            body.append(card);
        }

        if (data.truncated) {
            body.append(node(
                'p',
                `Showing ${data.editions.length} of ${data.total} editions in stored catalog order.`,
                'note'
            ));
        }

    } catch (error) {
        if (error.name !== 'AbortError') {
            status.textContent =
                'Release edition information is currently unavailable.';
        }
    }
});
