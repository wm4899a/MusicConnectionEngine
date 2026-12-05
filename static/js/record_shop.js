/* Local personal collections; no accounts or remote writes. */
(() => {
    'use strict';
    const KEY = 'mce.crates.v1';
    const node = (tag, text, cls) => { const el = document.createElement(tag); if (text !== undefined) el.textContent = text; if (cls) el.className = cls; return el; };
    const button = (text, action) => { const el = node('button', text); el.type = 'button'; el.addEventListener('click', action); return el; };
    const status = document.getElementById('shop-crate-status');
    const notify = text => { if (status) status.textContent = text; else window.alert(text); };
    function read() { const value = JSON.parse(localStorage.getItem(KEY) || '[]'); if (!Array.isArray(value)) throw new Error('Invalid collection data'); return value; }
    function write(value) { localStorage.setItem(KEY, JSON.stringify(value)); }
    function run(action) { try { action(); } catch { notify('Local collection storage is unavailable. No changes were saved.'); } }
    function create(name, crates) { const clean = name.trim().slice(0,80); if (!clean) return null; const existing = crates.find(c => c.name.toLocaleLowerCase() === clean.toLocaleLowerCase()); if (existing) return existing; const crate = {name:clean, items:[]}; crates.push(crate); return crate; }
    function safePath(path) { return typeof path === 'string' && /^\/explore\/(albums|artists|genres|geography\/areas)\/\d+$/.test(path); }
    const albumCache = new Map();

    function albumMetadata(path) {
        const match = /^\/explore\/albums\/(\d+)$/.exec(path);
        if (!match) return Promise.resolve(null);

        if (!albumCache.has(path)) {
            albumCache.set(path,
                fetch(`/api/albums/${match[1]}`)
                    .then(response => {
                        if (!response.ok) throw new Error('Unavailable');
                        return response.json();
                    })
                    .then(data => data.album || data)
                    .catch(() => {
                        albumCache.delete(path);
                        return null;
                    })
            );
        }

        return albumCache.get(path);
    }

    async function loadCrateArtwork(item, cover) {
        const album = await albumMetadata(item.path);

        if (!album?.cover_art_url || !cover.isConnected) return;

        try {
            const url = new URL(album.cover_art_url);

            if (url.protocol !== 'https:' ||
                url.hostname !== 'coverartarchive.org') return;

            const {createArtwork} = await import('./artwork.js');

            if (cover.isConnected) {
                cover.replaceChildren(
                    createArtwork(url.href, item.title)
                );
            }
        } catch {
            // Keep the existing placeholder.
        }
    }

    function manageItem(crate, item, trigger) {
        const body = node('div', undefined, 'content-stack');

        body.append(node('p', 'Your personal listening notes'));

        const note = node('textarea');
        note.value = item.note || '';
        note.maxLength = 2000;
        note.className = 'shop-crate-note';
        note.setAttribute('aria-label', `Notes for ${item.title}`);
        note.placeholder = 'What did you discover?';

        const actions = node('div', undefined, 'catalog-actions');

        actions.append(
            button('Save notes', () => run(() => {
                const data = read();
                const found = data.find(c => c.name === crate.name)
                    ?.items.find(x => x.path === item.path);

                if (!found) return;

                found.note = note.value;
                write(data);
                item.note = note.value;
                trigger.textContent = note.value ? 'Edit notes' : 'Add notes';
                window.MCEDialog.close();
                notify('Note saved.');
            })),
            button('Remove discovery', () => run(() => {
                const data = read();
                const collection = data.find(c => c.name === crate.name);

                if (!collection) return;

                collection.items = collection.items.filter(
                    x => x.path !== item.path
                );

                write(data);
                window.MCEDialog.close();
                render();
                document.getElementById('shop-crate-name')?.focus();
                notify('Discovery removed.');
            }))
        );

        body.append(note, actions);

        window.MCEDialog.open({
            heading: item.title,
            body,
            trigger
        });
    }

    let artworkObserver;

    function render() {
        const list = document.getElementById('shop-crate-list');
        if (!list) return;

        artworkObserver?.disconnect();

        artworkObserver = typeof IntersectionObserver !== 'undefined'
            ? new IntersectionObserver(entries => {
                for (const entry of entries) {
                    if (!entry.isIntersecting) continue;

                    artworkObserver.unobserve(entry.target);

                    loadCrateArtwork(
                        {path: entry.target.dataset.path,
                         title: entry.target.dataset.title},
                        entry.target
                    );
                }
            }, {rootMargin: '200px'})
            : null;

        const crates = read();
        list.replaceChildren();

        if (!crates.length) {
            list.append(node('p',
                'No crates yet. Start your own collection above.'));
        }

        crates.forEach((crate, i) => {
            const card = node('article', undefined, 'shop-crate-card');
            const header = node('header', undefined, 'shop-crate-header');
            const heading = node('div');

            heading.append(
                node('h3', crate.name),
                node('p', `${crate.items.length} discoveries`, 'note')
            );

            header.append(
                heading,
                button('Delete crate', () => run(() => {
                    if (!window.confirm(`Delete "${crate.name}"?`)) return;

                    const data = read();
                    data.splice(i, 1);
                    write(data);
                    render();
                }))
            );

            card.append(header);

            const grid = node('div', undefined, 'shop-crate-grid');

            crate.items.forEach(item => {
                const tile = node('article', undefined, 'shop-crate-tile');
                const cover = node('div', undefined, 'shop-crate-cover');

                const kind = item.kind || 'discovery';

                const symbols = {
                    album: '◎',
                    artist: '♫',
                    genre: '♬',
                    area: '◇',
                    geography: '◇'
                };

                cover.append(
                    node('strong', symbols[kind] || '◇'),
                    node('span', kind)
                );

                const link = node(
                    safePath(item.path) ? 'a' : 'div',
                    undefined,
                    'shop-crate-record'
                );

                if (link.tagName === 'A') link.href = item.path;

                link.append(
                    cover,
                    node('strong', item.title, 'shop-crate-title')
                );

                const manage = button(
                    item.note ? 'Edit notes' : 'Add notes',
                    () => manageItem(crate, item, manage)
                );

                manage.classList.add('shop-crate-manage');
                tile.append(link, manage);
                grid.append(tile);

                if (/^\/explore\/albums\/\d+$/.test(item.path)) {
                    cover.dataset.path = item.path;
                    cover.dataset.title = item.title;

                    if (artworkObserver) {
                        artworkObserver.observe(cover);
                    } else {
                        loadCrateArtwork(item, cover);
                    }
                }
            });

            if (!crate.items.length) {
                grid.append(node('p',
                    'Nothing saved here yet.', 'note'));
            }

            card.append(grid);
            list.append(card);
        });
    }
    const form=document.getElementById('shop-create-crate'); if(form){form.addEventListener('submit',event=>{event.preventDefault();run(()=>{const data=read();const name=document.getElementById('shop-crate-name'); if(!create(name.value,data))return;write(data);name.value='';render();notify('Crate ready.');});});run(render);}
    for(const save of document.querySelectorAll('[data-crate-kind]')) save.addEventListener('click',()=>run(()=>{
        const path=location.pathname;if(!safePath(path)){notify('This page cannot be saved.');return;}
        const body = node('div', undefined, 'mce-crate-form');
        body.append(node('p', save.dataset.crateTitle));

        const select = node('select');
        select.setAttribute('aria-label', 'Existing crate');

        const empty = node('option', 'Choose an existing crate');
        empty.value = '';
        select.append(empty);

        read().forEach(c => {
            const option = node('option', c.name);
            option.value = c.name;
            select.append(option);
        });

        const input = node('input');
        input.placeholder = 'Or name a new crate';
        input.maxLength = 80;
        input.setAttribute('aria-label', 'New crate name');

        body.append(select, input);

        const actions = node('div', undefined, 'catalog-actions');

        actions.append(
            button('Save discovery', () => run(() => {
                const data = read();
                const crate = create(input.value || select.value, data);

                if (!crate) {
                    input.focus();
                    return;
                }

                if (!crate.items.some(x => x.path === path)) {
                    crate.items.push({
                        path,
                        title: save.dataset.crateTitle,
                        kind: save.dataset.crateKind,
                        note: ''
                    });
                }

                write(data);
                save.textContent = '✓ Saved to crate';

                window.MCEDialog.close();
                render();
            })),
            button('Cancel', () => window.MCEDialog.close())
        );

        body.append(actions);

        window.MCEDialog.open({
            heading: 'Add to crate',
            body,
            trigger: save
        });
    }));
    // Split stored introductions into readable paragraphs without interpreting markup.
    for(const el of document.querySelectorAll('.catalog-prose')){const paragraphs=el.textContent.split(/\n\s*\n/).map(s=>s.trim()).filter(Boolean);if(paragraphs.length>1)el.replaceChildren(...paragraphs.map(p=>node('p',p)));}
})();
