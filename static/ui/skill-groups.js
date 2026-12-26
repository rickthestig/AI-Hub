/* Skills: chips for the families in the library (the part of a skill's name before its first "-", such as remotion or penpot), above the
   Library list, under By name since hub 1.291.0. A chip fills the page's own filter box, so the count and the list follow it as when you type. */
(() => {
const U = window.AIHubUI, {$, el, watch, cachedRead} = U;
const MIN = 3, MAX_CHIPS = 10;
let row = null, fold = null, groups = [];

function names() {
  if (typeof skillList !== 'undefined' && Array.isArray(skillList) && skillList.length) return Promise.resolve(skillList.map(s => String(s.name || '')));
  return cachedRead('skill_catalog', {}, 60e3).then(r => (Array.isArray(r) ? r : (r && Array.isArray(r.skills) ? r.skills : [])).map(s => String(s.name || '')));
}
function family(name) {
  const m = /^([a-z0-9]+)[-_:.]/i.exec(name);
  return m ? m[1].toLowerCase() : '';
}
function paint() {
  if (!row) return;
  const f = $('skill-filter'), q = f ? f.value.trim().toLowerCase() : '';
  for (const b of row.querySelectorAll('button')) b.setAttribute('aria-pressed', String((b.dataset.q || '') === q));
}
function pick(q) {
  const f = $('skill-filter');
  if (!f) return;
  f.value = q;
  f.dispatchEvent(new Event('input', {bubbles: true}));
  paint();
}
function render(list) {
  const counts = new Map();
  for (const n of list) { const k = family(n); if (k) counts.set(k, (counts.get(k) || 0) + 1); }
  const next = [...counts].filter(([, n]) => n >= MIN).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, MAX_CHIPS);
  const key = JSON.stringify(next);
  if (key === JSON.stringify(groups) && row && row.isConnected) return paint();
  groups = next;
  const box = $('skill-list');
  if (!box) return;
  if (!groups.length) { if (fold) fold.hidden = true; return; }
  if (!row) {
    row = el('div', 'skill-groups');
    row.id = 'skill-groups';
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', 'Skill families');
    fold = el('details', 'again-more skill-families');
    fold.append(el('summary', '', 'By the first word of the name'), row);
    box.before(fold);
  }
  fold.hidden = false;
  const all = el('button', 'chip', 'All ' + list.length);
  all.type = 'button';
  all.dataset.q = '';
  all.onclick = () => pick('');
  const chips = groups.map(([k, n]) => {
    const b = el('button', 'chip');
    b.type = 'button';
    b.dataset.q = k + '-';
    b.title = `Show the ${n} skills whose names start with ${k}-`;
    b.append(el('span', '', k), el('span', 'chip-n', String(n)));
    b.onclick = () => pick(k + '-');
    return b;
  });
  row.replaceChildren(all, ...chips);
  paint();
}
function refresh() { names().then(render).catch(() => {}); }

function startSkillGroups() {
  if (!$('skill-list') || !$('skill-filter')) return;
  watch('skill-list', refresh);
  $('skill-filter').addEventListener('input', paint);
  refresh();
}
U.startSkillGroups = startSkillGroups;
})();
