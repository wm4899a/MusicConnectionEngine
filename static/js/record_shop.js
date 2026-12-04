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
    function render() {
        const list = document.getElementById('shop-crate-list'); if (!list) return;
        const crates = read(); list.replaceChildren();
        if (!crates.length) list.append(node('p','No crates yet. Create one above or save something from a profile.'));
        crates.forEach((crate, i) => {
            const card = node('article',undefined,'shop-crate-card'); card.append(node('h3',crate.name), node('p',`${crate.items.length} discoveries`));
            crate.items.forEach((item,j) => {
                const row = node('div',undefined,'shop-crate-item'); const title = safePath(item.path) ? node('a',item.title) : node('span',item.title); if (title.tagName==='A') title.href=item.path;
                row.append(title,button('Remove',()=>run(()=>{const data=read(); data[i].items.splice(j,1);write(data);render();})));
                const note = node('textarea'); note.value = item.note || ''; note.maxLength=2000; note.setAttribute('aria-label',`Notes for ${item.title}`);note.placeholder='What did you discover?';
                note.addEventListener('change',()=>run(()=>{const data=read(); const found=data.find(c=>c.name===crate.name)?.items.find(x=>x.path===item.path); if(found){found.note=note.value;write(data);notify('Note saved.');}})); row.append(note);card.append(row);
            });
            card.append(button('Delete crate',()=>run(()=>{if(window.confirm(`Delete “${crate.name}” and its saved items?`)){const data=read();data.splice(i,1);write(data);render();}}))); list.append(card);
        });
    }
    const form=document.getElementById('shop-create-crate'); if(form){form.addEventListener('submit',event=>{event.preventDefault();run(()=>{const data=read();const name=document.getElementById('shop-crate-name'); if(!create(name.value,data))return;write(data);name.value='';render();notify('Crate ready.');});});run(render);}
    for(const save of document.querySelectorAll('[data-crate-kind]')) save.addEventListener('click',()=>run(()=>{
        const path=location.pathname;if(!safePath(path)){notify('This page cannot be saved.');return;}
        const dialog=node('dialog',undefined,'shop-dialog');dialog.setAttribute('aria-label','Save to a crate');dialog.append(node('h2','Add to crate'),node('p',save.dataset.crateTitle));
        const select=node('select');select.setAttribute('aria-label','Existing crate');const empty=node('option','Choose an existing crate');empty.value='';select.append(empty);read().forEach(c=>{const option=node('option',c.name);option.value=c.name;select.append(option);});
        const input=node('input');input.placeholder='Or name a new crate';input.maxLength=80;input.setAttribute('aria-label','New crate name');dialog.append(select,input);
        dialog.append(button('Save discovery',()=>run(()=>{const data=read();const crate=create(input.value || select.value,data);if(!crate){input.focus();return;}if(!crate.items.some(x=>x.path===path))crate.items.push({path,title:save.dataset.crateTitle,kind:save.dataset.crateKind,note:''});write(data);save.textContent='✓ Saved to crate';dialog.close();render();})),button('Cancel',()=>dialog.close()));
        dialog.addEventListener('close',()=>dialog.remove(),{once:true});document.body.append(dialog);dialog.showModal();
    }));
    // Split stored introductions into readable paragraphs without interpreting markup.
    for(const el of document.querySelectorAll('.catalog-prose')){const paragraphs=el.textContent.split(/\n\s*\n/).map(s=>s.trim()).filter(Boolean);if(paragraphs.length>1)el.replaceChildren(...paragraphs.map(p=>node('p',p)));}
})();
