/* How much may wait for a person in the projects you maintain, on your own page (hub 1.273.0; static/me.html, hubweb/look_ops.py me_look_limit). The choice is
   static/js/look-limit.js's, as in the portal. Hidden for someone who maintains no project. Classic script, no inline code. */
'use strict';
(()=>{
let seq=0;
async function show(project){
  const mine=++seq;let g;
  try{g=await api('me_look_limit',project?{project_id:project}:{})}
  catch(x){if(project&&mine===seq)notice(x.message,true);else $('me-look-panel').hidden=true;return}   // an older hub, or no access
  if(mine===seq)draw(g);
}
function draw(g){
  $('me-look-panel').hidden=!g.projects.length;if(!g.projects.length)return;
  const pick=$('me-look-project');pick.replaceChildren(...g.projects.map(p=>{const o=el('option',p.name);o.value=p.id;return o}));pick.value=g.project;pick.hidden=g.projects.length<2;
  const c=lookMostChoice(g,false),save=button('Save','',async()=>{const at=g.project,got=await api('me_look_limit_set',{project_id:at,most:c.get()});notice('Saved. It holds from the next look at the board.');if(pick.value===at)draw(got)});
  $('me-look').replaceChildren(c.box,save);
}
$('me-look-project').onchange=e=>show(e.target.value);
show('');
})();
