/* Projects: "Right now", one row of live facts above the project cards. Saves today and this week (with a 14-day bar chart),
   which computers are online, what is waiting for you, and the latest save. Reads: list_projects (the portal's own list),
   computers_list, hub_status, device_codes_waiting and the projects' save history. Every line that needs you opens the page to act on.
   1.97.0: each tile comes off on its own (Customize, static/js/widgets.js: AIHubWidgets.hidden('right-now')); a tile taken off makes no read. */
(() => {
const {$, el, button, plural, ago, cachedRead, onApi, onView, getProjects, activitySavesSince, perDay, barChart, growBars, isOnline, lastSeen, play} = window.AIHubUI;
const DAYS = 14;
let box, tiles, seq = 0, grown = false, lastSig = '', busy = false;
const W = () => window.AIHubWidgets;
const hiddenParts = () => new Set(W() && typeof W().hidden === 'function' ? W().hidden('right-now') : []);

function tile(cls, label) {
  const t = el('section', 'glance-tile ' + cls);
  t.append(el('h4', 'glance-label', label));
  return t;
}
function go(fn) { return () => { try { fn(); } catch (e) { /* the portal shows its own error */ } }; }
const openView = id => go(() => { const b = $(id); if (b) b.click(); });
const openWrong = go(() => { if (typeof window.statusGo === 'function') window.statusGo('wrong').catch(e => notice(e.message, true)); else $('status-tab').click(); });   // 1.248.0: What is wrong, at the top of Status

function savesTile(list) {
  const t = tile('glance-saves', 'Saves');
  const counts = perDay(list, DAYS), today = counts[DAYS - 1], week = counts.slice(-7).reduce((a, b) => a + b, 0);
  const big = el('p', 'glance-big');
  big.append(el('strong', '', String(today)), el('span', 'muted', ' today'));
  const days = [];
  for (let i = 0; i < DAYS; i++) { const d = new Date(); d.setDate(d.getDate() - (DAYS - 1 - i)); days.push(d); }
  const {pic, bars} = barChart(counts, {height: 40, title: (v, i) => `${days[i].toLocaleDateString([], {weekday: 'short', month: 'short', day: 'numeric'})}: ${plural(v, 'save')}`});
  pic.setAttribute('aria-label', `Saves per day over the last ${DAYS} days: ${counts.join(', ')}`);
  t.append(big, pic, el('p', 'glance-sub muted', `${plural(week, 'save')} in the last 7 days`));
  if (!grown) { grown = true; growBars(bars); }
  return t;
}
function computersTile(pcs) {
  const t = tile('glance-pcs', 'Computers');
  const real = pcs.filter(p => p && p.id);
  const on = real.filter(isOnline).length;
  const big = el('p', 'glance-big');
  big.append(el('strong', '', `${on} of ${real.length}`), el('span', 'muted', ' online'));
  const list = el('ul', 'glance-list');
  for (const pc of [...real].sort((a, b) => lastSeen(b) - lastSeen(a)).slice(0, 4)) {
    const li = el('li', isOnline(pc) ? 'is-on' : '');
    li.append(el('i', 'glance-dot'), el('span', 'glance-name', String(pc.name || 'Computer')), el('span', 'muted', isOnline(pc) ? 'online' : pc.uses === 'sleeps' && window.computerUse ? window.computerUse.word(pc) : ago(lastSeen(pc))));
    list.append(li);
  }
  if (real.length > 4) list.append(el('li', 'muted', `and ${real.length - 4} more`));
  if (!real.length) list.append(el('li', 'muted', 'No computers yet.'));
  const more = button('Manage computers', 'ghost sm glance-go');
  more.onclick = openView('connections-tab');
  t.append(big, list, more);
  return t;
}
function waitingTile(status, codes) {
  const t = tile('glance-wait', 'Waiting for you');
  const items = [];
  if (codes.length) items.push([`${plural(codes.length, 'computer')} waiting for sign-in approval`, 'Approve', openView('connections-tab')]);
  if (status.handoffs_pending) items.push([`${plural(status.handoffs_pending, 'handoff')} not picked up yet`, 'Status', openView('status-tab')]);
  if (status.tasks_failed_7d) items.push([`${plural(status.tasks_failed_7d, 'device task')} still ${status.tasks_failed_7d === 1 ? 'fails' : 'fail'}`, 'What is wrong', openWrong]);
  const bk = status.backup;
  if (bk && (bk.last_error || (bk.enabled && (!bk.last_ok || Date.now() / 1000 - bk.last_ok > 2 * 3600 * (bk.hours || 24))))) items.push([bk.last_error ? 'The last backup failed' : 'No recent backup', 'What is wrong', openWrong]);
  // 1.258.1: what has a line of its own above is not said again; the hub's alerts come first in warnings, in the same order
  const said = new Set((status.alerts || []).filter(a => (a.id === 'tasks-failed' && status.tasks_failed_7d) || (/^backup-(failed|stale)$/.test(a.id) && bk)).map(a => a.text));
  for (const w of (status.warnings || []).filter(w => !said.has(w)).slice(0, 2)) items.push([String(w), 'What is wrong', openWrong]);
  const big = el('p', 'glance-big');
  big.append(el('strong', '', String(items.length)), el('span', 'muted', items.length === 1 ? ' item' : ' items'));
  t.append(big);
  if (!items.length) { t.classList.add('is-clear'); t.append(el('p', 'glance-sub muted', 'Nothing needs you right now.')); return t; }
  const list = el('ul', 'glance-list glance-todo');
  for (const [text, label, fn] of items.slice(0, 4)) {
    const li = el('li');
    const b = button(label, 'sm');
    b.onclick = fn;
    li.append(el('span', 'glance-text', text), b);
    list.append(li);
  }
  t.append(list);
  return t;
}
function latestTile(list) {
  const t = tile('glance-last', 'Latest save');
  const p = [...getProjects()].filter(x => x.revision > 0).sort((a, b) => (b.updated || 0) - (a.updated || 0))[0];
  if (!p) { t.append(el('p', 'glance-sub muted', 'No saves yet.')); return t; }
  const last = p.last || {}, s = list.find(x => x.project === p.id && x.revision === p.revision);
  const open = button('', 'glance-open');
  open.append(el('strong', 'glance-name', String(p.name)), el('span', 'glance-summary', String(last.summary || (s && s.summary) || 'No summary')));
  open.title = 'Open ' + p.name;
  open.onclick = go(() => openProject(p.id));
  const who = [last.device || (s && s.device), last.model].filter(Boolean).join(' · ');
  t.append(open, el('p', 'glance-sub muted', `Revision ${p.revision} · ${ago(p.updated)}${who ? ' · ' + who : ''}`));
  return t;
}

async function load() {
  const mine = ++seq, off = hiddenParts();
  lastSig = [...off].sort().join(','); busy = true;
  const since = Date.now() / 1000 - DAYS * 86400;
  const w = typeof window.portalWho === 'function' ? await window.portalWho() : null;
  const canCodes = !off.has('waiting') && (typeof window.portalMay !== 'function' || window.portalMay('device_codes_waiting', w));
  const needSaves = !off.has('saves') || !off.has('latest');
  const [pcs, status, codes, list] = await Promise.all([
    off.has('computers') ? Promise.resolve([]) : cachedRead('computers_list').catch(() => []),
    off.has('waiting') ? Promise.resolve({}) : cachedRead('hub_status', {include_storage: false}).catch(() => cachedRead('hub_status')).catch(() => ({})),
    canCodes ? cachedRead('device_codes_waiting').catch(() => []) : Promise.resolve([]),
    needSaves ? activitySavesSince(since, getProjects()).catch(() => []) : Promise.resolve([]),
  ]).finally(() => { if (mine === seq) busy = false; });
  if (mine !== seq || !box) return;
  const parts = {saves: () => savesTile(list), computers: () => computersTile(Array.isArray(pcs) ? pcs : []),
    waiting: () => waitingTile(status || {}, Array.isArray(codes) ? codes : []), latest: () => latestTile(list)};
  const next = Object.keys(parts).filter(k => !off.has(k)).map(k => parts[k]());
  const first = !tiles.children.length;
  tiles.classList.toggle('is-partial', next.length < 4);
  tiles.replaceChildren(...next);
  box.hidden = false;
  if (first) next.forEach((n, i) => play(n, [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}], {duration: 320, delay: i * 50, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'backwards'}));
}

function startGlance() {
  const anchor = $('home-overview') || $('search-results');
  const page = $('home-overview') ? 'home' : 'projects';
  if (!anchor) return;
  box = el('section', 'glance');
  box.id = 'glance';
  box.setAttribute('aria-label', 'Right now');
  box.hidden = true;
  tiles = el('div', 'glance-grid');
  box.append(tiles);
  if (!(window.AIHubWidgets && window.AIHubWidgets.place('right-now', box))) anchor.after(box);   // 1.92.0: in the widget section (static/js/widgets.js)
  const again = () => (window.AIHubWidgets && window.AIHubWidgets.off('right-now') ? Promise.resolve() : load()).catch(e => console.warn('[ui] right now', e));
  onView(page, again);
  // 1.97.0: a tile taken off or put back, or Right now put back, draws it again (while the widget is visible).
  if (W() && typeof W().watch === 'function') W().watch(() => {
    const sig = [...hiddenParts()].sort().join(',');
    if (document.body.dataset.view === page && (sig !== lastSig || (box && box.hidden && !busy))) again();
  });
  // A fresh project list (Refresh, a save, a new project) refreshes the facts.
  onApi(op => { if (op === 'list_projects' && document.body.dataset.view === page) again(); });
}
window.AIHubUI.startGlance = startGlance;
})();
