/* Project detail: actions, storage and history pruning. */
/* ---- Project detail: actions ---- */
function renderProjectActions(){
  const historical=current.selected_revision!==current.revision;
  $('restore-revision').hidden=!historical;
  $('compare-latest').hidden=!historical;
  $('archive-project').textContent=current.archived?'Unarchive':'Archive';
  const again=$('settings-archive');if(again)again.textContent=$('archive-project').textContent;   // the project's Settings tab
  $('archived-badge').hidden=!current.archived;
  const banner=$('historical-banner');
  banner.hidden=!historical;
  if(historical)banner.textContent=`You are viewing revision ${current.selected_revision}; the latest is ${current.revision}. Files and the resume prompt are from this revision, and saving or uploading is turned off until you return to the latest.`;
}
$('restore-revision').onclick=busyHandler($('restore-revision'),async()=>{
  const from=current.selected_revision;
  if(from===current.revision)return;
  if(!confirm(`Restore the files of revision ${from} as a NEW checkpoint on top of revision ${current.revision}? Nothing is deleted; the revisions in between stay in the history.`))return;
  const r=await api('restore_revision',{project_id:current.id,revision:from,base_revision:current.revision});
  await openProject(current.id);
  notice(r.unchanged?`Revision ${from} already matches the latest files; nothing to restore.`:`Restored revision ${from} as new revision ${r.revision}.`);
});
$('compare-latest').onclick=busyHandler($('compare-latest'),()=>showDiff(current.selected_revision,current.revision));
$('archive-project').onclick=busyHandler($('archive-project'),async()=>{
  const archive=!current.archived;
  if(archive&&!confirm(`Archive "${current.name}"? It is hidden from the default list but everything is kept and it still syncs.`))return;
  await api('project_archive',{project_id:current.id,archived:archive});
  await openProject(current.id);
  notice(archive?'Project archived.':'Project unarchived.');
});
$('delete-project').onclick=busyHandler($('delete-project'),async()=>{
  const id=current.id;
  if(!confirm(`Permanently delete "${current.name}" with its whole history? This cannot be undone.`))return;
  const typed=prompt(`Type the project id to confirm deletion:\n${id}`);
  if(typed===null)return;
  if(typed.trim()!==id)throw Error('The typed id did not match; nothing was deleted.');
  await api('project_delete',{project_id:id,confirm:id});
  current=null;
  view('projects');
  await refresh();
  notice('Project deleted.');
});
/* ---- Project detail: storage and history ---- */
let prunePreview=null;
async function renderStats(){
  const s=await api('project_stats',{project_id:current.id});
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
  const keep=keepLastValue();
  const r=await api('checkpoints_prune',{project_id:current.id,keep_last:keep,keep_days:0,dry_run:true});
  prunePreview={keep,revisions:r.revisions};
  $('prune-result').textContent=r.revisions
    ?`Would prune ${r.revisions} revision(s) (${r.first} to ${r.last}) and free about ${fmtBytes(r.bytes)}.`
    :'Nothing to prune with that setting.';
  $('prune-run').hidden=!r.revisions;
  anim($('prune-result'),[{opacity:0,transform:'translateY(-4px)'},{opacity:1,transform:'none'}]);
});
$('prune-run').onclick=busyHandler($('prune-run'),async()=>{
  if(!prunePreview||!prunePreview.revisions)return;
  const keep=keepLastValue();
  if(keep!==prunePreview.keep){resetPrune();throw Error('Preview again after changing the number.')}
  if(!confirm(`Prune ${prunePreview.revisions} old revision(s)? Pruned revisions keep only a one-line summary and can no longer be opened, compared or restored. The newest ${keep} revisions are kept.`))return;
  const r=await api('checkpoints_prune',{project_id:current.id,keep_last:keep,keep_days:0,dry_run:false});
  await openProject(current.id);
  notice(`Pruned ${r.revisions} revision(s), freed about ${fmtBytes(r.bytes)}.`);
});
