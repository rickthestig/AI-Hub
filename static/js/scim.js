/* Provisioning (SCIM 2.0, hub 1.46.0; hubstore/scim.py, hubweb/scim_web.py). On a hub for more than one person, an owner connects the
   company's identity provider (Okta, Microsoft Entra ID, ...) so it adds people, keeps their names and emails, turns them off (offboarding)
   and keeps groups in step. Under Settings, People: the base URL to paste into the provider, its tokens (made here, shown once), and the
   settings (role for new people, which team sign-in invites them, what turning someone off does). Owners only. Loaded from people.js like
   sso.js; people.js calls scimRender after ssoRender. Every top-level name here starts with scim. Labels are the owner's text. */
let scimSeq=0;
function scimBase(){return new URL('scim/v2',document.baseURI).href}
function scimSelect(opts,value,label){
  const s=document.createElement('select');if(label)s.setAttribute('aria-label',label);
  for(const [val,text] of opts){const o=el('option',text);o.value=val;s.append(o)}
  if(value!==undefined)s.value=value;return s;
}
function scimWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
async function scimRender(pane){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++scimSeq;
  const owner=typeof adminsIsOwner!=='function'||adminsIsOwner();
  const s=owner?await api('scim_settings').catch(()=>null):null;
  if(seq!==scimSeq)return;
  let p=$('scim-panel');
  if(!s||s.mode!=='multi'){if(p)p.remove();return}
  if(!p){p=el('article',undefined,'panel');p.id='scim-panel'}
  pane.append(p);
  const kids=[el('h3','Provisioning (SCIM)'),el('p','Your identity provider (Okta, Microsoft Entra ID or any SCIM 2.0 client) adds people here, keeps their names and emails up to date, turns them off when they leave and keeps its groups and their members in step. Their role on the hub and which projects each group reaches stay your choice. Every change goes to the audit trail as "Provisioning: <token name>"; adding, turning off and bringing back a person is an alert (Alerts: a destination that picks its own events needs "A person was offboarded…" ticked).','muted small-note')];
  const url=el('p','','small-note');url.append('Base URL for the provider: ',el('code',scimBase()));
  kids.push(url,el('p','Behind the bundled proxy this address needs its own block in the proxy settings (docs/provisioning.md), because the provider sends its own token, not your proxy login.','muted small-note'));
  kids.push(el('p',`Managed by the provider now: ${s.people} ${s.people===1?'person':'people'} and ${s.groups} group${s.groups===1?'':'s'}.`,'small-note'));
  // settings
  const f=el('form');
  const role=scimSelect(peopleRoles,s.settings.default_role,'Role for new people');
  const prov=scimSelect([['auto',s.providers.length===1?`${s.providers[0].name} (the only one)`:'The only one, once there is just one'],['','No invite'],...s.providers.map(x=>[x.id,x.name])],s.settings.provider,'Team sign-in invite');
  const off=scimSelect([['offboard','Offboard them (revoke every key, app and session)'],['disable','Only disable them (keys kept but stop working)']],s.settings.deactivate,'When the provider turns someone off');
  const save=el('button','Save provisioning settings');save.type='submit';
  const pair=el('div',undefined,'field-pair');pair.append(peopleField('Role on the hub for new people',role),peopleField('Invite them to sign in with',prov));
  f.append(pair,peopleField('When the provider turns someone off',off),save);
  f.onsubmit=busyHandler(save,async()=>{await api('scim_settings_set',{default_role:role.value,provider:prov.value,deactivate:off.value});notice('Provisioning settings saved.');await scimRender(pane)});
  kids.push(f);
  // tokens
  const list=el('div',undefined,'rows');
  for(const t of s.tokens){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',t.label));info.append(head,el('small',`Made ${scimWhen(t.created)} by ${t.created_by||'an owner'} · last used ${scimWhen(t.last_used)}`,'muted'));
    const rm=el('button','Revoke','sm danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Revoke the provisioning token ${t.label}?`,text:'The provider using it is turned away at once; the people and groups it made stay.',yes:'Revoke token',danger:true}))return;await api('scim_token_revoke',{id:t.id});notice('Token revoked.');await scimRender(pane)});
    const acts=el('span',undefined,'row-actions');acts.append(rm);row.append(icon('device','row-ico'),info,acts);list.append(row);
  }
  if(!s.tokens.length)list.append(el('p','No provisioning token yet.','muted small-note'));
  kids.push(el('h4','Tokens'),list);
  const shown=el('div');shown.id='scim-token-shown';
  const tf=el('form'),label=document.createElement('input');label.maxLength=60;label.required=true;label.autocomplete='off';label.value='Identity provider';
  const make=el('button','Make a token','primary');make.type='submit';
  tf.append(peopleField('Token name',label),make);
  tf.onsubmit=busyHandler(make,async()=>{
    const r=await api('scim_token_create',{label:label.value.trim()});
    const pre=el('pre',r.token,'admins-code');pre.setAttribute('aria-label','Provisioning token');
    const done=el('button','I pasted it: hide the token','sm');done.type='button';done.onclick=()=>scimRender(pane);
    shown.replaceChildren(el('p','Paste this into your identity provider now with the base URL above. It is shown only this once; anyone holding it can add and turn off people on this hub.','banner banner-warn'),pre,done);
    notice('Provisioning token made. Copy it now.');
  });
  kids.push(tf,shown);
  p.replaceChildren(...kids);
}
