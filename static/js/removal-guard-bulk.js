/* Removal guard for several projects at once (hub 1.75.0, hubstore/removal_guard.py removal_guard_list and removal_guard_set_many).
   The Projects page keeps what matters at a glance: a small "Asks before removals" mark on each guarded project's card, and a Removal guard
   button that opens the pop-up where you pick projects and turn the guard on or off for all of them in one go. Settings, Projects shows how many
   projects have it on and opens the same pop-up. One project's own guard, its allow windows and its asks stay on that project's Settings tab
   (static/js/removal-guard.js). Who may change it: the hub's own account, and on a multi-user hub its co-owners and security admins; an auditor
   sees the marks and the list but changes nothing. Every top-level name here starts with removalBulk or REMOVAL_BULK. */
const REMOVAL_BULK_MARK='Asks before removals';
let removalBulkData=null,removalBulkShowArchived=false;
const removalBulkPicked=new Set();
function removalBulkMayRead(w){return typeof portalMay!=='function'||portalMay('removal_guard_list',w)}
function removalBulkMaySet(w){return typeof portalMay!=='function'||portalMay('removal_guard_set_many',w)}
async function removalBulkFetch(){
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!removalBulkMayRead(w)){removalBulkData=null;return null}
  removalBulkData=await api('removal_guard_list').catch(()=>null);
  return removalBulkData;
}
/* The cards on the Projects page: a mark on each guarded project, and the button's count. */
function removalBulkMark(){
  const d=removalBulkData,on=new Set(d?d.projects.filter(p=>p.on).map(p=>p.project_id):[]);
  for(const card of document.querySelectorAll('#project-list .card[data-pid]')){
    const had=card.querySelector('.rg-mark'),want=on.has(card.dataset.pid);
    if(had&&!want)had.remove();
    if(want&&!had){
      const badges=card.querySelector('.badges');if(!badges)continue;
      const m=pill(REMOVAL_BULK_MARK,'neutral');m.classList.add('rg-mark');m.title="Agents, computers and other people's keys ask before they remove files or restore a revision here";
      badges.prepend(m);
    }
  }
  const b=$('removal-bulk-open');
  if(b){b.hidden=!d;if(d)b.textContent=d.on?`Removal guard (on for ${d.on})`:'Removal guard'}
}
/* The pop-up: one row per project with its state, quick picks, and Turn on / Turn off for the picked ones. */
function removalBulkPopup(){
  const p=popupMake('removal-bulk','Removal guard for several projects',"When it is on, agents, computers and other people's keys ask before they delete files or restore a revision in that project. You, in this portal, are never stopped.");
  if(!p.body.childElementCount){
    const note=el('p',undefined,'muted small-note');note.id='removal-bulk-who';
    const picks=el('div',undefined,'actions start removal-bulk-picks');
    const all=el('button','Pick all','sm');all.type='button';all.id='removal-bulk-all';
    const none=el('button','Pick none','sm');none.type='button';none.id='removal-bulk-none';
    const off=el('button','Pick the ones that are off','sm');off.type='button';off.id='removal-bulk-off-ones';
    const arch=el('button',undefined,'chip');arch.type='button';arch.id='removal-bulk-archived';
    picks.append(all,none,off,arch);
    const list=el('div',undefined,'rows removal-bulk-list');list.id='removal-bulk-list';
    const acts=el('div',undefined,'actions start removal-bulk-acts');acts.id='removal-bulk-acts';
    const on=el('button','Turn on','primary');on.type='button';on.id='removal-bulk-on';
    const offb=el('button','Turn off');offb.type='button';offb.id='removal-bulk-turn-off';
    acts.append(on,offb);
    const after=el('p',"One project's allow windows and the asks waiting in it are on that project's Settings tab, and in Settings, Approvals.",'muted small-note');
    p.body.append(note,picks,list,acts,after);
    const shown=()=>removalBulkShown().map(x=>x.project_id);
    all.onclick=()=>{for(const id of shown())removalBulkPicked.add(id);removalBulkRender()};
    none.onclick=()=>{removalBulkPicked.clear();removalBulkRender()};
    off.onclick=()=>{removalBulkPicked.clear();for(const x of removalBulkShown())if(!x.on)removalBulkPicked.add(x.project_id);removalBulkRender()};
    arch.onclick=()=>{removalBulkShowArchived=!removalBulkShowArchived;if(!removalBulkShowArchived)for(const x of removalBulkData.projects)if(x.archived)removalBulkPicked.delete(x.project_id);removalBulkRender()};
    on.onclick=busyHandler(on,()=>removalBulkApply(true));
    offb.onclick=busyHandler(offb,()=>removalBulkApply(false));
  }
  return p;
}
function removalBulkShown(){return removalBulkData?removalBulkData.projects.filter(x=>removalBulkShowArchived||!x.archived):[]}
function removalBulkRender(){
  const d=removalBulkData,list=$('removal-bulk-list');if(!d||!list)return;
  const w=typeof portalWhoData!=='undefined'?portalWhoData:null,may=removalBulkMaySet(w);
  // Only on a multi-user hub do other people's keys and narrower admin roles exist, so only there is the note about who may change it.
  $('removal-bulk-who').textContent=d.multi_user
    ?(may?'On this hub the owners and security admins can change it. A person whose removals always wait (Settings, Approvals) still waits in every project.':'Your admin role can see this but not change it; the owners and security admins can.')
    :(may?'Pick the projects, then turn the guard on or off for all of them.':'');
  $('removal-bulk-who').hidden=!$('removal-bulk-who').textContent;
  const archived=d.projects.filter(x=>x.archived).length,arch=$('removal-bulk-archived');
  arch.hidden=!archived;arch.textContent=(removalBulkShowArchived?'Hide archived (':'Show archived (')+archived+')';arch.setAttribute('aria-pressed',String(removalBulkShowArchived));
  for(const id of [...removalBulkPicked])if(!d.projects.some(x=>x.project_id===id))removalBulkPicked.delete(id);
  const rows=removalBulkShown().map(x=>{
    const row=el('label',undefined,'token-row removal-bulk-row');
    const box=document.createElement('input');box.type='checkbox';box.checked=removalBulkPicked.has(x.project_id);box.disabled=!may;box.dataset.pid=x.project_id;
    box.onchange=()=>{if(box.checked)removalBulkPicked.add(x.project_id);else removalBulkPicked.delete(x.project_id);removalBulkCounts()};
    const info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',x.name),' ',pill(x.on?'on':'off',x.on?'success':'neutral'));
    if(x.archived)head.append(' ',pill('archived'));
    info.append(head);
    const sub=[];
    if(x.on&&x.allowed_until)sub.push('removals allowed until '+shortDate(x.allowed_until));
    if(x.on&&x.asks)sub.push(x.asks===1?'1 ask waiting':x.asks+' asks waiting');
    if(sub.length)info.append(el('small',sub.join(' · '),'muted'));
    row.append(box,info);
    return row;
  });
  list.replaceChildren(...rows);
  if(!rows.length)list.append(el('p',d.projects.length?'Every project is archived. Show archived to pick them.':'No projects yet.','muted small-note'));
  for(const id of ['removal-bulk-all','removal-bulk-none','removal-bulk-off-ones'])$(id).hidden=!may||!rows.length;
  $('removal-bulk-acts').hidden=!may;
  removalBulkCounts();
}
function removalBulkCounts(){
  const n=removalBulkPicked.size,on=$('removal-bulk-on'),off=$('removal-bulk-turn-off');if(!on)return;
  const d=removalBulkData,picked=d?d.projects.filter(x=>removalBulkPicked.has(x.project_id)):[];
  on.textContent=n?`Turn on for ${n}`:'Turn on';off.textContent=n?`Turn off for ${n}`:'Turn off';
  on.disabled=!picked.some(x=>!x.on);off.disabled=!picked.some(x=>x.on);
}
async function removalBulkApply(turnOn){
  const d=removalBulkData;if(!d)return;
  const ids=d.projects.filter(x=>removalBulkPicked.has(x.project_id)).map(x=>x.project_id);if(!ids.length)return;
  if(!turnOn){
    const asks=d.projects.filter(x=>removalBulkPicked.has(x.project_id)&&x.on).reduce((s,x)=>s+x.asks,0);
    if(!await askYesNo({title:`Stop asking before removals in ${ids.length===1?'this project':'these '+ids.length+' projects'}?`,text:'Agents and computers can then delete files and restore revisions there without your yes.'+(asks?` The ${asks} ask${asks===1?'':'s'} waiting there will be forgotten.`:''),yes:'Stop asking',danger:true}))return;
  }
  const r=await api('removal_guard_set_many',{project_ids:ids,on:turnOn});
  const n=r.changed.length;
  notice(n?`The removal guard is ${turnOn?'on':'off'} for ${n} more project${n===1?'':'s'}`+(r.unchanged.length?` (${r.unchanged.length} already ${turnOn?'had it on':'had it off'}).`:'.'):`Nothing changed: ${turnOn?'they all had it on':'none had it on'}.`);
  removalBulkPicked.clear();
  await removalBulkRefresh();
  if(current&&ids.includes(current.id)&&typeof renderRemovalGuard==='function')await renderRemovalGuard();   // that project's own Settings tab
}
async function removalBulkRefresh(){await removalBulkFetch();removalBulkMark();removalBulkRender();removalBulkSettings()}
async function removalBulkOpen(from){
  removalBulkPopup();
  await removalBulkFetch();removalBulkMark();removalBulkRender();
  if(!removalBulkData)throw Error('You cannot see the removal guard of every project.');
  popupOpen('removal-bulk',from);
}
/* Settings, Projects: how many have it on, and the same pop-up. */
function removalBulkSettings(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('removal-bulk-panel');if(!slot)return;
  let box=$('removal-bulk-panel');
  if(!box){
    box=el('article',undefined,'panel');box.id='removal-bulk-panel';
    const text=el('p',undefined,'muted small-note');text.id='removal-bulk-summary';
    const acts=el('div',undefined,'actions start'),open=el('button','Choose projects');open.type='button';open.id='removal-bulk-settings-open';open.setAttribute('aria-haspopup','dialog');
    open.onclick=busyHandler(open,()=>removalBulkOpen(open));
    acts.append(open);
    box.append(el('h3','Removal guard'),el('p',"Agents, computers and other people's keys ask you before they delete files or restore a revision in the projects you pick.",'muted small-note'),text,acts);
    slot.append(box);
  }
  const d=removalBulkData;box.hidden=!d;if(!d)return;
  const live=d.projects.filter(x=>!x.archived),onLive=live.filter(x=>x.on).length,onArch=d.on-onLive;
  $('removal-bulk-summary').textContent=`On for ${onLive} of ${live.length} project${live.length===1?'':'s'}`+(onArch?` and ${onArch} archived`:'')+'.';
}
async function removalBulkLoad(){await removalBulkFetch();removalBulkSettings();removalBulkMark()}
{
  const b=$('removal-bulk-open');
  if(b)b.onclick=busyHandler(b,()=>removalBulkOpen(b));
  // After the first list of projects: whether this person may see the guard decides whether the button and the marks show at all.
  Promise.resolve().then(()=>removalBulkLoad()).catch(()=>{});
}
