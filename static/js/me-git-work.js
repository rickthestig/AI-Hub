/* Work from GitHub or GitLab in the projects you are in, on a person's own page (hub 1.245.0; static/me.html, hubweb/sso_ops.py me_git_work,
   hubstore/git_work.py). What it shows is static/js/git-work.js's, as in the portal; here each call is the person's own, a member only looks and a
   maintainer changes it. Hidden for someone with no linked project. Classic script, no inline code. */
'use strict';
(()=>{
const OPS={set:'me_git_work_set',try:'me_git_work_try',list:'me_git_work_list',take:'me_git_work_take',item:'me_git_work_item_set',look:'me_git_work_look'};
let seq=0;
async function show(project,draft){
  const mine=++seq;let g;
  try{g=await api('me_git_work',project?{project_id:project}:{})}
  catch(x){if(project&&mine===seq)notice(x.message,true);else $('me-git-work-panel').hidden=true;return}   // an older hub, or no access
  if(mine!==seq)return;
  draw(g,draft);
}
function draw(g,draft){
  $('me-git-work-panel').hidden=!g.projects.length||!g.linked;
  if($('me-git-work-panel').hidden)return;
  const pick=$('me-git-work-project');
  pick.replaceChildren(...g.projects.map(p=>{const o=el('option',p.name);o.value=p.id;return o}));pick.value=g.project;pick.hidden=g.projects.length<2;
  gitWorkDraw($('me-git-work'),g,{edit:g.edit,call:(op,a)=>api(OPS[op],{project_id:g.project,...a}),again:d=>show(g.project,d),draw:(got,d)=>{if(pick.value===got.project)draw(got,d)},wait:act,say:t=>notice(t),time:t=>el('span',when(t)),open:null},draft);
}
$('me-git-work-project').onchange=e=>show(e.target.value);
show('');
})();
