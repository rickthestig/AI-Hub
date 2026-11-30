/* Files tab: a size map of the open revision. Each tile's area is its share of the bytes; a folder opens with a zoom,
   a file opens in the preview pane the same way a click in the file list does. Drawn from the sizes the portal already reads. */
(() => {
const {$, bytes, el, getCurrent, onApi, watch, onWidth, play, plural} = window.AIHubUI;
const SHOW = 60;
function tree(sizes) {
    const root = { name: 'All files', path: '', size: 0, files: 0, kids: [] };
    const dirs = new Map([['', root]]);
    for (const [path, size] of Object.entries(sizes)) {
        const parts = path.split('/');
        let node = root;
        for (let i = 0; i < parts.length - 1; i++) {
            const dir = parts.slice(0, i + 1).join('/') + '/';
            let next = dirs.get(dir);
            if (!next) {
                next = { name: parts[i], path: dir, size: 0, files: 0, kids: [] };
                dirs.set(dir, next);
                node.kids.push(next);
            }
            node = next;
        }
        node.kids.push({ name: parts[parts.length - 1], path, size: Math.max(0, size), files: 1 });
    }
    const sum = (n) => {
        if (!n.kids)
            return;
        n.size = 0;
        n.files = 0;
        for (const k of n.kids) {
            sum(k);
            n.size += k.size;
            n.files += k.files;
        }
        n.kids.sort((a, b) => b.size - a.size || a.name.localeCompare(b.name));
    };
    sum(root);
    return root;
}
/** Squarified treemap: rectangles for the values (largest first), in the order given, filling r. */
function squarify(values, r) {
    const out = [];
    const total = values.reduce((a, b) => a + b, 0);
    if (!total || r.w <= 0 || r.h <= 0)
        return values.map(() => ({ x: r.x, y: r.y, w: 0, h: 0 }));
    const areas = values.map(v => (v / total) * r.w * r.h);
    let { x, y, w, h } = r, i = 0;
    const worst = (row, side) => {
        const s = row.reduce((a, b) => a + b, 0), hi = Math.max(...row), lo = Math.min(...row);
        return Math.max((side * side * hi) / (s * s), (s * s) / (side * side * lo));
    };
    while (i < areas.length) {
        const side = Math.min(w, h), row = [areas[i]];
        let j = i + 1;
        while (j < areas.length && worst([...row, areas[j]], side) <= worst(row, side))
            row.push(areas[j++]);
        const s = row.reduce((a, b) => a + b, 0);
        if (w >= h) {
            const cw = s / h;
            let cy = y;
            for (const a of row) {
                out.push({ x, y: cy, w: cw, h: a / cw });
                cy += a / cw;
            }
            x += cw;
            w -= cw;
        }
        else {
            const rh = s / w;
            let cx = x;
            for (const a of row) {
                out.push({ x: cx, y, w: a / rh, h: rh });
                cx += a / rh;
            }
            y += rh;
            h -= rh;
        }
        i = j;
    }
    return out;
}
const KINDS = [
    ['code', /\.(py|js|mjs|cjs|ts|tsx|jsx|c|h|cc|cpp|hpp|rs|go|java|kt|rb|php|sh|ps1|bat|lua|swift|cs|sql)$/i],
    ['web', /\.(html?|css|scss|svg|vue|svelte)$/i],
    ['doc', /\.(md|txt|rst|pdf|docx?|odt|rtf|tex)$/i],
    ['data', /\.(json|ya?ml|toml|ini|csv|tsv|xml|lock|env|conf|cfg|sha256)$/i],
    ['media', /\.(png|jpe?g|gif|webp|bmp|ico|avif|mp4|webm|mov|mp3|wav|ogg|ttf|woff2?)$/i],
];
const KIND_NAMES = { code: 'Code', web: 'Web pages and styles', doc: 'Documents', data: 'Data and settings', media: 'Images and media', other: 'Other files', dir: 'Folders' };
const kindOf = (n) => (n.kids ? 'dir' : KINDS.find(([, re]) => re.test(n.name))?.[0] ?? 'other');
let root = null, at = null, shownKey = '';
let host, crumbs, stageBox, note, legend;
function findDir(n, path) {
    if (n.path === path)
        return n;
    for (const k of n.kids ?? [])
        if (k.kids && path.startsWith(k.path)) {
            const f = findDir(k, path);
            if (f)
                return f;
        }
    return null;
}
function trail(n) {
    const out = [];
    let cur = root;
    while (cur) {
        out.push(cur);
        if (cur === n)
            break;
        cur = (cur.kids ?? []).find(k => k.kids && n.path.startsWith(k.path)) ?? null;
    }
    return out;
}
function openFile(path) {
    const row = [...document.querySelectorAll('#files .file')].find(b => b.dataset.path === path);
    if (!row)
        return;
    row.scrollIntoView?.({ block: 'nearest' });
    row.click();
}
function layer(dir) {
    const box = el('div', 'fm-layer');
    const W = stageBox.clientWidth || 600, Hh = stageBox.clientHeight || 200;
    const kids = (dir.kids ?? []).filter(k => k.size > 0);
    let items = kids.slice(0, SHOW), rest = kids.slice(SHOW);
    // Tiles below about 0.15% of the area cannot be seen; they join the "smaller files" tile.
    const floor = dir.size * 0.0015;
    while (items.length > 8 && items[items.length - 1].size < floor)
        rest.unshift(items.pop());
    const restBytes = rest.reduce((a, b) => a + b.size, 0);
    const values = items.map(k => k.size).concat(rest.length ? [restBytes] : []);
    const rects = squarify(values, { x: 0, y: 0, w: W, h: Hh });
    rects.forEach((r, i) => {
        const n = items[i];
        const pct = { left: (r.x / W) * 100, top: (r.y / Hh) * 100, width: (r.w / W) * 100, height: (r.h / Hh) * 100 };
        const tiny = r.w < 64 || r.h < 30;
        const share = Math.round((values[i] / dir.size) * 1000) / 10;
        let tile;
        if (!n) {
            tile = el('div', 'fm-tile fm-rest');
            tile.title = `${plural(rest.length, 'smaller item')} · ${bytes(restBytes)}`;
            tile.append(el('span', 'fm-name', `+${rest.length} smaller`));
        }
        else {
            tile = el('button', `fm-tile fm-${kindOf(n)}`);
            tile.type = 'button';
            const what = n.kids ? `${n.name}/ folder, ${plural(n.files, 'file')}` : n.path;
            tile.title = `${what} · ${bytes(n.size)} · ${share}% of ${dir === root ? 'this revision' : dir.name + '/'}`;
            tile.setAttribute('aria-label', `${what}, ${bytes(n.size)}, ${share} percent${n.kids ? ', open folder' : ', preview file'}`);
            tile.append(el('span', 'fm-name', n.kids ? n.name + '/' : n.name), el('span', 'fm-size', bytes(n.size)));
            tile.onclick = () => (n.kids ? zoomInto(n, pct) : openFile(n.path));
        }
        tile.classList.toggle('is-tiny', tiny);
        Object.assign(tile.style, { left: pct.left + '%', top: pct.top + '%', width: pct.width + '%', height: pct.height + '%' });
        box.append(tile);
    });
    return box;
}
function paint(dir, from) {
    at = dir;
    const old = [...stageBox.querySelectorAll('.fm-layer')];
    const next = layer(dir);
    stageBox.append(next);
    crumbs.replaceChildren();
    const path = trail(dir);
    path.forEach((n, i) => {
        if (i)
            crumbs.append(el('span', 'fm-sep', '/'));
        if (i === path.length - 1) {
            crumbs.append(el('span', 'fm-here', n === root ? 'All files' : n.name));
            return;
        }
        const b = el('button', 'fm-crumb', n === root ? 'All files' : n.name);
        b.type = 'button';
        b.onclick = () => paint(n);
        crumbs.append(b);
    });
    note.textContent = `${bytes(dir.size)} in ${plural(dir.files, 'file')}${dir === root ? '' : ' in this folder'}`;
    const kinds = [...new Set((dir.kids ?? []).slice(0, SHOW).map(kindOf))];
    legend.replaceChildren(...kinds.map(k => { const s = el('span', `fm-key fm-${k}`); s.append(el('i'), document.createTextNode(KIND_NAMES[k])); return s; }));
    const done = () => old.forEach(o => o.remove());
    if (from) {
        const a = play(next, [
            { transform: `translate(${from.left}%,${from.top}%) scale(${Math.max(0.02, from.width / 100)},${Math.max(0.02, from.height / 100)})`, opacity: 0.4 },
            { transform: 'none', opacity: 1 },
        ], { duration: 380, easing: 'cubic-bezier(.2,.8,.2,1)' });
        old.forEach(o => play(o, [{ opacity: 1 }, { opacity: 0 }], { duration: 260, fill: 'forwards' }));
        if (a) {
            a.onfinish = done;
            return;
        }
    }
    else if (old.length) {
        const a = play(next, [{ opacity: 0 }, { opacity: 1 }], { duration: 220 });
        if (a) {
            old.forEach(o => o.style.opacity = '0');
            a.onfinish = done;
            return;
        }
    }
    done();
}
function zoomInto(n, from) {
    // A folder that holds a single folder opens straight through to the first level with a choice.
    let dir = n;
    while (dir.kids && dir.kids.length === 1 && dir.kids[0].kids)
        dir = dir.kids[0];
    paint(dir, from);
    crumbs.querySelector('.fm-crumb:last-of-type')?.focus?.({ preventScroll: true });
}
function show(sizes, key) {
    const paths = Object.keys(sizes);
    if (paths.length < 2) {
        host.hidden = true;
        shownKey = key;
        return;
    }
    const sameProject = shownKey.split(':')[0] === key.split(':')[0];
    const keep = sameProject && at ? at.path : '';
    shownKey = key;
    root = tree(sizes);
    host.hidden = false;
    let start = root;
    while (!keep && start.kids && start.kids.length === 1 && start.kids[0].kids)
        start = start.kids[0];
    paint(keep ? findDir(root, keep) ?? start : start);
}
function startFileMap() {
    const pane = $('pane-files'), split = pane?.querySelector('.files-split');
    if (!pane || !split)
        return;
    host = el('section', 'fm');
    host.id = 'file-map';
    host.setAttribute('aria-label', 'File sizes');
    host.hidden = true;
    const head = el('div', 'fm-head');
    crumbs = el('nav', 'fm-crumbs');
    crumbs.setAttribute('aria-label', 'Folder');
    note = el('span', 'fm-note');
    head.append(crumbs, note);
    stageBox = el('div', 'fm-stage');
    legend = el('div', 'fm-legend');
    host.append(head, stageBox, legend);
    split.before(host);
    onApi((op, args, r) => {
        if (op !== 'file_sizes' || !r?.sizes)
            return;
        const c = getCurrent();
        if (!c || args?.project_id !== c.id || Number(args?.revision) !== Number(c.selected_revision))
            return;
        const sizes = {};
        for (const path of Object.keys(c.manifest ?? {}))
            if (typeof r.sizes[path] === 'number')
                sizes[path] = r.sizes[path];
        show(sizes, `${c.id}:${c.selected_revision}`);
    });
    // Another project or revision opened: hide the old map until its sizes arrive (an older hub without sizes keeps it hidden).
    watch('files', () => { const c = getCurrent(); if (c && `${c.id}:${c.selected_revision}` !== shownKey)
        host.hidden = true; });
    onWidth(stageBox, () => { if (at && !host.hidden)
        paint(at); });
}
window.AIHubUI.startFileMap = startFileMap;
})();
