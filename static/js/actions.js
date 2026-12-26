/* Project detail: actions, storage and history pruning. */
/* ---- Project detail: actions ---- */
/* hub 1.286.0: what a project's header keeps in More: its name, a copy, Archive and Delete. The buttons stay the ones their own scripts make and hide;
   they are only moved in here, in this order, whenever one has come. */
function projectMenu(){
  const acts=document.querySelector('.project-actions');if(!acts||typeof moreMenu!=='function')return;
  if(!$('project-more-button'))acts.append(moreMenu('project-more-button','More','More for this project').wrap);
  const menu=$('project-more-button-menu'),want=['project-edit','project-copy','archive-project','delete-project'].map(id=>$(id)).filter(Boolean);
  if(want.some((n,i)=>menu.children[i]!==n))menu.replaceChildren(...want);
}
function renderProjectActions(){
  const historical=current.selected_revision!==current.revision;
  $('restore-revision').hidden=!historical;
  $('compare-latest').hidden=!historical;
  projectMenu();
  $('archive-project').textContent=current.archived?'Unarchive':'Archive';
  const again=$('settings-archive');if(again)again.textContent=$('archive-project').textContent;   // the project's Settings tab
  $('archived-badge').hidden=!current.archived;
  const banner=$('historical-banner');
  banner.hidden=!historical;
  if(historical){
    const go=el('button','Go to the latest','sm');go.type='button';go.onclick=busyHandler(go,()=>openProject(current.id));   // 1.307.0: the way back, where it is said
    banner.replaceChildren(el('span',`You are viewing revision ${current.selected_revision}; the latest is ${current.revision}. Files and the resume prompt are from this revision, and saving or uploading is turned off until you return to the latest.`),' ',go);
  }
}
// Restore: first a preview of what it would bring back, take away and change (static/js/history.js), with the Restore button in that dialog.
$('restore-revision').onclick=busyHandler($('restore-revision'),async()=>{
  const from=current.selected_revision;
  if(from===current.revision)return;
  await showDiff(current.revision,from,from);
});
$('compare-latest').onclick=busyHandler($('compare-latest'),()=>showDiff(current.selected_revision,current.revision));
$('archive-project').onclick=busyHandler($('archive-project'),async()=>{
  const archive=!current.archived,id=current.id;   // hub 1.226.0: the id is read before the question, which no longer blocks the page
  if(archive&&!await askYesNo({title:`Archive "${current.name}"?`,text:'It is hidden from the default list but everything is kept and it still syncs.',yes:'Archive project'}))return;
  await api('project_archive',{project_id:id,archived:archive});
  await projectReload(id);
  notice(archive?'Project archived.':'Project unarchived.');
});
$('delete-project').onclick=busyHandler($('delete-project'),async()=>{
  const id=current.id,name=current.name;
  // hub 1.211.0 (Q-10): one pop-up that asks for the project's name (its id also works), not two browser boxes and a random id to retype
  if(!await askTyped({title:`Delete "${name}"?`,text:'This permanently deletes the project with its whole history. This cannot be undone.',expect:name,accept:[id],
    expectLabel:"Type the project's name to delete it: ",label:"The project's name",mismatch:'The typed name does not match, so nothing was deleted.',yes:'Delete project'}))return;
  await api('project_delete',{project_id:id,confirm:id});
  if(current&&current.id===id){const here=currentView==='detail';current=null;if(here)view('projects')}   // 1.231.0: not when another project was opened meanwhile
  await refresh();
  notice('Project deleted.');
});
projectMenu();
/* ---- Project detail: storage and history ---- */
let prunePreview=null;
async function renderStats(){
  const still=projectStill(),s=await api('project_stats',{project_id:current.id});
  if(!still())return;   // 1.231.0: another project was opened meanwhile
  const k='p:'+current.id+':';
  $('stats').replaceChildren(
    stat('files (latest)',s.files,'',{scope:k}),
    stat('size (latest)',fmtBytes(s.bytes_current),'',{scope:k}),
    stat('size incl. history',fmtBytes(s.bytes_history),'',{scope:k}),
    stat('revisions kept',s.revisions,'',{scope:k}),
    stat('revisions pruned',s.pruned,'',{scope:k}),
    stat('oldest kept',s.oldest?date(s.oldest):'—','text',{count:false})
  );
}
function resetPrune(){
  prunePreview=null;
  $('prune-run').hidden=true;
  $('prune-result').textContent='';
}
$('keep-last').oninput=resetPrune;
function keepLastValue(){
  const n=parseInt($('keep-last').value,10);
  if(!(n>=1))throw Error('Keep at least 1 revision.');
  return n;
}
$('prune-preview').onclick=busyHandler($('prune-preview'),async()=>{
  const keep=keepLastValue(),id=current.id,still=projectStill();
  const r=await api('checkpoints_prune',{project_id:id,keep_last:keep,keep_days:0,dry_run:true});
  if(!still()||parseInt($('keep-last').value,10)!==keep)return;   // 1.231.0: these numbers belong to the project (and the number) they were asked for
  prunePreview={project:id,keep,revisions:r.revisions};
  $('prune-result').textContent=r.revisions
    ?`Would prune ${r.revisions} revision(s) (${r.first} to ${r.last}) and free about ${fmtBytes(r.bytes)}.`
    :'Nothing to prune with that setting.';
  if(r.named_kept)$('prune-result').textContent+=` ${countNoun(r.named_kept,'older revision')} with a name ${r.named_kept===1?'stays':'stay'} whole.`;   // 1.243.0
  $('prune-run').hidden=!r.revisions;
  anim($('prune-result'),[{opacity:0,transform:'translateY(-4px)'},{opacity:1,transform:'none'}]);
});
$('prune-run').onclick=busyHandler($('prune-run'),async()=>{
  if(!prunePreview||!prunePreview.revisions)return;
  const keep=keepLastValue();
  if(keep!==prunePreview.keep){resetPrune();throw Error('Preview again after changing the number.')}
  const id=current.id;
  if(prunePreview.project!==id){resetPrune();throw Error('Preview again: the numbers were for another project.')}
  if(!await askYesNo({title:`Prune ${countNoun(prunePreview.revisions,'old revision')} of "${current.name}"?`,text:`Pruned revisions keep only a one-line summary and can no longer be opened, compared or restored. The newest ${keep} revisions are kept.`,yes:'Prune revisions',danger:true}))return;
  if(!prunePreview||prunePreview.project!==id||!current||current.id!==id)throw Error('Another project was opened while the question was open, so nothing was pruned.');
  const r=await api('checkpoints_prune',{project_id:id,keep_last:keep,keep_days:0,dry_run:false});
  await projectReload(id);
  notice(`Pruned ${r.revisions} revision(s), freed about ${fmtBytes(r.bytes)}.`);
});
