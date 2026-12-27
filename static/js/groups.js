/* Groups and one-click offboarding (hub 1.46.0; hubstore/groups.py, hubstore/offboard.py). On a hub for more than one person: under Settings,
   People, a Groups panel (make a group, put people in it, add it to projects with a role); in each project's Settings tab, Members, the groups
   added to it; on each person's row, Offboard (a preview of what goes, then one confirm). A group your identity provider sends (provisioning,
   static/js/scim.js) keeps its name and members from there; which projects it reaches is chosen here. Loaded from people.js like sso.js;
   people.js calls groupsRender, groupsProjectRender and groupsOffboard. Every top-level name here starts with groups. Names are people's own
   text, shown only as text. */
let groupsSeq=0;
function groupsWhen(t){return t?fmtDate(t):''}   // hub 1.217.0: static/js/display.js
function groupsSelect(opts,value,label){
  const s=document.createElement('select');if(label)s.setAttribute('aria-label',label);
  for(const [val,text] of opts){const o=el('option',text);o.value=val;s.append(o)}
  if(value!==undefined)s.value=value;return s;
}

/* ---- Settings, People: Groups ---- */
function groupsRow(g,people,projects,pane){
  const box=el('div',undefined,'token-row groups-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',g.name),' ',pill(g.members.length+(g.members.length===1?' person':' people'),'neutral'));
  if(g.provisioned)head.append(' ',pill('from your identity provider','neutral'));
  info.append(head);
  const reach=g.projects.length?g.projects.map(p=>p.name+' ('+p.role+')').join(', '):'no projects yet';
  info.append(el('small','Projects: '+reach+' · id '+g.id,'muted'));
  if(g.note)info.append(el('small',g.note,'note'));
  const names=g.members.map(m=>m.name+(m.source==='rules'?' (sign-in rules)':'')+(m.disabled?' (disabled)':''));
  info.append(el('small',names.length?'Members: '+names.join(', '):'Nobody in it yet.','muted'));
  const acts=el('span',undefined,'row-actions row-settings');
  // people: add and take out (a group made here; a provisioned group's members come from the provider)
  if(!g.provisioned){
    const inside=new Set(g.members.map(m=>m.user)),free=people.filter(u=>!inside.has(u.id)&&!u.disabled);
    if(free.length){
      const who=groupsSelect([['','Add a person…'],...free.map(u=>[u.id,u.name])],'','Add a person to '+g.name);
      choiceAsk(who,{ask:to=>g.projects.length?{title:`Add ${free.find(u=>u.id===to)?.name||'this person'} to ${g.name}?`,text:'They get what the group gives at once: '+g.projects.map(p=>p.name+' ('+p.role+')').join(', ')+', never more than their own role on the hub.',yes:'Add to group'}:null,
        save:async to=>{await api('group_member_set',{id:g.id,user:to});notice('Added to '+g.name+'.');return ()=>groupsRender(pane)}});
      acts.append(who);
    }
    if(g.members.length){
      const out=groupsSelect([['','Take out…'],...g.members.map(m=>[m.user,m.name])],'','Take a person out of '+g.name);
      const them=id=>g.members.find(x=>x.user===id);
      choiceAsk(out,{ask:to=>({title:`Take ${them(to).name} out of ${g.name}?`,text:'They lose what the group gave them in its projects; their own memberships stay.',yes:'Take them out',danger:true}),
        save:async to=>{const m=them(to);await api('group_member_set',{id:g.id,user:m.user,member:false});notice(m.name+' is out of '+g.name+'.');return async()=>{await groupsRender(pane);peopleRefreshWork()}}});
      acts.append(out);
    }
  }
  // projects: add with a role, or take off
  const there=new Set(g.projects.map(p=>p.project)),free=projects.filter(p=>!there.has(p.id));
  if(free.length){
    const proj=groupsSelect([['','Add to a project…'],...free.map(p=>[p.id,p.name||p.id])],'','Add '+g.name+' to a project');
    const role=groupsSelect(peopleRolesShort,'member','Role of '+g.name+' there');
    choiceAsk(proj,{ask:to=>({title:`Add ${g.name} to ${free.find(p=>p.id===to)?.name||'this project'} as ${role.value}?`,text:(g.members.length?`Its ${g.members.length===1?'one person gets':g.members.length+' people get'} that role there at once`:'Everyone put in it later gets that role there')+', never more than their own role on the hub. To give another role, pick it first in the menu beside this one.',yes:'Add as '+role.value}),
      save:async to=>{await api('group_project_set',{id:g.id,project_id:to,role:role.value});notice(`${g.name} is now a ${role.value} there.`);return ()=>groupsRender(pane)}});
    acts.append(proj,role);
  }
  for(const p of g.projects){
    const b=el('button','Off '+p.name,'sm danger-ghost');b.type='button';b.title='Take '+g.name+' off '+p.name;
    b.onclick=busyHandler(b,async()=>{if(!await askYesNo({title:`Take ${g.name} off ${p.name}?`,text:'Its members lose what the group gave them there.',yes:'Take it off',danger:true}))return;
      await api('group_project_set',{id:g.id,project_id:p.project,role:''});notice('Taken off.');await groupsRender(pane);peopleRefreshWork()});
    acts.append(b);
  }
  if(!g.provisioned){
    const ren=el('button','Rename','sm');ren.type='button';
    ren.onclick=busyHandler(ren,async()=>{const n=await askText({title:'Rename the group',label:'New name for '+g.name,value:g.name,required:true,yes:'Rename'});if(!n||n.trim()===g.name)return;await api('group_set',{id:g.id,name:n.trim()});notice('Renamed.');await groupsRender(pane)});
    const rm=el('button','Remove group','sm danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove the group ${g.name}?`,text:'Its members lose what it gave them (their own memberships stay). A sign-in rule naming it stops adding people.',yes:'Remove group',danger:true}))return;
      const r=await api('group_remove',{id:g.id});notice(`${g.name} removed${r.lost?': '+r.lost+(r.lost===1?' person':' people')+' lost access':''}.`);await groupsRender(pane);peopleRefreshWork()});
    acts.append(ren,rm);
  }
  box.append(icon('user','row-ico'),info,acts);
  return box;
}
async function groupsRender(pane){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++groupsSeq;
  const [r,people,projects]=await Promise.all([api('groups_list').catch(()=>null),typeof peopleList==='function'?peopleList(false):null,api('list_projects').catch(()=>[])]);
  if(seq!==groupsSeq)return;
  let p=$('groups-panel');
  if(!r||r.mode!=='multi'){if(p)p.remove();return}
  if(!p){
    p=el('article',undefined,'panel');p.id='groups-panel';
    const form=el('form');form.id='groups-add-form';
    const name=document.createElement('input');name.id='groups-add-name';name.required=true;name.maxLength=80;name.autocomplete='off';name.placeholder='Design';
    const note=document.createElement('input');note.id='groups-add-note';note.maxLength=300;note.autocomplete='off';note.placeholder='Optional';
    const add=el('button','Make group','primary');add.type='submit';
    const pair=el('div',undefined,'field-pair');pair.append(peopleField('Group name',name),peopleField('Note',note));
    form.append(pair,add);
    form.onsubmit=busyHandler(add,async()=>{const g=await api('group_add',{name:name.value.trim(),note:note.value.trim()});name.value='';note.value='';notice(`Made ${g.name}. Add people to it, then add it to projects.`);await groupsRender(pane)});
    const list=el('div',undefined,'rows');list.id='groups-list';
    p.append(el('h3','Groups'),el('p','Put people in a group and add the group to projects with a role: everyone in it gets that role there (the better of it and their own membership, never more than their role on the hub). A team sign-in rule like "design = group g_…" fills a group made here when people sign in; groups your identity provider sends (Provisioning, below) keep their members from there.','muted small-note'),form,list);
  }
  pane.append(p);
  const list=$('groups-list'),all=((people&&people.people)||[]),projs=(Array.isArray(projects)?projects:[]).filter(x=>!x.archived);
  const rows=r.groups.map(g=>groupsRow(g,all,projs,pane));
  if(!rows.length)rows.push(el('p','No groups yet.','muted small-note'));
  list.replaceChildren(...rows);
  fold(list,{keep:6,noun:'groups',key:'groups-list'});
}

/* ---- A project's Members: the groups added to it ---- */
function groupsProjectRender(r,project){
  const panel=$('project-members-panel');if(!panel)return;
  let box=$('project-groups');
  if(!r||!Array.isArray(r.groups)||(!r.groups.length&&!(r.all_groups||[]).length)){if(box)box.remove();return}
  if(!box){box=el('div');box.id='project-groups';const form=$('project-members-form');if(form)form.after(box);else panel.append(box)}
  const kids=[el('h4','Groups'),el('p','Everyone in a group added here gets its role in this project.','muted small-note')];
  for(const g of r.groups){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',g.name),' ',pill(g.members+(g.members===1?' person':' people'),'neutral'));
    if(g.source==='scim')head.append(' ',pill('identity provider','neutral'));
    info.append(head);
    const role=groupsSelect(peopleRolesShort,g.role,'Role of '+g.name+' in this project');
    choiceAsk(role,{ask:(to,was)=>({title:`Make ${g.name} a ${to} in this project?`,text:`Its ${g.members===1?'one person goes':g.members+' people go'} from ${was} to ${to} here at once: they can then ${peopleRoleMeans[to]||to}, never more than their own role on the hub.`,yes:'Make it a '+to,no:'Keep '+was}),
      save:async to=>{await api('group_project_set',{id:g.id,project_id:project,role:to});notice(`${g.name} is now a ${to} here.`);return async()=>{await peopleMembersRender();peopleRefreshWork()}}});
    const rm=el('button','Remove','sm danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Take ${g.name} off this project?`,text:'Its members lose what the group gave them here.',yes:'Take it off',danger:true}))return;await api('group_project_set',{id:g.id,project_id:project,role:''});notice('Taken off.');await peopleMembersRender();peopleRefreshWork()});
    const acts=el('span',undefined,'row-actions');acts.append(role,rm);
    row.append(icon('user','row-ico'),info,acts);kids.push(row);
  }
  const there=new Set(r.groups.map(g=>g.id)),free=(r.all_groups||[]).filter(g=>!there.has(g.id));
  if(free.length){
    const f=el('form'),who=groupsSelect(free.map(g=>[g.id,g.name]),undefined,'Group'),role=groupsSelect(peopleRoles,'member','Role in this project');
    const go=el('button','Add group');go.type='submit';
    const pair=el('div',undefined,'field-pair');pair.append(peopleField('Group',who),peopleField('Role in this project',role));f.append(pair,go);
    f.onsubmit=busyHandler(go,async()=>{await api('group_project_set',{id:who.value,project_id:project,role:role.value});notice('Group added to this project.');await peopleMembersRender()});
    kids.push(f);
  }
  box.replaceChildren(...kids);
}

/* ---- Offboarding a person ---- */
function groupsPlanText(name,pv){
  const p=pv.plan,lines=[];
  const keys=[...p.computers,...(p.apps||[])];
  if(keys.length)lines.push(`Revoke ${keys.length} key${keys.length===1?'':'s'} (computers and apps): ${keys.join(', ')}`);
  if(p.portal_key)lines.push('Sign out every browser of theirs (team sign-in)');
  if(p.sessions)lines.push(`End ${p.sessions} sign-in session${p.sessions===1?'':'s'}`);
  if(p.invites)lines.push('Drop their sign-in invite');
  if(p.passkeys||p.links)lines.push('Forget '+[p.passkeys?`their ${p.passkeys===1?'passkey':p.passkeys+' passkeys'}`:'',p.links?'their open invite link':''].filter(Boolean).join(' and '));
  if(p.app_approvals||p.computer_signins)lines.push('Turn down app and computer sign-ins still waiting');
  if(p.handoffs||p.quick_tasks)lines.push(`Withdraw ${p.handoffs+p.quick_tasks} waiting handoff${p.handoffs+p.quick_tasks===1?'':'s'} and quick task${p.handoffs+p.quick_tasks===1?'':'s'}`);
  if(p.admin_role)lines.push('Take away their hub admin role');
  if(!lines.length)lines.push('Disable them (they hold no keys or sessions now)');
  return '- Disable them\n- '+lines.join('\n- ')+'\n\nKept: their projects, saves, memories and memberships.'+(pv.warnings.length?'\n\n'+pv.warnings.join('\n'):'');
}
async function groupsOffboard(u,pane){
  const pv=await api('person_offboard',{id:u.id});
  if(pv.blocked){notice(pv.warnings.join(' ')||`${u.name} cannot be offboarded now.`,true);return}
  if(!await askYesNo({title:`Offboard ${u.name}?`,text:groupsPlanText(u.name,pv),yes:'Offboard',danger:true}))return;   // hub 1.226.0: the heading asks, the plan is the text
  const r=await api('person_offboard',{id:u.id,confirm:true});
  if(typeof peopleForget==='function')peopleForget();
  notice(`${u.name} is offboarded: ${r.revoked} key${r.revoked===1?'':'s'} revoked${r.cancelled?', '+r.cancelled+' waiting task'+(r.cancelled===1?'':'s')+' withdrawn':''}. Their work is kept.`);
  if(typeof peopleLoad==='function')await peopleLoad(pane,true);
  peopleRefreshWork();
}
