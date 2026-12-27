/* Invite someone with a link (hub 1.332.0; hubweb/invite_ops.py, hubstore/invites.py, docs/invite-links.md): the panel under Settings, People. An owner names a person,
   says what they may reach, and gets an address to send and a code to tell them another way, both shown once. Whoever opens it makes a passkey and signs in with it from
   then on. Off until the hub's own account turns it on. Loaded from people.js like sso.js; people.js calls invitesRender. Every top-level name here starts with invites.
   Names are people's own text, shown only as text. */
let invitesSeq=0,invitesShown=null;
const invitesHours={1:'1 hour',24:'1 day',72:'3 days',168:'1 week'};
const invitesStates={open:'open',expired:'ended',used:'used',withdrawn:'taken back',replaced:'replaced by a newer one',locked:'ended after wrong codes',refused:'went to the wrong person',ended:'ended'};
function invitesText(tag,...parts){const n=el(tag);for(const p of parts)n.append(p);return n}
function invitesInput(id,most,hint){const i=document.createElement('input');i.id=id;i.maxLength=most;i.autocomplete='off';if(hint)i.placeholder=hint;return i}
function invitesCopy(text,label){
  const b=el('button',label,'sm');b.type='button';
  b.onclick=async()=>{const ok=typeof copyText==='function'&&await copyText(text);b.textContent=ok?'Copied':'Select it and copy';setTimeout(()=>{b.textContent=label},1800)};
  return b;
}
// The link and the code, once: they stand here until Done, or until the page is left.
function invitesOnce(){
  const box=$('invites-once');if(!box)return;
  const r=invitesShown;box.hidden=!r;if(!r){box.replaceChildren();return}
  const link=el('pre',r.url,'invites-link');link.setAttribute('aria-label','Invite link for '+r.name);
  const rows=[el('h4','Send this to '+r.name),el('p','Shown once: the hub keeps neither. It works one time, until '+fmtDateTime(r.expires)+'.','small-note'),link,invitesCopy(r.url,'Copy link')];
  if(r.digits)rows.push(invitesText('p','Tell them this code another way, such as a call: ',el('strong',r.digits.slice(0,3)+' '+r.digits.slice(3),'invites-digits')),invitesCopy(r.digits,'Copy code'),
    el('p','A link that is passed on opens nothing without the code. Do not send both in one message.','muted small-note'));
  else rows.push(el('p','There is no code: whoever opens the link first is '+r.name+' on this hub.','banner banner-warn'));
  const done=el('button','Done');done.type='button';done.onclick=()=>{invitesShown=null;invitesOnce()};
  rows.push(done);box.replaceChildren(...rows);
}
async function invitesMake(args){
  let r=await api('invite_link_make',args);
  if(r.state==='confirm'){
    if(!await askYesNo({title:'New way in for '+r.name+'?',text:r.confirm,yes:'Forget and make a link',danger:true}))return false;
    r=await api('invite_link_make',{...args,confirm:true});
  }
  invitesShown=r;peopleForget();return true;
}
function invitesForm(pane){
  const f=el('form');f.id='invites-form';
  const who=peopleSelect('invites-who',[['','Somebody new']],''),name=invitesInput('invites-name',80,'Sam Rivera');name.required=true;
  const role=peopleSelect('invites-role',peopleRoles,'member'),hours=peopleSelect('invites-hours',Object.entries(invitesHours),'24');
  const projs=document.createElement('details');projs.id='invites-projects';projs.append(el('summary','Projects: none yet'),el('div',undefined,'invites-projects'));
  const code=document.createElement('input');code.type='checkbox';code.id='invites-code';code.checked=true;
  const codeLine=el('label',undefined,'inline');codeLine.append(code,' Ask for a code that you tell them another way');
  const go=el('button','Make the link','primary');go.type='submit';
  const pair=(a,b)=>{const d=el('div',undefined,'field-pair');d.append(a,b);return d};
  const fresh=el('div');fresh.id='invites-new';fresh.append(pair(peopleField('Their name',name),peopleField('Role on this hub',role)),projs);
  who.onchange=()=>{fresh.hidden=!!who.value;name.required=!who.value};
  f.append(pair(peopleField('For',who),peopleField('The link works for',hours)),fresh,codeLine,go);
  f.onsubmit=busyHandler(go,async()=>{
    const args={hours:Number(hours.value),code:code.checked};
    if(who.value)args.user=who.value;
    else Object.assign(args,{name:name.value.trim(),role:role.value,projects:[...projs.querySelectorAll('select')].filter(s=>s.value).map(s=>({project:s.dataset.project,role:s.value}))});
    if(!await invitesMake(args))return;
    name.value='';who.value='';who.onchange();projs.open=false;for(const s of projs.querySelectorAll('select'))s.value='';invitesProjectsSaid();
    if(typeof peopleLoad==='function')await peopleLoad(pane,true);else await invitesRender(pane);
    const once=$('invites-once');if(once&&once.scrollIntoView)once.scrollIntoView({block:'center'});
  });
  return f;
}
function invitesProjectsSaid(){
  const d=$('invites-projects');if(!d)return;
  const n=[...d.querySelectorAll('select')].filter(s=>s.value).length;d.querySelector('summary').textContent='Projects: '+(n||'none yet');
}
function invitesProjects(list){
  const box=$('invites-projects')?.querySelector('div');if(!box)return;
  const had=Object.fromEntries([...box.querySelectorAll('select')].map(s=>[s.dataset.project,s.value]));
  box.replaceChildren(...(list.length?list.map(p=>{
    const s=peopleSelect('',[['','No access'],...peopleRolesShort],had[p.id]||'');s.dataset.project=p.id;s.onchange=invitesProjectsSaid;
    return peopleField(p.name||p.id,s);
  }):[el('p','There are no projects yet.','muted small-note')]));
}
function invitesLinkRow(l,pane){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),open=l.state==='open';
  head.append(el('strong',l.name),' ',pill(open&&!l.works?'does not work now':invitesStates[l.state]||l.state,open&&l.works?'success':l.state==='used'?'neutral':open||l.state==='locked'||l.state==='refused'?'warn':'neutral'));
  const bits=['made '+fmtWhen(l.created)+' by '+l.by];
  if(open)bits.push('works until '+fmtDateTime(l.expires),l.code?'asks for the code'+(l.fails?', '+countNoun(l.fails,'wrong try','wrong tries'):''):'no code',l.opened?'opened '+fmtWhen(l.opened):'not opened yet');
  else if(l.state==='used')bits.push('used '+fmtWhen(l.ended)+(l.used_from?' from '+l.used_from:''));
  else if(l.ended)bits.push('ended '+fmtWhen(l.ended));
  info.append(head,el('small',bits.join(' · '),'muted'));
  if(l.why&&l.state!=='replaced')info.append(el('small',l.why[0].toUpperCase()+l.why.slice(1)+'.','muted'));
  row.append(icon('user','row-ico'),info);
  if(open&&portalMay('invite_link_withdraw')){
    const b=el('button','Take back','sm danger-ghost'),acts=el('span',undefined,'row-actions');b.type='button';
    b.onclick=busyHandler(b,async()=>{
      if(!await askYesNo({title:`Take back the link for ${l.name}?`,text:`It never opens again. ${l.name} stays on the list of people, without a way in until you make a new link.`,yes:'Take it back',danger:true}))return;
      await api('invite_link_withdraw',{id:l.id});if(invitesShown&&invitesShown.id===l.id)invitesShown=null;notice('The link does not work any more.');await invitesRender(pane)});
    acts.append(b);row.append(acts);
  }
  return row;
}
function invitesPersonRow(p,pane){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),n=p.passkeys.length;
  const last=Math.max(0,...p.passkeys.map(k=>k.last_used||k.created));
  info.append(el('strong',p.name),el('small',p.passkeys.map(k=>k.label).join(', ')+' · last sign-in '+fmtWhen(last)+(p.elsewhere?' · does not work: '+p.elsewhere:''),'muted'));
  if(portalMay('invite_link_make')&&!p.elsewhere){
    const b=el('button','Lost passkey','sm');b.type='button';b.title='Forget the passkeys of '+p.name+' and make a link for a new one';
    b.onclick=busyHandler(b,async()=>{if(await invitesMake({user:p.id,hours:Number($('invites-hours')?.value||24),code:true})){await invitesRender(pane);$('invites-once')?.scrollIntoView?.({block:'center'})}});
    acts.append(b);
  }
  if(portalMay('person_passkey_remove')){
    const b=el('button','Forget '+(n===1?'passkey':n+' passkeys'),'sm danger-ghost');b.type='button';
    b.onclick=busyHandler(b,async()=>{
      if(!await askYesNo({title:`Forget ${n===1?'the passkey':'the '+n+' passkeys'} of ${p.name}?`,text:'They are signed out everywhere and cannot sign in until you make them a new link. The keys of their computers and apps keep working: Offboard, above, ends those too.',yes:'Forget',danger:true}))return;
      await api('person_passkey_remove',{user:p.id});notice(p.name+' is signed out.');await invitesRender(pane)});
    acts.append(b);
  }
  row.append(icon('user','row-ico'),info,acts);return row;
}
async function invitesRender(pane){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++invitesSeq,[s,list]=await Promise.all([portalMay('invites_get')?api('invites_get').catch(()=>null):null,api('list_projects').catch(()=>[])]);
  if(seq!==invitesSeq)return;
  let p=$('settings-invites');
  if(!s||!s.multi){if(p)p.remove();invitesShown=null;return}   // a hub before 1.332.0, or for one person
  if(!p){
    p=el('article',undefined,'panel');p.id='settings-invites';
    const once=el('div',undefined,'invites-once');once.id='invites-once';once.hidden=true;once.setAttribute('role','status');
    const open=el('div',undefined,'rows'),people=el('div',undefined,'rows'),old=document.createElement('details'),oldRows=el('div',undefined,'rows'),sw=el('div',undefined,'actions start');
    open.id='invites-open';people.id='invites-people';old.id='invites-old';oldRows.id='invites-ended';sw.id='invites-switch';old.append(el('summary','Links that ended'),oldRows);
    const keys=el('h4','Who signs in with a passkey');keys.id='invites-people-h';
    const about=el('p','','muted small-note');about.id='invites-about';
    p.append(el('h3','Invite links'),about,once,invitesForm(pane),open,keys,people,old,sw);
  }
  const after=$('settings-people');if(after)after.after(p);else pane.append(p);
  const may=portalMay('invite_link_make'),live=s.links.filter(l=>l.state==='open'),ended=s.links.filter(l=>l.state!=='open'),keyed=s.people.filter(x=>x.passkeys.length);
  $('invites-about').textContent=s.on?'You send somebody a link, they open it once and make a passkey, and sign in with that from then on. The hub sends nothing itself.'
    :'Off. With this on, you can send somebody a link that lets them in once: they make a passkey and sign in with it from then on, without a company sign-in. '+(s.portal_login?'Nothing changes for you or for people who are here.':'It needs the portal\'s own sign-in on first (Sign-in and passkeys, Portal sign-in).');
  $('invites-form').hidden=!s.on||!may;
  const who=$('invites-who'),was=who.value,free=s.people.filter(x=>!x.elsewhere);
  who.replaceChildren(...[['','Somebody new'],...free.map(x=>[x.id,x.name+(x.passkeys.length?' (has a passkey)':'')])].map(([v,t])=>{const o=el('option',t);o.value=v;return o}));
  who.value=free.some(x=>x.id===was)?was:'';who.onchange();
  invitesProjects((Array.isArray(list)?list:[]).filter(x=>!x.archived));
  invitesOnce();
  $('invites-open').replaceChildren(...live.map(l=>invitesLinkRow(l,pane)));
  const people=$('invites-people');people.replaceChildren(...keyed.map(x=>invitesPersonRow(x,pane)));people.hidden=!keyed.length;$('invites-people-h').hidden=!keyed.length;
  fold(people,{keep:6,noun:'people',key:'invites-people'});
  $('invites-ended').replaceChildren(...ended.map(l=>invitesLinkRow(l,pane)));$('invites-old').hidden=!ended.length;
  const sw=$('invites-switch');sw.replaceChildren();
  if(portalMay('invites_set')&&(s.on||s.portal_login)){
    const b=el('button',s.on?'Turn off invite links':'Turn on invite links',s.on?'danger-ghost':'primary');b.type='button';
    b.onclick=busyHandler(b,async()=>{
      if(s.on&&!await askYesNo({title:'Turn off invite links?',text:'Open links end for good, and everyone who signs in with a passkey from an invite is signed out. The keys of their computers and apps keep working. Their passkeys work again when you turn this back on.',yes:'Turn off',danger:true}))return;
      await api('invites_set',{on:!s.on});if(s.on)invitesShown=null;notice(s.on?'Invite links are off.':'Invite links are on.');await invitesRender(pane)});
    sw.append(b);
  }
}
