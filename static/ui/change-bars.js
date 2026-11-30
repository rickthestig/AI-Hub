/* Diff dialog: one bar for how the files changed between two revisions, then added and removed lines for the files that
   changed most (up to ten, read the same way the dialog reads one file). A row opens that file's diff below. */
(() => {
const {$, api, el, getCurrent, onApi, eachLimited, play, plural} = window.AIHubUI;
const MAX_FILES = 10;
let seq = 0;
function countLines(diff) {
    let adds = 0, dels = 0, inHunk = false;
    for (const line of diff.split('\n')) {
        if (line.startsWith('@@')) {
            inHunk = true;
            continue;
        }
        if (!inHunk)
            continue;
        if (line[0] === '+')
            adds++;
        else if (line[0] === '-')
            dels++;
    }
    return { adds, dels };
}
function openPath(path) {
    const b = [...document.querySelectorAll('#diff-paths .file')].find(x => x.querySelector('.file-name')?.textContent === path);
    if (b) {
        b.scrollIntoView?.({ block: 'nearest' });
        b.click();
    }
}
function host() {
    let box = $('diff-bars');
    if (!box) {
        box = el('section', 'db');
        box.id = 'diff-bars';
        box.setAttribute('aria-label', 'Size of the changes');
        $('diff-paths')?.before(box);
    }
    return box;
}
function fileBar(d) {
    const parts = [
        ['db-add', d.added.length, 'added'], ['db-del', d.removed.length, 'removed'], ['db-chg', d.changed.length, 'changed'], ['db-same', Number(d.unchanged) || 0, 'unchanged'],
    ];
    const bar = el('div', 'db-files');
    bar.setAttribute('role', 'img');
    bar.setAttribute('aria-label', parts.filter(p => p[1]).map(p => `${p[1]} ${p[2]}`).join(', ') + ' files');
    parts.forEach(([cls, n, word], i) => {
        if (!n)
            return;
        const seg = el('span', cls);
        seg.style.flexGrow = String(n);
        seg.title = `${plural(n, 'file')} ${word}`;
        bar.append(seg);
        play(seg, [{ transform: 'scaleX(0)' }, { transform: 'none' }], { duration: 420, delay: 70 * i, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards' });
    });
    return bar;
}
function rows(list, total) {
    const max = Math.max(1, ...list.map(c => c.adds + c.dels));
    const wrap = el('div', 'db-rows');
    list.forEach((c, i) => {
        const b = el('button', `db-row db-${c.kind}`);
        b.type = 'button';
        b.title = `Show the changes in ${c.path}`;
        const name = el('span', 'db-path');
        const cut = c.path.lastIndexOf('/');
        if (cut >= 0)
            name.append(el('span', 'db-dir', c.path.slice(0, cut + 1)));
        name.append(el('span', 'db-base', c.path.slice(cut + 1)));
        const nums = el('span', 'db-nums');
        const track = el('span', 'db-track');
        track.setAttribute('aria-hidden', 'true');
        if (c.binary)
            nums.append(el('span', 'db-bin', 'binary'));
        else {
            nums.append(el('span', 'db-plus', `+${c.adds.toLocaleString()}${c.cut ? '+' : ''}`), el('span', 'db-minus', `−${c.dels.toLocaleString()}${c.cut ? '+' : ''}`));
            const a = el('span', 'db-a'), r = el('span', 'db-r');
            a.style.width = `${(c.adds / max) * 100}%`;
            r.style.width = `${(c.dels / max) * 100}%`;
            track.append(a, r);
            [a, r].forEach(s => play(s, [{ transform: 'scaleX(0)' }, { transform: 'none' }], { duration: 460, delay: 40 * i + 120, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards' }));
        }
        b.setAttribute('aria-label', `${c.path}: ${c.binary ? 'binary file' : `${plural(c.adds, 'line')} added, ${c.dels.toLocaleString()} removed${c.cut ? ', diff cut short' : ''}`}`);
        b.append(name, nums, track);
        b.onclick = () => openPath(c.path);
        wrap.append(b);
    });
    const head = el('div', 'db-head');
    head.append(el('strong', '', 'Lines changed'), el('span', 'db-sub', total > list.length ? `the ${list.length} biggest of ${plural(total, 'file')}` : `${plural(total, 'file')}, biggest first`));
    return [head, wrap];
}
async function show(d, args) {
    const mine = ++seq, box = host(), c = getCurrent();
    const changed = Array.isArray(d?.changed) ? d.changed : [], added = Array.isArray(d?.added) ? d.added : [], removed = Array.isArray(d?.removed) ? d.removed : [];
    if (!changed.length && !added.length && !removed.length) {
        box.hidden = true;
        return;
    }
    box.hidden = false;
    const wait = el('p', 'db-wait', 'Counting changed lines…');
    box.replaceChildren(fileBar(d), wait);
    const pick = [
        ...changed.map(path => ({ path, kind: 'changed' })), ...added.map(path => ({ path, kind: 'added' })), ...removed.map(path => ({ path, kind: 'removed' })),
    ].slice(0, MAX_FILES).map(p => ({ ...p, adds: 0, dels: 0, binary: false, cut: false }));
    const project = args?.project_id ?? c?.id, a = d.a ?? args?.a, b = d.b ?? args?.b;
    const alive = () => mine === seq; // another comparison opened: stop reading for this one
    await eachLimited(pick, 3, async (item) => {
        const r = await api('diff_revisions', { project_id: project, a, b, path: item.path });
        const f = r?.file ?? {};
        if (f.binary)
            item.binary = true;
        else if (f.diff)
            Object.assign(item, countLines(String(f.diff)), { cut: !!f.truncated });
    }, alive);
    if (mine !== seq)
        return;
    const list = pick.filter(p => p.binary || p.adds || p.dels).sort((x, y) => (y.adds + y.dels) - (x.adds + x.dels));
    if (!list.length) {
        wait.remove();
        return;
    }
    wait.replaceWith(...rows(list, changed.length + added.length + removed.length));
}
function startChangeBars() {
    if (!$('diff-paths'))
        return;
    onApi((op, args, r) => {
        if (op !== 'diff_revisions' || args?.path || !r)
            return;
        // After the dialog has filled in its own list.
        setTimeout(() => { show(r, args).catch(e => console.warn('[ui] change bars', e)); }, 0);
    });
}
window.AIHubUI.startChangeBars = startChangeBars;
})();
