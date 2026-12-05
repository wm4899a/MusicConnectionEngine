(() => {
    'use strict';

    const dialog = document.getElementById('shared-dialog');

    if (!dialog || !window.MCEDialog) return;

    const node = (tag, text, cls) => {
        const el = document.createElement(tag);
        if (text !== undefined) el.textContent = text;
        if (cls) el.className = cls;
        return el;
    };

    const labels = {
        albums: 'record',
        artists: 'artist',
        genres: 'genre'
    };

    function safeURL(value) {
        try {
            const url = new URL(value);

            return ['https:', 'http:'].includes(url.protocol)
                ? url.href : null;
        } catch {
            return null;
        }
    }

    function catalogPath(link) {
        const href = link.getAttribute('href');

        if (!href) return null;

        const match = /^\/explore\/(albums|artists|genres)\/(\d+)$/
            .exec(href);

        if (!match) return null;

        return {
            path: href,
            kind: match[1],
            id: match[2]
        };
    }

    function graphEvidence(graph, id) {
        const evidence = [];
        const names = new Map();

        graph.querySelectorAll('a').forEach(link => {
            const n = link.__data__;

            if (n?.id !== undefined) {
                names.set(String(n.id), n.name || n.label);
            }
        });

        graph.querySelectorAll('line').forEach(line => {
            const edge = line.__data__;

            if (!edge) return;

            const source = String(edge.source?.id ?? edge.source);
            const target = String(edge.target?.id ?? edge.target);

            if (source !== id && target !== id) return;

            const other = source === id ? target : source;

            const description =
                line.querySelector('title')?.textContent ||
                edge.relationship_type ||
                edge.relationship ||
                edge.evidence?.label ||
                'Documented relationship';

            evidence.push(
                `${names.get(other) || 'Connected node'} — ${description}`
            );
        });

        const section = node('section', undefined, 'mce-preview-evidence');
        section.append(node('h3', 'Connections in this graph'));

        if (!evidence.length) {
            section.append(node('p',
                'No incident relationships are available in this view.',
                'note'));
            return section;
        }

        section.append(node('p',
            `${evidence.length} displayed relationships`, 'note'));

        const list = node('ul');

        evidence.slice(0, 30).forEach(text => {
            list.append(node('li', text));
        });

        section.append(list);

        if (evidence.length > 30) {
            section.append(node('p',
                'Showing the first 30 relationships.', 'note'));
        }

        return section;
    }

    async function renderPreview(link, target, graph) {
        const body = node('div', undefined, 'mce-preview');
        const info = node('div', undefined, 'mce-preview-info');
        const status = node('p', 'Loading catalog information…', 'note');

        status.setAttribute('role', 'status');
        info.append(status);

        const full = node(
            'a',
            `Explore full ${labels[target.kind]} →`,
            'shop-button'
        );

        full.href = target.path;

        body.append(info, full);

        if (graph) {
            body.append(graphEvidence(graph, target.id));
        }

        const heading =
            link.getAttribute('aria-label') ||
            link.querySelector('strong, .album-card-title, title')
                ?.textContent ||
            'Catalog preview';

        const opened = window.MCEDialog.open({
            heading,
            body,
            variant: graph || target.kind !== 'albums'
                ? 'drawer' : 'modal',
            trigger: link
        });

        if (!opened) return;

        const controller = new AbortController();

        dialog.addEventListener(
            'close',
            () => controller.abort(),
            {once: true}
        );

        try {
            const response = await fetch(
                `/api/explore/previews/${target.kind}/${target.id}`,
                {signal: controller.signal}
            );

            if (!response.ok) throw new Error('Preview unavailable');

            const data = await response.json();

            if (!body.isConnected || !dialog.open) return;

            document.getElementById('shared-dialog-title')
                .textContent = data.title || heading;

            info.replaceChildren();

            if (target.kind === 'albums') {
                const header = node('div', undefined, 'mce-preview-album');

                const artworkURL = safeURL(data.cover_art_url);

                if (artworkURL &&
                    new URL(artworkURL).hostname === 'coverartarchive.org') {

                    const {createArtwork} = await import('./artwork.js');

                    if (!body.isConnected) return;

                    header.append(createArtwork(
                        artworkURL,
                        data.title
                    ));
                }

                const metadata = node('div');

                metadata.append(
                    node('h3', data.artist_names || 'Artist unavailable'),
                    node('p',
                        data.release_date?.slice(0, 4) ||
                        'Release year unknown',
                        'note')
                );

                header.append(metadata);
                info.append(header);

            } else if (target.kind === 'artists') {
                const metadata = [
                    data.artist_type,
                    data.country,
                    data.region
                ].filter(Boolean);

                if (metadata.length) {
                    info.append(node('p',
                        metadata.join(' · '), 'note'));
                }

                if (data.begin_date || data.end_date) {
                    info.append(node('p',
                        `Dates: ${data.begin_date || 'Unknown'} – ${
                            data.end_date || 'Not recorded'
                        }`
                    ));
                }
            }

            if (data.description?.trim()) {
                info.append(node('h3',
                    target.kind === 'genres'
                        ? 'About this sound'
                        : target.kind === 'artists'
                            ? 'About the artist'
                            : 'The story behind the record'
                ));

                data.description.split(/\n\s*\n/)
                    .map(text => text.trim())
                    .filter(Boolean)
                    .forEach(text => info.append(node('p', text)));

            } else {
                info.append(node('p',
                    'A sourced description is not yet available.',
                    'note'));
            }

            const sourceURL = safeURL(data.source_url);

            if (sourceURL) {
                const source = node('a',
                    data.source_name || 'Read original source');

                source.href = sourceURL;
                source.target = '_blank';
                source.rel = 'noopener noreferrer';

                info.append(source);

                if (data.source_license) {
                    info.append(node('p', data.source_license, 'note'));
                }
            } else if (data.source_name) {
                info.append(node('p', data.source_name, 'note'));
            }

        } catch (error) {
            if (error.name === 'AbortError' || !body.isConnected) return;

            info.replaceChildren(node('p',
                'Preview unavailable. You can still open the full profile.',
                'note'));
        }
    }

    function openEvidence(details, summary) {
        // Keep the original DOM nodes, including source links.
        const children = [...details.childNodes]
            .filter(child => child !== summary);

        const body = node('div', undefined, 'mce-evidence-content');

        const opened = window.MCEDialog.open({
            heading: summary.textContent.trim(),
            body,
            trigger: summary
        });

        if (!opened) return false;

        body.append(...children);
        details.open = false;

        dialog.addEventListener('close', () => {
            details.append(...children);
        }, {once: true});

        return true;
    }

    function evidenceEnabled(details, summary) {
        if (details.hasAttribute('data-mce-evidence')) return true;

        const historical = location.pathname.startsWith('/explore/history');
        const lab = location.pathname === '/explore/lab';

        // Do not move interactive filters or experiment controls.
        if (details.querySelector('form, input, select, textarea, button')) {
            return false;
        }

        return (historical || lab) &&
            /why|evidence|source|methodology|score breakdown/i
                .test(summary.textContent);
    }

    document.addEventListener('click', event => {
        if (event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey || event.ctrlKey ||
            event.shiftKey || event.altKey) return;

        if (!(event.target instanceof Element)) return;

        if (event.target.closest('#shared-dialog')) return;

        const summary = event.target.closest('summary');

        if (summary) {
            const details = summary.parentElement;

            if (details?.tagName === 'DETAILS' &&
                evidenceEnabled(details, summary) &&
                openEvidence(details, summary)) {

                event.preventDefault();
                return;
            }
        }

        const link = event.target.closest('a');

        if (!link) return;

        const graph = link.closest(
            '#genre-graph, #artist-discovery-graph'
        );

        const card = link.matches(
            '.catalog-album, .catalog-row, .shop-crate-record'
        );

        if (!graph && !card) return;

        const target = catalogPath(link);

        if (!target) return;

        event.preventDefault();

        renderPreview(link, target, graph);
    });

    // Announce the preview behavior on existing catalog links.
    document.querySelectorAll(
        'a.catalog-album, a.catalog-row, a.shop-crate-record'
    ).forEach(link => {
        if (!catalogPath(link)) return;

        link.setAttribute('aria-haspopup', 'dialog');
        link.dataset.mcePreview = 'true';
        link.title = 'Quick preview';
    });
})();
