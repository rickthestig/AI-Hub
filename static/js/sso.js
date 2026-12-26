/* Team sign-in (hub 1.44.0; hubstore/sso.py, hubweb/sso_web.py): on a hub for more than one person, people sign in to their own page through
   the owner's OpenID Connect provider (Google, Microsoft Entra ID, Okta, Keycloak or any other). This is the owner's panel under Settings,
   People: the providers, the redirect address to register at each, who signed in through which, and invites. Loaded from people.js, which calls
   ssoRender after drawing the People list. Every top-level name here starts with sso. Provider names, groups and emails are shown only as text. */
let ssoSeq=0,ssoEditing='';
const ssoAuth=[['client_secret_basic','Client secret (sent as Basic)'],['client_secret_post','Client secret (sent in the form)'],['none','None: a public client with PKCE only']];
const ssoDefaultRoles=[['','Turn them away'],['viewer','Viewer'],['member','Member'],['maintainer','Maintainer']];
// Starting points for the add form: the issuer's shape and where each provider puts groups. Nothing here is sent anywhere.
const ssoPresets={
  keycloak:{name:'Keycloak',issuer:'https://<host>/realms/<realm>',groups_claim:'groups',hint:'Keycloak: a confidential client with Standard flow, PKCE S256, and a Group Membership mapper named groups (full group path off).'},
  entra:{name:'Microsoft',issuer:'https://login.microsoftonline.com/<tenant id>/v2.0',groups_claim:'groups',hint:'Microsoft Entra ID: an app registration (Web) with a client secret; under Token configuration add the groups claim. Entra sends group ids, not names: use the ids in the rules.'},
  google:{name:'Google',issuer:'https://accounts.google.com',groups_claim:'',hint:'Google: an OAuth client (Web application). Google sends no groups, so use a default role, email domains or invites.'},
  okta:{name:'Okta',issuer:'https://<your org>.okta.com',groups_claim:'groups',hint:'Okta: an OIDC Web app with PKCE; add a groups claim to the ID token (filter Matches regex .*).'},
  other:{name:'',issuer:'',groups_claim:'groups',hint:'Any OpenID Connect provider: the issuer exactly as its /.well-known/openid-configuration names it.'}};
function ssoInput(id,placeholder,type){const i=document.createElement('input');i.id=id;i.type=type||'text';i.autocomplete='off';if(placeholder)i.placeholder=placeholder;return i}
function ssoCheck(id,text,checked){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=checked;const l=el('label',undefined,'inline');l.append(i,' '+text);return l}
function ssoRules(text){
  // One rule a line: "group = role" for a hub-wide role, "group = role @ project-id" for one project, "group = admin role" for a hub admin
  // (hub 1.45.0: owner, security, people or auditor; static/js/admins.js), "group = group hub-group-id" to fill a hub group (hub 1.46.0,
  // static/js/groups.js: the group's id is on its row under Groups).
  const out=[];
  for(const raw of text.split('\n')){
    const line=raw.trim();if(!line)continue;
    const a=line.match(/^(.+?)\s*=\s*admin\s+(owner|security|people|auditor)$/i);
    if(a){out.push({group:a[1].trim(),admin:a[2].toLowerCase()});continue}
    const g=line.match(/^(.+?)\s*=\s*group\s+(g_[0-9a-f]+)$/i);
    if(g){out.push({group:g[1].trim(),hub_group:g[2].toLowerCase()});continue}
    const m=line.match(/^(.+?)\s*=\s*(maintainer|member|viewer)\s*(?:@\s*(\S+))?$/i);
    if(!m)throw Error('Each rule is "group = role", "group = role @ project-id", "group = admin owner|security|people|auditor" or "group = group g_…" (a hub group\'s id): '+line);
    out.push(Object.assign({group:m[1].trim(),role:m[2].toLowerCase()},m[3]?{project:m[3]}:{}));
  }
  return out;
}
function ssoRulesText(rules){return (rules||[]).map(r=>r.admin?r.group+' = admin '+r.admin:r.hub_group?r.group+' = group '+r.hub_group:r.group+' = '+r.role+(r.project?' @ '+r.project:'')).join('\n')}
function ssoForm(s,pane){
  const f=el('form');f.id='sso-form';
  const preset=peopleSelect('sso-preset',[['','Start from…'],['keycloak','Keycloak'],['entra','Microsoft Entra ID'],['google','Google'],['okta','Okta'],['other','Other OpenID Connect']],'');
  const hint=el('p','','muted small-note');hint.id='sso-hint';
  const name=ssoInput('sso-name','Company sign-in'),issuer=ssoInput('sso-issuer','https://…'),client=ssoInput('sso-client-id','ai-hub');
  const secret=ssoInput('sso-secret','','password');secret.autocomplete='new-password';
  const auth=peopleSelect('sso-auth',ssoAuth,'client_secret_basic');
  const scopes=ssoInput('sso-scopes');scopes.value='openid email profile';
  const groups=ssoInput('sso-groups-claim');groups.value='groups';
  const domains=ssoInput('sso-domains','example.com (empty: any)');
  const role=peopleSelect('sso-default-role',ssoDefaultRoles,'');
  const rules=document.createElement('textarea');rules.id='sso-rules';rules.rows=4;rules.placeholder='hub-admins = maintainer\nstaff = member\nresearch = member @ project-id\nit-security = admin security\ndesign = group g_0123456789ab';
  const create=ssoCheck('sso-create','Create a person on their first sign-in (off: only people you invite)',true);
  const sync=ssoCheck('sso-sync','Set roles and rule-made memberships again at every sign-in',true);
  const on=ssoCheck('sso-enabled','Show the button and allow sign-ins',true);
  preset.onchange=()=>{const p=ssoPresets[preset.value];if(!p)return;if(!name.value)name.value=p.name;issuer.placeholder=p.issuer;groups.value=p.groups_claim;hint.textContent=p.hint};
  const save=el('button','Add provider','primary');save.type='submit';save.id='sso-save';
  const cancel=el('button','Cancel','ghost');cancel.type='button';cancel.hidden=true;cancel.id='sso-cancel';
  cancel.onclick=()=>{ssoEditing='';f.reset();scopes.value='openid email profile';groups.value='groups';save.textContent='Add provider';cancel.hidden=true;secret.placeholder=''};
  const pair=(a,b)=>{const d=el('div',undefined,'field-pair');d.append(a,b);return d};
  // hub 1.282.0: how strongly the provider checked the person (hubweb/oidc.py strong_enough)
  const acr=ssoInput('sso-acr','phr phrh (empty: any)'),amr=ssoInput('sso-amr','hwk sc fido (empty: any)'),ask=ssoInput('sso-ask-acr','the same as asked for, when empty');
  const strong=document.createElement('details');strong.id='sso-strong';
  strong.append(el('summary','Ask for a passkey, security key or smart card at the provider'),
    el('p','A sign-in is turned away unless the provider\'s ID token carries one of these values. Okta sends the acr values phr and phrh; Microsoft Entra sends amr values such as fido and mfa once the amr claim is added to the app\'s ID token; ask others which values they send. Try it with your own account from a private window before you rely on it. PIV and CAC cards work through a provider that takes them.','muted small-note'),
    pair(peopleField('One of these acr values',acr),peopleField('One of these amr values',amr)),peopleField('Send as acr_values',ask));
  f.append(peopleField('Provider',preset),hint,pair(peopleField('Button name ("Sign in with …")',name),peopleField('Issuer',issuer)),
    pair(peopleField('Client id',client),peopleField('Client secret',secret)),pair(peopleField('How the hub proves it is that app',auth),peopleField('Scopes',scopes)),
    pair(peopleField('Groups claim (empty: none)',groups),peopleField('Only these email domains',domains)),
    peopleField('Someone no rule matches',role),peopleField('Groups to roles, one rule a line',rules),strong,create,sync,on);
  const row=el('div',undefined,'actions start');row.append(save,cancel);f.append(row);
  f.onsubmit=busyHandler(save,async()=>{
    const args={name:name.value.trim(),issuer:issuer.value.trim(),client_id:client.value.trim(),auth:auth.value,scopes:scopes.value.trim(),groups_claim:groups.value.trim(),
      email_domains:domains.value.trim(),default_role:role.value,rules:ssoRules(rules.value),create_people:$('sso-create').checked,sync:$('sso-sync').checked,enabled:$('sso-enabled').checked,
      require_acr:ssoWords(acr.value),require_amr:ssoWords(amr.value),ask_acr:ask.value.trim()};
    if(ssoEditing)args.id=ssoEditing;
    if(secret.value||!ssoEditing)args.client_secret=auth.value==='none'?'':secret.value;
    const r=await api('sso_provider_set',args);
    notice(ssoEditing?`Saved ${r.name}.`:`Added ${r.name}. Press Check to test its address and keys, then sign in with it from a private window.`);
    cancel.onclick();await ssoRender(pane);
  });
  return f;
}
function ssoWords(text){return text.split(/[\s,]+/).filter(Boolean)}
function ssoFill(p){
  ssoEditing=p.id;
  const set=(id,v)=>{$(id).value=v};
  set('sso-name',p.name);set('sso-issuer',p.issuer);set('sso-client-id',p.client_id);set('sso-auth',p.auth);set('sso-scopes',p.scopes);set('sso-groups-claim',p.groups_claim);
  set('sso-domains',(p.email_domains||[]).join(' '));set('sso-default-role',p.default_role||'');set('sso-rules',ssoRulesText(p.rules));
  set('sso-acr',(p.require_acr||[]).join(' '));set('sso-amr',(p.require_amr||[]).join(' '));set('sso-ask-acr',p.ask_acr||'');$('sso-strong').open=!![...(p.require_acr||[]),...(p.require_amr||[])].length;
  $('sso-secret').value='';$('sso-secret').placeholder=p.has_secret?'Saved: leave empty to keep it':'';
  $('sso-create').checked=p.create_people;$('sso-sync').checked=p.sync;$('sso-enabled').checked=p.enabled;
  $('sso-save').textContent='Save '+p.name;$('sso-cancel').hidden=false;$('sso-form').scrollIntoView({block:'center'});
}
function ssoProviderRow(p,pane){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  head.append(el('strong',p.name),' ',pill(p.enabled?'on':'off',p.enabled?'success':'neutral'));
  info.append(head,el('small',p.issuer+' · '+p.client_id+(p.rules.length?' · '+p.rules.length+' rule'+(p.rules.length===1?'':'s'):'')+(p.default_role?' · others: '+p.default_role:'')+((p.require_acr||[]).length||(p.require_amr||[]).length?' · asks for a strong sign-in':''),'muted'));
  const check=el('button','Check','sm');check.type='button';
  check.onclick=busyHandler(check,async()=>{
    const r=await api('sso_provider_check',{id:p.id});
    if(!r.ok){notice(p.name+': '+r.error,true);return}
    notice(`${p.name} answers: ${r.keys} signing key${r.keys===1?'':'s'}`+(p.groups_claim?(r.groups_listed?`, and it lists the ${p.groups_claim} claim.`:`. It does not list a ${p.groups_claim} claim: add one (see the hint for this provider), or the rules match nothing.`):'.'));
  });
  const edit=el('button','Edit','sm');edit.type='button';edit.onclick=()=>ssoFill(p);
  const off=el('button',p.enabled?'Turn off':'Turn on','sm');off.type='button';
  off.onclick=busyHandler(off,async()=>{const keep=['name','issuer','client_id','auth','scopes','groups_claim','email_domains','default_role','rules','sync','create_people'];await api('sso_provider_set',{...Object.fromEntries(keep.map(k=>[k,p[k]])),id:p.id,enabled:!p.enabled});notice(p.enabled?`${p.name} is off: its button is gone and sign-ins are refused.`:`${p.name} is on.`);await ssoRender(pane)});
  const rm=el('button','Remove','sm danger-ghost');rm.type='button';
  rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove ${p.name}?`,text:'People who signed in through it stay on the hub with their keys and projects, but cannot sign in through it, and their sessions from it end now.',yes:'Remove provider',danger:true}))return;await api('sso_provider_remove',{id:p.id});notice('Removed.');await ssoRender(pane)});
  actions.append(check,edit,off,rm);row.append(icon('user','row-ico'),info,actions);
  return row;
}
async function ssoRender(pane){
  pane=pane||$('settings-pane-people');if(!pane)return;
  const seq=++ssoSeq,s=await api('sso_settings').catch(()=>null);
  if(seq!==ssoSeq||!s||s.mode!=='multi'){const old=$('settings-sso');if(old&&(!s||s.mode!=='multi'))old.remove();return}
  let p=$('settings-sso');
  if(!p){
    p=el('article',undefined,'panel');p.id='settings-sso';
    p.append(el('h3','Team sign-in'),el('p','People sign in to their own page with your company\'s sign-in (OpenID Connect), make their own keys, connect their own Claude apps and see only their projects. Your own sign-in is never replaced: team sign-in never makes anyone the hub\'s own account. A rule like "it-security = admin security" makes a group\'s members hub admins (Admins, below); a role you give by hand there is never changed by the rules.','muted small-note'));
    const warn=el('p','','banner banner-warn');warn.id='sso-portal-warn';
    const cb=el('p','','small-note');cb.id='sso-callback';
    const list=el('div',undefined,'rows');list.id='sso-providers';
    const people=el('div',undefined,'rows');people.id='sso-identities';
    const invites=el('div',undefined,'rows');invites.id='sso-invites';
    p.append(warn,cb,list,el('h4','Add a provider'),ssoForm(s,pane),el('h4','Who signed in'),people,el('h4','Invites'),
      el('p','Link someone you already added to their first sign-in, by the email the provider verifies. Useful when people are not created on sign-in.','muted small-note'),ssoInviteForm(pane),invites);
    pane.append(p);
  }
  $('sso-portal-warn').hidden=!!s.portal_login;
  $('sso-portal-warn').textContent='Turn on portal sign-in first (Connect devices, Portal sign-in). Until then team sign-in refuses everyone: with only the proxy\'s login in front of the hub, everyone past it would be you.';
  const cb=$('sso-callback');cb.replaceChildren('Redirect address to register at the provider: ',el('code',s.callback));
  const list=$('sso-providers');
  list.replaceChildren(...(s.providers.length?s.providers.map(x=>ssoProviderRow(x,pane)):[el('p','No provider yet.','muted small-note')]));
  const byId=Object.fromEntries(s.providers.map(x=>[x.id,x.name]));
  $('sso-identities').replaceChildren(...(s.identities.length?s.identities.map(i=>{
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('strong',i.name),el('small',[byId[i.provider]||i.provider,i.email||'no verified email',i.last?'last '+ago(i.last):''].filter(Boolean).join(' · '),'muted'));
    const un=el('button','Unlink','sm danger-ghost');un.type='button';
    un.onclick=busyHandler(un,async()=>{if(!await askYesNo({title:`Unlink ${i.name} from ${byId[i.provider]||i.provider}?`,text:'Their next sign-in there is a new person (or refused), and their sessions from it end now. Their keys stay.',yes:'Unlink person',danger:true}))return;await api('sso_identity_remove',{user:i.user,provider:i.provider});notice('Unlinked.');await ssoRender(pane)});
    const a=el('span',undefined,'row-actions');a.append(un);row.append(icon('user','row-ico'),info,a);return row;
  }):[el('p','Nobody yet.','muted small-note')]));
  $('sso-invites').replaceChildren(...s.invites.map(i=>{
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('strong',i.name),el('small',(byId[i.provider]||i.provider)+' · '+i.email,'muted'));
    const w=el('button','Withdraw','sm');w.type='button';
    w.onclick=busyHandler(w,async()=>{await api('sso_invite',{user:i.user,provider:i.provider,email:''});notice('Invite withdrawn.');await ssoRender(pane)});
    const a=el('span',undefined,'row-actions');a.append(w);row.append(info,a);return row;
  }));
  const who=$('sso-invite-person'),via=$('sso-invite-provider');
  if(who&&via){
    const people=(await peopleList(false)||{people:[]}).people;
    who.replaceChildren(...people.map(u=>{const o=el('option',u.name);o.value=u.id;return o}));
    via.replaceChildren(...s.providers.map(x=>{const o=el('option',x.name);o.value=x.id;return o}));
    $('sso-invite-form').hidden=!people.length||!s.providers.length;
  }
}
function ssoInviteForm(pane){
  const f=el('form');f.id='sso-invite-form';
  const who=peopleSelect('sso-invite-person',[]),via=peopleSelect('sso-invite-provider',[]),mail=ssoInput('sso-invite-email','sam@example.com','email');mail.required=true;
  const go=el('button','Invite','sm');go.type='submit';
  const d=el('div',undefined,'field-pair');d.append(peopleField('Person',who),peopleField('Provider',via));
  f.append(d,peopleField('Their email at the provider',mail),go);
  f.onsubmit=busyHandler(go,async()=>{await api('sso_invite',{user:who.value,provider:via.value,email:mail.value.trim()});mail.value='';notice('Invited: their first sign-in with that email becomes theirs.');await ssoRender(pane)});
  return f;
}
