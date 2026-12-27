/* More than one hub admin (hub 1.45.0, hubstore/admins.py). On a hub for more than one person: who this portal session is (the hub's own
   account, perhaps signed in with the break-glass code, or a hub admin signed in with team sign-in), a bar that says so, the break-glass banner
   until an owner acknowledges a use, and the sections a narrower admin cannot use hidden (the hub refuses those calls anyway). Under
   Settings, People: Admins (owners give, change and take away roles) and Break-glass (seal a one-time code, shown once, whole or in two parts).
   Loaded from people.js like sso.js; people.js calls adminsRender after ssoRender. On a one-person hub nothing here shows. Every top-level
   name here starts with admins. Names are people's own text, shown only as text. */
var adminsWho=null,adminsSeq=0;
const adminsRoles=[['owner','Co-owner'],['security','Security admin'],['people','People admin'],['auditor','Auditor']];
// What a narrower admin sees: Settings tabs and sidebar sections. Their projects come through their own key, as any person's do.
const adminsTabs={security:['general','account','security','approvals','people','data','usage','integrations','plugins'],people:['general','account','people','integrations'],auditor:['general','account','security','approvals','people','data','usage','integrations','plugins']};   // data: hub 1.55.0 (security admins place holds and export; auditors read); integrations: hub 1.59.0 (every admin links their own chat account; security admins and auditors read the settings); usage: hub 1.74.0 (the usage alerts, budgets and flags they read on Status before); plugins: hub 1.100.0 (security admins turn plugins off, auditors read)
// demo (hub 1.125.0): a visitor to the try-it demo hub sees the work, not the hub's settings or connections
const adminsNav={demo:['projects-tab','board-tab','skills-tab','memories-tab','status-tab'],security:['projects-tab','status-tab','settings-tab'],people:['projects-tab','settings-tab'],auditor:['projects-tab','status-tab','settings-tab']};

async function adminsStart(fresh){
  const w=await (typeof portalWho==='function'?portalWho(fresh):api('portal_whoami').catch(()=>null));   // a hub before 1.45.0: nothing to do
  if(!w)return;
  adminsWho=w;adminsBar();adminsApply();
}
function adminsIsOwner(){return !adminsWho||adminsWho.role==='owner'}
function adminsApply(){
  const w=adminsWho;if(!w||w.hub_account)return;
  for(const id of ['signin-link','settings-signin']){const n=$(id);if(n)n.hidden=true}   // the hub account's own passkeys and password are not an admin's
  if(w.role==='owner')return;
  for(const id of ['alerts-link','look-toggle','identity-toggle','settings-identity-change']){const n=$(id);if(n)n.hidden=true}
  const gc=$('gc-preview');if(gc){gc.hidden=true;const p=gc.closest('.panel');if(p)p.hidden=true}
  const keep=adminsNav[w.role]||[];
  for(const id of ['projects-tab','connections-tab','board-tab','talk-tab','skills-tab','memories-tab','status-tab','settings-tab']){const b=$(id);if(b&&!keep.includes(id))b.hidden=true}
  if(typeof moveNavIndicator==='function')moveNavIndicator();   // 1.329.0: fewer entries above it: the highlight stood below the menu as an empty box
  if(typeof settingsTabs!=='undefined'&&settingsTabs&&typeof SETTINGS_TABS!=='undefined'){
    const tabs=adminsTabs[w.role]||['general'];
    for(const [k] of SETTINGS_TABS)if(!tabs.includes(k))settingsTabs.show(k,false);
  }
}
function adminsWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
async function adminsSignOut(){
  const r=await fetch('oauth/portal/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const d=await r.json().catch(()=>({}));location.assign(d.redirect||'oauth/portal');
}
function adminsBar(){
  const w=adminsWho;if(!w)return;
  let bar=$('admins-bar');
  if(!w.break_glass&&w.hub_account&&!w.banner){if(bar)bar.remove();return}
  if(!bar){bar=el('div');bar.id='admins-bar';bar.setAttribute('role','region');bar.setAttribute('aria-label','Who is signed in');($('main')||document.body).prepend(bar)}
  const rows=[];
  if(w.break_glass){
    const b=el('div',undefined,'banner banner-warn admins-row'),t=el('span');
    t.append(el('strong','Break-glass account. '),'You are the hub\'s own account for up to an hour. Add a new passkey or password now, then sign in with it.');
    const go=el('a','Sign-in and passkeys','button sm');go.href='#settings/account/signin';
    b.append(t,go);rows.push(b);
  }else if(w.demo){   /* 1.125.0: the try-it demo hub (hubstore/demo.py): no sign-in, a notice that it is shared and resets every night */
    const b=el('div',undefined,'banner banner-warn admins-row'),t=el('span');b.setAttribute('role','note');
    const at=w.next_reset?new Date(w.next_reset*1000).toLocaleString([], {weekday:'short',hour:'numeric',minute:'2-digit'}):'';
    t.append(el('strong','Demo hub. '),(w.notice||'Anyone can see and change what is here, and it goes back to its starting state every night. Do not put anything private in it.')+(at?' Next reset: '+at+'.':''));
    b.append(t);rows.push(b);
  }else if(!w.hub_account){
    const b=el('div',undefined,'banner banner-info admins-row'),t=el('span');
    t.append('Signed in as ',el('strong',w.name),' · '+w.label+(w.role==='owner'?'':' (some sections are hidden: they belong to an owner)'));
    const me=el('a','Your page','button sm ghost');me.href='me';
    const out=el('button','Sign out','sm ghost');out.type='button';out.onclick=run(adminsSignOut);
    const acts=el('span',undefined,'admins-acts');acts.append(me,out);b.append(t,acts);rows.push(b);
  }
  if(w.banner){
    const b=el('div',undefined,'banner banner-warn admins-row'),t=el('span');b.setAttribute('role','alert');
    t.append(el('strong','The break-glass account was used. '),'On '+adminsWhen(w.banner.used_at)+(w.banner.used_from?' from '+w.banner.used_from:'')+'. Check what it did in the audit trail (Settings, Security).'+(adminsIsOwner()?'':' An owner acknowledges it.'));
    const acts=el('span',undefined,'admins-acts');
    if(typeof openHubSettings==='function'){const look=el('button','Audit trail','sm ghost');look.type='button';look.onclick=()=>openHubSettings('security');acts.append(look)}
    if(adminsIsOwner()&&!w.break_glass){
      const ack=el('button','Acknowledge','sm');ack.type='button';
      ack.onclick=busyHandler(ack,async()=>{if(!await askYesNo({title:'Acknowledge the break-glass use?',text:'Do this after checking the audit trail. Then seal a new code (Settings, People, Break-glass).',yes:'Acknowledge'}))return;
        await api('break_glass_ack');notice('Acknowledged. Seal a new break-glass code next.');await adminsStart(true);adminsRenderAgain()});
      acts.append(ack);
    }
    b.append(t,acts);rows.push(b);
  }
  bar.replaceChildren(...rows);
}
function adminsRenderAgain(){const pane=$('settings-pane-people');if(pane&&$('admins-panel'))adminsRender(pane)}

/* ---- Settings, People: Admins and Break-glass ---- */
function adminsSelect(opts,value,label){
  const s=document.createElement('select');if(label)s.setAttribute('aria-label',label);
  for(const [val,text] of opts){const o=el('option',text);o.value=val;s.append(o)}
  if(value!==undefined)s.value=value;return s;
}
// admin_role_set asks again before the last co-owner who can sign in loses the role: say what happens and send confirm.
async function adminsSetRole(user,role,name){
  try{await api('admin_role_set',{user,role})}
  catch(e){
    if(!/confirm true/.test(e.message))throw e;
    if(!await askYesNo({title:`Change ${name}'s admin role?`,text:e.message.replace(/ Send confirm true to go ahead\.?$/,'').replace(/[.\s]*$/,'.'),yes:'Change role',danger:true}))return false;
    await api('admin_role_set',{user,role,confirm:true});
  }
  notice(role?`${name} is now a ${(adminsRoles.find(r=>r[0]===role)||[0,role])[1].toLowerCase()}. Every alert destination was told.`:`${name} is no longer a hub admin. Every alert destination was told.`);
  return true;
}
function adminsRow(a,owner,pane){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',a.name),' ',pill(a.label,'neutral'));
  if(a.disabled)head.append(' ',pill('disabled','warn'));
  else if(!a.can_sign_in)head.append(' ',pill('cannot sign in','warn'));
  info.append(head,el('small',(a.source==='rules'?'from the sign-in groups ('+a.provider+')':'given by '+(a.granted_by||'an owner'))+' · since '+adminsWhen(a.since),'muted'));
  row.append(icon('user','row-ico'),info);
  const self=adminsWho&&!adminsWho.hub_account&&adminsWho.user===a.user;
  if(owner&&!self){
    const acts=el('span',undefined,'row-actions');
    const s=adminsSelect([['','Not an admin'],...adminsRoles],a.role,'Admin role of '+a.name);
    s.onchange=run(async()=>{const done=await adminsSetRole(a.user,s.value,a.name);if(done===false)s.value=a.role;await adminsRender(pane)});
    acts.append(s);row.append(acts);
  }
  return row;
}
async function adminsRender(pane){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++adminsSeq;
  const [a,people]=await Promise.all([api('admins_list').catch(()=>null),typeof peopleList==='function'?peopleList(true):null]);
  if(seq!==adminsSeq)return;
  let p=$('admins-panel'),g=$('admins-glass');
  if(!a||a.mode!=='multi'){if(p)p.remove();if(g)g.remove();return}
  const owner=adminsIsOwner();
  if(!p){p=el('article',undefined,'panel');p.id='admins-panel'}
  if(!g){g=el('article',undefined,'panel');g.id='admins-glass'}
  pane.append(p,g);   // after People and Team sign-in
  const kids=[el('h3','Admins'),el('p','Hub admins sign in as themselves with team sign-in and use this portal. A co-owner does everything the hub\'s own account does here except that account\'s own sign-in, turning portal sign-in on or off, and the hub mode. A security admin, a people admin and an auditor do less (below). Every change, and an admin losing their way to sign in, goes to the audit trail and to all your alert destinations.','muted small-note')];
  if(a.warning){const w=el('p',undefined,'banner banner-warn');w.append(el('strong','One way in. '),a.warning);kids.push(w)}
  const roles=el('ul',undefined,'small-note muted');for(const r of a.roles)roles.append(el('li',r.label+': '+r.text));kids.push(roles);
  const list=el('div',undefined,'rows');
  const acct=el('div',undefined,'token-row'),ai=el('span',undefined,'row-info'),ah=el('span',undefined,'row-title');
  ah.append(el('strong','The hub\'s own account'),' ',pill('Owner, always','neutral'));if(!a.hub_account_can_sign_in)ah.append(' ',pill('no sign-in set up','warn'));
  ai.append(ah,el('small','Signs in with its passkey or password and authenticator code; it cannot be removed.','muted'));acct.append(icon('user','row-ico'),ai);list.append(acct);
  for(const x of a.admins)list.append(adminsRow(x,owner,pane));
  if(!a.admins.length)list.append(el('p','No other admins yet.','muted small-note'));
  kids.push(list);
  if(owner){
    const have=new Set(a.admins.map(x=>x.user)),choices=((people&&people.people)||[]).filter(u=>!have.has(u.id)&&!u.disabled);
    const f=el('form',undefined,'admins-add');
    if(choices.length){
      const who=adminsSelect(choices.map(u=>[u.id,u.name]),undefined,'Person');who.id='admins-add-person';
      const role=adminsSelect(adminsRoles,'auditor','Admin role');role.id='admins-add-role';
      const go=el('button','Make admin','primary');go.type='submit';
      const pair=el('div',undefined,'field-pair');
      const l1=el('label','Person');l1.append(who);const l2=el('label','Admin role');l2.append(role);pair.append(l1,l2);
      f.append(pair,go);
      f.onsubmit=busyHandler(go,async()=>{const u=choices.find(x=>x.id===who.value),to=role.value;if(!u)return;
        if(to==='owner'&&!await askYesNo({title:`Make ${u.name} a co-owner?`,text:'They can do almost everything you can here, including changing admins.',yes:'Make co-owner'}))return;
        await adminsSetRole(u.id,to,u.name);await adminsRender(pane)});
      kids.push(f,el('p','They need a way to sign in with team sign-in (Team sign-in, above). A role given here is never changed by the sign-in group rules.','muted small-note'));
    }else kids.push(el('p','Add the person under People first, and give them a way to sign in with team sign-in.','muted small-note'));
  }else kids.push(el('p','Only an owner changes admins.','muted small-note'));
  p.replaceChildren(...kids);
  adminsGlass(g,a.break_glass,owner,pane);
}
function adminsGlass(g,bg,owner,pane){
  const kids=[el('h3','Break-glass account'),el('p','A one-time code for when no owner can sign in: a lost passkey, or the sign-in provider down. On the sign-in page, it signs one browser in as the hub\'s own account for an hour, so a new passkey or password can be added. Keep it offline, for example printed in a safe. Split it in two so that two people must come together to use it. Every use and every wrong try is recorded and sent to all your alert destinations.','muted small-note')];
  const state=el('p');
  if(bg.state==='none')state.append(pill('none','warn'),' No code is sealed.');
  else if(bg.state==='sealed')state.append(pill('sealed','success'),` Sealed ${adminsWhen(bg.sealed_at)} by ${bg.sealed_by}, in ${bg.parts===2?'two parts':'one part'}.`);
  else if(bg.state==='used')state.append(pill('used','warn'),` Used ${adminsWhen(bg.used_at)}${bg.used_from?' from '+bg.used_from:''}. Check the audit trail, then acknowledge it.`);
  else state.append(pill('spent','neutral'),` Used ${adminsWhen(bg.used_at)} and acknowledged by ${bg.acked_by}. Seal a new code.`);
  kids.push(state);
  const shown=el('div');shown.id='admins-glass-code';kids.push(shown);
  if(owner){
    const acts=el('div',undefined,'actions start');
    if(bg.state==='used'){
      const ack=el('button','Acknowledge','primary');ack.type='button';
      ack.onclick=busyHandler(ack,async()=>{if(!await askYesNo({title:'Acknowledge the break-glass use?',text:'Do this after checking the audit trail.',yes:'Acknowledge'}))return;await api('break_glass_ack');notice('Acknowledged. Seal a new code next.');await adminsStart(true);await adminsRender(pane)});
      acts.append(ack);
    }else{
      const split=el('label',undefined,'inline'),box=document.createElement('input');box.type='checkbox';box.id='admins-glass-split';split.append(box,' In two parts');
      const seal=el('button',bg.state==='sealed'?'Seal a new code':'Seal a code','primary');seal.type='button';
      seal.onclick=busyHandler(seal,async()=>{
        const again=bg.state==='sealed',parts=box.checked;
        if(again&&!await askYesNo({title:'Seal a new code?',text:'The code sealed now stops working.',yes:'Seal new code',danger:true}))return;
        const r=await api('break_glass_seal',{split:parts,confirm:again});
        adminsShowCode(shown,r);notice('Break-glass code sealed. Store it now: it is shown only this once.');
      });
      acts.append(split,seal);
      if(bg.state==='sealed'){
        const off=el('button','Void the code','danger-ghost');off.type='button';
        off.onclick=busyHandler(off,async()=>{if(!await askYesNo({title:'Void the break-glass code?',text:'Until you seal a new one there is no way in if every owner is locked out.',yes:'Void the code',danger:true}))return;await api('break_glass_unseal');notice('Break-glass code voided.');await adminsRender(pane)});
        acts.append(off);
      }
    }
    kids.push(acts);
  }else kids.push(el('p','Only an owner seals or voids the code.','muted small-note'));
  g.replaceChildren(...kids);
}
function adminsShowCode(box,r){
  const out=[el('p',r.note,'banner banner-warn')];
  const codes=r.parts&&r.parts.length?r.parts.map((c,i)=>['Part '+(i+1),c]):[['Code',r.code]];
  for(const [label,c] of codes){const pre=el('pre',c,'admins-code');pre.setAttribute('aria-label',label);out.push(el('p',label,'muted small-note'),pre)}
  const done=el('button','I stored it: hide the code','sm');done.type='button';
  done.onclick=()=>{box.replaceChildren();adminsRenderAgain()};
  out.push(done);box.replaceChildren(...out);
}
adminsStart();
