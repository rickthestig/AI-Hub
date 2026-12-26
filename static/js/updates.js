/* Updates from GitHub (hub 1.48.0, hubstore/updates.py): Settings, Updates. The updater on the hub's computer (update.py, from a timer; see
   UPDATING.md) checks GitHub, keeps the changes made on that computer, installs and rolls back; this tab shows what it last said, decides, and
   answers the files both that computer and the update changed. Where updates come from (repository, releases or a branch) is set on that
   computer only. On a one-person hub you install with a press or let updates install by themselves; on a multi-user hub every update waits
   for a yes (here or in Settings, Approvals) from an owner, or a security admin when you allow it. settings-page.js calls updatesBuild and
   updatesLoad. Every top-level name here starts with updates or UPDATES. */
const UPDATES_HOURS=[[0,'Only when I press Check now'],[1,'Every hour'],[3,'Every 3 hours'],[6,'Every 6 hours'],[12,'Every 12 hours'],[24,'Once a day']];
const UPDATES_INSTALL=[['ask','Wait for me to press Install'],['auto','Install by themselves']];
const UPDATES_APPROVERS=[['owners','Owners only'],['owners_security','Owners and security admins']];
const UPDATES_STATES={waiting:['Waiting for your yes','warn'],approved:['Approved','success'],conflicts:['Needs your answer','danger'],installing:['Installing','warn']};
const UPDATES_EVENTS={checked:'Checked GitHub',conflicts:'Stopped on files changed on both sides',installing:'Installing',installed:'Installed',rolled_back:'Failed, rolled back',
  rollback_failed:'Failed, not rolled back',rolled_back_by_hand:'Rolled back by hand'};
function updatesHours(){
  const out=[['','Any time']];
  for(let h=0;h<24;h++)out.push([String(h),String(h).padStart(2,'0')+':00']);
  return out;
}
function updatesSelect(id,options,value,label){
  const s=el('select',undefined,'sm');s.id=id;if(label)s.setAttribute('aria-label',label);
  for(const [v,t] of options){const o=el('option',t);o.value=String(v);o.selected=String(v)===String(value??'');s.append(o)}
  return s;
}
function updatesVersion(v){return v&&v.version?v.version+(v.client?' (client '+v.client+')':''):'unknown'}
function updatesSource(src){
  if(!src||!src.repo)return 'not reported yet';
  const from=src.source==='branch'?'new pushes to '+src.branch:'releases';
  return `${from} of github.com/${src.repo}`+(src.install==='git'?' (a Git checkout)':'');
}
function updatesBuild(){
  if($('settings-updates-now')||!$('settings-pane-updates'))return;
  const now=settingsPanel('updates','settings-updates-now','This hub','The updater runs on the computer that runs the hub and checks GitHub on its own timer (UPDATING.md). Changes made on that computer, and features added there, are kept through an update; where both sides changed the same lines, the update stops and asks you.');
  const facts=el('div',undefined,'rows');facts.id='updates-facts';
  const check=el('button','Check now');check.id='updates-check';check.type='button';
  check.onclick=busyHandler(check,async()=>{await api('update_check_now');notice('Asked. The updater checks GitHub at its next pass.');await updatesLoad()});
  const row=el('div',undefined,'actions start');row.append(check);now.append(facts,row);
  const av=settingsPanel('updates','settings-updates-available','Available update','What GitHub has that this hub does not, and what waits on you.');
  const box=el('div',undefined,'rows');box.id='updates-available';av.append(box);
  const how=settingsPanel('updates','settings-updates-how','How updates install','Installing asks you to confirm your sign-in. Every install keeps a snapshot, and a failed one rolls back by itself.');
  const form=el('div');form.id='updates-settings';how.append(form);
  const hist=settingsPanel('updates','settings-updates-history','Recent','What the updater reported lately, newest first. The audit trail (Settings, Security) keeps each install.');
  const list=el('div',undefined,'rows');list.id='updates-history';hist.append(list);
}
function updatesFacts(s){
  const box=$('updates-facts');if(!box)return;
  const u=s.updater,line=(k,v)=>{const p=el('p');p.append(el('span',k+': ','muted'),v);return p};
  const parts=[line('Installed',updatesVersion(u.installed&&u.installed.version?u.installed:{version:s.version})),line('Updates come from',updatesSource(u.source)),
    line('Last check',u.last_check?timeEl(u.last_check):'never')];
  if(u.late)parts.push(el('p',u.seen?'The updater has not been in touch for a while: check its timer on the hub\'s computer (UPDATING.md).':'No updater has been in touch yet: set up its timer on the hub\'s computer (UPDATING.md). Until then, run python update.py there.','muted small-note'));
  if(u.check_asked)parts.push(el('p','A check is asked for: it runs at the updater\'s next pass.','muted small-note'));
  box.replaceChildren(...parts);
}
async function updatesDecide(id,yes,what){
  if(yes&&!await askYesNo({title:`Install ${what} on this hub?`,text:"The updater installs it at its next pass, keeps the changes made on the hub's computer and rolls back by itself if the new version is not healthy.",yes:'Install update'}))return;
  await api(yes?'approval_approve':'approval_decline',{id:'update:'+id});
  notice(yes?'Approved. It installs at the updater\'s next pass.':'Declined. Later checks do not offer it again; Offer it again brings it back.');
  await updatesLoad();
}
function updatesConflicts(req){
  const out=[];
  if(!req.conflicts||!req.conflicts.length)return out;
  const chosen=(req.choices||{}).paths||{},all=(req.choices||{}).prefer||'';
  out.push(el('p',`${req.conflicts.length} file${req.conflicts.length===1?' was':'s were'} changed both on the hub's computer and in the update. Keep yours, or take the update's (yours stays in the snapshot). On that computer, python update.py conflicts shows each one and lets you merge it by hand.`,'muted small-note'));
  for(const c of req.conflicts){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
    const pick=chosen[c.path]||all;
    info.append(el('strong',c.path),el('small',(c.why||c.reason||'')+(pick?' · chosen: '+(pick==='mine'?'keep yours':'take the update'):''),'muted'));
    for(const [choice,text] of [['mine','Keep yours'],['theirs','Take the update']]){
      const b=el('button',text,'sm');b.type='button';b.disabled=pick===choice;
      b.onclick=busyHandler(b,async()=>{await api('update_choose',{id:req.id,path:c.path,choice});await updatesLoad()});
      actions.append(b);
    }
    row.append(info,actions);out.push(row);
  }
  const both=el('div',undefined,'actions start');
  for(const [prefer,text] of [['mine','Keep yours for all'],['theirs','Take the update for all']]){
    const b=el('button',text);b.type='button';
    b.onclick=busyHandler(b,async()=>{await api('update_choose',{id:req.id,prefer});notice('Answered for every file.');await updatesLoad()});
    both.append(b);
  }
  out.push(both);
  return out;
}
function updatesAvailable(s){
  const box=$('updates-available');if(!box)return;
  const a=s.available,req=s.request,parts=[];
  if(!a&&!req){box.replaceChildren(el('p',s.updater.last_check?'This hub is up to date with GitHub.':'Nothing yet: the updater has not checked GitHub.','muted small-note'));return}
  const t=(req&&req.target)||a,name=t.name||updatesVersion(t.version);
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  const [word,tone]=req?UPDATES_STATES[req.state]||[req.state,'warn']:s.declined?[s.declined.state==='failed'?'Failed':'Declined','neutral']:['Available','warn'];
  head.append(pill(word,tone),' ',el('strong',name));
  const facts=[t.version&&t.version.version?'version '+updatesVersion(t.version):'',t.kind==='branch'?'a new push to '+t.ref:t.kind==='release'?'a release':'',
    req&&req.decided_by?'approved by '+req.decided_by:'',req?ago(req.created):''];
  info.append(head,el('small',facts.filter(Boolean).join(' · '),'muted'));
  if(req&&req.state==='waiting'){
    const ok=el('button',s.mode==='multi'?'Approve':'Install','sm'),no=el('button',s.mode==='multi'?'Decline':'Not this one','danger-ghost sm');ok.type=no.type='button';
    ok.onclick=busyHandler(ok,()=>updatesDecide(req.id,true,name));no.onclick=busyHandler(no,()=>updatesDecide(req.id,false,name));
    actions.append(ok,no);
  }else if(!req&&s.declined){
    const again=el('button','Offer it again','sm');again.type='button';
    again.onclick=busyHandler(again,async()=>{await api('update_check_now',{again:true});notice('It is offered again after the updater\'s next check.');await updatesLoad()});
    actions.append(again);
  }
  row.append(info,actions);parts.push(row);
  if(req&&req.state==='approved'){
    const w=s.settings,windowed=w.window_start!=null&&w.window_end!=null&&w.window_start!==w.window_end;
    parts.push(el('p','It installs at the updater\'s next pass'+(windowed?`, between ${String(w.window_start).padStart(2,'0')}:00 and ${String(w.window_end).padStart(2,'0')}:00 on the hub computer's clock`:'')+'.','muted small-note'));
  }
  if(req&&req.state==='installing')parts.push(el('p','Installing now. The portal may stop answering for a minute while the hub restarts.','muted small-note'));
  if(req&&req.state==='waiting'&&s.mode==='multi')parts.push(el('p','It is also in Settings, Approvals.','muted small-note'));
  if(s.declined&&s.declined.state==='failed'&&!req)parts.push(el('p','The last try failed and the old version runs again. The Recent list says why.','muted small-note'));
  if(req)parts.push(...updatesConflicts(req));
  box.replaceChildren(...parts);
}
function updatesSettings(s){
  const box=$('updates-settings');if(!box)return;
  const w=s.settings,fields=[];
  const hours=updatesSelect('updates-hours',UPDATES_HOURS,w.check_hours);
  fields.push(settingsField('Check GitHub',hours));
  let install=null,approvers=null;
  if(s.mode==='single'){install=updatesSelect('updates-install',UPDATES_INSTALL,w.install);fields.push(settingsField('Updates',install))}
  else{approvers=updatesSelect('updates-approvers',UPDATES_APPROVERS,w.approvers);fields.push(settingsField('Who approves updates',approvers))}
  const start=updatesSelect('updates-window-start',updatesHours(),w.window_start,'From'),end=updatesSelect('updates-window-end',updatesHours(),w.window_end,'Until');
  const pair=el('div',undefined,'field-pair');pair.append(settingsField('Install only from',start),settingsField('until',end));
  const save=el('button','Save','primary');save.id='updates-save';save.type='button';
  save.onclick=busyHandler(save,async()=>{
    const hour=v=>v===''?-1:parseInt(v,10);
    const args={check_hours:parseInt(hours.value,10),window_start:hour(start.value),window_end:hour(end.value)};
    if(install)args.install=install.value;if(approvers)args.approvers=approvers.value;
    await api('updates_settings_set',args);notice('Saved how updates install.');await updatesLoad();
  });
  const row=el('div',undefined,'actions start');row.append(save);
  box.replaceChildren(...fields,pair,el('p',s.mode==='multi'?'On a hub for more than one person every update waits for a yes. Maintainers never decide updates.':'Updates that install by themselves still stop and ask when a file was changed on both sides.','muted small-note'),row);
}
function updatesHistory(s){
  const box=$('updates-history');if(!box)return;
  box.replaceChildren(...s.history.map(h=>{
    const p=el('p',undefined,'small-note'),d=h.detail||{},t=d.target||{};
    const extra=h.event==='checked'?(d.available?' · found '+(t.name||t.key||'an update'):' · nothing new'):t.name?' · '+t.name:'';
    p.append(el('strong',UPDATES_EVENTS[h.event]||h.event),extra+(d.message?' · '+d.message:'')+' · ',timeEl(h.at));
    return p;
  }));
  if(!s.history.length)box.append(el('p','Nothing yet.','muted small-note'));
  else fold(box,{keep:5,noun:'reports',key:'updates-history'});
}
function updatesCount(s){
  const b=$('settings-tabs-updates');if(!b)return;
  const waits=s.request&&(s.request.state==='waiting'||s.request.state==='conflicts');
  b.textContent='Updates'+(waits?' (1)':'');b.setAttribute('aria-label',waits?'Updates, one waits for you':'Updates');
  if(typeof settingsTabs!=='undefined'&&settingsTabs)settingsTabs.move();
}
async function updatesLoad(){
  updatesBuild();
  const s=await api('updates_status').catch(()=>null);
  if(!s){const box=$('updates-facts');if(box)box.replaceChildren(el('p','This hub cannot show updates here.','muted small-note'));return}
  updatesFacts(s);updatesAvailable(s);updatesSettings(s);updatesHistory(s);updatesCount(s);
}
