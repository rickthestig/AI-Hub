/* Starts the layer, loaded last by look.js. Each piece starts on its own, so one that fails leaves the rest and the portal
   as they are. The graphs and panels stay when Motion is off; only the movement stops. */
(() => {
const U = window.AIHubUI;
const PIECES = [
  ['motion switch', 'startMotionSwitch'],
  ['jump to', 'startCommandPalette'],
  ['at a glance', 'startGlance'],
  ['project activity', 'startSparks'],
  ['project order and pins', 'startProjectOrder'],
  ['save facts', 'startSaveFacts'],
  ['file size map', 'startFileMap'],
  ['change bars', 'startChangeBars'],
  ['prune preview', 'startPrunePreview'],
  ['handoff target', 'startHandoffTarget'],
  ['computer activity', 'startComputerStrip'],
  ['client versions', 'startClientVersions'],
  ['newest skills', 'startNewestSkills'],
  ['skill families', 'startSkillGroups'],
  ['memory scopes', 'startMemoryScopes'],
  ['hub checks', 'startChecks'],
  ['storage chart', 'startStorageChart'],
  ['bursts', 'startBursts'],
];
function start() {
  document.documentElement.classList.add('ui-layer');
  for (const [label, name] of PIECES) {
    try { if (typeof U[name] === 'function') U[name](); }
    catch (e) { console.warn('[ui] ' + label + ' did not start', e); }
  }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
else start();
})();
