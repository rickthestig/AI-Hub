/* Storage tab: what "Keep the newest N revisions" would do to this project, drawn as one bar per revision (newest on the
   left) that settles as you change the number: kept revisions stay full height, the ones pruning would cut shrink. Uses the
   portal's own project_stats read; it only previews. The Preview button still gives the exact revisions and space. */
(() => {
const {$, el, plural, onApi, getCurrent} = window.AIHubUI;
const MAX_BARS = 60;
let box, bars, note, total = 0, pruned = 0, project = '';

function keepN() {
  const v = Number(($('keep-last') || {}).value);
  return Number.isFinite(v) && v >= 1 ? Math.floor(v) : 0;
}
function draw() {
  if (!box) return;
  box.hidden = !total;
  if (!total) return;
  const n = keepN(), shown = Math.min(total, MAX_BARS), cur = getCurrent() || {};
  if (bars.children.length !== shown) {
    bars.replaceChildren(...Array.from({length: shown}, (_, i) => {
      const b = el('span', 'prune-bar');
      if (cur.revision) b.title = `Revision ${cur.revision - i}`;
      return b;
    }));
  }
  [...bars.children].forEach((b, i) => b.classList.toggle('is-cut', !!n && i >= n));
  const gone = n ? Math.max(0, total - n) : 0;
  let text;
  if (!n) text = 'Enter how many revisions to keep.';
  else if (gone) text = `Keeping the newest ${n} of ${plural(total, 'revision')}: the oldest ${gone} would keep only a one-line summary and could no longer be opened or restored.`;
  else text = `All ${plural(total, 'revision')} fit in the newest ${n}, so nothing would be pruned.`;
  if (pruned) text += ` ${plural(pruned, 'revision')} ${pruned === 1 ? 'is' : 'are'} already pruned.`;
  if (total > shown) text += ` The bars show the newest ${shown}.`;
  note.textContent = text;
}

function startPrunePreview() {
  const row = document.querySelector('#pane-storage .prune-row');
  if (!row) return;
  box = el('div', 'prune-view');
  box.id = 'prune-view';
  box.hidden = true;
  bars = el('div', 'prune-bars');
  bars.setAttribute('aria-hidden', 'true');
  const legend = el('p', 'prune-legend');
  legend.setAttribute('aria-hidden', 'true');
  legend.append(el('i', 'prune-key'), 'kept whole', el('i', 'prune-key is-cut'), 'cut to a summary', el('span', 'prune-newest', 'newest on the left'));
  note = el('p', 'muted small-note');
  note.setAttribute('aria-live', 'polite');
  box.append(bars, legend, note);
  row.after(box);
  const input = $('keep-last');
  if (input) { input.addEventListener('input', draw); input.addEventListener('change', draw); }
  onApi((op, args, r) => {
    const cur = getCurrent();
    if (op !== 'project_stats' || !r || !args || !cur || args.project_id !== cur.id) return;
    if (project !== cur.id) { project = cur.id; bars.replaceChildren(); }
    total = Number(r.revisions) || 0;
    pruned = Number(r.pruned) || 0;
    draw();
  });
}
window.AIHubUI.startPrunePreview = startPrunePreview;
})();
