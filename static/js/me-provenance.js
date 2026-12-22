/* Your signed saves, on a person's own page (hub 1.128.0; static/me.html, hubweb/sso_ops.py me_provenance, hubstore/provenance.py). On a hub
   for more than one person, it lists the saves made with your own keys, newest first: the project and revision, the agent, and whether the hub
   signed its record and the agent signed the request. Read only. Summaries were written by agents: shown only as text. Uses me.js's helpers
   ($, el, api, act, row, when). Classic script, no inline code. */
'use strict';
(()=>{
const AGENT={verified:'signed by the agent','bad signature':'agent signature bad','unknown key':'unknown signing key','too old':'agent signature too old'};
let before=null;
function item(r){
  const marks=[r.signed?'signed by the hub':'not signed',AGENT[r.agent_signed]].filter(Boolean).join(', ');
  return row(`${r.project_name} · revision ${r.revision}`,[when(r.at),[r.agent,r.model,r.computer].filter(Boolean).join(' · '),marks,r.summary||''].filter(Boolean).join(' · '));
}
async function show(more){
  let m;
  try{m=await api('me_provenance',more&&before?{before}:{})}
  catch(x){$('me-pv-panel').hidden=true;return}   // an older hub, or no access
  $('me-pv-panel').hidden=false;
  const items=m.records.map(item),box=$('me-pv-items');
  if(more)box.append(...items);
  else box.replaceChildren(...(items.length?items:[el('p','No signed saves of yours yet.','muted small-note')]));
  before=m.before;$('me-pv-more').hidden=!m.more;
}
$('me-pv-more').onclick=act($('me-pv-more'),()=>show(true));
show(false);
})();
