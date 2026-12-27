/* Status tab. */
/* ---- Status tab ---- */
function statusTools(may){
  if($('status-tools'))return;
  const tools=el('div');
  tools.id='status-tools';
  const more=$('status-view').querySelector('.status-more');   // 1.287.0: the parts that fold stand last, after the widgets; the weekly digest is the first of them
  if(more)more.prepend(tools);else $('status-grid').after(tools);
  function section(title,load){
    const panel=el('details'),body=el('div'),refresh=el('button','Refresh','sm');
    refresh.type='button';
    panel.append(el('summary',title),body,refresh);
    refresh.onclick=busyHandler(refresh,async()=>{
      body.replaceChildren(el('p','Checking…','muted'));
      try{await load(body)}catch(error){body.replaceChildren(el('p',error.message,'warn-text'))}
    });
    panel.ontoggle=()=>{if(panel.open)refresh.click()};
    tools.append(panel);
  }
  section('Connection diagnostics',async body=>{
    const start=performance.now();
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),10000);
    try{
      const response=await fetch('api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},
        body:JSON.stringify({op:'portal_whoami',args:{}}),signal:controller.signal,cache:'no-store'});
      const elapsed=Math.round(performance.now()-start);
      const result=await response.json().catch(()=>null);
      const message=response.status===401?'Sign in again.':response.status===403?'Portal access denied.':
        response.ok&&result?'Portal session verified.':'Unexpected gateway or API response.';
      body.replaceChildren(el('p',message+' HTTP '+response.status+' · '+elapsed+' ms'));
    }catch(error){
      body.replaceChildren(el('p',!navigator.onLine?'Browser is offline.':controller.signal.aborted?'API timed out.':'Could not connect to the hub.','warn-text'));
    }finally{clearTimeout(timeout)}
    body.append(el('p','Check DNS, the device key and project access from the affected computer.','muted'),el('pre','python aihub.py doctor'));
  });
  if(may('prompt_handoffs_list'))section('Agent performance',async body=>{
    const rows=await api('prompt_handoffs_list',{limit:200});
    const groups=new Map();
    for(const task of rows){
      if(!['answered','failed'].includes(task.status))continue;
      const name=[task.agent||'Default agent',task.model,task.claimed_label].filter(Boolean).join(' · ');
      const group=groups.get(name)||{total:0,answered:0,times:[]};
      group.total++;
      if(task.status==='answered')group.answered++;
      if(task.claimed&&task.finished>=task.claimed)group.times.push(task.finished-task.claimed);
      groups.set(name,group);
    }
    body.replaceChildren(el('p','Finished tasks among the latest '+rows.length+' requests, grouped by requested agent, model and receiver. Times start at pickup.','muted small-note'));
    if(!groups.size)body.append(el('p','No completed tasks yet.'));
    for(const [name,group] of groups){
      const row=el('div',undefined,'row');
      const rate=Math.round(100*group.answered/group.total);
      const avg=group.times.length?Math.round(group.times.reduce((a,b)=>a+b,0)/group.times.length):null;
      row.append(el('strong',name),el('p',rate+'% answered · '+group.answered+' of '+group.total+' · '+(group.total-group.answered)+' failed'+(avg===null?'':' · '+avg+' s average')));
      body.append(row);
    }
  });
}
// 1.231.0: loading and showing are two things: after Back up now the page loads again only while it is on screen.
async function statusPage(){view('status');await statusLoad()}
// 1.248.0: a place on the page by its address: #status/wrong (static/js/hub-health.js) and #status/tasks, the device tasks.
let statusAt='',statusKnown=false;   // statusKnown: the page is read again after a fix, which told what is wrong already
async function statusGo(at){
  statusAt=at==='wrong'||at==='again'?at:'';
  view('status');await statusLoad();if(currentView!=='status')return;
  if(at==='wrong'&&typeof hubHealthShow==='function')hubHealthShow();
  else if(at==='again'&&typeof againShow==='function')againShow();   // 1.249.0: Keeps coming back (static/js/again.js)
  else if(at==='tasks'&&typeof popupOpen==='function')popupOpen('tasks');
}
async function statusAgain(known){if(currentView!=='status')return;statusKnown=known===true;await statusLoad()}
async function statusLoad(){
  const known=statusKnown;statusKnown=false;
  const who=typeof portalWho==='function'?await portalWho():null;
  const may=op=>typeof portalMay!=='function'||portalMay(op,who);
  statusTools(may);
  const gcBtn=$('gc-preview');
  if(gcBtn){const canGc=may('gc_blobs');gcBtn.hidden=!canGc;const p=gcBtn.closest('.panel');if(p)p.hidden=!canGc}
  // 1.74.0: usage by day and usage and cost open in a pop-up from their figures; usage alerts are on Settings, Usage and alerts.
  const seq=++statusSeq,jobs=[],wrong=typeof hubHealthRefresh==='function'&&may('hub_health');   // 1.248.0: What is wrong takes the place of the warnings
  if(wrong&&!known)jobs.push(hubHealthRefresh());
  if(typeof againRefresh==='function'&&may('again_list'))jobs.push(againRefresh());   // static/js/again.js (hub 1.249.0)
  if(typeof usageDaysRefresh==='function'&&may('usage_days'))jobs.push(usageDaysRefresh());   // static/js/usage-days.js
  if(typeof usageCostRefresh==='function'&&may('usage_cost'))jobs.push(usageCostRefresh());   // static/js/usage-cost.js (hub 1.54.0)
  if(typeof usageAlertsRefresh==='function'&&may('usage_alerts'))jobs.push(usageAlertsRefresh());   // static/js/usage-alerts.js (hub 1.71.0)
  if(typeof weeklyDigestRefresh==='function'&&may('weekly_digest_settings'))jobs.push(weeklyDigestRefresh());   // static/js/weekly-digest.js (hub 1.114.0)
  const usageDone=Promise.all(jobs.map(j=>Promise.resolve(j).catch(e=>notice(e.message,true))));
  const usage=may('usage_list')?await api('usage_list'):[];   // the portal audit log is on Settings, Security (static/js/settings-page.js)
  $('usage-list').replaceChildren(...(usage.length?usage.map(r=>el('p',r.label+' · '+r.agent+' · limit reported '+new Date(r.observed*1000).toLocaleString()+(r.resets?' · expected reset '+new Date(r.resets*1000).toLocaleString():'')+(r.counts?' · '+r.counts:''))):[el('p','No limits reported yet.')]));
  fold($('usage-list'),{keep:8,noun:'limits'});
  if(!$('status-grid').children.length){
    $('status-grid').replaceChildren(...skelStats(6));
    $('status-handoffs').replaceChildren(...skelRows(2));$('task-list').replaceChildren(...skelRows(3));
  }
  const [s,tasks,devices,handoffs]=await Promise.all([
    api('hub_status'),
    api('tasks_list',{limit:listWant('status-tasks',100,200),open_first:true}),
    api('devices_list'),
    api('handoffs_list',{limit:listWant('status-handoffs',30,200)}),
    projects.length?null:api('list_projects').then(p=>{projects=p})
  ]);
  const few=s.checkpoints===undefined;   // 1.329.0: an admin who is no owner gets the hub's version and uptime only; the page ended in an error here
  $('status-grid').replaceChildren(
    stat('version',s.version,'',{count:false}),
    stat('uptime',dur(s.uptime),'',{count:false}));
  if(!few)$('status-grid').append(
    stat('database size',fmtBytes(s.db_bytes),'',{sub:s.storage&&s.storage.storage==='postgres'?'PostgreSQL':''}),
    stat('free disk',fmtBytes(s.free_bytes)),
    stat('projects',s.projects,'',{sub:s.archived?`${s.archived} archived`:''}),
    stat('checkpoints kept / pruned',`${s.checkpoints.toLocaleString()} / ${s.pruned.toLocaleString()}`,'',{count:false}),
    stat('file storage',s.file_bytes==null?'n/a':fmtBytes(s.file_bytes),'',{count:false,sub:s.file_bytes==null?'':`every version · latest revisions ${fmtBytes(s.file_bytes_latest)} in ${s.files_latest.toLocaleString()} file(s)${s.upload_bytes?` · ${fmtBytes(s.upload_bytes)} in unfinished uploads`:''}`}),
    stat('stored files',s.blobs),
    stat('devices seen in 24 h',`${s.devices_seen_24h} of ${s.devices}`),
    statusPop(stat('pending tasks',s.tasks_pending,s.tasks_pending?'warn':''),'tasks'),
    statusPop(stat('tasks that still fail',s.tasks_failed_7d,s.tasks_failed_7d?'bad':''),'tasks'),
    statusPop(stat('pending handoffs',s.handoffs_pending,s.handoffs_pending?'info':''),'handoffs'),
    stat('skills',s.skills),
    stat('memories',s.memories??0),
    statusPop(stat('agent limits reported',usage.length,'',{sub:usage.length?'last '+ago(Math.max(...usage.map(r=>r.observed))):''}),'limits')
  );
  const bk=s.backup;
  if(bk)$('status-grid').append(stat('last backup',bk.last_ok?ago(bk.last_ok):'never',bk.last_error?'bad':bk.last_ok?'':'warn',{count:false,sub:bk.enabled?`${bk.count} kept · ${fmtBytes(bk.bytes)} · every ${bk.hours} h`:`${bk.count} kept · schedule off`}));
  const off=s.offsite;   // hub 1.26: off-disk copies (offsite.js shows the panel)
  if(off)$('status-grid').append(statusPop(stat('off-disk copies',!off.enabled?'off':off.last_ok?ago(off.last_ok):'never',off.last_error?'bad':off.enabled&&(!off.last_ok||!off.key_saved)?'warn':'',{count:false,sub:off.enabled?`${off.places} place${off.places===1?'':'s'}`+(off.key_saved?'':' · recovery key not saved'):off.places?`${off.places} place${off.places===1?'':'s'} set up`:'no places yet'}),'settings:data','Set up in Settings'));
  const ha=s.storage;   // hub 1.67.0: a standby hub on the same PostgreSQL database (docs/postgres-and-standby.md)
  if(ha&&ha.failover)$('status-grid').append(stat('standby hubs',ha.standbys?`${ha.standbys} waiting`:'none waiting',ha.standbys?'':'warn',{count:false,sub:`active: ${ha.active||ha.node} · takes over within ${Math.round(ha.lease_seconds||15)} s`}));
  const warn=$('status-warnings');
  warn.replaceChildren();
  for(const w of wrong?[]:s.warnings||[]){
    const b=el('div',undefined,'warn banner banner-warn');b.append(icon('alert'),el('span',w));warn.append(b);
    const id=((s.alerts||[]).find(a=>a.text===w)?.id||'').match(/^notify-(?:failing|paused):(.+)$/)?.[1];   // 1.238.0: an alert destination that fails or was paused (hubstore/notify_retry.py)
    if(id&&may('notify_target_set')){
      const again=el('button','Try again','sm');again.type='button';
      again.onclick=run(async()=>{await api('notify_target_set',{id,enabled:true});notice('Trying again: what waits goes in a few seconds.');await statusAgain()});
      b.append(again);
    }
  }
  if(bk){
    // Backups: a verified copy of the database, made on a schedule; this makes one now.
    const line=el('div',undefined,'backup-line');
    if(may('backup_now')){
      const now=el('button','Back up now','sm');now.type='button';now.title='Copy the database now and check that the copy can be restored. Backups stay on the server and are never downloadable here.';
      now.onclick=run(async()=>{await api('backup_now');notice('Backup made.');await statusAgain()});
      line.append(now);
    }
    // 1.287.0: the button stands beside Refresh; a line under the heading only when the last one failed
    const head=$('status-refresh').parentNode,old=head.querySelector('.backup-line');if(old)old.remove();
    if(line.children.length)$('status-refresh').before(line);
    if(bk.last_error)warn.append(el('p','The last backup failed: '+bk.last_error,'warn-text'));
  }
  warn.hidden=!warn.children.length;
  statusTasksDraw(tasks,devices);
  statusHandoffsDraw(handoffs);
  statusFigures();
  await usageDone;statusUsageTiles(seq);statusFigures();
  if(typeof openDoorTile==='function')await openDoorTile($('status-grid'),seq,at=>at===statusSeq);   // 1.270.0: static/js/open-doors.js
  statusFigures();
}
/* 1.287.0: six figures at first, with every figure that asks for a look; the rest one press away. The choice stays while the page is open. */
const STATUS_FIRST=['pending tasks','tasks that still fail','last backup','free disk','devices seen in 24 h'];
let statusAllFigures=false;
function statusFigures(){
  const grid=$('status-grid');if(!grid)return;
  let extra=0;
  for(const t of grid.children){
    const name=t.querySelector('small'),said=name?name.textContent:'',first=STATUS_FIRST.includes(said)||said.startsWith('reported cost')||t.classList.contains('warn')||t.classList.contains('bad');
    t.classList.toggle('stat-extra',!first);if(!first)extra++;
  }
  grid.classList.toggle('is-all',statusAllFigures);
  let b=$('status-all');
  if(!b){
    b=el('button',undefined,'sm ghost');b.id='status-all';b.type='button';b.setAttribute('aria-controls','status-grid');grid.after(b);
    b.onclick=()=>{statusAllFigures=!statusAllFigures;statusFigures()};
  }
  b.hidden=!extra;b.textContent=statusAllFigures?'Show fewer figures':`Show all ${grid.children.length} figures`;b.setAttribute('aria-expanded',String(statusAllFigures));
}
// 1.74.0: a figure that opens its breakdown (popupTile in static/js/settings-page.js); a plain figure on a page without pop-ups.
let statusSeq=0;
function statusPop(tile,key,what){return typeof popupTile==='function'?popupTile(tile,key,what):tile}
// The usage figures, from what the usage scripts last loaded: saves by day, reported cost, and usage alerts crossed.
function statusUsageTiles(seq){
  const grid=$('status-grid');
  if(seq!==statusSeq||!grid)return;   // a newer load came after this one
  for(const n of grid.querySelectorAll('[data-usage-tile]'))n.remove();
  const tiles=[],d=typeof usageDaysLast!=='undefined'?usageDaysLast:null,c=typeof usageCostLast!=='undefined'?usageCostLast:null,a=typeof usageAlertsLast!=='undefined'?usageAlertsLast:null;
  if(d){
    const n=d.days.length,flagged=d.rows.filter(x=>x.flags.length).length,all=d.rows.length+d.more;
    tiles.push(statusPop(stat(`saves, last ${n} days`,d.totals.saves||0,flagged?'warn':'',{sub:all?`by ${all} ${all===1?'computer, app or person':'computers, apps and people'}`+(flagged?` · ${flagged} flagged`:''):'nothing yet'}),'usage-days'));
  }
  if(c){
    const b=c.budgets.items,over=b.filter(x=>x.level==='over').length,near=b.filter(x=>x.level==='warn').length;
    const month=new Date(c.month+'-15T12:00:00Z').toLocaleDateString(undefined,{month:'long'});
    tiles.push(statusPop(stat('reported cost, '+month,usageCostMoney(c.totals.cost),over?'bad':near?'warn':'',{count:false,
      sub:usageCostTokens(c.totals.tokens)+' tokens'+(c.person?' · one person':'')+(over?` · ${over} over budget`:near?` · ${near} near budget`:'')}),'usage-cost'));
  }
  if(a){
    const crossed=a.rules.filter(r=>r.crossed&&!r.paused).length;
    tiles.push(statusPop(stat('usage alerts crossed',crossed,crossed?'warn':'',{sub:a.rules.length?`of ${a.rules.length} set`:'none set yet'}),'settings:usage','Set them in Settings'));
  }
  for(const t of tiles){t.dataset.usageTile='1';grid.append(t)}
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
// The two lists in their pop-ups, which say when they stop and go on when asked (hub 1.231.0).
function statusTasksDraw(tasks,devices){
  const key='status-tasks';
  renderTasks(tasks.slice(0,listN(key,100)),devices);
  listEnd($('task-list'),{key,start:100,cap:200,got:tasks.length,noun:'device tasks',foldKey:'task-list',load:async()=>statusTasksDraw(await api('tasks_list',{limit:listWant(key,100,200),open_first:true}),devices)});
}
function statusHandoffsDraw(handoffs){
  const key='status-handoffs',hb=$('status-handoffs');   // in the Recent handoffs pop-up since 1.74.0
  hb.replaceChildren();
  for(const h of handoffs.slice(0,listN(key,30)))hb.append(handoffRow(h,true));
  if(!handoffs.length)hb.append(emptyState('ill-inbox','No handoffs yet.','',true));
  fold(hb,{keep:8,noun:'handoffs'});
  listEnd(hb,{key,start:30,cap:200,got:handoffs.length,noun:'handoffs',foldKey:'status-handoffs',load:async()=>statusHandoffsDraw(await api('handoffs_list',{limit:listWant(key,30,200)}))});
}
function renderTasks(tasks,devices){
  const labels=Object.fromEntries(devices.map(d=>[d.id,d.label]));
  const names=Object.fromEntries(projects.map(p=>[p.id,p.name]));
  const box=$('task-list');
  box.replaceChildren();
  fold(box,{rows:[]});   // takes away the old Show all button
  if(!tasks.length){box.append(emptyState('ill-inbox','No device tasks yet.',(typeof hvWords==='function'?hvWords:s=>s)('Sync and other requests sent to your computers appear here.'),true));return}
  const wrap=el('div',undefined,'table-wrap');
  const table=el('table',undefined,'tasks');
  const thead=el('thead'),head=el('tr');
  for(const h of ['Project','Device','Task','Status','When','Result'])head.append(el('th',h));
  thead.append(head);
  const body=el('tbody');
  for(const t of tasks){
    const tr=el('tr',undefined,t.status==='failed'?'bad':['pending','running'].includes(t.status)?'is-open':'');   // 1.307.0: what still waits stays in sight too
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
    }else if(t.waits)cell.append(el('span',t.waits,'muted'));   // 1.241.1: why a held one is held
    const st=el('td');st.append(pill(t.status));
    const when=el('td');when.append(timeEl(at));
    tr.append(el('td',t.kind==='update'?'All (client update)':t.kind==='usage_backfill'?'All (token backfill)':t.kind==='wake'?'None (a wake signal)':t.kind==='undo'?'None (undo on that computer)':t.kind==='save_here'?'None (Save it now)':(names[t.project]||t.project)),el('td',labels[t.target]||t.target),el('td',`${t.kind}${t.name&&!['wake','undo','save_here'].includes(t.kind)?' · '+t.name:''}`),st,when,cell);
    body.append(tr);
  }
  table.append(thead,body);
  wrap.append(table);
  box.append(wrap);
  fold(box,{keep:10,rows:[...body.children],noun:'device tasks',pin:r=>r.classList.contains('bad')||r.classList.contains('is-open')});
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
  if(!await askYesNo({title:`Permanently delete ${gcPreview.orphans} unreferenced stored file(s) (${fmtBytes(gcPreview.bytes)})?`,text:'No checkpoint uses them.',yes:'Delete files',danger:true}))return;
  const r=await api('gc_blobs',{dry_run:false,min_age_days:7});
  gcPreview=null;
  $('gc-run').hidden=true;
  $('gc-result').textContent=`Removed ${r.orphans} file(s), freed ${fmtBytes(r.bytes)}.`;
  await statusAgain();
});
$('status-tab').onclick=run(()=>{statusAt='';return statusPage()});
$('status-refresh').onclick=busyHandler($('status-refresh'),statusPage);
// Off-disk copies (hub 1.26): its own script, loaded here so both looks have it (skipped when bundled).
if(!window.__AIHUB_BUNDLED){const s=document.createElement('script');s.src=new URL('offsite.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
