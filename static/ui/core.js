/* Portal look layer, shared plumbing (loaded first by static/js/look.js). Plain scripts, no libraries and no build step:
   every drawing is SVG or CSS, every figure comes from the portal's own reads, and nothing here saves anything except through
   the portal's own api() on the user's click. The pieces share window.AIHubUI. */
(() => {
const W = window;
const U = W.AIHubUI = W.AIHubUI || {};
const $ = id => document.getElementById(id);
const api = (op, args) => W.api(op, args);
const getCurrent = () => (typeof current !== 'undefined' ? current : null);
const getProjects = () => (typeof projects !== 'undefined' && Array.isArray(projects) ? projects : []);
const reduceMotion = () => W.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---- The Motion switch (sidebar, beside the theme switch): stops the layer's animations. The panels and graphs stay. ---- */
const MOTION_KEY = 'aihub-motion';
function motionOn() {
  const d = document.documentElement.dataset.motion;
  if (d) return d === 'on';
  try { return localStorage.getItem(MOTION_KEY) !== 'off'; } catch (e) { return true; }
}
function onMotion(fn) { W.addEventListener('aihub-motion', e => fn(!!(e.detail && e.detail.on))); }
const animate = () => motionOn() && !reduceMotion();
function startMotionSwitch() {
  if ($('motion-toggle')) return;
  const b = document.createElement('button');
  b.id = 'motion-toggle'; b.type = 'button'; b.className = 'ghost sm';
  const paint = on => {
    b.textContent = 'Motion · ' + (on ? 'On' : 'Off');
    b.setAttribute('aria-pressed', String(on));
    b.setAttribute('aria-label', 'Animations ' + (on ? 'on' : 'off') + '. Activate to turn them ' + (on ? 'off' : 'on') + '.');
    document.documentElement.dataset.motion = on ? 'on' : 'off';
  };
  b.onclick = () => {
    const on = !motionOn();
    try { localStorage.setItem(MOTION_KEY, on ? 'on' : 'off'); } catch (e) { /* kept for this visit only */ }
    paint(on);
    W.dispatchEvent(new CustomEvent('aihub-motion', {detail: {on}}));
  };
  paint(motionOn());
  const theme = $('theme-toggle');
  if (theme) theme.after(b);
}

/* ---- Watching the portal ---- */
function debounce(fn, ms) { let t = 0; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; }
function watch(id, fn, opts = {childList: true}) {
  const n = $(id);
  if (n) new MutationObserver(debounce(fn, 120)).observe(n, opts);
}
/** Hear about the portal's own calls after they succeed. Calls still go through the portal unchanged. */
const hooks = [];
function onApi(fn) {
  hooks.push(fn);
  if (W.__uiApiWrapped) return;
  W.__uiApiWrapped = true;
  const portalApi = W.api;
  W.api = async (op, args = {}, signal) => {
    const r = await portalApi(op, args, signal);
    for (const h of hooks) { try { h(op, args, r); } catch (e) { /* never in the portal's way */ } }
    return r;
  };
}
/** A read shared by several panels for a short while, so one view never asks the hub the same thing twice. */
const recent = new Map();
function cachedRead(op, args = {}, ms = 30e3) {
  const key = op + '|' + JSON.stringify(args), hit = recent.get(key);
  if (hit && Date.now() - hit.t < ms) return hit.p;
  const p = api(op, args);
  recent.set(key, {t: Date.now(), p});
  p.catch(() => recent.delete(key));
  return p;
}
/** Run fn whenever the portal shows view `name` (body[data-view]), and once now if it is showing. */
function onView(name, fn) {
  let was = '';
  const check = () => {
    const v = document.body.dataset.view || '';
    if (v === name && was !== name) { try { fn(); } catch (e) { console.warn('[ui]', name, e); } }
    was = v;
  };
  new MutationObserver(check).observe(document.body, {attributes: true, attributeFilter: ['data-view']});
  check();
}

/* ---- DOM, SVG and text helpers ---- */
function el(tag, cls = '', text = '') {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
}
function button(text, cls = 'ghost sm') { const b = el('button', cls, text); b.type = 'button'; return b; }
const SVGNS = 'http://www.w3.org/2000/svg';
function svg(tag, attrs = {}) {
  const n = document.createElementNS(SVGNS, tag);
  for (const k in attrs) n.setAttribute(k, String(attrs[k]));
  return n;
}
/** Play an animation only when Motion is on and the system allows motion; the end state never depends on it. */
function play(node, frames, opts) {
  if (!animate() || !node || typeof node.animate !== 'function') return null;
  try { return node.animate(frames, opts); } catch (e) { return null; }
}
const plural = (n, one, many = one + 's') => `${Number(n).toLocaleString()} ${n === 1 ? one : many}`;
function bytes(n) {
  try { return fmtBytes(n); } catch (e) { /* older portal */ }
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = n;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${v < 10 && i ? v.toFixed(1) : Math.round(v)} ${u[i]}`;
}
function ago(t) {
  if (typeof W.fmtWhen === 'function') return W.fmtWhen(t, {never: 'never'});   // hub 1.217.0: static/js/display.js formats, with the person's choices
  if (!t) return 'never';
  const s = Math.max(0, Date.now() / 1000 - t);
  if (s < 90) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
/** Run fn when the element scrolls into view; returns a function that stops watching. */
function whenVisible(node, fn) {
  if (typeof IntersectionObserver === 'undefined') { fn(); return () => {}; }
  const io = new IntersectionObserver(entries => { if (entries.some(e => e.isIntersecting)) fn(); });
  io.observe(node);
  return () => io.disconnect();
}
/** Watch an element's width and call fn when it really changes (not on every pixel). */
function onWidth(node, fn, step = 8) {
  if (typeof ResizeObserver === 'undefined') return;
  let last = -1;
  new ResizeObserver(entries => {
    const w = Math.round((entries[0] && entries[0].contentRect.width) || 0);
    // Redraw in the next frame, outside the observer's callback, so a redraw can never start a resize loop.
    if (w && Math.abs(w - last) >= step) { const first = last < 0; last = w; if (!first) requestAnimationFrame(() => fn()); }
  }).observe(node);
}
/** Run fn over items, at most `width` at a time; stops starting new ones once `alive()` turns false. */
async function eachLimited(items, width, fn, alive = () => true) {
  let next = 0;
  const lane = async () => {
    while (next < items.length && alive()) {
      const item = items[next++];
      try { await fn(item); } catch (e) { /* one failed read leaves the rest */ }
    }
  };
  await Promise.all(Array.from({length: Math.min(width, items.length)}, lane));
}
/** A panel of the layer: an article the portal's own .panel styles, with a heading row. */
function panel(id, title, sub = '') {
  const box = el('article', 'panel ui-panel');
  box.id = id;
  const head = el('div', 'ui-head');
  const words = el('div', 'ui-words');
  words.append(el('h3', '', title));
  if (sub) words.append(el('p', 'muted small-note', sub));
  head.append(words);
  box.append(head);
  return {box, head};
}
/** A computer counts as online when one of its clients checked in within 20 minutes (clients check in about every ten). */
const ONLINE_S = 20 * 60;
function lastSeen(pc) {
  let t = Number(pc && pc.last_seen) || 0;
  for (const c of (pc && Array.isArray(pc.clients) ? pc.clients : [])) t = Math.max(t, Number(c.last_seen) || 0);
  return t;
}
const isOnline = pc => Date.now() / 1000 - lastSeen(pc) < ONLINE_S;

/* ---- Saves: each project's save history, cached per revision, fetched a few at a time (get_project only). ---- */
const saveCache = new Map();
let running = 0;
const waiting = [];
function queued(fn) {
  return new Promise((resolve, reject) => {
    const go = () => { running++; fn().then(resolve, reject).finally(() => { running--; const n = waiting.shift(); if (n) n(); }); };
    if (running < 3) go(); else waiting.push(go);
  });
}
/** The newest saves of a project (up to 200), newest first. A new revision is a new cache entry. */
function saves(p) {
  const key = `${p.id}:${p.revision}`;
  let hit = saveCache.get(key);
  if (!hit) {
    hit = queued(() => api('get_project', {project_id: p.id, history_limit: 200})).then(g =>
      (Array.isArray(g && g.history) ? g.history : []).filter(h => typeof (h && h.created) === 'number').map(h => ({
        project: p.id, name: String((g && g.name) || p.name || p.id), revision: Number(h.revision), created: h.created,
        device: String((h.metadata && h.metadata.device) || ''), auth: String((h.metadata && h.metadata.auth) || ''),
        summary: String((h.metadata && h.metadata.summary) || ''),
      })));
    hit.catch(() => saveCache.delete(key));
    saveCache.set(key, hit);
  }
  return hit;
}
async function projectList() {
  const known = getProjects();
  if (known.length) return known;
  const r = await api('list_projects');
  return Array.isArray(r) ? r : [];
}
/** Saves across every project made since `since` (epoch seconds). Only projects updated since then are read. Pass `known`
    (a project list) to read no list of its own. */
async function savesSince(since, known) {
  const list = (known || await projectList()).filter(p => (p.updated || 0) >= since && p.revision > 0);
  const all = await Promise.all(list.map(p => saves(p).catch(() => [])));
  return all.flat().filter(s => s.created >= since);
}
let activityCache = null, activityUnsupported = false;
function clearActivityCache() { activityCache = null; }
if (typeof W.api === 'function') {
  onApi(op => {
    if (op === 'list_projects' || op === 'checkpoint' || op === 'restore_revision' || op === 'delete_project' || op === 'prune_project') clearActivityCache();
  });
}
/** One lightweight RPC for all projects' save timestamps over the last `days` days, shared by glance, cards and checks.
    Returns `{project_id: [epoch_seconds, ...]}` or `null` if the hub does not support `project_activity_summary`. */
function activitySummary(days = 30) {
  if (activityUnsupported) return Promise.resolve(null);
  const d = Math.max(1, Math.min(365, Math.round(days)));
  if (activityCache && activityCache.days >= d && Date.now() - activityCache.t < 30e3) return activityCache.p;
  const p = api('project_activity_summary', {days: d}).then(
    r => (r && typeof r === 'object' && !Array.isArray(r) ? r : null),
    err => {
      if (err && /unknown operation/i.test(String(err.message || err))) activityUnsupported = true;
      return null;
    }
  );
  activityCache = {days: d, t: Date.now(), p};
  p.then(r => { if (!r && activityCache && activityCache.p === p) activityCache = null; });
  return p;
}
/** Save timestamps for one project over the last `days` days (1 shared RPC; falls back to `saves(p)` on older hubs). */
async function activitySaves(p, days = 30) {
  const summary = await activitySummary(Math.max(30, days));
  if (summary) {
    const list = Array.isArray(summary[p.id]) ? summary[p.id] : [];
    return list.filter(t => typeof t === 'number').map(created => ({project: p.id, created}));
  }
  return saves(p);
}
/** Save timestamps across every visible project since `since` (1 shared RPC; falls back to `savesSince` on older hubs). */
async function activitySavesSince(since, known) {
  const needDays = Math.max(30, Math.ceil(Math.max(0, Date.now() / 1000 - since) / 86400) + 1);
  const summary = await activitySummary(needDays);
  if (summary) {
    const out = [];
    for (const [project, list] of Object.entries(summary)) {
      if (!Array.isArray(list)) continue;
      for (const created of list) if (typeof created === 'number' && created >= since) out.push({project, created});
    }
    return out;
  }
  return savesSince(since, known);
}
/** Saves per local calendar day for the last `days` days, oldest first; the last bucket is today so far. */
function perDay(list, days, now = Date.now()) {
  const out = new Array(days).fill(0), today = new Date(now);
  today.setHours(0, 0, 0, 0);
  for (const s of list) {
    const d = new Date(s.created * 1000);
    d.setHours(0, 0, 0, 0);
    const back = Math.round((today - d) / 864e5);
    if (back >= 0 && back < days) out[days - 1 - back]++;
  }
  return out;
}

/* ---- A small bar chart in SVG: one bar per value, its own width, labels inside the drawing so nothing reaches the edge. ---- */
function barChart(values, {height = 56, labels = [], title = n => String(n), cls = ''} = {}) {
  const n = values.length, max = Math.max(1, ...values), Wd = n * 10, H = height;
  const pic = svg('svg', {viewBox: `0 0 ${Wd} ${H}`, preserveAspectRatio: 'none', class: 'ui-bars ' + cls, role: 'img'});
  const bars = [];
  values.forEach((v, i) => {
    const h = v ? Math.max(2, (v / max) * (H - 4)) : 1.5;
    const r = svg('rect', {x: i * 10 + 1.5, y: H - h, width: 7, height: h, rx: 1.5, class: v ? 'ui-bar' : 'ui-bar is-zero'});
    const t = svg('title');
    t.textContent = title(v, i);
    r.append(t);
    pic.append(r);
    bars.push(r);
  });
  if (labels.length) pic.setAttribute('aria-label', labels.join(', '));
  return {pic, bars};
}
function growBars(bars) {
  bars.forEach((r, i) => play(r, [{transform: 'scaleY(0)'}, {transform: 'scaleY(1)'}], {duration: 520, delay: i * 18, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards'}));
}

Object.assign(U, {
  W, $, api, getCurrent, getProjects, reduceMotion, motionOn, onMotion, animate, startMotionSwitch,
  debounce, watch, onApi, cachedRead, onView, el, button, svg, play, plural, bytes, ago, whenVisible, onWidth, eachLimited,
  panel, lastSeen, isOnline, ONLINE_S, saves, projectList, savesSince, activitySummary, activitySaves, activitySavesSince, perDay, barChart, growBars,
});
})();
