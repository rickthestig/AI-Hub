/* Handoff tab: "Where this goes", live facts about the computer picked in "Send to" (online or when last seen, its agents,
   client version, and whether it asks first, opens handoffs on its own or has them off), what is already waiting for it from
   this project, and a warning when the agent typed is not on that computer. Reads computers_list (the form's own read),
   tokens_list and the project's handoffs_list. */
(() => {
const {$, el, plural, ago, cachedRead, onApi, getCurrent, isOnline, lastSeen} = window.AIHubUI;
let box, pcs = [], keys = [], hands = [], seq = 0;

const MODE = {notify: ['warn', 'asks first: someone at that computer accepts it'], auto: ['ok', 'opens handoffs on its own'], off: ['bad', 'has handoffs turned off, so it will not pick this up']};
function fact(kind, text) {
  const li = el('li', 'target-fact is-' + kind);
  li.append(el('i', 'check-dot'), el('span', '', text));
  return li;
}
function clientsFor(value) {
  for (const pc of pcs) {
    if (pc.id && pc.id === value) return {pc, clients: pc.clients || []};
    const c = (pc.clients || []).find(x => x.id === value);
    if (c) return {pc, clients: [c]};
  }
  return null;
}
function modeOf(c) {
  const k = keys.find(t => t.id === c.id) || {}, info = k.info || {}, wish = (k.modes || {}).handoffs || '';
  return wish || info.handoff_mode || '';
}

function draw() {
  if (!box) return;
  const sel = $('handoff-device'), value = sel ? sel.value : '', agent = (($('handoff-agent') || {}).value || '').trim().toLowerCase();
  const facts = el('ul', 'target-facts'), head = el('p', 'target-head');
  const waiting = hands.filter(h => h.status === 'pending');
  if (!value) {
    const on = pcs.filter(p => p.id && isOnline(p));
    head.append(el('strong', '', 'Any device'), ' · the first computer to check in picks it up');
    facts.append(on.length ? fact('ok', `Online now: ${on.map(p => p.name).join(', ')}`) : fact('warn', 'No computer is online right now, so it waits until one checks in'));
  } else {
    const hit = clientsFor(value);
    if (!hit) { box.hidden = true; return; }
    const {pc, clients} = hit, seen = clients.reduce((t, c) => Math.max(t, Number(c.last_seen) || 0), 0) || lastSeen(pc);
    const name = clients.length === 1 && pc.clients.length > 1 ? `${clients[0].label} on ${pc.name}` : pc.name;
    head.append(el('strong', '', String(name || 'Computer')), ' · ' + (Date.now() / 1000 - seen < 20 * 60 ? 'online now' : 'last seen ' + ago(seen)));
    if (Date.now() / 1000 - seen >= 20 * 60) facts.append(fact(Date.now() / 1000 - seen > 86400 ? 'warn' : 'ok', 'It picks this up the next time it checks in'));
    const agents = [...new Set(clients.flatMap(c => c.agents || []))];
    facts.append(fact('ok', agents.length ? `Agents there: ${agents.join(', ')}` : 'No agents reported there yet'));
    if (agent && agents.length && !agents.includes(agent)) facts.append(fact('warn', `"${agent}" is not one of them, so the computer picks its own`));
    const versions = [...new Set(clients.map(c => c.client).filter(Boolean))];
    if (versions.length) facts.append(fact('ok', `Client ${versions.join(', ')}`));
    const modes = [...new Set(clients.map(modeOf).filter(Boolean))];
    for (const m of modes) if (MODE[m]) facts.append(fact(MODE[m][0], `That computer ${MODE[m][1]}`));
  }
  const ids = new Set(value ? [value, ...((clientsFor(value) || {}).clients || []).map(c => c.id)] : ['']);
  const same = waiting.filter(h => ids.has(h.to_device || ''));
  if (same.length) facts.append(fact('warn', `${plural(same.length, 'handoff')} from this project already waiting for it, sent ${ago(Math.max(...same.map(h => h.created || 0)))}`));
  box.replaceChildren(head, facts);
  box.hidden = false;
}

async function load() {
  const mine = ++seq;
  const k = await cachedRead('tokens_list', {}, 60e3).catch(() => []);
  if (mine !== seq) return;
  keys = Array.isArray(k) ? k : [];
  draw();
}

function startHandoffTarget() {
  const sel = $('handoff-device');
  const label = sel && sel.closest('label');
  if (!label) return;
  box = el('div', 'target');
  box.id = 'handoff-target';
  box.setAttribute('aria-live', 'polite');
  box.hidden = true;
  label.after(box);
  sel.addEventListener('change', draw);
  const agent = $('handoff-agent');
  if (agent) agent.addEventListener('input', draw);
  onApi((op, args, r) => {
    if (op === 'computers_list' && Array.isArray(r)) { pcs = r; if (document.body.dataset.view === 'detail') load().catch(() => draw()); }
    const cur = getCurrent();
    if (op === 'handoffs_list' && args && args.project_id && cur && args.project_id === cur.id && Array.isArray(r)) { hands = r; draw(); }
  });
}
window.AIHubUI.startHandoffTarget = startHandoffTarget;
})();
