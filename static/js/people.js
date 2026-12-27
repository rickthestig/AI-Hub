/* People (hub 1.32.0, docs/design-teamwork.md subtask 4): on a hub for more than one person, the owner adds people with a role (Settings,
   People), makes keys for them (a person picker on device sign-in approval and on the key ZIP form), and says which projects each may use
   (a Members panel in each project's Settings tab). On a one-person hub none of this shows. Loaded from files.js (the pages only gained the
   user icon); files.js calls peopleMembersRender each time a project's files are drawn, and settings-page.js calls peopleLoad for the People tab.
   Every top-level name here starts with people. Names and notes are the owner's text, shown only as text. */
let peopleSeq=0,peopleMembersSeq=0,peopleCache=null;
const peopleRoles=[['maintainer','Maintainer: changes their projects, manages their members'],['member','Member: reads and changes their projects'],['viewer','Viewer: reads their projects only']];
const peopleRolesShort=[['maintainer','Maintainer'],['member','Member'],['viewer','Viewer']];   // on a row, where the long names crowd a phone
function peopleSelect(id,opts,value){
  const s=document.createElement('select');if(id)s.id=id;
  for(const [val,text] of opts){const o=el('option',text);o.value=val;s.append(o)}
  if(value!==undefined)s.value=value;
  return s;
}
// The question before a role changes, up or down (hub 1.231.0): who, where, from what to what, and what that means.
const peopleRoleMeans={maintainer:'change the project and manage who is in it',member:'read and change the project',viewer:'only read the project'};
function peopleRoleAsk(who,where,to,was,more){
  const up=['viewer','member','maintainer'].indexOf(to)>['viewer','member','maintainer'].indexOf(was);
  return {title:`Make ${who} a ${to} ${where}?`,text:`${who} ${up?'gets more':'loses some'} access: from ${was} to ${to}. As a ${to}, they can ${peopleRoleMeans[to]||to}.${more?' '+more:''} It takes effect at once.`,yes:'Make them a '+to,no:'Keep '+was};
}
function peopleField(label,input){const l=el('label',label);l.append(input);return l}
// The hub mode and the people on it, read once a minute at most (the pickers ask often).
async function peopleList(fresh){
  if(!fresh&&peopleCache&&Date.now()-peopleCache.at<60000)return peopleCache.r;
  const r=await api('people_list').catch(()=>null);   // a hub before 1.32.0 has no people
  peopleCache={at:Date.now(),r};
  return r;
}
function peopleForget(){peopleCache=null}   // the hub mode or the people changed: the pickers read them again
// Team sign-in (hub 1.44.0), hub admins and break-glass (hub 1.45.0), and groups/offboarding/provisioning (hub 1.46.0),
// loaded from here so the portal pages need no change (skipped when static/bundle-core.js already carries them).
if(!window.__AIHUB_BUNDLED){
{const s=document.createElement('script');s.src=new URL('sso.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
{const s=document.createElement('script');s.src=new URL('admins.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
for(const f of ['groups.js','scim.js','invites.js']){const s=document.createElement('script');s.src=new URL(f,document.currentScript.src).href;s.async=false;document.head.append(s)}
}
function peopleRefreshWork(){if(typeof locksRender==='function')locksRender();if(typeof scratchRender==='function')scratchRender()}   // a member change can end their locks and intents (hub 1.32.1)

/* ---- Settings, People ---- */
function peopleBuild(pane){
  if($('settings-people'))return;
  const p=el('article',undefined,'panel');p.id='settings-people';
  p.append(el('h3','People'),el('p','Everyone besides you who works on this hub. A person\'s role here is the most they may do in any project; each project\'s Settings tab, Members, says which projects they use and with which role. People work through keys you make for them (Connections, Add a computer, which asks whose key it is), or sign in themselves and make their own: with a passkey from a link you send them (Invite links, below), or through your company\'s sign-in provider (Team sign-in).','muted small-note'));
  const form=el('form');form.id='people-add-form';
  const name=document.createElement('input');name.id='people-add-name';name.required=true;name.maxLength=80;name.autocomplete='off';name.placeholder='Sam Rivera';
  const note=document.createElement('input');note.id='people-add-note';note.maxLength=300;note.autocomplete='off';note.placeholder='Optional';
  const role=peopleSelect('people-add-role',peopleRoles,'member');
  const add=el('button','Add person','primary');add.type='submit';
  const pair=el('div',undefined,'field-pair');pair.append(peopleField('Name',name),peopleField('Role on this hub',role));
  form.append(pair,peopleField('Note',note),add);
  form.onsubmit=busyHandler(add,async()=>{
    const r=await api('person_add',{name:name.value.trim(),role:role.value,note:note.value.trim()});
    name.value='';note.value='';role.value='member';
    peopleForget();
    notice(`Added ${r.name}. Next: make a key for them (Connections, Add a computer) and add them to projects (each project's Settings tab, Members).`);
    await peopleLoad(pane,true);
  });
  const list=el('div',undefined,'rows');list.id='people-list';
  p.append(form,list);
  pane.replaceChildren(p);
}
function peopleRow(u,pane){
  const row=el('div',undefined,'token-row people-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',u.name),' ',pill(u.role,'neutral'));
  if(u.offboarded)head.append(' ',pill('offboarded','warn'));else if(u.disabled)head.append(' ',pill('disabled','warn'));
  if(u.provisioned)head.append(' ',pill('from your identity provider','neutral'));
  const projects=u.projects.length?u.projects.map(m=>m.name+' ('+m.effective+(m.effective!==m.role?', set to '+m.role:'')+((m.via||[]).length?', through '+m.via.join(', '):'')+')').join(', '):'no projects yet';
  const bits=[u.keys.length?u.keys.length+' key'+(u.keys.length===1?'':'s'):'no keys yet','projects: '+projects];
  if((u.groups||[]).length)bits.push('groups: '+u.groups.map(g=>g.name).join(', '));
  info.append(head,el('small',bits.join(' · '),'muted'));
  if(u.offboarded)info.append(el('small','Offboarded '+new Date(u.offboarded.at*1000).toLocaleString()+' by '+u.offboarded.by+'. Enable them to give their projects back; they need new keys or a new sign-in.','muted'));
  if(u.note)info.append(el('small',u.note,'note'));
  const actions=el('span',undefined,'row-actions'),more=el('span',undefined,'row-actions row-settings');
  const role=peopleSelect('',peopleRolesShort,u.role);role.setAttribute('aria-label','Role of '+u.name);
  choiceAsk(role,{ask:(to,was)=>({...peopleRoleAsk(u.name,'on this hub',to,was,'This is the most they may do in any project, whatever their role there.')}),
    save:async to=>{await api('person_set',{id:u.id,role:to});notice(`${u.name} is now a ${to} on this hub.`);await peopleLoad(pane,true)}});
  const off=el('button',u.disabled?'Enable':'Disable','sm'+(u.disabled?'':' danger-ghost'));off.type='button';
  off.onclick=busyHandler(off,async()=>{
    if(!u.disabled&&!await askYesNo({title:`Disable ${u.name}?`,text:`Their ${u.keys.length} key${u.keys.length===1?'':'s'} stop working at once, and their locks and intents end. Their projects and keys are kept, so you can enable them again.`,yes:'Disable person',danger:true}))return;
    await api('person_set',{id:u.id,disabled:!u.disabled});peopleForget();
    notice(u.disabled?`${u.name} can work again.`:`${u.name} is disabled.`);await peopleLoad(pane,true);
  });
  actions.append(role,off);
  if(!u.offboarded&&typeof groupsOffboard==='function'){   // one-click offboarding (static/js/groups.js, hub 1.46.0)
    const ob=el('button','Offboard','sm danger-ghost');ob.type='button';ob.title='Disable '+u.name+' and revoke every key, app and session at once; their work is kept';
    ob.onclick=busyHandler(ob,()=>groupsOffboard(u,pane));actions.append(ob);
  }
  if(!u.offboarded&&u.keys.length&&typeof keyHygienePersonButton==='function')more.append(keyHygienePersonButton(u,()=>peopleLoad(pane,true)));   // 1.51.0 (static/js/key-hygiene.js)
  for(const k of u.keys){
    const b=el('button','Revoke '+k.label,'sm danger-ghost');b.type='button';
    b.title=(k.read_only?'Read-only key · ':'')+(k.last_seen?'seen '+ago(k.last_seen):'never seen');
    b.onclick=busyHandler(b,async()=>{if(!await askYesNo({title:`Revoke ${u.name}'s key ${k.label}?`,text:'It stops working at once, its locks and intents end, and it cannot be turned back on.',yes:'Revoke key',danger:true}))return;await api('tokens_revoke',{id:k.id});notice('Key revoked.');await peopleLoad(pane,true)});
    more.append(b);
  }
  row.append(icon('user','row-ico'),info,actions);
  if(u.keys.length)row.append(more);
  return row;
}
async function peopleLoad(pane,fresh){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++peopleSeq,r=await peopleList(fresh!==false);
  if(seq!==peopleSeq)return;
  if(!r||r.mode!=='multi'){
    const go=el('button','Settings, Teamwork','link-button');go.type='button';go.dataset.settingsLink='teamwork';
    const p=el('p','','muted small-note');p.append('This is a one-person hub. To add people, switch the hub mode in ',go,'.');
    pane.replaceChildren(p);return;
  }
  peopleBuild(pane);
  const list=$('people-list'),rows=r.people.map(u=>peopleRow(u,pane));
  if(!rows.length)rows.push(el('p','Nobody else yet. Add a person above.','muted small-note'));
  list.replaceChildren(...rows);
  fold(list,{keep:8,noun:'people',key:'people-list'});
  if(typeof invitesRender==='function')await invitesRender(pane);   // Invite links (static/js/invites.js, hub 1.332.0)
  if(typeof groupsRender==='function')await groupsRender(pane);   // Groups (static/js/groups.js, hub 1.46.0)
  if(typeof ssoRender==='function')await ssoRender(pane);   // Team sign-in (static/js/sso.js, hub 1.44.0)
  if(typeof scimRender==='function')await scimRender(pane);   // Provisioning (static/js/scim.js, hub 1.46.0)
  if(typeof adminsRender==='function')await adminsRender(pane);   // Admins and Break-glass (static/js/admins.js, hub 1.45.0)
}

/* ---- A project's Members (its Settings tab) ---- */
function peopleMembersPanel(){
  let p=$('project-members-panel');if(p)return p;
  const home=$('pane-settings');if(!home)return null;
  p=el('article',undefined,'panel');p.id='project-members-panel';p.hidden=true;
  const note=el('p','','muted small-note');
  const go=el('button','Settings, People','link-button');go.type='button';go.dataset.settingsLink='people';
  note.append('Who besides you may use this project, and with which role. A project with no members is yours alone. Nobody gets more here than their role on the hub (',go,').');
  const list=el('div',undefined,'rows');list.id='project-members-list';
  const form=el('form');form.id='project-members-form';
  const who=peopleSelect('project-members-who',[]),role=peopleSelect('project-members-role',peopleRoles,'member');
  const add=el('button','Add to this project');add.type='submit';
  const pair=el('div',undefined,'field-pair');pair.append(peopleField('Person',who),peopleField('Role in this project',role));
  form.append(pair,add);
  form.onsubmit=busyHandler(add,async()=>{
    if(!who.value||!current)return;
    const id=current.id,name=current.name;
    await api('project_member_set',{project_id:id,user:who.value,role:role.value});
    notice(current&&current.id===id?'Added to this project.':`Added to "${name}".`);await peopleMembersRender();
  });
  p.append(el('h3','Members'),note,list,form);
  const after=$('project-access-panel');if(after)after.after(p);else{const danger=$('project-danger');if(danger)danger.before(p);else home.append(p)}
  return p;
}
function peopleMemberRow(m,project){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',m.name),' ',pill(m.effective,'neutral'));
  if(m.disabled)head.append(' ',pill('disabled','warn'));
  info.append(head);
  const via=m.via||[],direct=m.direct===undefined?m.role:m.direct;   // hub 1.46.0: a role may come through groups
  if(via.length)info.append(el('small',(direct?'Also':'Only')+' through the group'+(via.length===1?' ':'s ')+via.join(', ')+(direct?'':': change it under Groups below or in Settings, People.'),'muted'));
  if(m.effective!==m.role)info.append(el('small',`Set to ${m.role} here, but a ${m.effective} on the hub, so a ${m.effective}.`,'muted'));
  row.append(icon('user','row-ico'),info);
  if(!direct)return row;   // nothing of their own to change here
  const role=peopleSelect('',peopleRolesShort,direct);role.setAttribute('aria-label','Role of '+m.name+' in this project');
  choiceAsk(role,{ask:(to,was)=>peopleRoleAsk(m.name,'in this project',to,was),save:async to=>{await api('project_member_set',{project_id:project,user:m.user,role:to});notice(`${m.name} is now a ${to} here.`);return async()=>{await peopleMembersRender();peopleRefreshWork()}}});
  const rm=el('button','Remove','sm danger-ghost');rm.type='button';
  rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove ${m.name} from this project?`,text:'Their keys stop reaching it at once, and their locks and intents here end.',yes:'Remove person',danger:true}))return;await api('project_member_set',{project_id:project,user:m.user,role:''});notice('Removed.');await peopleMembersRender();peopleRefreshWork()});
  const actions=el('span',undefined,'row-actions');actions.append(role,rm);
  row.append(actions);
  return row;
}
async function peopleMembersRender(){
  if(typeof current==='undefined'||!current)return;
  const id=current.id,seq=++peopleMembersSeq,panel=peopleMembersPanel();if(!panel)return;
  const r=await api('project_members',{project_id:id}).catch(()=>null);   // a hub before 1.32.0 has no members
  if(seq!==peopleMembersSeq||!current||current.id!==id)return;
  panel.hidden=!r||r.mode!=='multi';if(panel.hidden)return;
  const list=$('project-members-list'),rows=r.members.map(m=>peopleMemberRow(m,id));
  if(!rows.length&&!(r.groups||[]).length)rows.push(el('p','No members: this project is yours alone.','muted small-note'));
  list.replaceChildren(...rows);
  if(typeof groupsProjectRender==='function')groupsProjectRender(r,id);   // the groups added to it (static/js/groups.js, hub 1.46.0)
  const taken=new Set(r.members.filter(m=>m.direct===undefined||m.direct).map(m=>m.user)),free=r.people.filter(u=>!taken.has(u.id));
  $('project-members-who').replaceChildren(...free.map(u=>new Option(u.name+' ('+u.role+' on the hub)',u.id)));
  $('project-members-form').hidden=!free.length;
}

/* ---- Whose key: device sign-in approval and the key ZIP form ---- */
// A select of the owner and every enabled person, shown only on a multi-user hub; its value goes to the hub as `user` ('' is the owner).
function peoplePicker(id){
  const label=el('label','Whose key'),pick=peopleSelect(id,[['','Mine (the owner)']]);
  label.append(pick);label.hidden=true;
  peoplePickerFill(label);
  return label;
}
async function peoplePickerFill(label){
  const pick=label.querySelector('select'),keep=pick.value,r=await peopleList(false);
  const people=r&&r.mode==='multi'?r.people.filter(u=>!u.disabled):[];
  pick.replaceChildren(new Option('Mine (the owner)',''),...people.map(u=>new Option(u.name+' ('+u.role+')',u.id)));
  pick.value=[...pick.options].some(o=>o.value===keep)?keep:'';
  label.hidden=!people.length;
}
function peopleKeyForm(){
  const form=$('token-form');if(!form||$('device-person'))return;
  const label=peoplePicker('device-person');
  form.insertBefore(label,form.querySelector('button'));
  form.addEventListener('focusin',()=>peoplePickerFill(label));   // the hub mode may have changed since the page loaded
}
peopleKeyForm();
peopleMembersRender();   // a project opened before this script loaded
