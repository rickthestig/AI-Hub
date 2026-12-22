/* Settings, Integrations (hub 1.59.0; hubstore/webhooks.py, hubstore/chat_actions.py, docs/chat-and-webhooks.md). Three panels:
   - Event webhooks: signed events (Standard Webhooks) to the owner's own HTTPS addresses; add, change, pause or resume, test, rotate the
     secret (shown once), remove. Only the host and the last characters of an address are ever shown.
   - Chat actions: Slack and Teams, their signing secrets (write only), what chat may do and decide, on a multi-user hub who may link and what
     people may do; a link code for your own chat account (a fresh sign-in), and the linked chat accounts.
   - Daily digest: its time and zone, and Send now.
   Owners change settings; other hub admins whose role reads them see them, and every admin may link their own chat account.
   settings-page.js calls integrationsBuild and integrationsLoad. Every top-level name here starts with integrations or INTEGRATIONS. */
const INTEGRATIONS_APPS=[['slack','Slack'],['teams','Teams']];
let integrationsSeq=0;
function integrationsWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function integrationsField(text,control){const l=el('label',text);l.append(control);return l}
function integrationsInput(id,type,max){const i=document.createElement('input');i.id=id;i.type=type||'text';if(max)i.maxLength=max;i.autocomplete='off';i.spellcheck=false;return i}
function integrationsChecks(id,choices,chosen,disabled){
  const box=el('span',undefined,'integrations-checks');box.id=id;box.style.display='flex';box.style.flexWrap='wrap';box.style.gap='.4em 1.2em';
  for(const [v,t] of choices){const i=document.createElement('input');i.type='checkbox';i.value=v;i.checked=chosen.includes(v);i.disabled=!!disabled;const l=el('label',undefined,'inline');l.append(i,' '+t);box.append(l)}
  return box;
}
function integrationsPicked(box){return [...box.querySelectorAll('input[type=checkbox]')].filter(i=>i.checked).map(i=>i.value)}
function integrationsTick(id,text,on,disabled){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;i.disabled=!!disabled;const l=el('label',undefined,'inline');l.append(i,' '+text);return l}
function integrationsShowOnce(box,title,value,note,again){
  const pre=el('pre',value,'admins-code');pre.setAttribute('aria-label',title);
  const done=el('button','I copied it: hide it','sm');done.type='button';done.onclick=()=>{box.replaceChildren();if(again)again()};
  box.replaceChildren(el('p',note,'banner banner-warn'),pre,done);
}
function integrationsBuild(){
  if($('integrations-webhooks')||!$('settings-pane-integrations'))return;
  const w=settingsPanel('integrations','integrations-webhooks','Event webhooks','Your own systems hear when work is saved, handed off, approved, locked or signed in to: each event is a small JSON post signed with a secret only you and the receiver know (the Standard Webhooks format). Events carry names and states only, never files, prompts, replies or keys. Setup and the receiver\'s signature check: docs/chat-and-webhooks.md.');
  const list=el('div',undefined,'rows');list.id='integrations-webhook-list';
  const shown=el('div');shown.id='integrations-webhook-secret';
  const add=el('div');add.id='integrations-webhook-add';
  w.append(list,shown,add);
  const c=settingsPanel('integrations','integrations-chat','Chat actions','People linked to this hub can see what waits for a yes, approve or decline it, send a quick task and get the daily digest from Slack or Microsoft Teams. Each request is checked against the app\'s signature, and each person acts with the rights their hub account has now. Every action goes to the audit trail.');
  const body=el('div');body.id='integrations-chat-body';c.append(body);
  const d=settingsPanel('integrations','integrations-digest','Daily digest','A few lines once a day: saves, quick tasks, decisions, refused sign-ins, broken locks and what waits for a yes. It goes to every alert destination that ticks Daily digest (Settings menu, Alerts), such as a Slack or Teams channel.');
  const dbody=el('div');dbody.id='integrations-digest-body';d.append(dbody);
}
async function integrationsLoad(){
  integrationsBuild();
  if(!$('integrations-webhooks'))return;
  const seq=++integrationsSeq;
  const who=typeof portalWho==='function'?await portalWho():null;
  const may=op=>typeof portalMay!=='function'||portalMay(op,who);
  const [w,c,links,plist]=await Promise.all([may('webhooks_list')?api('webhooks_list').catch(()=>null):null,may('chat_settings')?api('chat_settings').catch(()=>null):null,may('chat_links_list')?api('chat_links_list').catch(()=>null):null,
    (typeof projects!=='undefined'&&projects.length?Promise.resolve(projects):api('list_projects').catch(()=>[]))]);
  if(seq!==integrationsSeq)return;
  const owner=typeof adminsIsOwner!=='function'||adminsIsOwner();
  integrationsWebhooks(w,owner,plist||[]);
  integrationsChat(c,links,owner);
  integrationsDigest(c,owner);
}
/* ---- event webhooks ---- */
function integrationsWebhookRow(h,w,owner,plist){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',h.name),' ',h.enabled?pill('On','success'):pill(h.paused||'Paused','warn'));
  if(!h.secret_ok)head.append(' ',pill('Secret does not open: add it again','danger'));
  const cats=h.events.join(', ')||'nothing';
  const only=h.projects.length?' · only '+h.projects.map(id=>(plist.find(p=>p.id===id)||{name:id}).name).join(', '):'';
  info.append(head,el('small',`${h.shown} · ${cats}${only}${h.people?' · names people':''}${h.allow_local?' · own network allowed':''}`,'muted'));
  const state=[`Sent ${h.sent}`,h.last_ok?'last delivered '+integrationsWhen(h.last_ok):'nothing delivered yet'];
  if(h.waiting)state.push(`${h.waiting} waiting`);
  if(h.missed)state.push(`${h.missed} missed (kept 3 days)`);
  if(h.skipped)state.push(`${h.skipped.count} of them refused by the receiver and skipped, the last ${h.skipped.type} of ${integrationsWhen(h.skipped.at)} (HTTP ${h.skipped.status})`);   // 1.238.0
  if(h.fails)state.push(`${h.fails} failed in a row: ${h.last_error||'HTTP '+h.last_status}`+(h.next_try?', next try '+integrationsWhen(h.next_try):''));
  if(h.old_secret_until)state.push('old secret also signs until '+integrationsWhen(h.old_secret_until));
  info.append(el('small',state.join(' · '),h.fails?'':'muted'));
  const acts=el('span',undefined,'row-actions');
  if(owner){
    const test=el('button','Test','sm');test.type='button';
    test.onclick=busyHandler(test,async()=>{const r=await api('webhook_test',{id:h.id});notice(r.ok?`Test delivered (HTTP ${r.status}).`:`The test did not arrive: ${r.error||'HTTP '+r.status}.`,!r.ok)});
    const pause=el('button',h.enabled?'Pause':'Resume','sm');pause.type='button';
    pause.onclick=busyHandler(pause,async()=>{await api('webhook_set',{id:h.id,enabled:!h.enabled});notice(h.enabled?`${h.name} is paused; events wait for 3 days.`:`${h.name} resumed; what waited is sent now.`);await integrationsLoad()});
    const edit=el('button','Change','sm');edit.type='button';edit.onclick=()=>integrationsWebhookForm(w,plist,h);
    const keep=el('select',undefined,'sm');keep.setAttribute('aria-label','How long the old secret keeps signing');
    for(const hours of w.rotate_hours){const o=el('option',hours?`Old secret signs for ${hours===1?'1 hour':hours<48?hours+' hours':hours/24+' days'}`:'Old secret stops at once');o.value=String(hours);o.selected=hours===24;keep.append(o)}
    const rot=el('button','Rotate secret','sm');rot.type='button';
    rot.onclick=busyHandler(rot,async()=>{
      const hours=keep.value;   // hub 1.226.0: read before the question, which no longer blocks the page
      if(!await askYesNo({title:`Make a new signing secret for ${h.name}?`,text:`Put the new one in the receiver; the old one ${hours==='0'?'stops signing at once':'keeps signing too until then'}.`,yes:'Rotate secret'}))return;
      const r=await api('webhook_secret_rotate',{id:h.id,keep_old_hours:Number(hours)});
      integrationsShowOnce($('integrations-webhook-secret'),'Signing secret',r.secret,`The new signing secret for ${h.name}. It is shown only this once: put it in the receiver now.`,integrationsLoad);
      notice('New secret made. Copy it now.');
    });
    const rm=el('button','Remove','sm danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove the webhook ${h.name}?`,text:'Nothing more is sent to it.',yes:'Remove webhook',danger:true}))return;await api('webhook_remove',{id:h.id});notice('Webhook removed.');await integrationsLoad()});
    acts.append(test,pause,edit,keep,rot,rm);
  }
  row.append(icon('handoff','row-ico'),info,acts);
  return row;
}
function integrationsWebhookForm(w,plist,h){
  const box=$('integrations-webhook-add');if(!box)return;
  const f=el('form');
  const url=integrationsInput('integrations-wh-url','url',2000);url.required=!h;url.placeholder=h?'Leave empty to keep '+h.shown:'https://receiver.example.com/aihub';
  const name=integrationsInput('integrations-wh-name','text',60);name.value=h?h.name:'';
  const cats=integrationsChecks('integrations-wh-events',Object.entries(w.events).map(([k,v])=>[k,k[0].toUpperCase()+k.slice(1)+': '+v]),h?h.events:Object.keys(w.events));
  const pick=document.createElement('select');pick.multiple=true;pick.id='integrations-wh-projects';pick.size=Math.min(5,Math.max(2,plist.length));
  for(const p of plist.filter(p=>!p.archived)){const o=el('option',p.name);o.value=p.id;o.selected=!!(h&&h.projects.includes(p.id));pick.append(o)}
  const people=integrationsTick('integrations-wh-people','Name who did it (person, key, agent and computer)',h?h.people:!w.multi);
  const local=integrationsTick('integrations-wh-local','Allow my own network (private addresses, Tailscale, plain http)',h?h.allow_local:false);
  const save=el('button',h?'Save changes':'Add webhook','primary');save.type='submit';
  const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>integrationsWebhookAddButton(w,plist);
  const acts=el('div',undefined,'actions start');acts.append(save,cancel);
  f.append(el('h4',h?'Change '+h.name:'Add a webhook'),integrationsField('Receiver address',url),integrationsField('Name',name),el('p','Events','small-note'),cats,
    integrationsField('Only these projects (choose none for every project)',pick),people,local,acts);
  f.onsubmit=busyHandler(save,async()=>{
    const events=integrationsPicked(cats);if(!events.length)throw Error('Tick at least one kind of event.');
    const args={name:name.value.trim(),events,projects:[...pick.selectedOptions].map(o=>o.value),people:people.querySelector('input').checked,allow_local:local.querySelector('input').checked};
    if(h){if(url.value.trim())args.url=url.value.trim();await api('webhook_set',{id:h.id,...args});notice('Webhook saved.');await integrationsLoad();return}
    const r=await api('webhook_add',{url:url.value.trim(),...args});
    await integrationsLoad();
    integrationsShowOnce($('integrations-webhook-secret'),'Signing secret',r.secret,`The signing secret for ${r.name}. It is shown only this once: put it in the receiver now, then send a test.`,null);
    notice('Webhook added. Copy its secret now.');
  });
  box.replaceChildren(f);url.focus();
}
function integrationsWebhookAddButton(w,plist){
  const box=$('integrations-webhook-add');if(!box)return;
  const b=el('button','Add a webhook');b.type='button';b.disabled=w.webhooks.length>=w.max;b.onclick=()=>integrationsWebhookForm(w,plist,null);
  const acts=el('div',undefined,'actions start');acts.append(b);box.replaceChildren(acts);
}
function integrationsWebhooks(w,owner,plist){
  const list=$('integrations-webhook-list');
  if(!w){list.replaceChildren(el('p','Event webhooks are not available to you here.','muted small-note'));$('integrations-webhook-add').replaceChildren();return}
  list.replaceChildren(...w.webhooks.map(h=>integrationsWebhookRow(h,w,owner,plist)));
  if(!w.webhooks.length)list.append(el('p','No webhooks yet.','muted small-note'));
  if(w.multi)list.append(el('p','On a hub for more than one person, events name who did it only for webhooks set to name people.','muted small-note'));
  if(owner)integrationsWebhookAddButton(w,plist);else $('integrations-webhook-add').replaceChildren();
}
/* ---- chat actions ---- */
function integrationsChatApp(app,label,a,owner){
  const box=el('div',undefined,'integrations-app');box.style.marginTop='.8em';
  const head=el('h4');head.append(label,' ',a.on?pill('On','success'):pill('Off','neutral'));
  if(a.secret_set&&!a.secret_ok)head.append(' ',pill('Secret does not open: enter it again','danger'));
  const url=el('p','','small-note');url.append(label==='Slack'?'Slash command and interactivity URL: ':'Outgoing webhook callback URL: ',el('code',new URL(a.path,document.baseURI).href));
  const seen=el('p',a.seen?'Last good request '+integrationsWhen(a.seen)+'.':'No good request yet.','muted small-note');
  box.append(head,url,seen);
  if(!owner)return box;
  const f=el('form');
  const secret=integrationsInput(`integrations-${app}-secret`,'password',200);secret.placeholder=a.secret_set?'Saved: leave empty to keep it':'';
  const on=integrationsTick(`integrations-${app}-on`,'Turn '+label+' on',a.on);
  const fields=[integrationsField(app==='slack'?'Signing secret (Basic Information, App Credentials)':'Security token (shown when you made the outgoing webhook)',secret)];
  let name=null;
  if(app==='teams'){name=integrationsInput('integrations-teams-name','text',40);name.value=a.name||'AI Hub';fields.push(integrationsField('Outgoing webhook name (what people type after @)',name))}
  const save=el('button','Save '+label,'primary');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);
  if(a.secret_set){
    const rm=el('button','Remove secret','danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove the ${label} secret?`,text:`${label} is turned off and its requests are turned away.`,yes:'Remove secret',danger:true}))return;await api('chat_settings_set',{[app+'_secret']:''});notice(label+' turned off.');await integrationsLoad()});
    acts.append(rm);
  }
  f.append(...fields,on,acts);
  f.onsubmit=busyHandler(save,async()=>{
    const args={};
    if(secret.value.trim())args[app+'_secret']=secret.value.trim();
    if(name)args.teams_name=name.value;
    args[app+'_on']=on.querySelector('input').checked;
    await api('chat_settings_set',args);secret.value='';notice(label+' saved.');await integrationsLoad();
  });
  box.append(f);return box;
}
function integrationsChat(c,links,owner){
  const body=$('integrations-chat-body');
  if(!c){body.replaceChildren(integrationsMine(true));return}   // a people admin: no settings to read, but their own chat account to link
  const kids=[];
  for(const [app,label] of INTEGRATIONS_APPS)kids.push(integrationsChatApp(app,label,c.apps[app],owner));
  kids.push(el('p','Behind a reverse proxy (nginx, Caddy, Traefik or SWAG) with its own login in front of the portal, the chat address needs its own location block (docs/chat-and-webhooks.md), because Slack and Teams sign their requests instead of signing in.','muted small-note'));
  // what chat may do
  const f=el('form');f.style.marginTop='.8em';
  const acts=integrationsChecks('integrations-chat-actions',Object.entries(c.choices.actions),c.actions,!owner);
  const kinds=integrationsChecks('integrations-chat-kinds',Object.entries(c.choices.approve_kinds),c.approve_kinds,!owner);
  f.append(el('h4','What chat may do'),acts,el('h4','What chat may decide'),el('p','A computer\'s sign-in is always approved in the portal. A deploy is approved only for the revision named.','muted small-note'),kinds);
  let linkBy=null,peopleMay=null;
  if(c.multi){
    linkBy=document.createElement('select');linkBy.id='integrations-chat-link-by';linkBy.disabled=!owner;
    for(const [v,t] of [['owner','The hub account and hub admins only'],['people','Also people, from their own page']]){const o=el('option',t);o.value=v;o.selected=c.link_by===v;linkBy.append(o)}
    peopleMay=integrationsChecks('integrations-chat-people',Object.entries(c.choices.people_may),c.people_may,!owner);
    f.append(el('h4','People (not hub admins)'),integrationsField('Who may link a chat account',linkBy),el('p','What people may do from chat, with their own rights: what waits for them, a yes or no in projects they maintain, quick tasks through their own key.','muted small-note'),peopleMay);
  }
  if(owner){
    const save=el('button','Save what chat may do');save.type='submit';
    const row=el('div',undefined,'actions start');row.append(save);f.append(row);
    f.onsubmit=busyHandler(save,async()=>{
      const args={actions:integrationsPicked(acts),approve_kinds:integrationsPicked(kinds)};
      if(linkBy)args.link_by=linkBy.value;if(peopleMay)args.people_may=integrationsPicked(peopleMay);
      await api('chat_settings_set',args);notice('Chat actions saved.');await integrationsLoad();
    });
  }
  kids.push(f);
  kids.push(integrationsMine(INTEGRATIONS_APPS.some(([a])=>c.apps[a].on)),...integrationsLinks(links,owner));
  body.replaceChildren(...kids);
}
function integrationsMine(any){
  const mine=el('div');mine.style.marginTop='.8em';
  const code=el('div');code.id='integrations-chat-code';
  const make=el('button','Link my chat account');make.type='button';make.disabled=!any;
  make.onclick=busyHandler(make,async()=>{
    const r=await api('chat_link_code',{});
    const lines=Object.entries(r.type_in).map(([a,t])=>{const p=el('p','','small-note');p.append((INTEGRATIONS_APPS.find(x=>x[0]===a)||[a,a])[1]+': ',el('code',t));return p});
    const done=el('button','Done','sm');done.type='button';done.onclick=()=>{code.replaceChildren();integrationsLoad()};
    code.replaceChildren(el('p',r.note,'banner banner-warn'),el('pre',r.code,'admins-code'),...lines,done);
  });
  const row=el('div',undefined,'actions start');row.append(make);
  mine.append(el('h4','Your chat account'),el('p',any?'Make a one-time code, then type it in Slack or Teams. That chat account then acts as you, here.':'Turn Slack or Teams on first.','muted small-note'),row,code);
  return mine;
}
function integrationsLinks(links,owner){
  const kids=[];
  const list=el('div',undefined,'rows');
  for(const l of (links&&links.links)||[]){
    const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',l.chat_name||'(no name)'),' ',pill(l.app_name,'neutral'));
    info.append(head,el('small',`Acts as ${l.name} · linked ${integrationsWhen(l.created)} · last used ${integrationsWhen(l.last_used)}`,'muted'));
    const a=el('span',undefined,'row-actions');
    if(owner){
      const rm=el('button','Unlink','sm danger-ghost');rm.type='button';
      rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Unlink ${l.chat_name||'this chat account'}?`,text:'It can do nothing more until linked again.',yes:'Unlink account',danger:true}))return;await api('chat_link_remove',{id:l.id});notice('Unlinked.');await integrationsLoad()});
      a.append(rm);
    }
    r.append(icon('user','row-ico'),info,a);list.append(r);
  }
  if(links&&!links.links.length)list.append(el('p','No chat account is linked yet.','muted small-note'));
  if(links)kids.push(el('h4','Linked chat accounts'),list);
  return kids;
}
/* ---- daily digest ---- */
function integrationsDigest(c,owner){
  const body=$('integrations-digest-body');
  if(!c){body.replaceChildren();return}
  const d=c.digest,kids=[];
  kids.push(el('p',d.on?`On: next one ${integrationsWhen(d.next)}.`:'Off.','small-note'));
  const shown=el('div');shown.id='integrations-digest-shown';
  if(owner){
    const f=el('form');
    const on=integrationsTick('integrations-digest-on','Send the daily digest',d.on);
    const time=integrationsInput('integrations-digest-time','time');time.value=String(d.hour).padStart(2,'0')+':'+String(d.minute).padStart(2,'0');
    const zone=integrationsInput('integrations-digest-tz','text',64);
    const here=(Intl.DateTimeFormat().resolvedOptions().timeZone)||'UTC';
    zone.value=d.tz&&d.tz!=='UTC'?d.tz:here;
    const pair=el('div',undefined,'field-pair');pair.append(integrationsField('Time',time),integrationsField('Time zone',zone));
    const save=el('button','Save digest','primary');save.type='submit';
    const now=el('button','Send now');now.type='button';
    now.onclick=busyHandler(now,async()=>{
      const r=await api('chat_digest_send_now');
      shown.replaceChildren(el('p',r.title,'small-note'),el('p',r.body,'muted small-note'));
      notice(r.sent?'Digest sent.':'Shown here; no alert destination that is on ticks Daily digest (Settings menu, Alerts).',!r.sent);
    });
    const acts=el('div',undefined,'actions start');acts.append(save,now);
    f.append(on,pair,acts);
    f.onsubmit=busyHandler(save,async()=>{
      const [hh,mm]=(time.value||'09:00').split(':').map(Number);
      await api('chat_settings_set',{digest_on:on.querySelector('input').checked,digest_hour:hh,digest_minute:mm,digest_tz:zone.value.trim()||'UTC',digest_utc_offset:-new Date().getTimezoneOffset()});
      notice('Digest saved.');await integrationsLoad();
    });
    kids.push(f);
  }
  kids.push(shown);
  body.replaceChildren(...kids);
}
