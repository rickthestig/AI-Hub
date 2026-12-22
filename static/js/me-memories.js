/* Memories to check, on a person's own page (hub 1.80.0; static/me.html, hubweb/sso_ops.py me_memory_check, hubstore/memory_check.py). When the
   hub's owner gives people their own weekly memory check (a hub for more than one person), this lists the memories you may change that may be
   stale, unused or doubled up, when the check runs and your latest summaries, and lets you turn your own check off. Keep marks one still true
   (me_memory_keep); the check never deletes anything. Earlier (hub 1.229.0, hubstore/memory_history.py) shows what a memory said before and brings
   it back as you, and Deleted memories lists the ones deleted in the last 30 days where you may save. Memory text is written by agents: shown only as text. Uses me.js's helpers ($, el, notice,
   api, act, row, button, when). Classic script, no inline code. */
'use strict';
(()=>{
const WORDS={same_name:'Same name, other text',similar:'Looks like another',stale:'Not touched lately',never_found:'Never found by a search'};
const args=m=>({project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide});
const by=w=>w?' by '+(w==='web'?'the hub\'s owner':w):'';
const line=v=>`Saved ${when(v.saved)}${by(v.author)}. ${v.how==='replaced'?'Replaced':v.how==='moved'?'Moved away':'Deleted'} ${when(v.replaced)}${by(v.by)}.`;
/** One version: when, by whom, how it starts; Show gives its whole text, Restore (where you may save) makes it the memory's text again. */
function version(m,v,title,may){
  const text=el('pre',undefined,'me-diff');text.hidden=true;
  const show=button('Show','',async()=>{
    if(!text.hidden){text.hidden=true;show.textContent='Show';return}
    if(!text.textContent)text.textContent=(await api('me_memory_history',{...args(m),version:v.id})).version.body;
    text.hidden=false;show.textContent='Hide';
  });
  const back=may?[button('Restore','',async()=>{
    const got=await api('me_memory_restore',{...args(m),id:v.id});
    notice(got.waiting?got.message:got.unchanged?m.name+' has that text already.':'Brought back '+m.name+'.');await refresh();
  })]:[];
  const box=el('div');box.append(row(title,line(v)+' '+v.start,show,...back),text);return box;
}
async function earlier(m,holder){
  if(holder.children.length){holder.replaceChildren();return}
  const h=await api('me_memory_history',args(m));
  holder.replaceChildren(...(h.versions.length?h.versions.map(v=>version(m,v,m.name,h.may_restore)):[el('p','No earlier text is kept.','muted small-note')]));
}
async function deleted(){
  let got;
  try{got=await api('me_memory_deleted')}catch(x){got={deleted:[]}}   // an older hub, or no access
  $('me-md-panel').hidden=!got.deleted.length;
  $('me-md-items').replaceChildren(...got.deleted.map(v=>version(v,v,`${v.name} · ${v.hub_wide?'Hub-wide':v.project_name}`,true)));
}
async function refresh(){await deleted();await show()}
function item(i){
  const where=i.hub_wide?'Hub-wide':i.project_name,why=i.reasons.map(r=>WORDS[r]||r).join(', ');
  const box=el('div'),holder=el('div',undefined,'rows');
  const r=row(i.name,`${where} · ${why}${i.snippet?' · '+i.snippet:''}`,button('Earlier','ghost',()=>earlier(i,holder)),
    button('Keep','',async()=>{await api('me_memory_keep',{project_id:i.hub_wide?'':i.project_id,name:i.name,hub_wide:!!i.hub_wide});notice('Kept '+i.name+'.');await show()}));
  r.title='Keep: still true. Ask an agent, or the hub\'s owner, to edit or delete it.';
  box.append(r,holder);return box;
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
refresh();
})();
