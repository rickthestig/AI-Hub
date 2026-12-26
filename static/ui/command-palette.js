/* "Jump to": Ctrl+K (⌘K on a Mac), or the button at the bottom of the sidebar. One box to reach a view, a project, a skill or a common
   action by typing part of its name. From three letters on it also searches inside the hub (files, checkpoint notes, memories and handoffs,
   through static/js/search-all.js) and lists what it found under the name matches. It only moves around the portal and opens its own dialogs;
   it never saves anything.
   Hub 1.220.0: the Classic look loads this file alone (static/js/shortcuts.js, shortcutsJumpClassic), without core.js, so it brings its
   own small helpers when the layer's are not there; a phone opens it from the quick tools; other scripts add their own lines by pushing
   a function that returns [{label, hint, run, group}] onto window.jumpToExtras.
   Hub 1.227.0: pages, actions and settings come before projects and skills (see rank and results); a line from jumpToExtras may bring
   words (more text it is found by: the typed text anywhere in it, as Find a setting matches) and at (the Settings tab, or tab/panel, it
   opens, so that this file's own line for the same place is not listed twice). static/js/settings-page.js adds every Settings tab and
   panel that Find a setting finds this way (settingsJump).
   Hub 1.252.0: a line that depends on what is typed: push a function of the typed text onto window.jumpToTyped; its lines come first.
   Hub 1.300.0: files by name and what you opened last come from static/js/find-names.js (fdMix, fdRecentLines); AIHubUI.jumpAgain draws again when its answer is there.
   Hub 1.307.0: words in any order, everyday words and a wrong letter: static/js/word-match.js, shared with Find a setting. Review and Work Log are pages here.
   Hub 1.292.0: window.jumpToLast, the same for lines that come last: called with the typed text and how many lines match it well. */
(() => {
const U = window.AIHubUI = window.AIHubUI || {};
const $ = U.$ || (id => document.getElementById(id));
const el = U.el || ((tag, cls = '', text = '') => { const n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; });
const cachedRead = (op, args, ms) => (typeof U.cachedRead === 'function' ? U.cachedRead(op, args, ms) : window.api(op, args || {}));
const getProjects = () => (typeof U.getProjects === 'function' ? U.getProjects() : (typeof projects !== 'undefined' && Array.isArray(projects) ? projects : []));
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');
const VIEWS = [['home', 'Home'], ['projects', 'Projects'], ['connections', 'Connect devices'], ['board', 'Board'], ['review', 'Review'], ['talk', 'Talk'], ['skills', 'Skills'], ['memories', 'Memories'], ['status', 'Status'], ['work-log', 'Work Log']];
const MAX = 40, SETTINGS_MAX = 8;   // SETTINGS_MAX: the most lines found by their search words (the Settings panels) in one list
let dlg = null, input = null, list = null, shown = [], active = 0, skillNames = [], lines = null;
let found = [], foundFor = '', foundTimer = 0, foundSeq = 0;
const FOUND_KINDS = ['files', 'notes', 'memories', 'handoffs', 'board'];
const call = fn => (typeof run === 'function' ? run(fn) : fn)();
const navShown = id => { const b = $(id + '-tab'); return !!b && !b.hidden; };
const settingsTabShown = key => { const b = $('settings-tabs-' + key); return !!b && !b.hidden; };
const signinShown = () => { const b = $('signin-link'); return !!b && !b.hidden; };
const may = op => typeof window.portalMay === 'function' ? window.portalMay(op) : true;
const tab = name => () => { const b = $(name + '-tab'); if (b && !b.hidden) b.click(); };
const focusLater = id => setTimeout(() => { const f = $(id); if (f) { if (window.revealIn) window.revealIn(f); f.focus(); if (f.select) f.select(); } }, 60);
const settings = tab => () => { if (window.openHubSettings && settingsTabShown(tab)) window.openHubSettings(tab); };   // static/js/settings-page.js

function actions() {
  const out = VIEWS.filter(([id]) => navShown(id)).map(([id, name]) => ({group: 'Go to', label: name, hint: 'View', run: tab(id), said: wmSaid('page:' + id)}));
  const add = (ok, item) => { if (ok) out.push(item); };
  add(navShown('projects'), {group: 'Actions', label: 'New project', hint: 'Action', run: () => { const b = $('new-project'); if (b) b.click(); }});
  add(navShown('projects') && may('search_everything'), {group: 'Actions', label: 'Search everything: files, notes, memories, skills, handoffs and board tasks', hint: 'Action', run: () => { tab('projects')(); focusLater('search'); }});
  add(navShown('connections'), {group: 'Actions', label: 'Approve a computer\'s code', hint: 'Action', run: () => { tab('connections')(); focusLater('signin-code'); }});
  add(navShown('memories'), {group: 'Actions', label: 'Add a memory', hint: 'Action', run: () => { tab('memories')(); focusLater('memory-new-name'); }});
  add(navShown('skills'), {group: 'Actions', label: 'Import skills from a git repository', hint: 'Action', run: () => { tab('skills')(); focusLater('git-url'); }});
  add(true, {group: 'Actions', label: 'Change the colour theme', hint: 'Action', run: () => { if (window.aihubColours) window.aihubColours.open(); }});
  add(true, {group: 'Actions', label: 'See-through panels', hint: 'Action', run: () => { if (window.aihubColours) window.aihubColours.open('glass'); }});   // 1.77.0
  add(typeof window.helpOpen === 'function', {group: 'Actions', label: 'Help: glossary and guides', hint: 'Help', run: () => window.helpOpen()});   // 1.225.0 (static/js/help.js)
  add(settingsTabShown('general'), {group: 'Actions', label: 'Settings', hint: 'Page', run: settings('general')});
  add(settingsTabShown('security'), {group: 'Actions', label: 'Security settings: access, guardrails, who may send work', hint: 'Settings', at: 'security', run: settings('security')});
  add(settingsTabShown('approvals'), {group: 'Actions', label: 'Approvals: deploys and removals waiting for your yes', hint: 'Settings', at: 'approvals', run: settings('approvals')});
  add(settingsTabShown('security'), {group: 'Actions', label: 'Audit trail', hint: 'Settings', at: 'security/settings-audit', run: () => window.openHubSettings('security','settings-audit')});
  add(settingsTabShown('projects'), {group: 'Actions', label: 'Project state defaults', hint: 'Settings', at: 'projects/settings-state-defaults', run: settings('projects')});
  add(settingsTabShown('data'), {group: 'Actions', label: 'Data: retention times, legal holds, export or delete', hint: 'Settings', at: 'data', run: settings('data')});   // hub 1.55.0
  add(settingsTabShown('data') && may('restore_sources'), {group: 'Actions', label: 'Restore a project or person from a backup', hint: 'Settings, Data', at: 'data/settings-data-restore', run: settings('data')});   // hub 1.56.0
  const folded = typeof HV_FOLD !== 'undefined' && Array.isArray(HV_FOLD) ? HV_FOLD : [];   // [tab, panel id, name, name in Jump to]
  if (typeof window.hvJump === 'function') for (const j of window.hvJump()) {   // hub 1.212.0: the panels a one-person hub folds, by name (static/js/hub-views.js)
    const f = folded.find(x => x[3] === j.label);
    add(true, {group: 'Actions', label: j.label, hint: 'Settings', at: f ? f[0] + '/' + f[1] : '', run: j.run});
  }
  add(signinShown(), {group: 'Actions', label: 'Sign-in and passkeys', hint: 'Settings', run: () => location.assign('#settings/account/signin')});
  add(signinShown(), {group: 'Actions', label: 'Add a passkey', hint: 'Settings', run: () => location.assign('#settings/account/signin/passkeys')});
  add(signinShown(), {group: 'Actions', label: 'Set up or change the password', hint: 'Settings', run: () => location.assign('#settings/account/signin/password')});
  for (const more of (Array.isArray(window.jumpToExtras) ? window.jumpToExtras : [])) {   // hub 1.220.0: lines other scripts add
    try {
      for (const a of more() || []) {
        if (!a || !a.label || typeof a.run !== 'function') continue;
        const words = a.words ? String(a.words) : '';
        // 1.227.0: a place this list already names keeps its line and its name; it is now found by the place's words and opens it the same way
        const mine = a.at ? out.find(x => x.at === a.at) : null;
        if (mine) { mine.words = words; mine.run = a.run; continue; }   // what people call it (said) goes by its place, below
        out.push({group: a.group || 'Actions', label: String(a.label), hint: a.hint || 'Action', run: a.run, words, byWords: !!words, at: a.at || ''});
      }
    } catch (e) { /* never in the way */ }
  }
  for (const a of out) if (!a.said) a.said = wmSaid('line:' + a.label) + (a.at && wmSaid(a.at) ? ',' + wmSaid(a.at) : '');   // hub 1.307.0
  const ps = getProjects().slice().sort((a, b) => (!!a.archived - !!b.archived) || ((b.updated || 0) - (a.updated || 0)));
  for (const p of ps)
    out.push({group: 'Projects', label: String(p.name || p.id), hint: p.archived ? 'Archived' : 'Revision ' + (p.revision || 0), project: p.id,
      run: () => call(() => openProject(p.id))});
  if (navShown('skills'))
    for (const name of skillNames)
      out.push({group: 'Skills', label: name, hint: 'Skill', run: () => call(async () => { tab('skills')(); await showSkill(name); })});
  return out;
}

/** 0 for no match; higher is better. A substring beats letters in order; earlier and at a word start beats later. */
function score(label, q) {
  const s = label.toLowerCase();
  const at = s.indexOf(q);
  if (at >= 0) return 1000 - at * 4 - (s.length - q.length) * 0.1 + (at === 0 || /[\s\-_/.]/.test(s[at - 1]) ? 50 : 0);
  let i = 0, gaps = 0, last = -1;
  for (const ch of q) {
    const j = s.indexOf(ch, i);
    if (j < 0) return 0;
    if (last >= 0) gaps += j - last - 1;
    last = j; i = j + 1;
  }
  return Math.max(1, 400 - gaps * 6 - s.length * 0.2);
}

/** How well a line answers what was typed, as a grade (0 is no match) and a score for lines of the same grade. Hub 1.227.0; since 1.307.0 by
    static/js/word-match.js (wmScore), the same way Find a setting does:
    4  its name is exactly what was typed;
    3  a page, action or setting has a word that starts with it, has every word of it, or is called that by people (WM_SAID); a project's or a skill's
       name starts with it;
    2  it is elsewhere in the name, or in the words the line is also found by (a Settings panel's search words), in any order;
    1  the words are scattered over what it is found by; or, when nothing better was found (loose), with one letter wrong; or only its letters appear in
       the name, in order (letters: results() drops these when there is anything else; a line found by its words is never matched this loosely). */
function rank(a, q, loose) {
  const thing = a.group === 'Projects' || a.group === 'Skills', got = wmScore(q, {name: a.label, words: a.words, said: a.said, thing}, loose);
  if (got && got.grade > 1) return {a, ...got};
  const pts = a.byWords ? 0 : score(a.label, q);
  return got && got.pts > pts ? {a, ...got} : {a, grade: pts > 0 ? 1 : 0, pts, letters: true};
}
const ORDER = {'Go to': 0, 'Actions': 1, 'Projects': 2, 'Skills': 3};
const place = a => (a.group in ORDER ? ORDER[a.group] : 1);   // a group of a script's own sits with the actions

/** The lines for what was typed. Sections come in the order of their best line's grade, and on a tie pages first, then actions and
    settings, then projects, then skills: so a page, action or setting that matches at the start of a word is always above projects and
    skills, and a project or skill is first only when its name is, or starts with, what was typed and no page, action or setting matches
    that well. What the search inside the hub found (files, notes, memories, handoffs) follows, as before. */
function results(q) {
  const all = lines || (lines = actions()), first = [];
  for (const more of (Array.isArray(window.jumpToTyped) ? window.jumpToTyped : [])) try { first.push(...(more(q.trim()) || [])); } catch (e) { /* never in the way */ }   // hub 1.252.0
  const typed = q.trim();
  q = typed.toLowerCase();
  if (!q) {
    const recent = all.filter(a => a.group === 'Projects').slice(0, 6);
    return [...(typeof window.fdRecentLines === 'function' ? window.fdRecentLines() : []), ...all.filter(a => (a.group === 'Go to' || a.group === 'Actions') && !a.byWords), ...recent];   // the Settings panels wait to be asked for
  }
  const better = (x, y) => (y.grade - x.grade) || (y.pts - x.pts) || (place(x.a) - place(y.a));
  let byWords = 0;
  let hits = all.map(a => rank(a, q)).filter(x => x.grade > 0);
  if (q.length > 3 && !hits.some(x => x.grade > 1)) hits = all.map(a => rank(a, q, true)).filter(x => x.grade > 0);   // hub 1.307.0: a wrong letter
  if (hits.some(x => !x.letters)) hits = hits.filter(x => !x.letters);   // hub 1.312.6: "errors" is not "Dependencies of projects"
  const best = hits.sort(better)
    .filter(x => !x.a.byWords || ++byWords <= SETTINGS_MAX).slice(0, MAX);
  const top = {};
  for (const x of best) if (!(x.a.group in top)) top[x.a.group] = x;   // best is sorted: the first line of a section is its best
  let named = best.sort((x, y) => x.a.group === y.a.group ? better(x, y) : (top[y.a.group].grade - top[x.a.group].grade) || (place(x.a) - place(y.a)) || (x.a.group < y.a.group ? -1 : 1))
    .map(x => x.a);
  if (typeof window.fdMix === 'function') named = window.fdMix(typed, named, new Map(Object.keys(top).map(g => [g, top[g].grade])));   // hub 1.300.0: files by name
  if (first.length) named.unshift(...first);
  const out = foundFor && foundFor === q ? named.concat(found) : named, good = best.filter(x => x.grade > 1 || x.pts > 400).length + named.filter(a => a.file && !a.loose).length + out.length - named.length;
  for (const more of (Array.isArray(window.jumpToLast) ? window.jumpToLast : [])) try { const add = more(typed, good); if (add && add.length) return out.concat(add); } catch (e) { /* never in the way */ }   // hub 1.292.0
  return out;   // what the search inside the hub found for this very query
}

/** Search inside the hub a moment after typing stops (three letters or more), then add what it found under the name matches. */
function findInHub(q) {
  clearTimeout(foundTimer);
  q = q.trim().toLowerCase();
  if (q.length < 3 || typeof window.searchEverythingItems !== 'function' || !may('search_everything')) { found = []; foundFor = ''; return; }
  if (q === foundFor) return;
  const mine = ++foundSeq;
  foundTimer = setTimeout(() => {
    window.searchEverythingItems(q, FOUND_KINDS).then(items => {
      if (mine !== foundSeq || !dlg || !dlg.open) return;
      found = items; foundFor = q;
      const keep = shown[active];
      paint();
      const i = keep ? shown.indexOf(keep) : -1;   // keep the highlighted line where it was
      if (i >= 0 && i !== active) { active = i; mark(); }
    }).catch(() => {});
  }, 250);
}

function paint() {
  shown = results(input.value);
  if (active >= shown.length) active = Math.max(0, shown.length - 1);
  list.replaceChildren();
  // Group in a stable order, keeping the best match first within each group.
  const groups = [];
  for (const a of shown) { let g = groups.find(x => x.name === a.group); if (!g) groups.push(g = {name: a.group, items: []}); g.items.push(a); }
  const flat = [];
  for (const g of groups) {
    list.append(el('li', 'cmdk-group', g.name));
    list.lastChild.setAttribute('role', 'presentation');
    for (const a of g.items) {
      const i = flat.length;
      flat.push(a);
      const li = el('li', 'cmdk-item');
      li.id = 'cmdk-opt-' + i;
      li.setAttribute('role', 'option');
      li.append(el('span', 'cmdk-label', a.label), el('span', 'cmdk-hint', a.hint || ''));
      if (a.file) li.classList.add('cmdk-file');   // hub 1.300.0
      if (a.project && typeof window.pgBefore === 'function') window.pgBefore(li.firstChild, a.project);   // hub 1.295.0: the project's mark
      li.onmousemove = () => { if (active !== i) { active = i; mark(); } };
      li.onclick = () => choose(i);
      list.append(li);
    }
  }
  shown = flat;
  if (!shown.length) { const none = el('li', 'cmdk-none', 'Nothing matches "' + input.value.trim() + '".'); none.setAttribute('role', 'presentation'); list.append(none); }
  mark();
}
U.jumpAgain = q => {   // hub 1.300.0: an answer for exactly this text is there; the line somebody moved to stays the one that is lit
  if (!dlg || !dlg.open || input.value.trim() !== q) return;
  const keep = shown[active], weak = !active && (!keep || rank(keep, q.toLowerCase()).grade < 2);
  paint();
  const i = keep && !weak ? shown.indexOf(keep) : -1;
  if (i >= 0 && i !== active) { active = i; mark(); }
};
function mark() {
  for (const li of list.querySelectorAll('.cmdk-item')) li.setAttribute('aria-selected', String(li.id === 'cmdk-opt-' + active));
  const cur = $('cmdk-opt-' + active);
  if (cur) { input.setAttribute('aria-activedescendant', cur.id); cur.scrollIntoView({block: 'nearest'}); }
  else input.removeAttribute('aria-activedescendant');
}
function choose(i) {
  const a = shown[i];
  if (!a) return;
  dlg.close();
  try { a.run(); } catch (e) { console.warn('[ui] jump to', e); }
}

function build() {
  dlg = el('dialog', 'cmdk');
  dlg.id = 'cmdk';
  dlg.setAttribute('aria-label', 'Jump to');
  const box = el('div', 'cmdk-box');
  input = el('input', 'cmdk-input');
  input.type = 'text';
  input.placeholder = 'Jump to a page, setting, project or skill, a file by name, or search your hub…';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-expanded', 'true');
  input.setAttribute('aria-controls', 'cmdk-list');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-label', 'Jump to');
  list = el('ul', 'cmdk-list');
  list.id = 'cmdk-list';
  list.setAttribute('role', 'listbox');
  const foot = el('p', 'cmdk-foot');
  foot.append(el('kbd', '', '↑'), el('kbd', '', '↓'), ' to move · ', el('kbd', '', 'Enter'), ' to open · ', el('kbd', '', 'Esc'), ' to close');
  box.append(input, list, foot);
  dlg.append(box);
  input.oninput = () => { active = 0; paint(); findInHub(input.value); };
  input.onkeydown = e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (shown.length) { active = (active + (e.key === 'ArrowDown' ? 1 : -1) + shown.length) % shown.length; mark(); }
    } else if (e.key === 'Enter') { e.preventDefault(); choose(active); }
  };
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });   // a click on the backdrop closes it
  document.body.append(dlg);
}
function loadSkills() {
  if (!navShown('skills')) { skillNames = []; return; }
  if (typeof skillList !== 'undefined' && Array.isArray(skillList) && skillList.length) { skillNames = skillList.map(s => String(s.name)); return; }
  cachedRead('skill_catalog', {}, 60e3).then(r => {
    skillNames = (Array.isArray(r) ? r : (r && Array.isArray(r.skills) ? r.skills : [])).map(s => String(s.name || '')).filter(Boolean);
    lines = null;
    if (dlg && dlg.open) paint();
  }).catch(() => {});
}
function open() {
  if (!dlg) build();
  if (dlg.open) return;
  if (document.querySelector('dialog[open]:not(.tp-docked)')) return;   // never over another dialog (the task panel beside the board is not one: 1.213.0)
  loadSkills();
  lines = null;   // 1.227.0: the list is read once each time Jump to opens (and again when the skills arrive), not on every letter
  input.value = '';
  active = 0;
  clearTimeout(foundTimer); ++foundSeq; found = []; foundFor = '';
  paint();
  dlg.showModal();
  input.focus();
}

let started = false;
function startCommandPalette() {
  if (started) return;   // hub 1.220.0: asked for by the layer's start.js or by shortcuts.js, whichever comes first
  started = true;
  document.addEventListener('keydown', e => {
    if ((e.key === 'k' || e.key === 'K') && (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey) {
      if (dlg && dlg.open) { e.preventDefault(); dlg.close(); return; }
      if (document.querySelector('dialog[open]:not(.tp-docked)')) return;
      e.preventDefault();
      open();
    }
  });
  const side = document.querySelector('.aside-bottom');
  if (side && !$('cmdk-open')) {
    const b = el('button', 'cmdk-open');
    b.id = 'cmdk-open';
    b.type = 'button';
    b.setAttribute('aria-keyshortcuts', MAC ? 'Meta+K' : 'Control+K');
    b.append(el('span', '', 'Jump to…'), el('kbd', '', MAC ? '⌘K' : 'Ctrl K'));
    b.onclick = open;
    side.prepend(b);
  }
}
U.startCommandPalette = startCommandPalette;
U.openCommandPalette = open;
})();
