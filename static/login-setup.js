/* Sign-in and passkeys (static/login-setup.html, opened from the portal's Settings menu, Connect devices > Apps and Jump to).
   Add a passkey or a password with an authenticator app, ask for that sign-in to open the portal, and let a new app register.
   The server treats every change here as a step-up: a portal session older than a few minutes gets a "Confirm it is you" banner that signs in
   again and comes straight back to the same section. Nothing here relaxes a check; the server decides. Classic script, no inline code (strict CSP).
   1.115.0: the same sections also show in the portal, on Settings, Your account, Sign-in and passkeys: static/js/signin-settings.js copies
   them in with their ids prefixed and calls loginSetupStart with that prefix, the portal's own address and where a sign-in comes back to.
   This page starts itself only when it is the page (main.login-setup). */
function loginSetupStart(o={}){
 const P=o.prefix||'',B=o.base===undefined?'../':o.base,embedded=!!o.prefix;
 const $=id=>document.getElementById(P+id);
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
 const pill=(node,text,tone)=>{node.textContent=text;node.className='pill pill-'+tone};
 const note=(t,bad)=>{const n=$('note');n.textContent=t;n.className=t?(bad?'err':'ok'):''};
 const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
 const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
 const when=t=>new Date(t*1000).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'});
 let state=null,portal=null,secret='',where=embedded?(o.where||''):location.hash.slice(1);

 // Sign-in links come back to this page (and section). The server only follows a `next` under its own address.
 // In the portal, the address #settings/account/signin/<section> brings the sign-in back to the same part of Settings.
 const backTo=()=>embedded?location.pathname+'#settings/account/signin'+(where?'/'+where:''):location.pathname+(where?'#'+where:'');
 const signinUrl=stepup=>B+'oauth/portal?'+(stepup?'stepup=1&':'')+'next='+encodeURIComponent(backTo());
 function stepupBanner(on){$('stepup-link').href=signinUrl(true);$('stepup').hidden=!on;if(on)$('stepup').scrollIntoView({block:'nearest'})}
 async function api(op,args={}){
  const r=await fetch(B+'api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
  const d=await r.json().catch(()=>({}));
  if(r.status===401&&d.error==='Authentication required'){sessionEnded(signinUrl(false));throw Error('Sign in to continue, then try again.')}   // 1.231.0: in a window of its own, so what you typed stays (static/js/reauth.js)
  if((r.ok||d.stepup)&&typeof reauthOk==='function')reauthOk();
  if(r.status===403&&d.stepup){stepupBanner(true);throw Error('Confirm it is you first (the button at the top), then try again.')}
  if(!r.ok)throw Error(d.error||'Request failed');
  return d;
 }
 // Runs an action: clears the message, shows the pressed button as busy, and shows any error. `section` is where a step-up comes back to.
 const run=(f,section)=>async e=>{
  if(e&&e.preventDefault)e.preventDefault();
  const btn=e?(e.submitter||(e.currentTarget&&e.currentTarget.tagName==='BUTTON'?e.currentTarget:null)):null;
  if(section)where=section;
  if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
  try{note('');await f()}catch(x){note(x.message||String(x),true)}
  finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}}
 };
 async function copy(text,btn){
  try{await navigator.clipboard.writeText(text);const was=btn.textContent;btn.textContent='Copied';setTimeout(()=>{btn.textContent=was},1500)}
  catch(e){note('Copying did not work here: select the text and copy it instead.',true)}
 }

 // ---- What is set up ----
 function lastWayAfter(dropKey,dropPassword){
  const keys=state.passkeys.filter(k=>k.id!==dropKey).length,pw=state.methods.password&&!dropPassword;
  return (state.methods.password||state.passkeys.length>0)&&!keys&&!pw;
 }
 function removeText(what,last){
  let t='Remove '+what+'?';
  if(last)t+=portal&&portal.portal_login?'\n\nIt is your last way to sign in, and the portal asks for it. When this browser\'s sign-in ends you are locked out until someone runs the recovery command on the server.':'\n\nIt is your last way to sign in, so no app can be approved until you add another.';
  return t;
 }
 function deviceName(){
  const ua=navigator.userAgent||'';
  const os=/iPhone/.test(ua)?'iPhone':/iPad/.test(ua)?'iPad':/Android/.test(ua)?'Android':/Windows/.test(ua)?'Windows':/CrOS/.test(ua)?'Chromebook':/Mac OS X|Macintosh/.test(ua)?'Mac':/Linux/.test(ua)?'Linux':'';
  const br=/Edg\//.test(ua)?'Edge':/OPR\//.test(ua)?'Opera':/Firefox\//.test(ua)?'Firefox':/Chrome\//.test(ua)?'Chrome':/Safari\//.test(ua)?'Safari':'';
  const base=[os,br].filter(Boolean).join(' · ')||'Passkey',used=new Set((state?state.passkeys:[]).map(k=>k.label));
  if(!used.has(base))return base;
  for(let i=2;;i++)if(!used.has(base+' '+i))return base+' '+i;
 }
 function show(s){
  state=s;
  $('url').textContent=embedded?new URL(B+'mcp',location.href).href:s.origin+location.pathname.replace(/\/static\/login-setup\.html$/,'')+'/mcp';
  const n=s.passkeys.length,pwOn=s.methods.password,pwStarted=s.password_set||s.totp!=='none';
  // At a glance
  $('sum-keys').textContent=n?String(n):'None';
  $('sum-pw').textContent=pwOn?'On':pwStarted?'Not finished':'Off';
  $('sum-pw-box').className='stat text'+(!pwOn&&pwStarted?' warn':'');
  $('sum-empty').hidden=n>0||pwOn;
  $('jump-pw').textContent=pwOn?'Change password':pwStarted?'Finish the password':'Set up a password';
  // Passkeys
  const keys=$('keys');keys.replaceChildren();
  if(!n)keys.append(el('p','No passkeys yet.','muted'));
  for(const k of s.passkeys){
   const row=el('div',null,'token-row'),info=el('div',null,'row-info'),title=el('div',null,'row-title'),acts=el('div',null,'row-actions');
   title.append(el('strong',k.label));
   info.append(title,el('small','Added '+when(k.created)+' · '+(k.last_used?'last used '+when(k.last_used):'not used yet')));
   const b=el('button','Remove','danger-ghost sm');b.type='button';b.setAttribute('aria-label','Remove the passkey '+k.label);
   b.onclick=run(async()=>{if(!await askYesNo({title:'Remove this passkey?',text:removeText('the passkey "'+k.label+'"',lastWayAfter(k.id,false)),yes:'Remove passkey',danger:true}))return;show(await api('login_passkey_remove',{id:k.id}));note('Passkey removed.')},'passkeys');
   acts.append(b);row.append(info,acts);keys.append(row);
  }
  $('key-name').placeholder=deviceName();
  const warn=$('key-warn');
  if(!window.PublicKeyCredential){warn.textContent='This browser cannot make passkeys. Open this page in a current version of Chrome, Edge, Safari or Firefox.';warn.hidden=false}
  else if(s.origin&&s.origin!==location.origin){warn.textContent='Passkeys work only at this hub\'s own address, '+s.origin+', and this page is open at '+location.origin+'. Open the portal at '+s.origin+' to add one.';warn.hidden=false}
  else warn.hidden=true;
  // Password and authenticator
  pill($('pw-pill'),pwOn?'On':pwStarted?'Not finished':'Not set up',pwOn?'success':pwStarted?'warn':'neutral');
  $('pw-title').textContent=s.password_set?'Change your password':'Choose a password';
  $('pw-save').textContent=s.password_set?'Save new password':'Save password';
  $('pw-done').hidden=!s.password_set;
  $('totp-done').hidden=s.totp!=='active';
  $('totp-state').textContent=s.totp==='active'?'Your authenticator app is connected.':s.totp==='pending'?'Waiting for a code from your app. Lost the code to scan? Show a new one.':s.password_set?'Next, connect your authenticator app.':'You can do this before or after choosing the password.';
  $('totp-begin').textContent=s.totp==='active'?'Use a different authenticator app':s.totp==='pending'?'Show a new code to scan':'Show the code to scan';
  $('totp-remove').hidden=!pwStarted;
  if(s.locked_seconds)note('Password sign-in is paused for '+Math.ceil(s.locked_seconds/60)+' min after wrong attempts. Passkeys still work.',true);
 }
 function portalShow(p){
  portal=p;
  pill($('portal-pill'),p.portal_login?'On':'Off',p.portal_login?'success':'neutral');
  $('portal-state').textContent=p.portal_login?(p.fixed?'This hub has no other login in front of it, so the portal always asks for this sign-in.':p.sessions+' browser'+(p.sessions===1?' is':'s are')+' signed in.'):'Only your web server or proxy login protects the portal now.';
  $('sum-portal').textContent=p.portal_login?'On':'Off';
  $('portal-how').hidden=p.portal_login;
  $('test-signin').hidden=p.portal_login;
  $('portal-on').hidden=p.portal_login;
  $('portal-off').hidden=!p.portal_login||p.fixed;
  $('signout').hidden=!p.portal_login;
  const w=p.register_window;
  pill($('window-state'),w?'Open for '+Math.ceil(w/60)+' more min':'Closed',w?'success':'neutral');
  $('window-open').hidden=!!w;$('window-close').hidden=!w;
 }

 // ---- Passkeys ----
 function passkeyError(x){
  if(x&&x.name==='NotAllowedError')return Error('No passkey was added: it was cancelled, or the device did not answer in time.');
  if(x&&x.name==='InvalidStateError')return Error('This device already holds a passkey for this hub.');
  if(x&&x.name==='SecurityError')return Error('The browser refused: this page\'s address does not match the hub\'s address'+(state?' ('+state.origin+')':'')+'.');
  return x;
 }
 $('key-form').onsubmit=run(async()=>{
  if(!window.PublicKeyCredential)throw Error('This browser cannot make passkeys.');
  const name=($('key-name').value.trim()||$('key-name').placeholder||'Passkey').slice(0,80);
  const o=await api('login_passkey_options');
  let c;
  try{c=await navigator.credentials.create({publicKey:{challenge:unb64u(o.challenge),rp:{id:o.rp_id,name:o.rp_name},user:{id:unb64u(o.user_id),name:'operator',displayName:o.rp_name+' operator'},
   pubKeyCredParams:[{type:'public-key',alg:-7},{type:'public-key',alg:-257}],authenticatorSelection:{residentKey:'preferred',userVerification:'required'},attestation:'none',timeout:120000,
   excludeCredentials:(o.exclude||[]).map(id=>({type:'public-key',id:unb64u(id)}))}})}   // 1.115.0: a device that holds one already says so
  catch(x){throw passkeyError(x)}
  if(!c)throw Error('No passkey was added.');
  const r=c.response;let pk='';try{const k=r.getPublicKey&&r.getPublicKey();if(k)pk=b64u(k)}catch(e){}   // some password managers lack getPublicKey; the server reads the key from the attestation instead
  try{show(await api('login_passkey_add',{label:name,credential_id:b64u(c.rawId),client_data_json:b64u(r.clientDataJSON),attestation_object:b64u(r.attestationObject),public_key:pk}));$('key-name').value='';note('Passkey "'+name+'" added. You can sign in with it now.')}
  catch(x){try{show(await api('login_status'))}catch(e){}throw x}
 },'passkeys');

 // ---- Password and authenticator app ----
 $('pw-form').onsubmit=run(async()=>{
  const a=$('pw').value,b=$('pw2').value;
  if(a.length<12)throw Error('Use 12 characters or more.');
  if(a!==b)throw Error('The two passwords are different.');
  const had=state&&state.password_set;
  show(await api('login_password_set',{password:a}));$('pw').value='';$('pw2').value='';
  if(state.totp==='active')note(had?'Password changed.':'Password saved. Password sign-in is on.');
  else{note('Password saved. Next, connect your authenticator app.');$('totp-begin').focus()}
 },'password');
 $('totp-begin').onclick=run(async()=>{
  if(state&&state.totp==='active'&&!await askYesNo({title:'Connect a different authenticator app?',text:'Password sign-in stops working until you confirm a code from the new app. Passkeys keep working.',yes:'Connect another app',danger:true}))return;
  const t=await api('login_totp_begin');
  secret=t.secret;
  $('secret').textContent=t.secret.replace(/(.{4})(?=.)/g,'$1 ');
  $('uri').href=t.uri;
  const box=$('qr');box.replaceChildren();
  try{if(window.aihubQRSvg)box.append(window.aihubQRSvg(t.uri,'Code to scan with your authenticator app'))}catch(e){}
  box.hidden=!box.firstChild;
  $('totp-secret').hidden=false;
  try{show(await api('login_status'))}catch(e){}
  $('totp-code').focus();
 },'password');
 $('secret-copy').onclick=e=>copy(secret,e.currentTarget);
 $('totp-form').onsubmit=run(async()=>{
  const code=$('totp-code').value.replace(/\s/g,'');
  if(!/^\d{6}$/.test(code))throw Error('Type the six digits your app shows.');
  show(await api('login_totp_confirm',{code}));
  $('totp-code').value='';$('totp-secret').hidden=true;$('qr').replaceChildren();secret='';
  note(state.methods.password?'Authenticator connected. Password sign-in is on.':'Authenticator connected. Now choose a password to finish.');
 },'password');
 $('totp-remove').onclick=run(async()=>{
  if(!await askYesNo({title:'Remove password sign-in?',text:removeText('the password and the authenticator app',lastWayAfter(null,true)),yes:'Remove both',danger:true}))return;
  show(await api('login_totp_remove'));$('totp-secret').hidden=true;$('qr').replaceChildren();secret='';note('Password sign-in removed.');
 },'password');

 // ---- Portal sign-in ----
 $('test-signin').onclick=e=>{where='portal';e.currentTarget.href=signinUrl(false)};
 $('portal-on').onclick=run(async()=>{
  if(state&&!state.methods.password&&!state.passkeys.length)throw Error('Add a passkey or a password first.');
  portalShow(await api('login_portal_set',{on:true}));
  note('The portal now asks for your sign-in. Once you have checked that it works, remove the old login from your web server or proxy.');
 },'portal');
 $('portal-off').onclick=run(async()=>{
  if(!await askYesNo({title:'Stop asking for this sign-in to open the portal?',text:'Every browser is signed out, and only your web server or proxy login protects the portal.',yes:'Stop asking',danger:true}))return;
  portalShow(await api('login_portal_set',{on:false}));note('The portal no longer asks for this sign-in.');
 },'portal');
 $('signout').onclick=run(async()=>{const r=await fetch(B+'oauth/portal/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const d=await r.json().catch(()=>({}));location.assign(d.redirect||(B||'./'))});

 // ---- Apps ----
 $('window-open').onclick=run(async()=>{portalShow(await api('connector_window_open'));note('A new app can register in the next 10 minutes.')},'apps');
 $('window-close').onclick=run(async()=>portalShow(await api('connector_window_close')),'apps');
 $('url-copy').onclick=e=>copy($('url').textContent,e.currentTarget);
 setInterval(()=>{if(portal&&portal.register_window&&!document.hidden)api('portal_status').then(portalShow).catch(()=>{})},30000);

 // ---- Your own sign-in provider (hub 1.47.0: on a one-person hub, the account you link at an OpenID Connect provider signs you in) ----
 // Only the provider's own settings: group rules and the rest of team sign-in are for a multi-user hub (Settings, People).
 let ssoEditing=null;
 function ssoReset(){ssoEditing=null;$('sso-form').reset();$('sso-form-h').textContent='Add your provider';$('sso-save').textContent='Add provider';$('sso-cancel').hidden=true;$('sso-secret').placeholder='';$('sso-secret').disabled=false}
 function ssoShow(s){
  $('sso').hidden=false;
  const one=s.mode!=='multi';$('sso-one').hidden=!one;$('sso-multi').hidden=one;
  if(!one)return;
  $('sso-callback').textContent=s.callback;$('sso-portal').hidden=!!s.portal_login;
  const linked=Object.fromEntries((s.owner||[]).map(l=>[l.provider,l])),rows=$('sso-providers');rows.replaceChildren();
  if(!s.providers.length)rows.append(el('p','No provider yet. Add yours below.','muted'));
  for(const p of s.providers){
   const l=linked[p.id],row=el('div',null,'token-row'),info=el('div',null,'row-info'),title=el('div',null,'row-title'),acts=el('div',null,'row-actions'),tag=el('span');
   pill(tag,!p.enabled?'Off':l?'Linked':'Not linked',!p.enabled?'neutral':l?'success':'warn');
   title.append(el('strong',p.name),' ',tag);
   info.append(title,el('small',p.issuer+' · '+(l?'signs in '+(l.email||'your account')+(l.last_seen?' · last used '+when(l.last_seen):''):'no account linked yet')));
   const b=(text,cls,f,label)=>{const x=el('button',text,cls+' sm');x.type='button';if(label)x.setAttribute('aria-label',label);x.onclick=run(f,'sso');acts.append(x);return x};
   if(p.enabled)b(l?'Link again':'Link my account',l?'ghost':'primary',async()=>{
    if(l&&!await askYesNo({title:'Link again?',text:'The account you sign in with at '+p.name+' replaces the one linked now.',yes:'Link again'}))return;
    location.assign((await api('sso_owner_link_begin',{id:p.id})).url);
   },(l?'Link again at ':'Link my account at ')+p.name);
   b('Check','ghost',async()=>{const r=await api('sso_provider_check',{id:p.id});note(r.ok?p.name+' answers, with '+r.keys+' signing key'+(r.keys===1?'':'s')+'.':p.name+': '+r.error,!r.ok)},'Check '+p.name);
   b('Edit','ghost',async()=>{
    ssoEditing=p;$('sso-name').value=p.name;$('sso-issuer').value=p.issuer;$('sso-client').value=p.client_id;$('sso-public').checked=p.auth==='none';
    $('sso-secret').value='';$('sso-secret').placeholder=p.has_secret?'Saved: leave empty to keep it':'';$('sso-secret').disabled=p.auth==='none';
    $('sso-form-h').textContent='Change '+p.name;$('sso-save').textContent='Save';$('sso-cancel').hidden=false;$('sso-form').scrollIntoView({block:'center'});
   },'Edit '+p.name);
   b(p.enabled?'Turn off':'Turn on','ghost',async()=>{
    ssoShow(await ssoSave({name:p.name,issuer:p.issuer,client_id:p.client_id,auth:p.auth,scopes:p.scopes,groups_claim:p.groups_claim,id:p.id,enabled:!p.enabled}));
    note(p.enabled?p.name+' is off: its button is gone and it signs nobody in.':p.name+' is on.');
   },(p.enabled?'Turn off ':'Turn on ')+p.name);
   if(l)b('Unlink','danger-ghost',async()=>{
    if(!await askYesNo({title:'Unlink your account at '+p.name+'?',text:'It stops signing you in. Your passkey or password keep working, and browsers already signed in stay signed in.',yes:'Unlink account',danger:true}))return;
    await api('sso_owner_unlink',{provider:p.id});ssoShow(await api('sso_settings'));note('Unlinked.');
   },'Unlink '+p.name);
   b('Remove','danger-ghost',async()=>{
    if(!await askYesNo({title:'Remove '+p.name+'?',text:l?'Your account there is unlinked with it.':'',yes:'Remove provider',danger:true}))return;
    await api('sso_provider_remove',{id:p.id});ssoShow(await api('sso_settings'));note('Removed.');
   },'Remove '+p.name);
   row.append(info,acts);rows.append(row);
  }
 }
 async function ssoSave(args){await api('sso_provider_set',args);return api('sso_settings')}
 $('sso-public').onchange=e=>{$('sso-secret').disabled=e.currentTarget.checked;if(e.currentTarget.checked)$('sso-secret').value=''};
 $('sso-cancel').onclick=ssoReset;
 $('sso-form').onsubmit=run(async()=>{
  const pub=$('sso-public').checked,p=ssoEditing;
  const args={name:$('sso-name').value.trim(),issuer:$('sso-issuer').value.trim(),client_id:$('sso-client').value.trim(),auth:pub?'none':'client_secret_basic',enabled:p?p.enabled:true};
  if(p)Object.assign(args,{id:p.id,scopes:p.scopes,groups_claim:p.groups_claim,auth:pub?'none':(p.auth==='none'?'client_secret_basic':p.auth)});
  if(pub)args.client_secret='';else if($('sso-secret').value||!p||p.auth==='none')args.client_secret=$('sso-secret').value;
  const s=await ssoSave(args);ssoReset();ssoShow(s);
  note(p?'Saved '+args.name+'.':'Added '+args.name+'. Now press Link my account and sign in there with your own account.');
 },'sso');

 stepupBanner(false);
 if(!embedded)api('hub_identity').then(h=>{document.title='Sign-in and passkeys · '+h.name}).catch(()=>{});   // the hub's name (Settings, then Name and links)
 $('test-signin').href=signinUrl(false);
 const load=async go=>{
  show(await api('login_status'));portalShow(await api('portal_status'));
  try{ssoShow(await api('sso_settings'))}catch(e){}   // your own provider (hub 1.47.0); a hub without it leaves the section hidden
  if(go){const target=where&&$(where);if(target)target.scrollIntoView()}   // the page grew after loading, so go back to the section asked for
 };
 const first=run(()=>load(true))();
 if(!embedded&&typeof reauth==='object')reauth.back=()=>{if(!state)run(()=>load(true))()};   // 1.231.0: signed in again before anything was drawn
 // The portal loads it again each time Settings, Your account opens, and can send a section to show.
 return {loaded:first,reload:()=>run(()=>load(false))(),go:section=>{where=section||'';const t=where&&$(where);if(t)t.scrollIntoView({block:'start'})}};
}
if(document.querySelector('main.login-setup'))loginSetupStart();
