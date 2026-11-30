/* Memories: a bar of where the memories live, hub-wide or per project, sized by how many each scope holds. Pressing a part
   shows only those memories (it sets the page's own scope filter); pressing it again shows all. Uses the list the page has
   read (memory_catalog), so it makes no read of its own. The parts glide to new sizes with a CSS transition. */
(() => {
const {$, el, onApi} = window.AIHubUI;
const TONES = ['--accent', '--info', '--warn', '--success', '--neutral', '--danger'];
let box, bar, legend, rows = [];

function scopes() {
  const by = new Map();
  for (const m of rows) {
    const key = m.hub_wide ? '' : m.project_id;
    const s = by.get(key) || {key, label: m.hub_wide ? 'Hub-wide' : m.project_name || m.project_id, count: 0};
    s.count++;
    by.set(key, s);
  }
  return [...by.values()].sort((a, b) => (a.key === '' ? -1 : b.key === '' ? 1 : b.count - a.count));
}
function pick(key) {
  const sel = $('memory-scope');
  if (!sel) return;
  if (![...sel.options].some(o => o.value === key)) { try { fillScopeSelects(); } catch (e) { /* portal not ready */ } }
  if (![...sel.options].some(o => o.value === key)) return;
  sel.value = sel.value === key ? '*' : key;
  sel.dispatchEvent(new Event('change', {bubbles: true}));
}
function draw() {
  if (!box) return;
  const segs = scopes(), total = segs.reduce((n, s) => n + s.count, 0);
  box.hidden = !total;
  if (!total) return;
  const scope = ($('memory-scope') || {}).value || '*';
  const old = new Map([...bar.children].map(c => [c.dataset.key, c]));
  const nodes = segs.map((s, i) => {
    let b = old.get(s.key);
    if (!b) {
      b = document.createElement('button');
      b.type = 'button';
      b.className = 'scope-seg';
      b.dataset.key = s.key;
      b.onclick = () => pick(s.key);
      b.style.flexBasis = '0%';
    }
    b.style.setProperty('--seg', `var(${TONES[i % TONES.length]})`);
    b.setAttribute('aria-label', `${s.label}: ${s.count} memor${s.count === 1 ? 'y' : 'ies'}. ${scope === s.key ? 'Show all memories.' : 'Show only these.'}`);
    b.setAttribute('aria-pressed', String(scope === s.key));
    b.title = `${s.label}: ${s.count}`;
    b.textContent = s.count >= 2 ? String(s.count) : '';
    return b;
  });
  bar.replaceChildren(...nodes);
  // Set the sizes in the next frame, so a new part grows from nothing.
  requestAnimationFrame(() => nodes.forEach((n, i) => { n.style.flexBasis = `${((segs[i].count / total) * 100).toFixed(3)}%`; }));
  legend.replaceChildren(...segs.map((s, i) => {
    const li = el('li');
    const dot = el('span', 'scope-dot');
    dot.style.setProperty('--seg', `var(${TONES[i % TONES.length]})`);
    li.append(dot, document.createTextNode(`${s.label} · ${s.count}`));
    return li;
  }));
}

function startMemoryScopes() {
  const home = $('memory-summary-panel') || $('memory-list');
  if (!home) return;
  box = el('div', 'scopes');
  box.id = 'memory-scopes';
  box.hidden = true;
  bar = el('div', 'scope-bar');
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Memories by scope: press one to show only those');
  legend = el('ul', 'scope-legend');
  box.append(bar, legend);
  if (home.id === 'memory-list') home.before(box);
  else { const t = home.querySelector('h3'); if (t) t.after(box); else home.prepend(box); }
  onApi((op, _a, r) => { if (op === 'memory_catalog' && Array.isArray(r)) { rows = r; draw(); } });
  const sel = $('memory-scope');
  if (sel) sel.addEventListener('change', () => setTimeout(draw, 0));
  if (typeof memoryList !== 'undefined' && memoryList.length) { rows = memoryList; draw(); }
}
window.AIHubUI.startMemoryScopes = startMemoryScopes;
})();
