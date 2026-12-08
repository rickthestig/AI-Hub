/* Memories to check, on a person's own page (hub 1.80.0; static/me.html, hubweb/sso_ops.py me_memory_check, hubstore/memory_check.py). When the
   hub's owner gives people their own weekly memory check (a hub for more than one person), this lists the memories you may change that may be
   stale, unused or doubled up, when the check runs and your latest summaries, and lets you turn your own check off. Keep marks one still true
   (me_memory_keep); the check never deletes anything. Memory text is written by agents: shown only as text. Uses me.js's helpers ($, el, notice,
   api, act, row, button, when). Classic script, no inline code. */
'use strict';
(()=>{
const WORDS={same_name:'Same name, other text',similar:'Looks like another',stale:'Not touched lately',never_found:'Never found by a search'};
function item(i){
  const where=i.hub_wide?'Hub-wide':i.project_name,why=i.reasons.map(r=>WORDS[r]||r).join(', ');
  const r=row(i.name,`${where} · ${why}${i.snippet?' · '+i.snippet:''}`,
    button('Keep','',async()=>{await api('me_memory_keep',{project_id:i.hub_wide?'':i.project_id,name:i.name,hub_wide:!!i.hub_wide});notice('Kept '+i.name+'.');await show()}));
  r.title='Keep: still true. Ask an agent, or the hub\'s owner, to edit or delete it.';
  return r;
}
async function show(){
  let m;
  try{m=await api('me_memory_check')}
  catch(x){$('me-mc-panel').hidden=true;return}   // an older hub, or no access
  const panel=$('me-mc-panel');
  if(!m.shown){panel.hidden=true;return}
  panel.hidden=false;
  $('me-mc-on').checked=m.on;
  $('me-mc-note').textContent=m.note;
  $('me-mc-when').textContent=m.on?`Your check runs ${m.when}; next ${when(m.next)}. It reaches your alerts only when it finds something.`:'Your weekly check is off. Turn it on to get a summary when something is found.';
  const q=m.queue,items=q.items.map(item);
  if(q.total>q.items.length)items.push(el('p',`Showing ${q.items.length} of ${q.total}.`,'muted small-note'));
  $('me-mc-items').replaceChildren(...(items.length?items:[el('p','Nothing to check: none of your memories is stale, unused or doubled up.','muted small-note')]));
  const recent=m.recent.map(r=>row(when(r.at),r.body));
  $('me-mc-recent').replaceChildren(...(recent.length?recent:[el('p','None yet.','muted small-note')]));
}
$('me-mc-on').onchange=act(null,async()=>{
  const on=$('me-mc-on').checked;
  await api('me_memory_check_set',{on});notice(on?'Your weekly memory check is on.':'Your weekly memory check is off.');await show();
});
show();
})();
