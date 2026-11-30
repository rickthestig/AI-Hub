/* Overview tab: facts under "Save a checkpoint" about the save you are about to make: the revision it becomes, the last save
   (when, from which computer and model), how many files it carries, and a warning when an older revision is open, because
   the hub turns down a save that does not start from the latest one. Uses the project the portal has open; no reads. */
(() => {
const {$, el, plural, ago, getCurrent} = window.AIHubUI;
let box, lastSaved = null;

function draw() {
  const cur = getCurrent();
  if (!box || !cur || !cur.id) { if (box) box.hidden = true; return; }
  const items = [];
  const files = Object.keys(cur.manifest || {}).length;
  const latest = (cur.history || []).find(h => h.revision === cur.revision) || {};
  const m = latest.metadata || {};
  if (cur.selected_revision !== cur.revision) {
    items.push(['bad', `Revision ${cur.selected_revision} is open, but the latest is ${cur.revision}. A save from here is turned down: open the latest first.`]);
  } else {
    items.push(['ok', `Saves as revision ${cur.revision + 1}, with the ${plural(files, 'file')} of revision ${cur.revision}`]);
  }
  if (cur.revision) items.push(['ok', `Last save ${ago(latest.created || cur.updated)}${[m.device, m.model].filter(Boolean).length ? ' from ' + [m.device, m.model].filter(Boolean).join(' · ') : ''}${m.summary ? ': ' + m.summary : ''}`]);
  else items.push(['ok', 'No saves yet: this is the first one']);
  if (lastSaved && lastSaved.project === cur.id && Date.now() - lastSaved.at < 10 * 60e3) items.unshift(['ok', `Saved revision ${lastSaved.revision} ${ago(lastSaved.at / 1000)}`]);
  const list = el('ul', 'target-facts');
  for (const [kind, text] of items) { const li = el('li', 'target-fact is-' + kind); li.append(el('i', 'check-dot'), el('span', '', text)); list.append(li); }
  box.replaceChildren(list);
  box.hidden = false;
}

function startSaveFacts() {
  const form = $('checkpoint-form');
  if (!form) return;
  box = el('div', 'save-facts');
  box.id = 'save-facts';
  box.setAttribute('aria-live', 'polite');
  box.hidden = true;
  form.after(box);
  // The open project changes when the heading changes; redraw then.
  const name = $('project-name');
  if (name) new MutationObserver(draw).observe(name, {childList: true, characterData: true, subtree: true});
  const rev = $('revision');
  if (rev) new MutationObserver(draw).observe(rev, {childList: true, characterData: true, subtree: true});
  window.AIHubUI.onApi((op, args, r) => {
    if (op === 'checkpoint' && r && r.revision && args && !args.hashes) {
      lastSaved = {project: args.project_id, revision: r.revision, at: Date.now()};
      setTimeout(() => { draw(); box.classList.remove('just-saved'); void box.offsetWidth; box.classList.add('just-saved'); }, 0);
    }
  });
  setInterval(() => { if (!document.hidden && !box.hidden) draw(); }, 60e3);
  draw();
}
window.AIHubUI.startSaveFacts = startSaveFacts;
})();
