/* Start page (1.123.0, hubstore/start_page.py, docs/start-pages.md): on a project's Overview, inside the Current state panel, the hub's part of the
   project's start page, "Where the work stands", worked out fresh (latest saves, next steps, open board work, what is held now), and whether the
   state page file holds it. Add it to the project, write it now, or let the hub take it over again after someone changed it by hand. How the hub
   keeps it (start_page, start_quiet) is in the state settings form (static/js/state.js). The text comes from saves and the board: shown as Markdown (mdInto in
   markdown.js), which never lets HTML through. */
// A function, not a const: settings-page.js builds its form while the bundle loads, before this file's lines run (function declarations are hoisted).
function startModes(){return [['when_quiet','After new work, once the project is quiet'],['on_save','Right after every save'],['live','Only show it here and to agents (leave the file alone)'],['off','Off']]}
function startModeFill(select){if(select&&!select.options.length)for(const [v,t] of startModes()){const o=el('option',t);o.value=v;select.append(o)}}
function startPageBox(){
  let box=$('start-page-box');if(box)return box;
  box=el('details');box.id='start-page-box';box.open=true;
  const status=el('p');status.id='start-page-status';
  const pre=el('div',undefined,'resume md-panel');pre.id='start-page-text';
  const act=el('button','Write it now');act.id='start-page-act';act.type='button';
  box.append(el('summary','Start page: where the work stands'),status,act,pre);
  act.onclick=busyHandler(act,async()=>{
    const id=current.id,back=act.dataset.takeBack==='1';
    if(back&&!await askYesNo({title:'Let the hub write its part again?',text:'The hub replaces what is between the two marker lines of the start page with its own part again.',yes:'Replace that part',danger:true}))return;
    const r=await api('start_page_write',{project_id:id,take_back:back});
    notice(r.revision?(r.created?`Made ${r.file} with the start page as revision ${r.revision}.`:`Brought the start page in ${r.file} up to date as revision ${r.revision}.`):'The start page in the file is already up to date.');
    if(r.revision)await projectReload(id);else await renderProjectState();
  });
  const panel=$('project-state-panel'),page=$('state-page');
  if(page&&page.parentNode===panel)panel.insertBefore(box,page);else panel.append(box);
  return box;
}
function startPageWhen(sp){
  return sp.mode==='on_save'?'right after each save':sp.mode==='when_quiet'?`once the project has been quiet for ${sp.quiet_minutes} minute${sp.quiet_minutes===1?'':'s'} after new work`:'';
}
function renderStartPage(s){
  const sp=s&&s.start_page;
  if(!$('project-state-panel'))return;
  const box=startPageBox();
  if(!sp||sp.mode==='off'){box.hidden=true;return}
  box.hidden=false;
  const file=s.state.file,act=$('start-page-act'),when=startPageWhen(sp);
  act.dataset.takeBack='0';act.hidden=false;act.textContent='Write it now';
  let line;
  if(sp.state==='none'){line=`This project has no ${file} yet. Agents get the part below from brief_me; add it to the project so it is in the files too.`;act.textContent='Add it to the project'}
  else if(sp.state==='edited'||sp.state==='removed'){line=`Someone ${sp.state==='edited'?'changed':'took out'} the hub's part of ${file} by hand, so the hub stopped rewriting it.`;act.textContent='Let the hub take it over again';act.dataset.takeBack='1'}
  else if(sp.mode==='live'){line=`Shown here and to agents only: the hub leaves ${file} alone.`}
  else if(sp.state==='new'){line=`The hub adds this part to the end of ${file} ${when}.`}
  else{line=`Kept in ${file} by the hub${sp.written_for?` (last brought up to date for revision ${sp.written_for})`:''}, ${when}. Text outside its two marker lines is yours.`}
  $('start-page-status').textContent=line;
  mdInto($('start-page-text'),sp.block);
}
