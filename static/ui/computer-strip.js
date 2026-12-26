/* Connections: a strip per computer of when it saved and handed work off, over the last 24 hours (hourly squares) or 7 days
   (six-hour squares). Brighter squares hold more saves; a dot marks a handoff sent or picked up. A square with saves opens
   the project saved last in it. Built from the portal's own reads plus the saves in recently updated projects. */
(() => {
const {$, api, el, getProjects, onApi, savesSince, play, plural} = window.AIHubUI;
const RANGES = {
    '24h': { bins: 24, ms: 3600e3, label: '24 h' },
    '7d': { bins: 28, ms: 6 * 3600e3, label: '7 days' },
};
let computers = [];
const labels = new Map();
let range = (() => { try {
    return localStorage.getItem('aihub-strip-range') === '7d' ? '7d' : '24h';
}
catch (e) {
    return '24h';
} })();
let model = null, seq = 0, played = '';
let panel, grid, axis, status, buttons;
function windowStart(r, now = Date.now()) {
    const d = new Date(now);
    if (r === '24h')
        d.setMinutes(0, 0, 0);
    else
        d.setHours(Math.floor(d.getHours() / 6) * 6, 0, 0, 0);
    return d.getTime() - (RANGES[r].bins - 1) * RANGES[r].ms;
}
const isWeb = (k) => /^(web|web browser|web portal)$/i.test(k);
async function load() {
    const mine = ++seq;
    const t0 = windowStart('7d');
    if (!model)
        status.textContent = 'Reading recent saves and handoffs…';
    const [saves, hands] = await Promise.all([
        savesSince(t0 / 1000).catch(() => []),
        api('handoffs_list', { limit: 100 }).catch(() => []),
    ]);
    if (mine !== seq)
        return;
    const rows = [], byKey = new Map(), byName = new Map(), extra = new Map();
    for (const pc of computers) {
        const clients = Array.isArray(pc?.clients) ? pc.clients : [];
        const row = { name: String(pc?.name || clients[0]?.label || clients[0]?.hostname || 'Computer'), computer: true, marks: [] };
        rows.push(row);
        if (pc?.id)
            byKey.set(String(pc.id), row);
        if (pc?.name)
            byName.set(String(pc.name).toLowerCase(), row);
        for (const c of clients) {
            if (c?.id)
                byKey.set(String(c.id), row);
            for (const n of [c?.label, c?.hostname])
                if (n)
                    byName.set(String(n).toLowerCase(), row);
        }
    }
    const other = (name) => {
        let r = extra.get(name);
        if (!r)
            extra.set(name, (r = { name, computer: false, marks: [] }));
        return r;
    };
    const inWindow = (t) => t * 1000 >= t0;
    for (const s of saves) {
        if (!inWindow(s.created))
            continue;
        const row = byKey.get(s.auth) ?? byName.get(s.device.toLowerCase()) ?? byName.get(s.auth.toLowerCase())
            ?? other(isWeb(s.auth) || isWeb(s.device) ? 'Web portal' : s.device || labels.get(s.auth) || s.auth || 'Other');
        row.marks.push({ t: s.created, kind: 'save', project: s.project, name: s.name });
    }
    const names = new Map(getProjects().map(p => [p.id, p.name]));
    for (const h of Array.isArray(hands) ? hands : []) {
        const name = String(h?.project_name || names.get(h?.project) || h?.project || '');
        if (h?.created && inWindow(h.created)) {
            const from = String(h.from_device || '');
            (byKey.get(from) ?? other(isWeb(from) ? 'Web portal' : h.from_label || labels.get(from) || 'Other')).marks.push({ t: h.created, kind: 'sent', project: h.project, name });
        }
        if (h?.claimed && h?.claimed_by && inWindow(h.claimed)) {
            const by = String(h.claimed_by);
            (byKey.get(by) ?? other(h.claimed_label || labels.get(by) || 'Other')).marks.push({ t: h.claimed, kind: 'picked', project: h.project, name });
        }
    }
    model = [...rows, ...[...extra.values()].sort((a, b) => b.marks.length - a.marks.length)];
    render();
}
function span(t, ms) {
    const a = new Date(t), b = new Date(t + ms);
    const hour = (d) => d.toLocaleTimeString([], { hour: 'numeric' });
    return ms > 3600e3 ? `${a.toLocaleDateString([], { weekday: 'short' })} ${hour(a)} to ${hour(b)}` : `${hour(a)} to ${hour(b)}`;
}
function tip(row, saves, hands, t, ms) {
    const bits = [];
    if (saves.length)
        bits.push(`${plural(saves.length, 'save')} (${[...new Set(saves.map(m => m.name))].join(', ')})`);
    const sent = hands.filter(m => m.kind === 'sent').length, picked = hands.length - sent;
    if (sent)
        bits.push(`${plural(sent, 'handoff')} sent`);
    if (picked)
        bits.push(`${plural(picked, 'handoff')} picked up`);
    return `${row.name} · ${span(t, ms)}: ${bits.length ? bits.join(', ') : 'nothing'}`;
}
function render() {
    if (!model)
        return;
    const R = RANGES[range], t0 = windowStart(range), now = Date.now();
    const fresh = played !== range;
    played = range;
    const rows = model.filter(r => r.computer || r.marks.some(m => m.t * 1000 >= t0));
    const bins = rows.map(r => {
        const b = Array.from({ length: R.bins }, () => ({ saves: [], hands: [] }));
        for (const m of r.marks) {
            const i = Math.floor((m.t * 1000 - t0) / R.ms);
            if (i >= 0 && i < R.bins)
                (m.kind === 'save' ? b[i].saves : b[i].hands).push(m);
        }
        return b;
    });
    const top = Math.max(1, ...bins.flat().map(c => c.saves.length));
    grid.replaceChildren();
    let any = false;
    rows.forEach((r, ri) => {
        const b = bins[ri];
        const nSaves = b.reduce((a, c) => a + c.saves.length, 0), nHands = b.reduce((a, c) => a + c.hands.length, 0);
        any ||= !!(nSaves || nHands);
        const line = el('div', 'cs-row');
        const label = el('div', 'cs-label');
        label.append(el('strong', 'cs-name', r.name), el('span', 'cs-sub', [nSaves ? plural(nSaves, 'save') : '', nHands ? plural(nHands, 'handoff') : ''].filter(Boolean).join(' · ') || 'Quiet'));
        const track = el('div', 'cs-track');
        track.setAttribute('aria-hidden', 'true');
        track.style.setProperty('--bins', String(R.bins)); // hub 1.312.6: 28 squares for 7 days, else the last four fall onto a second line
        b.forEach((c, i) => {
            const cell = el('span', 'cs-cell');
            if (c.saves.length) {
                cell.classList.add('has-saves');
                cell.style.setProperty('--v', `${Math.round((0.3 + 0.7 * Math.sqrt(c.saves.length / top)) * 100)}%`);
                const last = c.saves.reduce((a, m) => (m.t > a.t ? m : a));
                cell.onclick = () => { openProject(last.project).catch(() => { }); };
            }
            if (c.hands.length)
                cell.append(el('i', 'cs-hand'));
            if (c.saves.length || c.hands.length) {
                cell.title = tip(r, c.saves, c.hands, t0 + i * R.ms, R.ms);
                if (fresh)
                    play(cell, [{ transform: 'scale(.2)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 340, delay: Math.min(900, (ri * R.bins + i) * 7), easing: 'cubic-bezier(.3,1.5,.5,1)', fill: 'backwards' });
            }
            track.append(cell);
        });
        const nowAt = Math.min(100, ((now - t0) / (R.bins * R.ms)) * 100);
        const mark = el('span', 'cs-now');
        mark.style.left = `${nowAt}%`;
        track.append(mark);
        line.append(label, track);
        grid.append(line);
    });
    axis.replaceChildren();
    for (let i = 0; i < R.bins; i++) {
        const d = new Date(t0 + i * R.ms);
        if ((range === '24h' ? d.getHours() % 6 : d.getHours()) || i / R.bins > 0.88)
            continue;
        const tick = el('span', 'cs-tick', range === '24h' ? d.toLocaleTimeString([], { hour: 'numeric' }) : d.toLocaleDateString([], { weekday: 'short' }));
        tick.style.left = `${(i / R.bins) * 100}%`;
        axis.append(tick);
    }
    status.textContent = rows.length ? (any ? '' : `No saves or handoffs in the last ${R.label}.`) : 'No computers yet.';
    for (const k of Object.keys(buttons))
        buttons[k].setAttribute('aria-pressed', String(k === range));
    panel.hidden = false;
}
function startComputerStrip() {
    const columns = $('computers-panel') ?? $('tokens')?.closest('.columns');
    if (!columns)
        return;
    panel = el('article', 'panel cs');
    panel.id = 'computer-activity';
    panel.hidden = true;
    const head = el('div', 'panel-heading');
    const words = el('div');
    words.append(el('h2', '', 'Activity by computer'), el('p', 'muted small-note', 'When each computer saved and handed work off.'));
    const group = el('div', 'cs-range');
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', 'Time range');
    buttons = {};
    for (const k of Object.keys(RANGES)) {
        const b = el('button', 'sm', RANGES[k].label);
        b.type = 'button';
        b.onclick = () => {
            range = k;
            try {
                localStorage.setItem('aihub-strip-range', k);
            }
            catch (e) { /* not kept */ }
            render();
        };
        buttons[k] = b;
        group.append(b);
    }
    head.append(words, group);
    grid = el('div', 'cs-grid');
    const axisRow = el('div', 'cs-row cs-axisrow');
    axis = el('div', 'cs-axis');
    axis.setAttribute('aria-hidden', 'true');
    axisRow.append(el('span', 'cs-label'), axis);
    const key = el('p', 'cs-key');
    key.setAttribute('aria-hidden', 'true');
    key.append(el('i', 'cs-cell has-saves'), 'more saves, brighter', el('i', 'cs-cell cs-keyhand'), 'handoff', el('i', 'cs-keynow'), 'now');
    status = el('p', 'muted small-note cs-status');
    status.setAttribute('aria-live', 'polite');
    panel.append(head, grid, axisRow, key, status);
    columns.after(panel);
    onApi((op, _args, r) => {
        if (op === 'tokens_list' && Array.isArray(r))
            for (const t of r)
                if (t?.id)
                    labels.set(String(t.id), String(t.label || t.id));
        // Draw only on the Connect devices page: the other pages read the same list for their own panels.
        if (op === 'computers_list' && Array.isArray(r)) {
            computers = r;
            if (document.body.dataset.view === 'connections')
                load().catch(e => console.warn('[ui] computer activity', e));
        }
    });
    // The squares move with the clock: keep "now" at the right edge while the page stays open.
    setInterval(() => { if (!panel.hidden && document.body.dataset.view === 'connections')
        render(); }, 5 * 60e3);
}
window.AIHubUI.startComputerStrip = startComputerStrip;
})();
