/* Your account (hub 1.107.0; hubstore/accounts.py, docs/accounts.md): the "Your account" panel on Settings, Your account (on General before 1.115.0). Shows whose account this
   portal is (the hub's own account, or the admin's own on a hub for more than one person), every key on it, computers and connected apps
   apart, each with a Rename, and whether the look and view choices follow you to your other devices (static/js/prefs-sync.js does the
   syncing). The owner of a hub for more than one person also sets the rules for people here: whether their choices may sync and how many keys
   each may add. settings-page.js calls accountBuild and accountLoad. Every top-level name here starts with account. */
let accountSeq=0;
function accountMay(op){return typeof portalMay!=='function'||portalMay(op)}
function accountBuild(){
  if($('settings-account')||!$('settings-pane-account'))return null;
  const p=settingsPanel('account','settings-account','Your account','One account for all your computers and apps: each keeps its own key, and your theme, colours and views can follow you from one device to the next.');
  const body=el('div');body.id='account-body';p.append(body);
  return p;
}
async function accountLoad(){
  if(!accountBuild()&&!$('settings-account'))return;
  const seq=++accountSeq,p=$('settings-account');
  if(!accountMay('account_get')){p.hidden=true;return}
  const a=await api('account_get').catch(()=>null);
  if(seq!==accountSeq)return;
  p.hidden=!a;if(a)accountRender(a);
}
function accountWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
async function accountDo(op,args,said){
  const a=await api(op,args);
  if(said)notice(said);
  if(a&&a.account)accountRender(a);else await accountLoad();
}
function accountKeyRow(k){
  const row=el('div',undefined,'backup-line');row.style.flexWrap='wrap';row.style.alignItems='center';
  const name=el('strong',k.label||k.id);
  const bits=[k.kind==='app'?'connected app':'computer',k.read_only?'read only':'','last used '+accountWhen(k.last_seen)].filter(Boolean).join(' · ');
  row.append(name,el('span',bits,'muted small-note'));
  if(accountMay('account_key_rename')){
    const b=el('button','Rename','sm ghost');b.type='button';
    b.onclick=()=>{
      const input=document.createElement('input');input.value=k.label||'';input.maxLength=100;input.setAttribute('aria-label','New name for '+(k.label||k.id));
      const save=el('button','Save','sm');save.type='button';const cancel=el('button','Cancel','sm ghost');cancel.type='button';
      save.onclick=busyHandler(save,()=>accountDo('account_key_rename',{id:k.id,label:input.value},'Renamed.'));
      input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();save.click()}if(e.key==='Escape')cancel.click()};
      cancel.onclick=()=>row.replaceWith(accountKeyRow(k));
      row.replaceChildren(input,save,cancel);input.focus();
    };
    row.append(b);
  }
  return row;
}
function accountRender(a){
  const body=$('account-body');if(!body)return;
  const kids=[],mayEdit=accountMay('account_set');
  // whose account
  const who=el('p','','small-note');who.append(el('span','Account: ','muted'),el('strong',a.name||(a.kind==='owner'?'This hub\'s account':'You')));
  if(a.kind==='owner')who.append(el('span',' (the hub\'s own account: every key that does not belong to a person)','muted'));
  kids.push(who);
  // 1.115.0: an account set up with one way in is told what is missing, with a link to add it (first-run setup offers both; Settings later).
  const miss=a.sign_in&&a.sign_in.missing||[];
  if(miss.length){
    const n=el('p','','banner banner-info small-note'),go=el('a',miss[0]==='passkey'?'Add a passkey':'Add a password and authenticator');
    go.href='#settings/account/signin/'+(miss[0]==='passkey'?'passkeys':'password');
    n.append('Finish setting up your account: it has '+(miss[0]==='passkey'?'a password but no passkey':'a passkey but no password')+'. A second way in keeps a lost phone or key from locking you out. ',go);
    kids.push(n);
  }
  if(a.kind==='owner'&&mayEdit){
    const input=document.createElement('input');input.value=a.name||'';input.maxLength=80;input.placeholder='A name for this account';input.id='account-name';
    const save=el('button','Save name','sm');save.type='button';
    save.onclick=busyHandler(save,()=>accountDo('account_set',{name:input.value},'Saved.'));
    const line=el('div',undefined,'actions start');line.append(settingsField('Account name',input),save);kids.push(line);
  }
  // keys
  kids.push(el('h4',`Computers (${a.computers}) and connected apps (${a.apps})`));
  if(!a.keys.length)kids.push(el('p','No keys yet. Add a computer on Connect devices, or connect an app such as Claude.','muted small-note'));
  const list=el('div',undefined,'rows');list.id='account-keys';
  for(const k of a.keys)list.append(accountKeyRow(k));
  kids.push(list);
  if(a.keys.length>4&&typeof fold==='function')setTimeout(()=>fold(list,{keep:4,noun:'keys',key:'account-keys'}));
  kids.push(el('p','Each computer and app keeps its own key, so you can rename, limit or revoke one without touching the others. Revoke keys on Connect devices.','muted small-note'));
  // syncing
  kids.push(el('h4','Sync across devices'));
  const state=el('p','','small-note');
  state.append(el('span','Theme, colours, motion and views: ','muted'),pill(a.sync?'follow you':'this browser only',a.sync?'success':'neutral'));
  if(a.why)state.append(el('span',' · '+a.why,'muted'));
  if(a.sync&&a.prefs)state.append(el('span',` · ${a.prefs} choice${a.prefs===1?'':'s'} kept on your account`,'muted'));
  kids.push(state);
  if(mayEdit){
    const acts=el('div',undefined,'actions start');
    const flip=el('button',a.sync_choice?'Stop syncing':'Sync across devices','sm');flip.type='button';
    flip.onclick=busyHandler(flip,async()=>{await accountDo('account_set',{sync:!a.sync_choice},a.sync_choice?'Syncing is off: each browser keeps its own choices.':'Syncing is on.');if(!a.sync_choice&&typeof prefsSync==='object')prefsSync.pull()});
    acts.append(flip);
    if(a.sync){
      const copy=el('button','Use this browser\'s look everywhere','sm ghost');copy.type='button';
      copy.onclick=busyHandler(copy,async()=>{
        if(typeof prefsSyncSeed!=='function')throw Error('Syncing did not load in this browser.');
        const r=await prefsSyncSeed();
        if(!r.on)throw Error(r.why||'Syncing is off.');
        notice(r.sent?`Copied ${r.sent} choice${r.sent===1?'':'s'} from this browser to your account. Your other devices pick them up within a minute.`:'Nothing new to copy, or it did not go through. Try again in a moment.');
        await accountLoad();
      });
      acts.append(copy);
    }
    if(a.prefs&&accountMay('account_prefs_clear')){
      const clear=el('button','Clear and stop syncing','sm ghost');clear.type='button';
      clear.onclick=busyHandler(clear,async()=>{await api('account_prefs_clear');notice('Cleared. Each browser keeps what it shows now.');await accountLoad()});
      acts.append(clear);
    }
    kids.push(acts);
  }
  // rules for people (hubs for more than one person)
  if(a.rules&&a.may_rules&&accountMay('accounts_settings_set')){
    kids.push(el('h4','Rules for people'));
    const sync=document.createElement('input');sync.type='checkbox';sync.checked=a.rules.people_sync;sync.id='account-people-sync';
    const syncL=el('label');syncL.append(sync,' People\'s theme, colours and views may follow them to their other devices');
    sync.onchange=run(()=>accountDo('accounts_settings_set',{people_sync:sync.checked},'Saved.'));
    const max=document.createElement('select');max.id='account-people-keys';
    for(const n of a.rules.keys_choices){const o=document.createElement('option');o.value=String(n);o.textContent=n?`Up to ${n} keys each`:'No limit';o.selected=n===a.rules.people_keys_max;max.append(o)}
    max.onchange=run(()=>accountDo('accounts_settings_set',{people_keys_max:Number(max.value)},'Saved.'));
    kids.push(syncL,settingsField('Keys a person may add (computers and apps together)',max));
    kids.push(el('p','A limit stops a person adding keys or connecting apps past it; keys already made stay. Keys an admin makes for them, and the hub\'s own keys, are not limited.','muted small-note'));
  }else if(a.rules){
    kids.push(el('p',a.rules.people_keys_max?`People may add up to ${a.rules.people_keys_max} keys each.`:'People may add as many keys as they need.','muted small-note'));
  }
  body.replaceChildren(...kids);
}
