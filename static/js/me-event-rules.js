/* Event rules in the projects you maintain, on a person's own page (hub 1.233.0; static/me.html, hubweb/sso_ops.py me_event_rules,
   hubstore/event_rules.py). The list and its form are static/js/event-rules.js's, as in the portal; here each call is the person's own, and only
   the project's own routines are offered. Hidden for someone who maintains no project. Classic script, no inline code. */
'use strict';
(()=>{
const OPS={save:'me_event_rule_save',switch:'me_event_rule_switch',delete:'me_event_rule_delete',try:'me_event_rule_try',history:'me_event_rule_history',why:'me_event_rule_decisions'};
let seq=0;
async function show(project){
  const mine=++seq;let g;
  try{g=await api('me_event_rules',project?{project_id:project}:{})}
  catch(x){if(project&&mine===seq)notice(x.message,true);else $('me-rules-panel').hidden=true;return}   // an older hub, or no access
  if(mine!==seq)return;
  $('me-rules-panel').hidden=!g.projects.length;
  if(!g.projects.length)return;
  const pick=$('me-rules-project');
  pick.replaceChildren(...g.projects.map(p=>{const o=el('option',p.name);o.value=p.id;return o}));pick.value=g.project;pick.hidden=g.projects.length<2;
  const again=()=>show(g.project);
  eventRulesDraw($('me-rules'),g,{edit:true,past:true,call:(op,a)=>api(OPS[op],{project_id:g.project,...a}),again,wait:act,say:t=>notice(t),time:t=>el('span',when(t)),
    undone:(t,d)=>{
      const p=el('p',t+' ','small-note'),b=button('Undo','',async()=>{await api('me_undo_restore',{id:d.undo});p.remove();notice('The rule is back.');await again()});
      p.append(b);$('me-rules-undo').replaceChildren(p);setTimeout(()=>p.remove(),20000);
    }});
}
$('me-rules-project').onchange=e=>show(e.target.value);
show('');
})();
