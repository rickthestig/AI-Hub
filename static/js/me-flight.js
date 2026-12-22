/* Your agents' record, on a person's own page (hub 1.127.0; static/me.html, hubweb/sso_ops.py me_flight, hubstore/flight_recorder.py). On a hub
   for more than one person, it lists what your own agents did on the hub (calls, saves, board work, reported states), newest first, from the
   hub's flight recorder. Read only. What an entry says was written by agents: shown only as text. Uses me.js's helpers ($, el, api, act, row,
   when). Classic script, no inline code. */
'use strict';
(()=>{
const KIND={change:'Did',read:'Read',refused:'Refused',board:'Board',status:'State',result:'Result'};
let before=null;
function words(e){
  const d=e.detail||{};
  if(e.kind==='status')return `${d.state||''}${d.task?': '+d.task:''}`;
  if(e.kind==='result')return d.result||'';
  if(e.kind==='board')return `${d.title?d.title+': ':''}${d.text||''}`;
  return [d.summary,d.target,d.revision!==undefined?'revision '+d.revision:'',d.why].filter(Boolean).join(' · ');
}
function item(e){
  const who=[e.agent,e.model,e.computer].filter(Boolean).join(' · ');
  return row(`${KIND[e.kind]||e.kind} ${e.op}${e.outcome&&e.outcome!=='ok'?' ('+e.outcome+')':''}`,
    [when(e.at),who,e.project_name||e.project||'',e.opens?words(e):'This entry does not open on this hub.'].filter(Boolean).join(' · '));
}
async function show(more){
  let m;
  try{m=await api('me_flight',more&&before?{before_id:before}:{})}
  catch(x){$('me-fr-panel').hidden=true;return}   // an older hub, or no access
  $('me-fr-panel').hidden=false;
  const items=m.entries.map(item),box=$('me-fr-items');
  if(more)box.append(...items);
  else box.replaceChildren(...(items.length?items:[el('p','Nothing recorded for your agents yet.','muted small-note')]));
  before=m.before_id;$('me-fr-more').hidden=!m.more;
}
$('me-fr-more').onclick=act($('me-fr-more'),()=>show(true));
show(false);
})();
