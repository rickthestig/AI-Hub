/* Project cards: a line of saves per day over the last 30 days, drawn above each card's footer once the card scrolls into view. */
(() => {
const {$, el, getProjects, watch, whenVisible, perDay, activitySaves, onWidth, play, plural, svg} = window.AIHubUI;
const DAYS = 30, H = 30;
const drawnOnce = new Set();
const drawn = new WeakMap();
function shown() {
    const all = getProjects();
    const archived = typeof showArchived !== 'undefined' && !!showArchived;
    return all.filter(p => archived || !p.archived);
}
function draw(box, counts, key) {
    drawn.set(box, counts);
    const W = Math.max(120, Math.round(box.clientWidth || 240)), n = counts.length, max = Math.max(1, ...counts);
    const x = (i) => (i / (n - 1)) * (W - 4) + 2;
    const y = (v) => H - 3 - (v / max) * (H - 8);
    const line = 'M' + counts.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('L');
    const area = `${line}L${x(n - 1).toFixed(1)},${H}L${x(0).toFixed(1)},${H}Z`;
    const total = counts.reduce((a, b) => a + b, 0);
    const pic = svg('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', 'aria-hidden': 'true', focusable: 'false' });
    const base = svg('line', { x1: 2, x2: W - 2, y1: H - 3, y2: H - 3, class: 'spark-base' });
    const fill = svg('path', { d: area, class: 'spark-area' });
    const stroke = svg('path', { d: line, class: 'spark-line', pathLength: 1 });
    pic.append(base, fill, stroke);
    if (counts[n - 1])
        pic.append(svg('circle', { cx: x(n - 1), cy: y(counts[n - 1]), r: 2.6, class: 'spark-dot' }));
    const peak = Math.max(...counts);
    const cap = el('span', 'spark-cap', total ? `${plural(total, 'save')} in the last 30 days` : 'No saves in the last 30 days');
    if (total && peak > 1)
        cap.append(el('span', 'spark-peak', ` · up to ${peak} a day`));
    box.classList.toggle('is-quiet', !total);
    box.replaceChildren(pic, cap);
    if (!key || drawnOnce.has(key))
        return;
    drawnOnce.add(key);
    play(stroke, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 900, easing: 'cubic-bezier(.2,.7,.2,1)' });
    play(fill, [{ opacity: 0 }, { opacity: 1 }], { duration: 600, delay: 300, fill: 'backwards' });
}
function attach() {
    const list = $('project-list');
    if (!list)
        return;
    const cards = [...list.querySelectorAll('.card')];   // hub 1.295.0: also those in a group
    const projects = shown(), byId = new Map(projects.map(p => [p.id, p])), byName = new Map(projects.map(p => [String(p.name), p]));
    cards.forEach((card, i) => {
        if (card.querySelector('.spark'))
            return;
        const name = card.querySelector('h2')?.textContent ?? '';
        const p = byId.get(card.dataset.pid) || (projects[i] && String(projects[i].name) === name ? projects[i] : byName.get(name));
        if (!p)
            return;
        const box = el('span', 'spark');
        card.insertBefore(box, card.querySelector('.card-foot'));
        const key = `${p.id}:${p.revision}`;
        if (!p.revision) {
            draw(box, new Array(DAYS).fill(0), key);
            return;
        }
        const stop = whenVisible(box, () => {
            stop();
            activitySaves(p, DAYS).then(list => { if (box.isConnected)
                draw(box, perDay(list, DAYS), key); }).catch(() => box.remove());
        });
    });
}
function startSparks() {
    const list = $('project-list');
    if (!list)
        return;
    watch('project-list', attach);
    attach();
    // Cards change width with the window: redraw the lines (without animating) so they never stretch.
    onWidth(list, () => list.querySelectorAll('.spark').forEach(box => { const c = drawn.get(box); if (c)
        draw(box, c, null); }));
}
window.AIHubUI.startSparks = startSparks;
})();
