/* Projects: sort the cards (last updated, name, most saves) and pin the ones you use most to the top. Pins and the sort are kept in this
   browser only. Pin or unpin from a project's page; on the list, Alt+Left and Alt+Right move a focused pinned card. Each card's
   "Latest" line shows its whole text on hover. Nothing here saves anything to the hub. */
(() => {
const U = window.AIHubUI, {$, el, watch, onView, getCurrent, getProjects} = U;
const PIN_KEY = 'aihub-pins', SORT_KEY = 'aihub-project-sort';
const SORTS = [['updated', 'Last updated'], ['name', 'Name'], ['saves', 'Most saves']];
const read = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* this visit only */ } };
let pins = read(PIN_KEY, []).filter(x => typeof x === 'string');
let sort = read(SORT_KEY, 'updated');
if (!SORTS.some(([k]) => k === sort)) sort = 'updated';

function shownProjects() {
  const archived = typeof showArchived !== 'undefined' && !!showArchived;
  return getProjects().filter(p => archived || !p.archived);
}
/** Tag each card with its project id once (a fresh render lists cards in the order of the projects it shows). */
function tag(cards) {
  const ps = shownProjects(), byName = new Map(ps.map(p => [String(p.name), p]));
  cards.forEach((card, i) => {
    if (card.dataset.pid) return;
    const name = card.querySelector('h2')?.textContent ?? '';
    const p = ps[i] && String(ps[i].name) === name ? ps[i] : byName.get(name);
    if (p) card.dataset.pid = p.id;
  });
}
function compare(a, b) {
  const pa = pins.indexOf(a.id), pb = pins.indexOf(b.id);
  if (pa >= 0 || pb >= 0) return (pa < 0 ? 1e9 : pa) - (pb < 0 ? 1e9 : pb);
  if (sort === 'name') return String(a.name).localeCompare(String(b.name), undefined, {sensitivity: 'base', numeric: true});
  if (sort === 'saves') return (b.revision || 0) - (a.revision || 0) || (b.updated || 0) - (a.updated || 0);
  return (b.updated || 0) - (a.updated || 0);
}
function arrange() {
  const list = $('project-list');
  if (list) for (const box of [list, ...list.querySelectorAll('.pg-cards')]) arrangeIn(box);   // hub 1.295.0: each group of projects by itself
}
function arrangeIn(list) {
  const cards = [...list.querySelectorAll(':scope > .card')];
  if (!cards.length) return;
  tag(cards);
  const byId = new Map(getProjects().map(p => [p.id, p]));
  for (const card of cards) {
    const p = byId.get(card.dataset.pid), pinned = !!p && pins.includes(p.id);
    card.classList.toggle('is-pinned', pinned);
    const badges = card.querySelector('.badges');
    let badge = card.querySelector('.pin-badge');
    if (pinned && !badge && badges) { badge = el('span', 'badge pin-badge', 'Pinned'); badges.prepend(badge); }
    if (!pinned && badge) badge.remove();
    if (pinned) card.setAttribute('aria-keyshortcuts', 'Alt+ArrowLeft Alt+ArrowRight'); else card.removeAttribute('aria-keyshortcuts');
    const latest = card.querySelector('small.latest');
    if (latest && !latest.title) latest.title = latest.textContent;
  }
  const want = cards.slice().sort((x, y) => {
    const a = byId.get(x.dataset.pid), b = byId.get(y.dataset.pid);
    if (!a || !b) return (a ? -1 : 0) - (b ? -1 : 0);
    return compare(a, b);
  });
  if (want.every((c, i) => c === cards[i])) return;
  // Moving the cards wakes the list watcher once more; by then the order is right and nothing moves.
  const focused = document.activeElement;
  list.append(...want);
  if (focused && want.includes(focused)) focused.focus({preventScroll: true});
}

function toolbar() {
  const list = $('project-list');
  if (!list || $('project-order')) return;
  const row = el('div', 'order-row');
  row.id = 'project-order';
  const label = el('label', 'order-sort');
  label.append(el('span', '', 'Sort'));
  const select = el('select', 'order-select');
  select.id = 'project-sort';
  for (const [k, text] of SORTS) { const o = el('option', '', text); o.value = k; if (k === sort) o.selected = true; select.append(o); }
  select.onchange = () => { sort = select.value; write(SORT_KEY, sort); arrange(); };
  label.append(select);
  const hint = el('span', 'order-hint muted', '');
  row.append(label, hint);
  const line = document.querySelector('#projects-view>.toggle-row');   // hub 1.291.0: one row with List, Explorer and the filter
  if (line) line.append(row); else list.before(row);
  const plain = $('project-sort-plain');   // the default look's own sort menu (static/js/projects.js), when it was made first
  if (plain) plain.parentNode.hidden = true;
  const paintHint = () => { hint.textContent = pins.length ? `${pins.length} pinned · Alt+←/→ moves a pinned card` : ''; select.title = 'Pin a project from its page to keep it first.'; };
  paintHint();
  U.__paintPinHint = paintHint;
}

function setPins(next) {
  pins = next;
  write(PIN_KEY, pins);
  if (U.__paintPinHint) U.__paintPinHint();
  if (typeof window.pgAgain === 'function' && document.querySelector('#project-list .pg-cards')) window.pgAgain();   // hub 1.298.0: in groups, the pinned ones are a part of their own
  arrange();
}
function pinButton() {
  const actions = document.querySelector('#detail-view .project-actions');
  if (!actions || $('pin-project')) return;
  const b = el('button', 'pin-toggle');
  b.id = 'pin-project';
  b.type = 'button';
  const paint = () => {
    const p = getCurrent(), on = !!(p && pins.includes(p.id));
    b.textContent = on ? 'Pinned' : 'Pin';
    b.setAttribute('aria-label', 'Pin to the top of Projects');
    b.setAttribute('aria-pressed', String(on));
    b.title = on ? 'Stop keeping this project first on the Projects page' : 'Keep this project first on the Projects page (this browser only)';
  };
  b.onclick = () => {
    const p = getCurrent();
    if (!p) return;
    setPins(pins.includes(p.id) ? pins.filter(x => x !== p.id) : [...pins, p.id]);
    paint();
    if (typeof notice === 'function') notice(pins.includes(p.id) ? `Pinned ${p.name || 'this project'} to the top of Projects.` : `Unpinned ${p.name || 'this project'}.`);
  };
  const more = $('project-more-button');   // hub 1.286.0: Pin stays in sight, before the header's More
  if (more && more.parentNode && more.parentNode.parentNode === actions) more.parentNode.before(b); else actions.append(b);
  paint();
  watch('project-name', paint, {childList: true, characterData: true, subtree: true});
  onView('detail', paint);
}
function keys() {
  const list = $('project-list');
  if (!list) return;
  list.addEventListener('keydown', e => {
    if (!e.altKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    const card = e.target.closest && e.target.closest('.card');
    const id = card && card.dataset.pid, i = pins.indexOf(id);
    if (i < 0) return;
    e.preventDefault();
    const j = i + (e.key === 'ArrowLeft' ? -1 : 1);
    if (j < 0 || j >= pins.length) return;
    const next = pins.slice();
    [next[i], next[j]] = [next[j], next[i]];
    setPins(next);
    (card.isConnected ? card : [...list.querySelectorAll('.card')].find(x => x.dataset.pid === id) || list).focus({preventScroll: true});   // hub 1.298.0: the groups may have been drawn again
  });
}

function startProjectOrder() {
  if (!$('project-list')) return;
  // Forget pins of projects that are gone, once the list has loaded.
  const prune = () => { const ids = new Set(getProjects().map(p => p.id)); if (ids.size && pins.some(x => !ids.has(x))) setPins(pins.filter(x => ids.has(x))); };
  toolbar();
  pinButton();
  keys();
  if (pins.length && typeof window.pgAgain === 'function') window.pgAgain();   // hub 1.295.0: with groups, the pinned ones are a part of their own
  watch('project-list', () => { prune(); arrange(); });
  arrange();
}
U.startProjectOrder = startProjectOrder;
})();
