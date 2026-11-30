/* Connect devices: one line under "Update all computers" that says how many enrolled clients run the client this hub carries and how many
   have an update available, read from the rows the page already lists. */
(() => {
const U = window.AIHubUI, {$, el, watch, plural} = U;
let line = null;

function count() {
  const box = $('tokens');
  if (!box || !line) return;
  let enrolled = 0, behind = 0;
  for (const row of box.querySelectorAll(':scope > .token-row')) {
    const pills = [...row.querySelectorAll('.row-title .pill')].map(p => p.textContent.trim().toLowerCase());
    if (!pills.includes('enrolled')) continue;
    enrolled++;
    if (pills.includes('update available')) behind++;
  }
  const latest = typeof latestClient !== 'undefined' && latestClient ? String(latestClient) : '';
  line.classList.toggle('is-behind', behind > 0);
  if (!enrolled) { line.hidden = true; return; }
  line.hidden = false;
  const dot = el('span', 'cv-dot');
  dot.setAttribute('aria-hidden', 'true');
  const words = behind
    ? `${behind} of ${plural(enrolled, 'enrolled client')} ${behind === 1 ? 'has' : 'have'} an update available${latest ? ' (' + latest + ')' : ''}. Update all computers asks them to install it.`
    : `All ${plural(enrolled, 'enrolled client')} run the newest client${latest ? ' (' + latest + ')' : ''}.`;
  line.replaceChildren(dot, el('span', '', words));
}

function startClientVersions() {
  const panel = $('computers-panel'), row = panel && panel.querySelector('.update-row');
  if (!row || $('client-versions')) return;
  line = el('p', 'client-versions small-note');
  line.id = 'client-versions';
  line.setAttribute('aria-live', 'polite');
  line.hidden = true;
  row.after(line);
  watch('tokens', count);
  count();
}
U.startClientVersions = startClientVersions;
})();
