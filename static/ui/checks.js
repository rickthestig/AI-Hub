/* Status: "Checks", one line per thing worth knowing about the hub right now (backup, disk, computers, client versions,
   device tasks, handoffs, agent limits), each with what to do about it; then saves per day over 14 days by computer count.
   Built from the reads the Status page already makes (hub_status, usage_list) plus computers_list and client_latest. */
(() => {
const {$, el, button, plural, ago, bytes, cachedRead, onApi, getProjects, activitySavesSince, perDay, barChart, growBars, isOnline, lastSeen} = window.AIHubUI;
const DAYS = 14;
let box, list, fineBox, fineList, chartBox, status = null, usage = [], seq = 0;

function older(mine, latest) {
  const n = v => (String(v).match(/\d+/g) || []).slice(0, 3).map(Number), a = n(mine), b = n(latest);
  for (let i = 0; i < 3; i++) if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) < (b[i] || 0);
  return false;
}
const goTo = id => () => { const b = $(id); if (b) b.click(); };
const scrollTo = id => () => { const n = $(id); if (n) n.scrollIntoView({behavior: 'smooth', block: 'start'}); };
// 1.74.0: device tasks and handoffs open in a pop-up from the Status figures (static/js/settings-page.js); scroll only on an older page.
const popTo = (key, id) => () => { if (typeof window.popupOpen === 'function' && document.getElementById('popup-' + key)) window.popupOpen(key); else scrollTo(id)(); };

function row(kind, title, detail, action) {
  const r = el('li', 'check check-' + kind);
  const dot = el('i', 'check-dot');
  dot.setAttribute('aria-hidden', 'true');
  const words = el('span', 'check-words');
  words.append(el('strong', '', title));
  if (detail) words.append(el('small', 'muted', detail));
  r.append(dot, words);
  if (action) { const b = button(action[0], 'sm'); b.onclick = action[1]; r.append(b); }
  const word = {ok: 'OK', warn: 'Worth a look', bad: 'Needs action'}[kind];
  r.setAttribute('aria-label', `${word}: ${title}${detail ? '. ' + detail : ''}`);
  return r;
}

function checks(s, pcs, latest) {
  const out = [], now = Date.now() / 1000;
  const bk = s.backup;
  if (bk) {
    const age = bk.last_ok ? now - bk.last_ok : Infinity, every = (bk.hours || 24) * 3600;
    if (bk.last_error) out.push(['bad', 'The last backup failed', String(bk.last_error), ['Back up now', () => { const b = document.querySelector('#status-view .section-title .backup-line button'); if (b) b.click(); }]]);
    else if (!bk.enabled) out.push(['warn', 'Scheduled backups are off', `${plural(bk.count || 0, 'backup')} kept`]);
    else if (age > 2 * every) out.push(['warn', bk.last_ok ? `Last backup ${ago(bk.last_ok)}` : 'No backup yet', `Scheduled every ${bk.hours} h`]);
    else out.push(['ok', `Backed up ${ago(bk.last_ok)}`, `${plural(bk.count || 0, 'backup')} kept · ${bytes(bk.bytes || 0)} · every ${bk.hours} h`]);
  }
  if (typeof s.free_bytes === 'number') {
    const gib = s.free_bytes / 2 ** 30;
    out.push([gib < 2 ? 'bad' : gib < 10 ? 'warn' : 'ok', `${bytes(s.free_bytes)} free on the hub's disk`, gib < 10 ? 'Prune old revisions or clean up unreferenced files below.' : '']);
  }
  const real = pcs.filter(p => p && p.id);
  if (real.length) {
    const away = real.filter(p => p.uses === 'sleeps' && !isOnline(p));   // 1.262.0: a computer that comes and goes is no warning
    const off = real.filter(p => p.uses !== 'sleeps' && now - lastSeen(p) > 86400), on = real.filter(isOnline), rest = away.map(p => `${p.name}: ${window.computerUse ? window.computerUse.word(p) : 'comes and goes'}`).join('. ');
    out.push([off.length ? 'warn' : 'ok', `${on.length} of ${plural(real.length, 'computer')} online now`,
      [off.length ? `Not seen for over a day: ${off.map(p => `${p.name} (${ago(lastSeen(p))})`).join(', ')}` : away.length ? '' : 'Every computer checked in within the last day.', rest].filter(Boolean).join('. '), ['Computers', goTo('connections-tab')]]);
    if (latest) {
      const behind = [], pinned = [];
      for (const p of real) for (const c of p.clients || []) {
        if (c.client_pin) pinned.push(`${c.label || p.name} (${c.client_pin})`);   // its owner chose to stay on that version
        else if (c.client && older(c.client, latest)) behind.push(`${c.label || p.name} (${c.client})`);
      }
      const kept = pinned.length ? `Pinned: ${pinned.join(', ')}` : '';
      // 1.307.0: an older client is worth a look when What is wrong says so (a week after the new one came), by the hub's own list (clients_late)
      if (behind.length && Array.isArray(s.clients_late) && !s.clients_late.length) out.push(['ok', `${latest} is new: ${plural(behind.length, 'client')} ${behind.length === 1 ? 'does' : 'do'} not have it yet`, [behind.join(', '), kept].filter(Boolean).join('. '), ['Update', goTo('connections-tab')]]);
      else if (behind.length) out.push(['warn', `${plural(behind.length, 'client')} behind ${latest}`, [behind.join(', '), kept].filter(Boolean).join('. '), ['Update', goTo('connections-tab')]]);
      else out.push(['ok', pinned.length ? `Every client is on ${latest} or pinned` : `Every client is on ${latest}`, kept]);
    }
  }
  if (s.tasks_failed_7d) out.push(['bad', `${plural(s.tasks_failed_7d, 'device task')} still ${s.tasks_failed_7d === 1 ? 'fails' : 'fail'}`, 'What was put right since is not counted. The failed rows are marked in Recent device tasks.', ['Show', popTo('tasks', 'task-list')]]);
  if (s.tasks_pending) out.push(['warn', `${plural(s.tasks_pending, 'device task')} waiting for a computer`, '', ['Show', popTo('tasks', 'task-list')]]);
  if (s.handoffs_pending) out.push(['warn', `${plural(s.handoffs_pending, 'handoff')} not picked up yet`, 'The receiving computer picks it up when it next checks in.', ['Show', popTo('handoffs', 'status-handoffs')]]);
  for (const u of usage) {
    if (u.resets && u.resets > now) out.push(['warn', `${u.agent} on ${u.label} hit its usage limit`, `Expected to reset ${new Date(u.resets * 1000).toLocaleString([], {weekday: 'short', hour: 'numeric', minute: '2-digit'})}`]);
  }
  const wrong = $('hub-health');   // 1.248.0: What is wrong at the top of the page says them, with a button for each
  if (!wrong || wrong.hidden) for (const w of s.warnings || []) out.push(['warn', String(w), '']);
  // Problems first, then the rest in the order above.
  const rank = {bad: 0, warn: 1, ok: 2};
  return out.map((c, i) => [c, i]).sort((a, b) => rank[a[0][0]] - rank[b[0][0]] || a[1] - b[1]).map(x => x[0]);
}

async function drawChart() {
  const mine = seq;
  const list = await activitySavesSince(Date.now() / 1000 - DAYS * 86400, getProjects()).catch(() => []);
  if (mine !== seq) return;
  const counts = perDay(list, DAYS), total = counts.reduce((a, b) => a + b, 0);
  const days = [];
  for (let i = 0; i < DAYS; i++) { const d = new Date(); d.setDate(d.getDate() - (DAYS - 1 - i)); days.push(d); }
  const {pic, bars} = barChart(counts, {height: 64, title: (v, i) => `${days[i].toLocaleDateString([], {weekday: 'short', month: 'short', day: 'numeric'})}: ${plural(v, 'save')}`});
  pic.setAttribute('aria-label', `Saves per day over the last ${DAYS} days: ${counts.join(', ')}`);
  const axis = el('div', 'ui-axis');
  axis.setAttribute('aria-hidden', 'true');
  axis.append(el('span', '', days[0].toLocaleDateString([], {month: 'short', day: 'numeric'})), el('span', '', 'today'));
  const busiest = Math.max(...counts);
  chartBox.replaceChildren(el('p', 'ui-chart-title', `${plural(total, 'save')} in the last ${DAYS} days${busiest > 1 ? ` · busiest day ${busiest}` : ''}`), pic, axis);
  growBars(bars);
}

async function load() {
  const mine = ++seq;
  if (!status) return;
  const [pcs, latest] = await Promise.all([cachedRead('computers_list').catch(() => []), cachedRead('client_latest', {}, 300e3).catch(() => ({}))]);
  if (mine !== seq) return;
  // 1.287.0: what is fine is one line that opens, so the list says what is worth a look
  const all = checks(status, Array.isArray(pcs) ? pcs : [], (latest && latest.client) || status.client || ''), fine = all.filter(c => c[0] === 'ok'), ask = all.filter(c => c[0] !== 'ok');
  list.replaceChildren(...ask.map(c => row(...c)));
  list.hidden = !ask.length;
  fineList.replaceChildren(...fine.map(c => row(...c)));
  fineBox.hidden = !fine.length;
  fineBox.firstElementChild.textContent = ask.length ? `Fine (${fine.length})` : `Everything is fine (${fine.length})`;
  box.hidden = false;
  drawChart().catch(() => {});
}

function startChecks() {
  const grid = $('status-grid');
  if (!grid) return;
  box = el('section', 'checks-wrap');
  box.id = 'hub-checks';
  box.hidden = true;
  const head = el('div', 'checks-cols');
  const left = el('article', 'panel ui-panel');
  left.append(el('h3', '', 'Checks'));
  list = el('ul', 'checks');
  fineBox = el('details', 'checks-fine');
  fineList = el('ul', 'checks');
  fineBox.append(el('summary'), fineList);
  left.append(list, fineBox);
  const right = el('article', 'panel ui-panel');
  right.append(el('h3', '', 'Saves per day'));
  chartBox = el('div', 'ui-chart');
  right.append(chartBox);
  head.append(left, right);
  box.append(head);
  if (!(window.AIHubWidgets && window.AIHubWidgets.place('checks', box))) grid.after(box);   // 1.92.0: in the widget section (static/js/widgets.js)
  onApi((op, _a, r) => {
    if (op === 'usage_list' && Array.isArray(r)) usage = r;
    if (op === 'hub_status' && r && document.body.dataset.view === 'status') { status = r; if (!(window.AIHubWidgets && window.AIHubWidgets.off('checks'))) load().catch(e => console.warn('[ui] checks', e)); }
  });
}
window.AIHubUI.startChecks = startChecks;
})();
