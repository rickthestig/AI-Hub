/* Project checklist: a starter for a plugin of your own (docs/plugin-api.md has every call used here).
   One item of the list is one item of the collection "items" in plugin.json:
     id     when it was made, and a few random letters, so that the list keeps its order
     title  what is to be done: the hub's search and agents find it by this
     text   a longer note, which an agent may write
     value  {done: true or false, task: the board task an agent works on it in}
   Agents add items with their tool plugin_data_save, so never expect an item to be complete: read each part with care, and show it as text only. */
'use strict';
const $ = id => document.getElementById(id), EVERY = 20000;
const rows = new Map();                       // id of an item: its line on the page
let hub, may, turn = 0, items = [], tasks = new Map();   // tasks: what the board says about the work this plugin asked for

/* What went wrong, in words with something to do. Every refusal of the hub has a code. */
const WORDS = {
  changed: 'Somebody changed this at the same moment. This is how it is now.',
  offline: 'The hub cannot be reached. Try again in a moment.',
  full: 'The list is full. Remove something, or ask an owner for more room.',
};
async function doing(job) {
  try { await job(); } catch (e) {
    if (e.code === 'closed') return;          // the screen is going away: nobody is here to read it
    hub.ui.notice(WORDS[e.code] || e.message).catch(() => {});
    if (e.code === 'changed') await load().catch(() => {});
  }
}
function make(tag, text, cls) { const n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; }
function button(text, label, job, cls = 'ghost sm') { const b = make('button', text, cls); b.type = 'button'; b.setAttribute('aria-label', label); b.onclick = () => doing(job); return b; }
const isDone = i => !!(i.value && i.value.done), valueOf = i => i.value && typeof i.value === 'object' && !Array.isArray(i.value) ? i.value : {};
const newId = n => new Date().toISOString() + '-' + String(n || 0).padStart(4, '0') + Math.random().toString(36).slice(2, 6);

/* ---- reading and drawing ---- */
async function load() {
  const mine = ++turn, [all, asked] = await Promise.all([hub.data.all('items'), may.board ? hub.board.list() : []]);
  if (mine !== turn) return;                  // a newer look is on its way
  items = all; tasks = new Map(asked.map(t => [t.id, t])); draw();
}
function draw() {
  const words = $('find').value.toLowerCase().split(/\s+/).filter(Boolean), list = $('list');
  const shown = items.filter(i => words.every(w => i.title.toLowerCase().includes(w)));
  for (const [id, n] of rows) if (!shown.some(i => i.id === id)) { n.remove(); rows.delete(id); }
  shown.forEach((i, at) => {                  // a line that is there already stays where it is, and keeps the keyboard
    let n = rows.get(i.id);
    if (!n || n.stamp !== stampOf(i)) { const fresh = line(i); if (n) n.replaceWith(fresh); rows.set(i.id, n = fresh); }
    if (list.children[at] !== n) list.insertBefore(n, list.children[at] || null);
  });
  $('count').textContent = items.length ? `${items.filter(isDone).length} of ${items.length} done` : '';
  $('none').hidden = shown.length > 0;
  $('none').textContent = items.length ? 'Nothing in the list has these words.' : 'Nothing to do yet. Add the first thing above, or ask an agent to fill the list.';
}
const stampOf = i => i.rev + ' ' + (tasks.get(valueOf(i).task) || {}).words;
function line(i) {
  const n = make('li', '', 'item' + (isDone(i) ? ' done' : '')), label = make('label'), tick = make('input'), task = tasks.get(valueOf(i).task);
  tick.type = 'checkbox'; tick.checked = isDone(i); tick.disabled = !may.data; tick.onchange = () => doing(() => change(i, { done: tick.checked }).catch(e => { tick.checked = isDone(i); throw e; }));   // not saved: not ticked
  label.append(tick, i.title || 'No words'); n.append(label); n.stamp = stampOf(i);
  if (i.agent) n.append(make('span', 'From an agent', 'pill info'));
  if (task) n.append(button(task.words, `${task.words}: open the task for ${i.title}`, () => hub.ui.openTask(task.id)));
  else if (may.board && may.data && !isDone(i)) n.append(button('Ask an agent', `Ask an agent to do ${i.title}`, () => ask(i)));
  if (may.data) n.append(button('Remove', `Remove ${i.title}`, () => remove(i)));
  return n;
}

/* ---- changing ---- */
async function change(i, what) {              // rev: refused with "changed" when somebody saved in between, so nobody's work is lost
  await hub.data.put('items', i.id, { ...valueOf(i), ...what }, { title: i.title, text: (await hub.data.get('items', i.id))?.text, rev: i.rev });
  await load();
}
async function add() {
  const title = $('what').value.trim(); if (!title) return;
  await hub.data.put('items', newId(), { done: false }, { title, rev: 0 });
  $('what').value = ''; await hub.ui.dirty(false); await load(); $('what').focus();
}
async function remove(i) {
  if (!await hub.ui.confirm({ title: 'Remove this from the list?', text: i.title, yes: 'Remove', danger: true })) return;
  await hub.data.remove('items', i.id); await load();
}
async function ask(i) {                       // the hub shows the whole request; nothing goes out before the person presses Send
  const task = await hub.board.ask({ title: i.title.slice(0, 200), detail: `Do this item of the project's checklist: ${i.title}\n\nWhen it is done, tick it: call plugin_data_get and then plugin_data_save with plugin ${hub.info.plugin.id}, `
    + `collection items and id ${i.id}. Keep its title and the rest of its value, set done to true, and write in text what you did.` });
  if (task) await change(i, { task: task.id });
}

/* ---- files of the project ---- */
async function save() {
  const text = '# Checklist\n\n' + items.map(i => `- [${isDone(i) ? 'x' : ' '}] ${i.title}\n`).join('');
  await hub.files.save([{ path: 'checklist/checklist.md', text }], { summary: 'Save the checklist' });
  await hub.ui.notice('Saved as checklist/checklist.md in the project.');
}
async function files() {
  const { files: found } = await hub.files.list({ types: ['md'] });
  $('from').replaceChildren(...found.map(f => { const o = make('option', f.path); o.value = f.path; return o; })); $('take').disabled = !found.length;
}
async function take() {                       // every line that starts with a dash or a star; what is in the list already is left out
  const text = await hub.files.text($('from').value), have = new Set(items.map(i => i.title)), fresh = [];
  for (const [, mark, words] of text.matchAll(/^\s*[-*+] (?:\[([ xX])\] )?(.+)$/gm)) {
    const title = words.trim().slice(0, 300); if (!title || have.has(title)) continue;
    have.add(title); fresh.push({ id: newId(fresh.length), value: { done: /x/i.test(mark || '') }, title });
  }
  for (let k = 0; k < fresh.length; k += 200) await hub.data.putMany('items', fresh.slice(k, k + 200));   // 200 is the most in one call
  await hub.ui.notice(fresh.length ? `Added to the list: ${fresh.length}.` : 'That file has nothing new for the list.'); await load();
}

/* ---- starting ---- */
(async () => {
  hub = await aihub.ready(); may = hub.info.may;    // what this person may do here: leave out what they may not
  $('add').hidden = !may.data; $('save').hidden = !may.files_write; $('import').hidden = !may.data || !may.files_read;
  $('add').onsubmit = e => { e.preventDefault(); doing(add); };
  $('what').oninput = () => hub.ui.dirty(!!$('what').value.trim()).catch(() => {});   // the hub asks before somebody leaves with words not added
  $('find').value = hub.params.get().find || '';
  $('find').oninput = () => { draw(); hub.params.set($('find').value ? { find: $('find').value } : {}).catch(() => {}); };   // in the address, so a link shows the same
  hub.on('params', p => { $('find').value = p.find || ''; draw(); });
  $('save').onclick = () => doing(save); $('take').onclick = () => doing(take);
  $('import').ontoggle = () => { if ($('import').open) doing(files); };
  let shown = true; hub.on('hide', () => { shown = false; }); hub.on('show', () => { shown = true; doing(load); });
  setInterval(() => { if (shown && !document.hidden) load().catch(() => {}); }, EVERY);   // others and agents change the list too
  await doing(load);
})().catch(e => { $('count').textContent = e.message; });
