/* Status tab. */
/* ---- Status tab ---- */
async function statusPage(){
  view('status');
  if(typeof usageDaysRefresh==='function')usageDaysRefresh().catch(e=>notice(e.message,true));   // static/js/usage-days.js, beside the rest
  if(typeof usageCostRefresh==='function')usageCostRefresh().catch(e=>notice(e.message,true));   // static/js/usage-cost.js (hub 1.54.0), under it
  const usage=await api('usage_list');   // the portal audit log is on Settings, Security (static/js/settings-page.js)
  $('usage-list').replaceChildren(...(usage.length?usage.map(r=>el('p',r.label+' · '+r.agent+' · limit reported '+new Date(r.observed*1000).toLocaleString()+(r.resets?' · expected reset '+new Date(r.resets*1000).toLocaleString():''))):[el('p','No limits reported yet.')]));
  fold($('usage-list'),{keep:2,noun:'limits'});
  if(!$('status-grid').children.length){
    $('status-grid').replaceChildren(...skelStats(12));
    $('status-handoffs').replaceChildren(...skelRows(2));$('task-list').replaceChildren(...skelRows(3));
  }
  const [s,tasks,devices,handoffs]=await Promise.all([
    api('hub_status'),
    api('tasks_list',{limit:100}),
    api('devices_list'),
    api('handoffs_list',{limit:30}),
    projects.length?null:api('list_projects').then(p=>{projects=p})
  ]);
  $('status-grid').replaceChildren(
    stat('version',s.version,'',{count:false}),
    stat('uptime',dur(s.uptime),'',{count:false}),
    stat('database size',fmtBytes(s.db_bytes)),
    stat('free disk',fmtBytes(s.free_bytes)),
    stat('projects',s.projects,'',{sub:s.archived?`${s.archived} archived`:''}),
    stat('checkpoints kept / pruned',`${s.checkpoints} / ${s.pruned}`),
    stat('file storage',s.file_bytes==null?'n/a':fmtBytes(s.file_bytes),'',{count:false,sub:s.file_bytes==null?'':`every version · latest revisions ${fmtBytes(s.file_bytes_latest)} in ${s.files_latest} file(s)${s.upload_bytes?` · ${fmtBytes(s.upload_bytes)} in unfinished uploads`:''}`}),
    stat('stored files',s.blobs),
    stat('devices seen in 24 h',`${s.devices_seen_24h} of ${s.devices}`),
    stat('pending tasks',s.tasks_pending,s.tasks_pending?'warn':''),
    stat('failed tasks (7 d)',s.tasks_failed_7d,s.tasks_failed_7d?'bad':''),
    stat('pending handoffs',s.handoffs_pending,s.handoffs_pending?'info':''),
    stat('skills',s.skills),
    stat('memories',s.memories??0)
  );
  const bk=s.backup;
  if(bk)$('status-grid').append(stat('last backup',bk.last_ok?ago(bk.last_ok):'never',bk.last_error?'bad':bk.last_ok?'':'warn',{count:false,sub:bk.enabled?`${bk.count} kept · ${fmtBytes(bk.bytes)} · every ${bk.hours} h`:`${bk.count} kept · schedule off`}));
  const off=s.offsite;   // hub 1.26: off-disk copies (offsite.js shows the panel)
  if(off)$('status-grid').append(stat('off-disk copies',!off.enabled?'off':off.last_ok?ago(off.last_ok):'never',off.last_error?'bad':off.enabled&&(!off.last_ok||!off.key_saved)?'warn':'',{count:false,sub:off.enabled?`${off.places} place${off.places===1?'':'s'}`+(off.key_saved?'':' · recovery key not saved'):off.places?`${off.places} place${off.places===1?'':'s'} set up`:'no places yet'}));
  const warn=$('status-warnings');
  warn.replaceChildren();
  for(const w of s.warnings||[]){const b=el('div',undefined,'warn banner banner-warn');b.append(icon('alert'),el('span',w));warn.append(b)}
  if(bk){
    // Backups: a verified copy of the database, made on a schedule; this makes one now.
    const now=el('button','Back up now','sm');now.type='button';now.title='Copy the database now and check that the copy can be restored';
    now.onclick=run(async()=>{await api('backup_now');await statusPage()});
    const line=el('div',undefined,'backup-line');line.append(now,el('small',bk.last_error?'Last attempt failed: '+bk.last_error:'Backups stay on the server and are never downloadable here.','muted'));warn.append(line);
  }
  warn.hidden=!(bk||(s.warnings&&s.warnings.length));
  renderTasks(tasks,devices);
  const hb=$('status-handoffs');
  hb.replaceChildren();
  for(const h of handoffs)hb.append(handoffRow(h,true));
  if(!handoffs.length)hb.append(emptyState('ill-inbox','No handoffs yet.','',true));
  fold(hb,{keep:2,noun:'handoffs'});
  if(typeof offsiteRefresh==='function')await offsiteRefresh(true);
}
// The whole output of a finished device task (hub 1.21: deploy_log keeps it, secrets stripped) in place of the 300-character tail.
function fullLogButton(id,pre){
  const b=el('button','Full log','sm ghost');b.type='button';
  b.onclick=async()=>{
    b.disabled=true;
    try{
      const log=await api('deploy_log',{task_id:id,limit:200000});
      pre.textContent=(log.offset?`… showing the last ${log.text.length.toLocaleString()} of ${log.stored.toLocaleString()} characters\n`:'')+log.text;
      b.remove();
    }catch(e){notice(e.message,true);b.disabled=false}
  };
  return b;
}
function renderTasks(tasks,devices){
  const labels=Object.fromEntries(devices.map(d=>[d.id,d.label]));
  const names=Object.fromEntries(projects.map(p=>[p.id,p.name]));
  const box=$('task-list');
  box.replaceChildren();
  fold(box,{rows:[]});   // takes away the old Show all button
  if(!tasks.length){box.append(emptyState('ill-inbox','No device tasks yet.','Sync and other requests sent to your computers appear here.',true));return}
  const wrap=el('div',undefined,'table-wrap');
  const table=el('table',undefined,'tasks');
  const thead=el('thead'),head=el('tr');
  for(const h of ['Project','Device','Task','Status','When','Result'])head.append(el('th',h));
  thead.append(head);
  const body=el('tbody');
  for(const t of tasks){
    const tr=el('tr',undefined,t.status==='failed'?'bad':'');
    const at=t.finished||t.claimed||t.created;
    const result=typeof t.result==='string'?t.result:(t.result==null?'':JSON.stringify(t.result));
    const cell=el('td');
    if(result){
      const d=el('details');
      const tail=result.length>300?'…'+result.slice(-300):result;
      const pre=el('pre',tail);
      d.append(el('summary',tail.split('\n').filter(Boolean).pop()?.slice(0,60)||'result'),pre);
      if(t.status!=='pending'&&t.status!=='running')d.append(fullLogButton(t.id,pre));
      cell.append(d);
    }
    const st=el('td');st.append(pill(t.status));
    const when=el('td');when.append(timeEl(at));
    tr.append(el('td',t.kind==='update'?'All (client update)':(names[t.project]||t.project)),el('td',labels[t.target]||t.target),el('td',`${t.kind}${t.name?' · '+t.name:''}`),st,when,cell);
    body.append(tr);
  }
  table.append(thead,body);
  wrap.append(table);
  box.append(wrap);
  fold(box,{keep:2,rows:[...body.children],noun:'device tasks',pin:r=>r.classList.contains('bad')});
}
let gcPreview=null;
$('gc-preview').onclick=busyHandler($('gc-preview'),async()=>{
  const r=await api('gc_blobs',{dry_run:true,min_age_days:7});
  gcPreview=r;
  $('gc-result').textContent=r.orphans?`${r.orphans} unreferenced file(s) older than 7 days could be removed, freeing ${fmtBytes(r.bytes)}.`:'Nothing to clean up.';
  $('gc-run').hidden=!r.orphans;
  anim($('gc-result'),[{opacity:0,transform:'translateY(-4px)'},{opacity:1,transform:'none'}]);
});
$('gc-run').onclick=busyHandler($('gc-run'),async()=>{
  if(!gcPreview||!gcPreview.orphans)return;
  if(!confirm(`Permanently delete ${gcPreview.orphans} unreferenced stored file(s) (${fmtBytes(gcPreview.bytes)})? No checkpoint uses them.`))return;
  const r=await api('gc_blobs',{dry_run:false,min_age_days:7});
  gcPreview=null;
  $('gc-run').hidden=true;
  $('gc-result').textContent=`Removed ${r.orphans} file(s), freed ${fmtBytes(r.bytes)}.`;
  await statusPage();
});
$('status-tab').onclick=run(statusPage);
$('status-refresh').onclick=busyHandler($('status-refresh'),statusPage);
// Off-disk copies (hub 1.26): its own script, loaded here so both looks have it.
{const s=document.createElement('script');s.src=new URL('offsite.js',document.currentScript.src).href;document.head.append(s)}
