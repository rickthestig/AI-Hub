/* Key hygiene (hub 1.51.0, hubstore/key_hygiene.py): the "Key hygiene" panel on Settings, Security (the longest life of keys and apps, the
   reminder, people's keys on a multi-user hub, and one button that revokes every key and app of the hub account), each key's last use, when to
   replace it and its networks on Connections (connections.js calls keyHygieneRow), Replace key and Networks there, and a person's
   "Revoke all keys and apps" on Settings, People (people.js calls keyHygienePersonButton). settings-page.js calls keyHygieneBuild and
   keyHygieneLoad. Every top-level name here starts with keyHygiene or KEY_HYGIENE. */
const KEY_HYGIENE_FIELDS=[['max_days','Longest life of a computer\'s key (days, 0 for no limit)',3650],['app_max_days','Longest an app stays connected (days, 0 for no limit)',3650],
  ['remind_days','Remind this many days before a key stops (0 for no reminder)',90]];
const KEY_HYGIENE_PEOPLE=[['people_max_days','Longest life of people\'s keys and apps (days, 0 for the same as above)',3650]];
function keyHygieneDate(t){return fmtDate(t)}   // hub 1.217.0: static/js/display.js
function keyHygieneBits(k){   // a key's last use, when to replace it, its networks and a replacement under way, as short phrases
  const bits=[];
  if(k.last_used)bits.push('last used '+ago(k.last_used)+(k.last_address?' from '+k.last_address:''));
  if(k.replace_by)bits.push(k.replace_state==='stopped'?'stopped: older than the longest life':(k.id||'').startsWith('oc_')?'connect again by '+keyHygieneDate(k.replace_by):'replace by '+keyHygieneDate(k.replace_by));
  if((k.networks||[]).length)bits.push('only from '+k.networks.join(', '));
  if(k.replaced)bits.push('being replaced: works until '+new Date(k.replaced.until*1000).toLocaleString()+' or soon after the new key is used');
  if(k.replace_asked&&!k.replaced)bits.push('the computer replaces its key at its next check-in');
  return bits;
}
function keyHygieneRow(k,head,info,more,reload,app){   // Connections: the key's hygiene line, a pill when it is due or stopped, and its buttons
  const bits=keyHygieneBits(k);
  if(bits.length)info.append(el('small',bits.join(' · '),'muted row-hygiene'));
  if(k.replace_state==='stopped')head.append(' ',pill('too old','danger'));else if(k.replace_state==='due')head.append(' ',pill(app?'connect again soon':'replace soon','warn'));
  if(!app&&!k.replaced){const b=el('button','Replace key','sm');b.type='button';b.title='A new key with the same name and settings; the old one stops soon after';b.onclick=busyHandler(b,()=>keyHygieneReplace(k,info,reload));more.append(b)}
  const n=el('button','Networks','sm');n.type='button';n.title='Where this '+(app?'app':'key')+' may be used from';n.onclick=busyHandler(n,()=>keyHygieneNets(k,reload));more.append(n);
}
async function keyHygieneReplace(k,box,reload){
  const self=k.enrolled&&k.info&&k.info.client&&!olderVersion(k.info.client,'aihub-1.22.0');
  // hub 1.226.0: "no" (Make it here, or Escape) goes on to the second question, as Cancel did in the browser's own box
  if(self&&await askYesNo({title:`Let ${k.label} replace its own key?`,text:`It does so at its next check-in (within about ten minutes). Nobody sees the new key.\n\nOr make the new key here instead, shown once.`,yes:'Let it replace',no:'Make it here'})){
    await api('key_rotate',{id:k.id,mode:'ask'});notice(`${k.label} replaces its key at its next check-in.`);await reload();return;
  }
  if(!await askYesNo({title:`Make a new key for ${k.label} now?`,text:'It keeps the same name, permissions, projects and settings. Put it on that computer (aihub.py setup --paste); the old key stops ten minutes after the new one is first used, or in 7 days.',yes:'Make new key'}))return;
  const r=await api('key_rotate',{id:k.id,mode:'now'});
  await reload();
  keyHygieneShow(r.token,`New key for ${r.label}. Copy it now: it is not shown again. On that computer run aihub.py setup --paste and paste it, or put it in its config.json as the token.`);
}
function keyHygieneShow(token,text){   // a new key's secret, once, at the top of Your computers
  if(typeof popupCloseAll==='function')popupCloseAll();   // 1.74.0: Replace key can be pressed in a computer's Details pop-up; the key shows on the page
  const old=$('key-hygiene-shown');if(old)old.remove();
  const box=el('div',undefined,'key-hygiene-shown');box.id='key-hygiene-shown';
  const pre=el('pre',token,'admins-code');pre.setAttribute('aria-label','New key');
  const copy=el('button','Copy key','sm');copy.type='button';copy.onclick=run(async()=>{await navigator.clipboard.writeText(token);notice('Key copied.')});
  const hide=el('button','I saved it: hide the key','sm');hide.type='button';hide.onclick=()=>box.remove();
  const acts=el('div',undefined,'actions start');acts.append(copy,hide);
  box.append(el('p',text,'small-note'),pre,acts);
  const where=$('tokens');if(where)where.before(box);else document.body.append(box);
  notice('Key replaced. Copy the new key now.');
}
async function keyHygieneNets(k,reload){
  const now=(k.networks||[]).join(', '),name=k.label||k.name;
  const text=await askText({title:`Where may ${name} be used from?`,label:'Addresses or ranges, separated with commas',hint:`For example 203.0.113.0/24, "local" for your own network, "anthropic" for Claude's connectors. Leave it empty for anywhere.`,value:now,yes:'Save'});
  if(text===null)return;
  const networks=text.split(/[\s,]+/).map(s=>s.trim()).filter(Boolean);
  let r=await api('key_nets_set',{id:k.id,networks});
  if(!r.saved){if(!await askYesNo({text:r.warning,yes:'Save anyway'}))return;r=await api('key_nets_set',{id:k.id,networks,confirm:true})}
  notice(r.networks.length?`${name} works only from ${r.networks.join(', ')}.`:`${name} works from anywhere again.`);
  await reload();
}
async function keyHygieneRevokeAll(user,name,after){   // every key and app of a person (user) or of the hub account (''), after a preview
  const p=await api('keys_revoke_all',{user,confirm:false});
  if(!p.count){notice((user?name:'The hub account')+' has no keys or apps to revoke.');return}
  const list=[p.computers.length?'computers: '+p.computers.join(', '):'',p.apps.length?'apps: '+p.apps.join(', '):'',p.portal?'their team sign-in (every browser of theirs signs out)':''].filter(Boolean).join('\n');
  if(!await askYesNo({title:`Revoke every key and app of ${user?name:'the hub account'}?`,text:`${p.count} in all:\n${list}${p.warnings.length?'\n\n'+p.warnings.join('\n'):''}\n\nThey stop at once. Computers sign in again with a code; apps connect again.`,yes:'Revoke all',danger:true}))return;
  const r=await api('keys_revoke_all',{user,confirm:true});
  notice(`Revoked ${r.revoked} key${r.revoked===1?'':'s'} and app${r.revoked===1?'':'s'} of ${user?name:'the hub account'}.`);
  if(after)await after();
}
function keyHygienePersonButton(u,after){   // Settings, People: one person's row
  const b=el('button','Revoke all keys and apps','sm danger-ghost');b.type='button';
  b.title=`Revoke every key and app of ${u.name} and sign them out everywhere; they are not disabled and can sign in again`;
  b.onclick=busyHandler(b,()=>keyHygieneRevokeAll(u.id,u.name,after));
  return b;
}
function keyHygieneBuild(){
  if($('settings-key-hygiene')||!$('settings-pane-security'))return;
  const p=settingsPanel('security','settings-key-hygiene','Key hygiene','How long a key may be used before it must be replaced, and a reminder before then. A computer with client aihub-1.22.0 or later replaces its own key before the reminder would go. A new or changed limit counts from the moment you save it, so no key stops at once. Each key\'s last use and its networks are on Connect devices, under Details.');
  const form=el('form');form.id='key-hygiene-form';
  const box=el('div',undefined,'field-pair');
  for(const [k,label,max] of [...KEY_HYGIENE_FIELDS,...KEY_HYGIENE_PEOPLE]){
    const i=document.createElement('input');i.type='number';i.min=0;i.max=max;i.step=1;i.id='key-hygiene-'+k;
    const f=settingsField(label,i);f.id='key-hygiene-field-'+k;box.append(f);
  }
  const nets=document.createElement('textarea');nets.id='key-hygiene-people_nets';nets.rows=2;nets.spellcheck=false;nets.placeholder='local\nanthropic\n203.0.113.0/24';
  const netsField=settingsField('People\'s keys and apps only from these networks (one a line; empty for anywhere)',nets);netsField.id='key-hygiene-field-people_nets';
  const save=el('button','Save','primary');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);
  form.append(box,netsField,acts);
  form.onsubmit=busyHandler(save,async()=>{
    const was=form._was||{},changed={};
    for(const [k] of [...KEY_HYGIENE_FIELDS,...KEY_HYGIENE_PEOPLE]){const i=$('key-hygiene-'+k);if(!i.closest('label').hidden&&i.value!==''&&Number(i.value)!==was[k])changed[k]=Number(i.value)}
    if(!netsField.hidden){const list=nets.value.split('\n').map(s=>s.trim()).filter(Boolean);if(list.join('\n')!==(was.people_nets||[]).join('\n'))changed.people_nets=list}
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    keyHygieneFill(await api('key_hygiene_set',changed),true);notice('Saved key hygiene.');
  });
  const state=el('div');state.id='key-hygiene-state';
  const all=el('button','Revoke every key and app','danger-ghost');all.type='button';
  all.title='A lost laptop or a leaked key: every key and app of the hub account stops at once (this portal\'s own sign-in stays)';
  all.onclick=busyHandler(all,()=>keyHygieneRevokeAll('','',keyHygieneLoad));
  const lost=el('div',undefined,'actions start');lost.append(all);
  p.append(form,state,el('p','Lost a computer or leaked a key? Revoke every key and app of the hub account at once, then sign your computers in again. A person\'s keys are revoked on their row in People.','muted small-note'),lost);
  return p;
}
function keyHygieneFill(s,saved=false){
  refreshDraftForm($('key-hygiene-form'),()=>keyHygieneFillFields(s),saved);
}
function keyHygieneFillFields(s){
  const form=$('key-hygiene-form');if(!form||!s)return;
  form._was=Object.assign({},s);
  for(const [k] of KEY_HYGIENE_FIELDS)$('key-hygiene-'+k).value=s[k];
  for(const [k] of KEY_HYGIENE_PEOPLE){$('key-hygiene-field-'+k).hidden=!s.multi;if(s.multi)$('key-hygiene-'+k).value=s[k]}
  $('key-hygiene-field-people_nets').hidden=!s.multi;if(s.multi)$('key-hygiene-people_nets').value=(s.people_nets||[]).join('\n');
  const lines=[];
  if(s.stopped.length)lines.push(['Stopped, too old: '+s.stopped.map(k=>k.label).join(', ')+'. Sign those computers in again, or connect those apps again.',true]);
  if(s.due.length)lines.push(['Due soon: '+s.due.map(k=>k.label+' ('+keyHygieneDate(k.replace_by)+')').join(', ')+'.',true]);
  if((s.max_days||s.people_max_days)&&(s.old_clients||[]).length)lines.push(['These computers run a client older than aihub-1.22.0 and cannot replace their own key: '+s.old_clients.join(', ')+'. Update them (Connections, Update all computers).',true]);
  if(s.replacing)lines.push([`${s.replacing} key${s.replacing===1?' is':'s are'} being replaced.`]);
  if(s.limited)lines.push([`${s.limited} key${s.limited===1?' has':'s have'} a network limit (Connections, Networks).`]);
  if(!lines.length)lines.push([s.max_days||s.app_max_days?'Every key is inside its longest life.':'No longest life is set: keys work until you revoke them.']);
  $('key-hygiene-state').replaceChildren(...lines.map(([t,warn])=>el('p',t,warn?'small-note warn-text':'muted small-note')));
}
async function keyHygieneLoad(){
  if(!keyHygieneBuild()&&!$('settings-key-hygiene'))return;
  keyHygieneFill(await api('key_hygiene_settings'));
}
