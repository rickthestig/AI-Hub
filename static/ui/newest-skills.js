/* Skills: "Newest skills", the three most recently added or updated skills as a row of cards above the library, with how many
   changed this week. It uses the catalog the Skills page has just read (skill_catalog), so it makes no read of its own. */
(() => {
const {$, el, button, plural, ago, onApi, play} = window.AIHubUI;
const SHOW = 3;   // 1.291.0: the sort menu lists every one by Newest
let box, row, note;

function draw(list) {
  if (!box) return;
  const all = (Array.isArray(list) ? list : []).filter(s => s && s.name);
  const newest = [...all].sort((a, b) => (b.updated || 0) - (a.updated || 0)).slice(0, SHOW);
  const week = all.filter(s => Date.now() / 1000 - (s.updated || 0) < 7 * 86400).length;
  note.textContent = all.length ? `${plural(week, 'skill')} added or updated in the last 7 days, of ${all.length} in the store.` : '';
  const cards = newest.map(s => {
    const b = button('', 'newest-card');
    const top = el('span', 'newest-top');
    top.append(el('span', 'newest-ver', 'v' + (s.version || 1)), el('span', 'muted', ago(s.updated)));
    b.append(top, el('strong', 'newest-name', String(s.name)), el('span', 'newest-desc', String(s.description || '')), el('span', 'newest-by muted', s.author ? 'by ' + s.author : ''));
    b.title = 'Open ' + s.name;
    b.onclick = () => { try { showSkill(s.name).catch(e => notice(e.message, true)); } catch (e) { /* older portal */ } };
    return b;
  });
  const first = !row.children.length;
  row.replaceChildren(...cards);
  box.hidden = !cards.length;
  if (first) cards.forEach((c, i) => play(c, [{opacity: 0, transform: 'translateY(8px)'}, {opacity: 1, transform: 'none'}], {duration: 300, delay: i * 45, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'backwards'}));
}

function startNewestSkills() {
  const anchor = document.querySelector('#skills-view .section-title');
  if (!anchor) return;
  box = el('section', 'newest');
  box.id = 'newest-skills';
  box.hidden = true;
  const head = el('div', 'section-title newest-head');
  head.append(el('h3', '', 'Newest skills'));
  note = el('p', 'muted small-note');
  row = el('div', 'newest-row');
  box.append(head, note, row);
  anchor.before(box);
  onApi((op, _a, r) => { if (op === 'skill_catalog') draw(r); });
  if (typeof skillList !== 'undefined' && skillList.length) draw(skillList);
}
window.AIHubUI.startNewestSkills = startNewestSkills;
})();
