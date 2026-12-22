/* Off-disk copies (hub 1.26; on Settings, Data since 1.74.0, on Status before): the hub's verified backups also go, encrypted, to up to four places the owner picks: a folder on another
   disk that the server offers (AI_BACKUP_COPY_DIRS), an S3-compatible bucket, or one of the owner's computers, which fetches each copy with
   `aihub.py backups pull` (client aihub-1.18 or newer). Off until the owner adds a place and turns copies on; Copy now works before that, to try
   a place. The recovery key that opens every copy shows after a fresh sign-in (the portal asks for it). The restore drill reads a copy back,
   decrypts it and opens it. status.js loads this script, so both looks have it. The panel refreshes with the Status view and every 20 s while
   it shows (every 3 s while a copy or drill runs); a place being edited, the new-place form and the schedule form keep what was typed.
   1.104.0 (full backups, hubstore/backup_full.py): the restore test line (the newest backup opened and checked file by file, Test now), its
   schedule and whether encrypted backups carry the key to the hub's sealed secrets; a computer's row shows what it reports it keeps. */
const OFFSITE_KINDS=[['folder','A folder on another disk'],['bucket','A storage bucket (S3-compatible)'],['computer','One of your computers']];
let offsiteBusy=false,offsiteLast=null,offsiteFast=0,offsiteTimer=0,fullLast=null;
function offsitePanel(){
  let box=$('offsite');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='offsite';box.hidden=true;   // shown once the hub answers (an older hub has no off-disk copies)
  box.append(el('h3','Off-disk copies'),
    el('p','Backups sit on the same disk as the hub, so one dead drive would lose both. Copies go, encrypted, to the places you pick here. Nothing is copied until you add a place and turn copies on.','muted small-note'));
  const head=el('div');head.id='offsite-head';
  const full=el('div');full.id='offsite-full';
  const key=el('div');key.id='offsite-key';
  const list=el('div',undefined,'rows');list.id='offsite-list';
  const add=document.createElement('details');add.id='offsite-new';add.append(el('summary','Add a place'));
  add.ontoggle=()=>{if(add.open&&!add.querySelector('form'))add.append(offsiteForm(null,()=>{add.open=false;add.querySelector('form')?.remove()}))};
  const plan=document.createElement('details');plan.id='offsite-plan';plan.append(el('summary','How often and how many'));
  plan.ontoggle=()=>{if(plan.open&&!plan.querySelector('form')&&offsiteLast)plan.append(offsitePlanForm(offsiteLast,()=>{plan.open=false;plan.querySelector('form')?.remove()}))};
  const rules=document.createElement('details');rules.id='offsite-rules';rules.append(el('summary','Restore test and secrets'));
  rules.ontoggle=()=>{if(rules.open&&!rules.querySelector('form')&&fullLast)rules.append(fullForm(fullLast,()=>{rules.open=false;rules.querySelector('form')?.remove()}))};
  box.append(full,head,key,list,add,plan,rules);
  const slot=typeof settingsSlot==='function'&&settingsSlot('offsite'),after=$('status-grid');   // 1.74.0: on Settings, Data
  if(slot)slot.append(box);else if(after)after.after(box);else $('status-view').append(box);
  return box;
}
function offsiteField(label,input){const l=el('label',label);l.append(input);return l}
function offsiteInput(value,ph,max,type){const i=document.createElement('input');i.value=value??'';i.placeholder=ph||'';if(max)i.maxLength=max;if(type)i.type=type;i.autocomplete='off';i.spellcheck=false;return i}
function offsiteNumber(value,min,max,step){const i=document.createElement('input');i.type='number';i.min=min;i.max=max;i.step=step;i.value=value;return i}
// A saved place as offsite_set takes it back: its id keeps it (and a bucket's secret, which the portal never sees).
function offsiteKeep(t){
  if(t.kind==='folder')return {id:t.id,kind:'folder',path:t.path};
  if(t.kind==='bucket')return {id:t.id,kind:'bucket',endpoint:t.endpoint,bucket:t.bucket,region:t.region,prefix:t.prefix,access_key:t.access_key};
  return {id:t.id,kind:'computer',device:t.device};
}
async function offsiteSave(args,said){
  const got=await api('offsite_set',args);
  if(said)notice(said);
  await offsiteRefresh(true,got);
  return got;
}
function offsiteForm(t,done){
  // A new place (t null) or a saved one being edited; a saved place keeps its kind.
  const form=document.createElement('form'),cfg=offsiteLast||{targets:[],folders:[]};
  const kind=document.createElement('select');
  for(const [v,label] of OFFSITE_KINDS)kind.append(new Option(label,v));
  kind.value=t?.kind||'folder';kind.disabled=!!t;
  const folder=document.createElement('select');
  for(const f of cfg.folders||[])folder.append(new Option(f,f));
  if(t?.kind==='folder'&&![...folder.options].some(o=>o.value===t.path))folder.append(new Option(t.path,t.path));
  if(t?.kind==='folder')folder.value=t.path;
  const noFolder=el('small','This server offers no folders for copies. Whoever runs it mounts a folder on another disk or a network share into the container and lists it in AI_BACKUP_COPY_DIRS (docs/full-backups.md).','muted');
  const folderBox=el('div');folderBox.append(folder.options.length?offsiteField('Folder',folder):noFolder);
  const endpoint=offsiteInput(t?.endpoint,'https://s3.us-east-1.amazonaws.com',300),bucket=offsiteInput(t?.bucket,'my-hub-backups',63);
  const region=offsiteInput(t?.region,'auto',40),prefix=offsiteInput(t?.prefix??'aihub/','aihub/',200);
  const access=offsiteInput(t?.access_key,'access key id',128),secret=offsiteInput('',t?.secret_set?'leave blank to keep the saved secret':'secret access key',256,'password');
  secret.autocomplete='new-password';
  const p1=el('div',undefined,'field-pair');p1.append(offsiteField('Endpoint',endpoint),offsiteField('Bucket',bucket));
  const p2=el('div',undefined,'field-pair');p2.append(offsiteField('Region',region),offsiteField('Folder in the bucket',prefix));
  const p3=el('div',undefined,'field-pair');p3.append(offsiteField('Access key',access),offsiteField('Secret',secret));
  const bucketBox=el('div');bucketBox.append(p1,p2,p3,el('small','Give the bucket its own key that can only list, read, write and delete in it. The secret stays on the hub and is never shown again.','muted'));
  const device=document.createElement('select');
  const deviceBox=el('div');deviceBox.append(offsiteField('Computer',device),el('small','On that computer, run aihub.py backups auto --dest FOLDER once (client aihub-1.54.0 or newer) and it fetches each copy by itself; older clients use aihub.py backups pull from a scheduled task. Pick one that is not the server.','muted'));
  api('devices_list').then(list=>{
    for(const d of list.filter(d=>!d.id.startsWith('oc_')))device.append(new Option(d.label+(d.hostname?' · '+d.hostname:''),d.id));
    if(t?.kind==='computer'){if(![...device.options].some(o=>o.value===t.device))device.append(new Option(t.label||t.device,t.device));device.value=t.device}
    if(!device.options.length)device.append(new Option('No computers connected yet',''));
  }).catch(()=>device.append(new Option('Could not list your computers','')));
  const show=()=>{folderBox.hidden=kind.value!=='folder';bucketBox.hidden=kind.value!=='bucket';deviceBox.hidden=kind.value!=='computer'};
  kind.onchange=show;show();
  const save=el('button',t?'Save place':'Add place','primary'),cancel=el('button','Cancel','sm ghost');cancel.type='button';cancel.onclick=()=>done();
  const actions=el('div',undefined,'row-actions');actions.append(save,cancel);
  form.append(offsiteField('Where',kind),folderBox,bucketBox,deviceBox,actions);
  form.onsubmit=busyHandler(save,async()=>{
    let place;
    if(kind.value==='folder'){if(!folder.value)throw Error('This server offers no folders for copies.');place={kind:'folder',path:folder.value}}
    else if(kind.value==='bucket')place={kind:'bucket',endpoint:endpoint.value.trim(),bucket:bucket.value.trim(),region:region.value.trim()||'auto',prefix:prefix.value.trim(),access_key:access.value.trim(),secret:secret.value};
    else{if(!device.value)throw Error('Pick one of your computers.');place={kind:'computer',device:device.value}}
    if(t)place.id=t.id;
    const fresh=await api('offsite_get'),targets=fresh.targets.map(x=>x.id===t?.id?place:offsiteKeep(x));
    if(!t)targets.push(place);
    await offsiteSave({targets},t?'Saved the place.':'Added the place. Press Copy now to try it.');
    done();
  });
  return form;
}
function offsitePlanForm(cfg,done){
  const form=document.createElement('form');
  const hours=offsiteNumber(cfg.hours,1,720,'any'),keep=offsiteNumber(cfg.keep,1,90,1),drill=offsiteNumber(cfg.drill_days,0,365,1);
  const pair=el('div',undefined,'field-pair');
  pair.append(offsiteField('Copy every (hours)',hours),offsiteField('Copies each place keeps',keep),offsiteField('Restore drill every (days, 0 = only the first)',drill));
  const save=el('button','Save','primary'),cancel=el('button','Cancel','sm ghost');cancel.type='button';cancel.onclick=()=>done();
  const actions=el('div',undefined,'row-actions');actions.append(save,cancel);
  form.append(pair,el('small','A computer keeps as many copies as its pull command says; the hub keeps only the newest one for it to fetch.','muted'),actions);
  form.onsubmit=busyHandler(save,async()=>{
    await offsiteSave({hours:Number(hours.value),keep:Number(keep.value),drill_days:Number(drill.value)},'Saved.');
    done();
  });
  return form;
}
function offsiteDrillLine(d,t){
  const line=el('small',undefined,'muted');
  if(!d){line.append(t.newest?'Restore drill: not run yet':'Restore drill: runs after the first copy');return line}
  line.append('Restore drill: ');
  if(d.ok)line.append(pill('passed','success'),' ',timeEl(d.at),d.check?` · ${d.check.files_checked} files of the newest revisions present`:'');
  else if(d.waiting)line.append(pill('waiting','info'),' ',d.error||'waiting for the computer to fetch a copy');
  else line.append(pill('failed','danger'),' ',timeEl(d.at),d.error?' · '+d.error:'');
  return line;
}
function offsiteRow(t,cfg){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  row.dataset.id=t.id;
  head.append(el('strong',t.label),' ',pill(t.kind,'neutral'));
  if(t.error)head.append(' ',pill('failed','danger'));
  info.append(head);
  const newest=el('small',undefined,'muted');
  if(t.newest)newest.append(`Newest copy ${fmtBytes(t.newest.bytes)}, made `,timeEl(t.newest.made),t.kind==='computer'?'':` · ${t.copies} kept`);
  else newest.append('No copy yet');
  info.append(newest);
  if(t.kind==='computer'){
    const got=el('small',undefined,'muted');
    if(t.fetched)got.append('Fetched ',timeEl(t.fetched.received));
    else got.append(t.newest?'Not fetched yet: run aihub.py backups auto --dest FOLDER (or backups pull) on that computer':'The computer fetches each copy (aihub.py backups auto --dest FOLDER)');
    info.append(got);
    const h=t.held;
    if(h){const kept=el('small',undefined,'muted');kept.append(`Kept there: ${h.count} ${h.count===1?'copy':'copies'}`,h.newest?`, newest ${h.newest}`:'',h.free>=0?` · ${fmtBytes(h.free)} free`:'',' · reported ',timeEl(h.at));
      if(h.damaged?.length)kept.append(' ',pill(h.damaged.length+' damaged','danger'));else if(h.checked)kept.append(' ',pill(h.checked+' re-checked','success'));
      info.append(kept)}
  }
  if(t.error)info.append(el('small','Last attempt failed: '+t.error,'muted'));
  if(t.same_disk)info.append(el('small','This folder is on the same disk as the hub, so a dead drive would still lose both. Pick a folder on another disk.','muted'));
  info.append(offsiteDrillLine(t.drill,t));
  row.append(icon(t.kind==='computer'?'device':'file','row-ico'),info);
  const a=el('span',undefined,'row-actions');
  const drill=el('button','Run the drill','sm');drill.type='button';drill.disabled=!t.newest||cfg.running;
  drill.title='Read the newest copy back from this place, decrypt it and check that it opens';
  drill.onclick=busyHandler(drill,async()=>{const r=await api('offsite_drill',{target:t.id});notice(r.running?'A copy or drill is running; try again when it ends.':'Restore drill started.');offsiteFast=Date.now();await offsiteRefresh(true)});
  const edit=el('button','Edit','sm');edit.type='button';
  edit.onclick=()=>{row.classList.add('offsite-editing');row.replaceChildren(offsiteForm(t,()=>{row.classList.remove('offsite-editing');offsiteRefresh(true)}))};
  const del=el('button','Remove','sm');del.type='button';
  del.onclick=busyHandler(del,async()=>{
    if(!await askYesNo({title:`Stop copying to ${t.label}?`,text:'Copies already there stay there.',yes:'Stop copying',danger:true}))return;
    const fresh=await api('offsite_get'),left=fresh.targets.filter(x=>x.id!==t.id);
    await offsiteSave(left.length||!fresh.enabled?{targets:left.map(offsiteKeep)}:{targets:[],enabled:false},left.length?'Removed the place.':'Removed the place. Copies are off until you add one.');
  });
  a.append(drill,edit,del);row.append(a);
  return row;
}
function offsiteHead(cfg){
  const head=$('offsite-head');
  const line=el('div',undefined,'backup-line');line.style.flexWrap='wrap';
  const state=cfg.enabled?['on','success']:['off','neutral'];
  const what=el('small',undefined,'muted');
  what.append(pill(state[0],state[1]),' ',`every ${cfg.hours} h · each place keeps ${cfg.keep} · restore drill ${cfg.drill_days?'every '+cfg.drill_days+' d':'after the first copy only'}`);
  if(cfg.running)what.append(' · ',pill('copying','info'));
  else if(cfg.last_error)what.append(' · last attempt failed: '+cfg.last_error);
  else if(cfg.last_ok)what.append(' · last copy ',timeEl(cfg.last_ok));
  const now=el('button','Copy now','sm');now.type='button';now.hidden=!cfg.targets.length;now.disabled=cfg.running;
  now.title='Copy the newest backup to every place now (a fresh backup first when it is old), then run the restore drill';
  now.onclick=busyHandler(now,async()=>{const r=await api('offsite_copy_now');notice(r.running?'A copy is already running.':'Copying now. The result shows here.');offsiteFast=Date.now();await offsiteRefresh(true)});
  const toggle=el('button',cfg.enabled?'Turn off':'Turn on','sm');toggle.type='button';toggle.hidden=!cfg.targets.length;
  toggle.onclick=busyHandler(toggle,async()=>{
    if(cfg.enabled&&!await askYesNo({title:'Turn off-disk copies off?',text:'Copies already made stay where they are.',yes:'Turn copies off'}))return;
    await offsiteSave({enabled:!cfg.enabled},cfg.enabled?'Off-disk copies are off.':`Off-disk copies are on: every ${cfg.hours} h.`+(cfg.key_saved?'':' Write the recovery key down too.'));
  });
  line.append(now,toggle,what);
  head.replaceChildren(line);
}
function offsiteKeyBox(cfg){
  const box=$('offsite-key');
  if(box.querySelector('.offsite-key-shown'))return;   // the key is on screen: leave it until the owner closes it
  box.replaceChildren();
  if(!cfg.targets.length&&(cfg.key_saved||!cfg.key_made))return;   // nothing to keep a key for yet
  const line=el('div',undefined,cfg.key_saved?'backup-line':'warn banner banner-warn');line.style.flexWrap='wrap';line.style.alignItems='center';
  if(!cfg.key_saved)line.append(icon('alert'));
  const say=el('span',undefined);say.style.flex='1 1 16em';
  line.append(say);say.append(cfg.key_saved?'You wrote the recovery key down.':'Keep the recovery key somewhere other than this server: without it no copy can be opened, even by you.');
  const show=el('button','Show recovery key','sm');show.type='button';
  show.onclick=busyHandler(show,async()=>{
    const k=await api('offsite_key');
    const shown=el('div',undefined,'backup-line offsite-key-shown');shown.style.flexWrap='wrap';
    const code=el('code',k.recovery_key);code.style.overflowWrap='anywhere';code.style.userSelect='all';
    const saved=document.createElement('input');saved.type='checkbox';saved.checked=k.saved;
    const savedL=el('label');savedL.append(saved,' I wrote it down somewhere other than this server');
    saved.onchange=run(async()=>{await api('offsite_set',{key_saved:saved.checked});if(offsiteLast)offsiteLast.key_saved=saved.checked});
    const hide=el('button','Hide','sm ghost');hide.type='button';hide.onclick=()=>{box.replaceChildren();offsiteRefresh(true)};
    const help=el('small',`Key ${k.key_id}. To open a copy on any computer, run python deploy/restore_backup.py COPY.aihb from a copy of the hub's files: it asks for this key.`,'muted');
    shown.append(code,savedL,hide,help);
    box.replaceChildren(shown);
  });
  line.append(show);
  box.append(line);
}
// 1.104.0: the full restore test of the newest backup, and its rules (backup_full_get, backup_test, backup_full_set).
function fullLine(f){
  const box=$('offsite-full'),line=el('div',undefined,'backup-line');line.style.flexWrap='wrap';
  const what=el('small',undefined,'muted'),t=f.last_test;
  what.append('Restore test: ');
  if(f.running)what.append(pill('testing','info'));
  else if(!t)what.append(f.backups.length?'not run yet':'runs once there is a backup');
  else if(t.ok)what.append(pill('passed','success'),' ',timeEl(t.at),` · ${t.name} opened, ${t.files_checked} files of the newest revisions present, ${t.rehashed} read back and hashed`);
  else what.append(pill('failed','danger'),' ',timeEl(t.at),` · ${t.name}: ${t.error}`);
  what.append(` · every ${f.test_days?f.test_days+' d':'(off)'} · secrets ${f.carry_secrets?'carried in encrypted backups':'entered again on a new hub'}`);
  const test=el('button','Test now','sm');test.type='button';test.hidden=!f.backups.length;test.disabled=f.running;
  test.title='Open the newest backup (decrypting it first), check every file of each project\'s newest revision is there and hash a sample';
  test.onclick=busyHandler(test,async()=>{const r=await api('backup_test');notice(r.running?'A test is already running.':'Testing the newest backup. The result shows here.');offsiteFast=Date.now();await offsiteRefresh(true)});
  line.append(test,what);box.replaceChildren(line);
}
function fullForm(f,done){
  const form=document.createElement('form'),days=offsiteNumber(f.test_days,0,90,1);
  const carry=document.createElement('input');carry.type='checkbox';carry.checked=f.carry_secrets;
  const carryL=el('label');carryL.append(carry,' Encrypted backups carry the key to the hub\'s sealed secrets (webhooks, bucket, sign-in, Git and tracker links), so a new hub started from one opens them with the recovery key');
  const save=el('button','Save','primary'),cancel=el('button','Cancel','sm ghost');cancel.type='button';cancel.onclick=()=>done();
  const actions=el('div',undefined,'row-actions');actions.append(save,cancel);
  form.append(offsiteField('Restore test every (days, 0 = off)',days),carryL,el('small','Off: those secrets are entered again on a new hub. Plain backups never carry them.','muted'),actions);
  form.onsubmit=busyHandler(save,async()=>{
    fullLast=await api('backup_full_set',{test_days:Number(days.value),carry_secrets:carry.checked});
    notice('Saved.');await offsiteRefresh(true);done();
  });
  return form;
}
// Showing: on Settings, Data since 1.74.0 (static/js/settings-page.js keeps its place), on Status on a page without that place.
function offsiteShowing(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('offsite');
  if(!slot)return currentView==='status';
  const pane=slot.closest('.pane');
  return currentView==='settings'&&!!pane&&!pane.hidden;
}
async function offsiteRefresh(full,got){
  if(offsiteBusy||document.hidden||!offsiteShowing())return;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('offsite_get',w))return;
  offsiteBusy=true;
  try{
    const box=offsitePanel(),cfg=got||await api('offsite_get'),list=$('offsite-list');
    offsiteLast=cfg;panelNote(box,null);
    offsiteHead(cfg);
    offsiteKeyBox(cfg);
    try{fullLast=await api('backup_full_get');fullLine(fullLast)}catch(e){if(!panelNote($('offsite-full'),e,'the restore test',()=>offsiteRefresh(false))&&!panelAway(e))$('offsite-full').replaceChildren()}   // nothing on a hub before 1.104.0
    const editing=new Map([...list.querySelectorAll('.offsite-editing')].map(n=>[n.dataset.id,n]));   // a place being edited keeps its form
    list.replaceChildren(...cfg.targets.map(t=>editing.get(t.id)||offsiteRow(t,cfg)));
    if(!cfg.targets.length)list.append(emptyState('ill-inbox','No places yet.','Add one below: a folder on another disk, a storage bucket or one of your computers.',true));
    const add=$('offsite-new');add.hidden=cfg.targets.length>=4&&!add.open;
    box.hidden=false;
    clearTimeout(offsiteTimer);
    if(cfg.running||fullLast?.running||Date.now()-offsiteFast<15000)offsiteTimer=setTimeout(()=>offsiteRefresh(false),3000);   // a copy or drill is running: follow it
  }catch(e){panelNote(offsitePanel(),e,'the off-disk copies',()=>offsiteRefresh(true))}   // quiet on an older hub, and for a role that may not read them
  finally{offsiteBusy=false}
}
setInterval(()=>offsiteRefresh(false),20000);
document.addEventListener('visibilitychange',()=>offsiteRefresh(false));
new MutationObserver(()=>offsiteRefresh(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
offsiteRefresh(true);
