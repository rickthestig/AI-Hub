/* Status: one bar of the file content the hub stores (latest revisions, older versions, unfinished uploads). Preview in
   "Clean up unreferenced files" marks the part that can go; Delete shrinks the bar, with an outline of the old total
   for a moment. Figures come from the portal's own Status reads. */
(() => {
const {$, bytes, el, onApi, play} = window.AIHubUI;
let fig = null, removable = 0, ghost = 0, grownOnce = false, busy = false, pending = null;
let box, title, bar, legend;
const EASE = 'cubic-bezier(.2,.8,.2,1)';
function parts(f, rem) {
    const latest = Math.max(0, Math.min(f.latest, f.file));
    let older = Math.max(0, f.file - latest), uploads = Math.max(0, f.uploads);
    const gone = Math.max(0, Math.min(rem, older + uploads)), fromOlder = Math.min(gone, older);
    older -= fromOlder;
    uploads -= gone - fromOlder;
    return [
        { k: 'latest', label: 'Latest revisions', v: latest },
        { k: 'older', label: 'Older versions', v: older },
        { k: 'gone', label: 'Can be removed', v: gone },
        { k: 'uploads', label: 'Unfinished uploads', v: uploads },
    ];
}
function render(grow = false) {
    if (!fig) {
        box.hidden = true;
        return;
    }
    box.hidden = false;
    const p = parts(fig, removable), total = p.reduce((a, s) => a + s.v, 0), scale = Math.max(total, ghost, 1);
    title.replaceChildren(el('span', '', 'Stored file content'), el('strong', 'sc-total', bytes(total)));
    bar.replaceChildren();
    bar.setAttribute('aria-label', p.filter(s => s.v).map(s => `${s.label} ${bytes(s.v)}`).join(', '));
    if (ghost > total) {
        const g = el('span', 'sc-ghost');
        g.style.width = `${(ghost / scale) * 100}%`;
        g.title = `Before the cleanup: ${bytes(ghost)}`;
        bar.append(g);
    }
    let left = 0;
    p.forEach((s, i) => {
        if (!s.v)
            return;
        const seg = el('span', `sc-seg sc-${s.k}`);
        seg.style.left = `${(left / scale) * 100}%`;
        seg.style.width = `${(s.v / scale) * 100}%`;
        seg.title = `${s.label}: ${bytes(s.v)}`;
        left += s.v;
        bar.append(seg);
        if (grow)
            play(seg, [{ transform: 'scaleX(0)' }, { transform: 'none' }], { duration: 560, delay: 90 * i, easing: EASE, fill: 'backwards' });
    });
    const keys = p.filter(s => s.v || s.k === 'latest').map(s => {
        const k = el('span', `sc-key sc-k-${s.k}`);
        k.append(el('i'), el('span', '', s.label), el('b', '', bytes(s.v)));
        return k;
    });
    if (ghost > total) {
        const k = el('span', 'sc-key sc-k-freed');
        k.append(el('i'), el('span', '', 'Freed'), el('b', '', bytes(ghost - total)));
        keys.push(k);
    }
    legend.replaceChildren(...keys);
}
/** The cleanup ran: the removable part shrinks to nothing and what follows slides over, then the outline fades. */
function collapse(freed) {
    if (!fig)
        return;
    const before = parts(fig, removable).reduce((a, s) => a + s.v, 0);
    const shrinkBy = Math.min(Math.max(freed, removable), Math.max(0, fig.file - fig.latest) + fig.uploads);
    const settle = () => {
        ghost = before;
        const f = fig, older = Math.max(0, f.file - f.latest), fromOlder = Math.min(shrinkBy, older);
        // Until the hub's own figures arrive, take the freed bytes off older versions first, then off unfinished uploads.
        fig = pending ?? { latest: f.latest, file: f.file - fromOlder, uploads: Math.max(0, f.uploads - (shrinkBy - fromOlder)) };
        pending = null;
        removable = 0;
        busy = false;
        render();
        window.setTimeout(() => {
            const g = bar.querySelector('.sc-ghost');
            const a = g && play(g, [{ opacity: 1 }, { opacity: 0 }], { duration: 600, fill: 'forwards' });
            const clear = () => { ghost = 0; if (!busy)
                render(); };
            if (a)
                a.onfinish = clear;
            else
                clear();
        }, 2600);
    };
    const gone = bar.querySelector('.sc-gone');
    const after = gone ? [...bar.querySelectorAll('.sc-gone ~ .sc-seg')] : [];
    if (!gone) {
        settle();
        return;
    }
    busy = true;
    // Show the outline of the old total first, then shrink against it.
    const outline = el('span', 'sc-ghost');
    outline.style.width = `${(before / Math.max(before, 1)) * 100}%`;
    bar.prepend(outline);
    const w = parseFloat(gone.style.width) || 0;
    const a = play(gone, [{ width: gone.style.width, opacity: 1 }, { width: '0%', opacity: 0.2 }], { duration: 700, easing: EASE, fill: 'forwards' });
    after.forEach(s => play(s, [{ left: s.style.left }, { left: `${(parseFloat(s.style.left) || 0) - w}%` }], { duration: 700, easing: EASE, fill: 'forwards' }));
    if (a)
        a.onfinish = settle;
    else
        settle();
}
function startStorageChart() {
    const actions = $('gc-preview')?.parentElement;
    if (!actions)
        return;
    box = el('div', 'sc');
    box.id = 'storage-chart';
    box.hidden = true;
    title = el('div', 'sc-title');
    bar = el('div', 'sc-bar');
    bar.setAttribute('role', 'img');
    legend = el('div', 'sc-legend');
    box.append(title, bar, legend);
    actions.before(box);
    onApi((op, args, r) => {
        if (op === 'hub_status') {
            if (args && args.include_storage === false)
                return;
            if (r?.file_bytes == null) {
                fig = null;
                render();
                return;
            }
            const next = { file: Number(r.file_bytes) || 0, latest: Number(r.file_bytes_latest) || 0, uploads: Number(r.upload_bytes) || 0 };
            if (busy) {
                pending = next;
                return;
            }
            fig = next;
            render(!grownOnce);
            grownOnce = true;
        }
        else if (op === 'gc_blobs' && r) {
            if (args?.dry_run === false) {
                collapse(Number(r.bytes) || 0);
                return;
            }
            removable = r.orphans ? Number(r.bytes) || 0 : 0;
            render();
            const gone = bar.querySelector('.sc-gone');
            if (gone)
                play(gone, [{ opacity: 0, transform: 'scaleY(.4)' }, { opacity: 1, transform: 'none' }], { duration: 380, easing: EASE });
        }
    });
}
window.AIHubUI.startStorageChart = startStorageChart;
})();
