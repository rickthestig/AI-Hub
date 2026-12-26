/* Connections: computers, clients, update requests, access settings. */
/* ---- Connections ---- */
let latestClient='';
// 1.74.0: each key's row shows its name, state and a short line; its full line, settings, conversations and key care open in the Details
// pop-up (popup 'computer', static/js/settings-page.js). connDetails holds what each Details shows; a reload redraws the open one.
const connDetails=new Map();
let connPopKey='';
function connShow(key,from){
  const d=connDetails.get(key);if(!d||typeof popupMake!=='function')return;
  const p=popupMake('computer','');
  if(!p.connWatch){p.dialog.addEventListener('close',()=>{connPopKey=''});p.connWatch=true}
  connPopKey=key;$('popup-computer-title').textContent=d.title;p.body.replaceChildren(d.node);
  popupOpen('computer',from);
  const h=$('popup-computer-title');h.tabIndex=-1;h.focus({preventScroll:true});   // not on the first choice in it, which saves at once
  if(window.localUndo)window.localUndo.load();if(window.unsavedWork)window.unsavedWork.load();
}
function connRedraw(){   // after connections() rebuilt the rows: the open pop-up shows the new ones, or closes when its key is gone
  if(!connPopKey)return;
  const d=connDetails.get(connPopKey),body=typeof popupBody==='function'&&popupBody('computer');
  if(d&&body){
    const h=$('popup-computer-title'),at=body.contains(document.activeElement)?document.activeElement:null,use=at&&at.closest('.computer-use');
    h.textContent=d.title;body.replaceChildren(d.node);
    if(at)(use&&body.querySelector('.computer-use select')||h).focus({preventScroll:true});   // "This computer is" was saved: the focus stays on it
  }else if(typeof popupClose==='function')popupClose('computer');
}
function olderVersion(mine,latest){const n=v=>(String(v).match(/\d+/g)||[]).slice(0,3).map(Number);const a=n(mine),b=n(latest);for(let i=0;i<3;i++){if((a[i]||0)!==(b[i]||0))return (a[i]||0)<(b[i]||0)}return false}
$('update-all').onclick=busyHandler($('update-all'),async()=>{
  const kit=$('update-kit').checked;
  if(!await askYesNo({title:'Update all computers?',text:'Ask every enrolled computer to install the client this hub carries'+(kit?' and update the Agent Kit':'')+'?',yes:'Update computers'}))return;
  const r=await api('update_request',{include_kit:kit});
  const kept=r.pinned?` ${r.pinned} pinned client${r.pinned===1?' keeps its':'s keep their'} version${kit?' (the Agent Kit still updates)':''}.`:'';
  notice((r.queued?`Update requested on ${r.queued} client${r.queued===1?'':'s'}. Progress shows under Status → Recent device tasks.`:r.pinned?'Nothing to update.':'No enrolled computers were seen in the last 30 days.')+kept);
});
function policyButton(t,withExpiry=true){   // withExpiry=false for approved apps: their access expiry is managed by the hub
  const policy=el('button','Key permissions','sm');
  policy.onclick=run(async()=>{
    // hub 1.211.0: a list to pick from and a date box in one pop-up (static/js/ask.js), where the browser asked for a typed keyword and a typed date
    const f=await askForm({title:'Key permissions for '+(t.label||t.name||'this key'),yes:'Save permissions',fields:[
      {name:'mode',label:'What it may do',type:'choice',value:t.read_only?'read-only':t.can_publish?'publish':'write',required:true,options:[
        {value:'read-only',label:'Read only',hint:'It reads and changes nothing.'},{value:'write',label:'Write',hint:'It reads and saves.'},
        {value:'publish',label:'Publish',hint:'It writes, publishes skills and changes hub-wide memories.'}]},
      ...(withExpiry?[{name:'date',label:'Expiry date (UTC)',type:'date',value:t.expires?new Date(t.expires*1000).toISOString().slice(0,10):'',none:'No expiry',hint:'Leave the date empty for no expiry.'}]:[])]});
    if(f===null)return;
    const mode=f.mode,date=withExpiry?f.date:'';
    if(!['read-only','write','publish'].includes(mode))throw Error('Unknown permission');
    const expires=date?Date.parse(date+'T00:00:00Z')/1000:null;
    if(date&&(!Number.isFinite(expires)||new Date(expires*1000).toISOString().slice(0,10)!==date))throw Error('Invalid date');
    await api('key_policy',{id:t.id,read_only:mode==='read-only',can_publish:mode==='publish',expires});
    await connectionsAgain();
  });
  return policy;
}
/* A computer's id with the portal's Copy button beside it (hub 1.227.0; static/js/copy.js, which loads later and is reached when the list is
   drawn), in the Details of its clients since 1.291.0; its name for a screen reader says whose id it copies. */
function connComputerId(pc){
  const id=el('p','Computer id: ','computer-id small-note');id.append(el('small',pc.id,'muted'));
  if(typeof copyButton==='function')id.append(copyButton(()=>pc.id,'computer id of '+pc.name));
  return id;
}
/* A computer's heading in the list: its name and how many clients it has. */
function connComputerHead(pc,count){
  const head=el('div',undefined,'computer-head');head.dataset.pc=pc.id;
  head.append(el('strong',pc.name),' ',el('small',countNoun(count,'client'),'muted'));
  const off=window.computerUse?window.computerUse.word(pc):'';if(off)head.append(' ',el('small',off,'muted computer-off'));   // hub 1.262.0 (static/js/computer-use.js)
  if(window.wakeUp&&pc.id)head.append(window.wakeUp.slot(pc.id));   // hub 1.258.0: Wake it, on a computer that allows it (static/js/wake-up.js)
  return head;
}
// 1.231.0: loading and showing are two things: after a change the list loads again only while this page is on screen, so a slow answer never pulls
// you back here (every way in to the page loads it anyway).
async function connections(){view('connections');await connectionsLoad()}
async function connectionsAgain(){if(currentView==='connections')await connectionsLoad()}
async function connectionsLoad(){
  if(!$('tokens').children.length||$('tokens').querySelector('.skel'))$('tokens').replaceChildren(...skelRows(2));
  const [allKeys,computers,latest,convs]=await Promise.all([api('tokens_list'),api('computers_list'),api('client_latest').catch(()=>({client:''})),api('conversations_list').catch(()=>[])]);
  // hub 1.212.0: on a multi-user hub, Mine or Everyone (static/js/hub-views.js); a one-person hub lists every key as before
  const all=typeof hvComputers==='function'?hvComputers(allKeys,typeof portalWho==='function'?await portalWho():null):allKeys;
  latestClient=latest.client||'';
  $('tokens').replaceChildren();connDetails.clear();if(window.localUndo)window.localUndo.fresh();if(window.unsavedWork)window.unsavedWork.fresh();
  // Clients are listed under their computer: keys that presented the same signature belong to one computer.
  const byId=Object.fromEntries(all.filter(t=>!t.id.startsWith('oc_')).map(t=>[t.id,t])),list=[],shown=new Set(),placed=new Set();   // approved apps have their own panel; shown: computers with a head
  for(const pc of computers){
    const members=pc.clients.map(c=>byId[c.id]).filter(Boolean);
    if(pc.id&&members.length){const head=connComputerHead(pc,members.length);members[0].groupHead=head;
      const cv=conversationsNext(convs.filter(r=>r.computer===pc.id),pc.name,'conv-'+pc.id);shown.add(pc.id);
      if(cv){   // which conversation comes back next on this computer: a button on its heading opens the list
        const key='conv-'+pc.id,n=cv.lastChild.children.length;connDetails.set(key,{title:pc.name+': comes back next',node:cv});
        const b=el('button',`Comes back next (${n})`,'sm ghost');b.type='button';b.setAttribute('aria-haspopup','dialog');b.onclick=()=>connShow(key,b);
        head.append(b);fold(cv.lastChild,{keep:12,noun:'conversations',key});
      }
    }
    list.push(...members);if(pc.id)for(const m of members)placed.add(m);
  }
  for(const t of Object.values(byId))if(!list.includes(t))list.push(t);
  const loose=list.filter(t=>!placed.has(t));   // 1.258.1: keys no computer has used stood under the last computer as if they were its own
  if(loose.length&&placed.size){const head=el('div',undefined,'computer-head');head.append(el('strong','Keys that are on no computer'),' ',el('small',countNoun(loose.length,'key'),'muted'));loose[0].groupHead=head}
  for(const t of list){
    if(t.groupHead)$('tokens').append(t.groupHead);
    const row=el('div',undefined,'token-row');
    const b=el('button','Revoke','danger-ghost sm');b.type='button';
    b.onclick=run(async()=>{if(!await askYesNo({title:'Revoke access for '+t.label+'?',yes:'Revoke access',danger:true}))return;await api('tokens_revoke',{id:t.id});await connectionsAgain()});
    const info=el('span',undefined,'row-info');
    const head=el('span',undefined,'row-title');head.append(el('strong',t.label),' ',pill(t.enrolled?'enrolled':t.bound?'needs enrollment':'not bound',t.enrolled?'success':t.bound?'warn':'neutral'));
    const whose=typeof hvWhose==='function'?hvWhose(t):t.person?[t.person+'\'s',t.person+'\'s key (Settings, People)']:null;   // another person's key (hub 1.32.0); under Everyone, whose every key is (1.212.0)
    if(whose){const who=pill(whose[0],'neutral');who.title=whose[1];head.append(' ',who)}
    if(t.info.client_pin){const u=pill('pinned','neutral');u.title='This computer stays on '+t.info.client_pin+(latestClient?' (the hub carries '+latestClient+')':'')+'. On that computer: aihub.py update --unpin';head.append(' ',u)}
    else if(t.enrolled&&latestClient&&t.info.client&&olderVersion(t.info.client,latestClient)){const u=pill('update available','warn');u.title=t.info.client+' → '+latestClient;head.append(' ',u)}
    if(t.bound&&!t.enrolled)head.title='This client predates computer enrollment. Update its aihub.py and run: python aihub.py enroll';
    const agents=[...new Set([t.info.agent,t.info.agents].filter(Boolean).join(',').split(',').filter(Boolean))];
    info.append(head,el('small',[t.info.hostname||'not yet connected',agents.length?countNoun(agents.length,'agent'):'',t.last_seen?'seen '+ago(t.last_seen):'never seen'].filter(Boolean).join(' · '),'muted'));
    // Details stays on the row; the full line, the computer's id, the settings, the conversations, key care and, last, Revoke open in its pop-up (1.291.0).
    const detail=el('div',undefined,'computer-detail');
    detail.append(el('p',[t.info.hostname||'not yet connected',agents.length?'agents: '+agents.join(', '):'',t.info.client||'',t.last_seen?'seen '+ago(t.last_seen):'never seen',t.bound?'fingerprint '+t.fingerprint:'not bound to a computer yet',t.homes.length?'home of '+t.homes.length+' project(s)':''].filter(Boolean).join(' · '),'muted small-note'));
    const actions=el('span',undefined,'row-actions'),more=el('div',undefined,'actions start computer-settings');
    if(t.bound){const u=el('button','Unbind','sm');u.type='button';u.title='Let this key pair with a replacement computer';u.onclick=run(async()=>{if(!await askYesNo({title:'Unbind '+t.label+'?',text:'The next computer to use its key becomes its device.',yes:'Unbind computer'}))return;await api('device_unbind',{id:t.id});await connectionsAgain()});more.append(u)}
    more.append(policyButton(t));
    const restrict=el('button',t.restricted?'Allow all projects':'Limit to granted projects','sm');
    restrict.onclick=run(async()=>{if(!await restrictAsk(t.label,t.restricted))return;await api('device_restrict',{id:t.id,restricted:!t.restricted});await connectionsAgain()});
    // Mode per client, chosen here and applied by the client at its next check-in (about every ten minutes). "computer decides" sends nothing.
    const modes=t.modes||{},wish=(key,label,options,actual)=>{
      const s=el('select',undefined,'sm mode-select');s.title=label+(actual?' (now on that computer: '+actual+')':'');
      for(const [value,text] of options){const o=el('option',text);o.value=value;if((modes[key]||'')===value)o.selected=true;s.append(o)}
      choiceAsk(s,{save:async to=>{await api('device_mode_set',{id:t.id,handoffs:key==='handoffs'?to:modes.handoffs||'',launch:key==='launch'?to:modes.launch||''});notice(t.label+': '+label+' saved. The computer takes it on when it next checks in.');return connectionsAgain}});
      return s;
    };
    more.append(
      wish('handoffs','Incoming handoffs',[['','Handoffs: computer decides'],['notify','Handoffs: ask first'],['auto','Handoffs: open automatically'],['off','Handoffs: off']],t.info.handoff_mode),
      wish('launch','How agents open',[['','Agents: computer decides'],['auto','Agents: app, else terminal'],['desktop','Agents: desktop app only'],['terminal','Agents: terminal only']],t.info.launch_mode));
    more.append(restrict);
    const gear=el('button','Details','sm');gear.type='button';gear.setAttribute('aria-haspopup','dialog');
    gear.title='Its full line, permissions, handoffs, how agents open, project limits, conversations and key care';
    gear.onclick=()=>connShow(t.id,gear);
    const set=[t.read_only?'read-only':t.can_publish?'can publish':'',t.restricted?'limited to granted projects':'',modes.handoffs?'handoffs: '+({notify:'ask first',auto:'open automatically',off:'off'}[modes.handoffs]||modes.handoffs):'',modes.launch?'agents: '+({auto:'app, else terminal',desktop:'desktop app only',terminal:'terminal only'}[modes.launch]||modes.launch):''].filter(Boolean);
    if(set.length)detail.append(el('p',set.join(' · '),'muted small-note row-set'));
    const own=conversationsNext(convs.filter(r=>r.device===t.id&&!shown.has(r.computer)),t.label,'conv-'+t.id);   // a key on no computer of this list
    if(own){detail.append(own);fold(own.lastChild,{keep:12,noun:'conversations',key:own.dataset.key})}
    if(typeof keyHygieneRow==='function')keyHygieneRow(t,head,detail,more,connectionsAgain);   // last use, replace by, networks, Replace key (static/js/key-hygiene.js, 1.51.0)
    const pc=computers.find(p=>p.clients.some(c=>c.id===t.id));
    detail.append(el('h3','Settings','computer-detail-head'));if(pc&&window.computerUse)detail.append(window.computerUse.field({id:pc.id||t.id,name:pc.name||t.label,uses:pc.uses},connectionsAgain));   // hub 1.262.0
    detail.append(more);
    if(pc&&pc.id)detail.insertBefore(connComputerId(pc),detail.children[1]||null);
    if(window.unsavedWork&&t.bound)window.unsavedWork.into(t.id,detail);   // hub 1.277.0: what is not saved in the project folders there (static/js/unsaved.js)
    if(window.localUndo&&t.bound)window.localUndo.into(t.id,detail);   // hub 1.266.0: the moments it keeps of project folders (static/js/local-undo.js)
    connDetails.set(t.id,{title:t.label,node:detail});
    if(t.paused){head.append(' ',pill('paused: not used lately','warn'));const w=el('button','Wake','sm');w.type='button';w.title='Let this key work again';w.onclick=run(async()=>{await api('key_wake',{id:t.id});await connectionsAgain()});actions.append(w)}
    const end=el('div',undefined,'actions start computer-revoke');end.append(b,el('small','This key stops working at once. The computer keeps its files.','muted'));detail.append(end);
    actions.append(gear);
    row.append(icon('device','row-ico'),info,actions);
    $('tokens').append(row);
  }
  connRedraw();if(window.wakeUp)window.wakeUp.load();if(connPopKey&&window.localUndo)window.localUndo.load();if(connPopKey&&window.unsavedWork)window.unsavedWork.load();
  if(!list.length)$('tokens').append(typeof hvComputersEmpty==='function'&&hvComputersEmpty()||emptyState('ill-inbox','No computers yet.','Add one with the steps on this page.',true));
  await Promise.all([connectors(),signinWaiting(),$('security-access')?null:accessSettings()]);   // with the Settings page, Security loads them
}
/* Which conversation each agent carries on next on a computer, per project, and Start fresh (hub 1.70.0, hubstore/conversations.py). The hub
   keeps only a short fingerprint, the folder inside the project, when it was last active and a short title; never the conversation itself. */
function conversationsNext(rows,name,key){
  const seen=new Set(),lines=el('div',undefined,'conv-lines');
  for(const r of rows){
    const id=[r.project,r.agent,r.ref].join('|');if(seen.has(id))continue;seen.add(id);
    const line=el('div',undefined,'conv-line'),text=el('span',undefined,'conv-text');
    text.append(el('strong',r.agent),' · '+[r.project_name||r.project,r.folder,'active '+ago(r.at)].filter(Boolean).join(' · '));
    if(r.title)text.append(' ',el('span','“'+r.title+'”','conv-title'));
    text.title='Conversation '+r.ref+(r.until?', carried on until '+new Date(r.until*1000).toLocaleDateString():'')+(r.reported?' (reported '+ago(r.reported)+')':'');
    line.append(text);
    if(!r.resumes)line.append(' ',pill(r.why==='off'?'starts new: always new here':'starts new: too old','neutral'));
    else if(r.fresh){const p=pill('Start fresh asked','warn');p.title='The computer forgets this conversation when it next checks in';line.append(' ',p)}
    else{
      const b=el('button','Start fresh','sm');b.type='button';b.title='The next '+r.agent+' session on this computer for this project starts a new conversation';
      b.onclick=run(async()=>{
        if(!await askYesNo({title:`Start fresh on ${name}?`,text:`The next ${r.agent} session there on ${r.project_name||r.project} starts a new conversation. The old one stays in ${r.agent}; it just isn't picked up next.`,yes:'Start fresh'}))return;
        const q=await api('conversation_fresh',{computer:r.computer||r.device,project_id:r.project,agent:r.agent});
        notice(`Asked ${q.name||name} to start fresh. It takes effect when the computer next checks in.`);await connectionsAgain();
      });
      line.append(' ',b);
    }
    lines.append(line);
  }
  if(!lines.children.length)return null;
  const box=el('div',undefined,'conv-next');box.dataset.key=key;
  box.append(el('small','Comes back next','muted conv-label'),lines);
  return box;
}
// Limit a key or an app to the projects granted to it, or let it into all of them: either way it says what changes first (hub 1.231.0).
async function restrictAsk(name,restricted){
  return await askYesNo(restricted?{title:`Let ${name} open all projects?`,text:'It can then read every project on this hub, and change them as far as its permissions allow.',yes:'Allow all projects'}
    :{title:`Limit ${name} to granted projects?`,text:"It then reaches only the projects granted to it (each project's Settings tab). Every other project stops for it at once, work under way included.",yes:'Limit it'});
}
function windowText(p){return p.register_window?'Open for '+Math.ceil(p.register_window/60)+' more minute(s).':'Closed.'}
async function connectors(){
  $('connector-url').textContent=new URL('mcp',location.href).href;
  const [apps,portal]=await Promise.all([api('connectors_list'),api('portal_status')]);
  $('window-state').textContent=windowText(portal);
  const box=$('connectors');box.replaceChildren();
  for(const a of apps){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',a.name),' ',pill('approved','success'));
    if(a.read_only)head.append(' ',pill('read-only','neutral'));
    if(a.restricted)head.append(' ',pill('limited projects','neutral'));
    info.append(head,el('small',[a.host?'via '+a.host:'','approved '+ago(a.approved),a.last_seen?'last used '+ago(a.last_seen):'never used','stays signed in until '+new Date(a.renews_until*1000).toLocaleDateString()+' if unused'].filter(Boolean).join(' · '),'muted'));
    const actions=el('span',undefined,'row-actions'),revoke=el('button','Disconnect','danger-ghost sm');revoke.type='button';revoke.dataset.danger='1';
    revoke.onclick=run(async()=>{if(!await askYesNo({title:'Disconnect '+a.name+'?',text:'It must be approved again to reconnect.',yes:'Disconnect app',danger:true}))return;await api('tokens_revoke',{id:a.id});await connectionsAgain()});
    const restrict=el('button',a.restricted?'Allow all projects':'Limit to granted projects','sm');restrict.type='button';
    restrict.onclick=run(async()=>{if(!await restrictAsk(a.name,a.restricted))return;await api('device_restrict',{id:a.id,restricted:!a.restricted});await connectionsAgain()});
    const kept={list:[],append(...b){this.list.push(...b)}};   // hub 1.291.0: all of it under the row's More
    if(typeof keyHygieneRow==='function')keyHygieneRow(a,head,info,kept,connectionsAgain,true);   // last use, connect again by, Networks (1.51.0)
    rowMore(actions,'app-more-'+a.id,a.name,policyButton(a,false),...kept.list,restrict,revoke);row.append(icon('device','row-ico'),info,actions);box.append(row);
  }
  if(!apps.length)box.append(emptyState('ill-inbox','No apps connected yet.','Add the address above in your AI app, as a connector (MCP server), and approve it.',true));
  fold(box,{keep:2,noun:'apps'});
}
$('window-open').onclick=run(async()=>{const p=await api('connector_window_open');$('window-state').textContent=windowText(p);notice('New apps may register for the next 10 minutes.')});
$('window-close').onclick=run(async()=>{const p=await api('connector_window_close');$('window-state').textContent=windowText(p)});
/* ---- Access settings: the owner's choices for new keys and apps, signatures, idle keys, new projects, skills, deploys, and who may send work to
   each computer (hubstore/policy.py, hubstore/inbox.py). Built here, under Your computers, so the page markup stays as it is. ---- */
const KEY_START=[['full','Full access (read, write, publish)'],['write','Read and write, no publishing'],['read','Read-only']];
const KEY_SCOPE=[['all','All projects'],['granted','Only projects granted to them']];
const DEPLOY_CHOICES=[['auto','At once'],['approve','After I approve each one'],['granted','At once from keys granted to the project, others after I approve']];
const ACCESS_CHOICES={new_keys:['Keys you create start with',KEY_START],new_keys_scope:['Projects new keys reach',KEY_SCOPE],
  connectors:['Newly approved apps start with',KEY_START],connectors_scope:['Projects new apps reach',KEY_SCOPE],
  connector_sending:['Apps may hand work to computers',[['allow','Yes'],['block','No']]],
  skill_publish:['Who publishes skills',[['anyone','Any key allowed to publish'],['first','Only the key that first published each skill'],['portal','Only this portal']]]};
// Deploy approval and the deploys waiting for it moved to Settings, Approvals in hub 1.43.0 (static/js/approvals.js); a page without that tab keeps them here.
const ACCESS_FLAGS={require_fingerprint:'Require device signatures: a key works only on the computer that first used it',
  protect_new_projects:'Protect new projects: only the key that created one, keys granted to it and this portal change it'};
function choiceSelect(options,value,onchange){
  const s=el('select',undefined,'sm');
  for(const [v,t] of options){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}
  s.onchange=run(async()=>{try{await onchange(s.value);value=s.value}catch(e){s.value=value;throw e}});   // 1.231.0: a refused choice goes back
  return s;
}
function accessPanel(){
  let p=$('access-panel');
  if(!p){
    p=el('article',undefined,'panel');p.id='access-panel';
    const home=$('security-access');   // Settings, Security (static/js/settings-page.js); a page without it keeps them on Connect devices
    if(home)home.append(p);else($('tokens').closest('.columns')||$('tokens').closest('article')).after(p);   // the animated and the classic portal
  }
  return p;
}
async function accessSettings(){
  const inbox=typeof approvalsBuild==='function';   // hub 1.43.0: deploys waiting for approval are in Settings, Approvals
  const [s,held,rules,computers,apps]=await Promise.all([api('access_settings'),inbox?[]:api('deploys_held'),api('inbox_list'),api('computers_list'),api('connectors_list')]);
  const box=accessPanel();
  box.replaceChildren(el('h2','Access settings'),el('p','Who may read, change and deploy your code, and who may send work to each computer. The defaults are how the hub always worked. Changing one asks you to confirm your sign-in.','muted small-note'));
  const save=async change=>{try{await api('access_settings_set',{settings:change})}finally{await accessSettings()}};
  const choices=inbox?ACCESS_CHOICES:{...ACCESS_CHOICES,deploys:['Saves reach home computers',DEPLOY_CHOICES]};
  for(const [key,[label,options]] of Object.entries(choices)){const row=el('label',label+' ');row.append(choiceSelect(options,s[key],v=>save({[key]:v})));box.append(row)}
  for(const [key,label] of Object.entries(ACCESS_FLAGS)){
    const input=document.createElement('input');input.type='checkbox';input.checked=!!s[key];input.disabled=s.forced.includes(key);
    input.onchange=run(()=>save({[key]:input.checked}));
    const row=el('label');row.append(input,' '+label+(input.disabled?' (set by the server)':''));box.append(row);
  }
  const idle=document.createElement('input');idle.type='number';idle.min='0';idle.max='3650';idle.value=String(s.idle_key_days);
  idle.onchange=run(()=>save({idle_key_days:Number(idle.value)||0}));
  const idleRow=el('label','Pause computer keys unused for this many days (0: never) ');idleRow.append(idle);box.append(idleRow);
  if(inbox){
    const p=el('p',undefined,'muted small-note');p.id='access-approvals-moved';
    const go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    p.append('Deploy approval, removals that need your yes, and everything waiting for it: ',go,'.');box.append(p);
  }else box.append(el('h3','Deploys waiting for approval'),heldDeploys(held));
  box.append(el('h3','Who may send work'),inboxRules(rules,computers,apps));
}
function heldDeploys(held){
  const list=el('div',undefined,'rows');
  for(const d of held){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
    info.append(el('strong',`${d.project_name} → ${d.target_label}`),el('small',[`revision ${d.revision}`,d.summary.slice(0,140),d.saved_by?'saved by '+d.saved_by:'',d.kind==='run'?'runs '+d.name:'',ago(d.created)].filter(Boolean).join(' · '),'muted'));
    const ok=el('button','Approve','sm'),no=el('button','Decline','danger-ghost sm');ok.type=no.type='button';
    ok.onclick=run(async()=>{if(!await askYesNo({title:'Approve this deploy?',text:`Let ${d.target_label} ${d.kind==='run'?'run '+d.name+' on':'pull'} revision ${d.revision} of ${d.project_name}? Its own after-pull steps run there.`,yes:'Approve deploy'}))return;await api('deploy_approve',{id:d.id,revision:d.revision});await accessSettings()});
    no.onclick=run(async()=>{if(!await askYesNo({title:'Decline this deploy?',text:`Revision ${d.revision} of ${d.project_name} is not sent to ${d.target_label}, and this cannot be taken back. A newer save asks again.`,yes:'Decline deploy',danger:true}))return;await api('deploy_reject',{id:d.id});await accessSettings()});
    actions.append(ok,no);row.append(info,actions);list.append(row);
  }
  if(!held.length)list.append(el('p','Nothing is waiting.','muted small-note'));
  return list;
}
function inboxRules(rules,computers,apps){
  const list=el('div',undefined,'rows'),byId=Object.fromEntries(rules.map(r=>[r.id,r]));
  const appIds=[...new Map(apps.map(a=>{const label=a.name.startsWith('Connector: ')?a.name:'Connector: '+a.name;return ['label:'+label.toLowerCase(),a.name]})).entries()];
  const receivers=[...computers.filter(pc=>pc.id).map(pc=>[pc.id,pc.name+' (computer)',true]),...appIds.map(([id,name])=>[id,name+' (app)',false])];
  for(const [id,name,computer] of receivers){
    const rule=byId[id]||{mode:'anyone',allowed:[]},row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
    const names=document.createElement('input');names.placeholder='Names or ids, comma separated';names.value=rule.allowed.join(', ');names.hidden=rule.mode!=='listed';
    const saveRule=async mode=>{try{await api('inbox_set',{id,mode,allowed:names.value.split(',').map(x=>x.trim()).filter(Boolean)})}finally{await accessSettings()}};
    names.onchange=run(()=>saveRule('listed'));
    info.append(el('strong',name));
    actions.append(choiceSelect([['anyone','Anyone may send'],['own',computer?'Only its own clients and this portal':'Only this portal'],['listed','This portal and the senders listed']],rule.mode,saveRule),names);
    row.append(info,actions);list.append(row);
  }
  if(!receivers.length)list.append(el('p','No computers or apps yet.','muted small-note'));
  return list;
}
