/* Encryption (hub 1.102.0; hubstore/atrest.py, hubweb/transport.py, docs/encryption.md): the "Encryption" panel on Settings, Security.
   Shows what the hub keeps encrypted, its backups, the disk under its data folder and keys seen over plain HTTP, and lets the owner turn
   encryption on or off (with a fresh sign-in), show the recovery key and mark it written down. Turning it on waits until the recovery key is
   written down, because without it nothing encrypted opens if the web token is lost. settings-page.js calls encryptionBuild and
   encryptionLoad. Every top-level name here starts with encryption. */
let encryptionSeq=0;
const ENCRYPTION_WHAT='Stored secrets are alert and webhook addresses, the audit forward header, bucket secrets, sign-in provider secrets and authenticator secrets. A recovery key you write down opens them if the web token is ever lost.';
/* hub 1.312.6: what is encrypted now, in one sentence: it is the panel's line while it is closed (static/js/part-folds.js), which said yes on every hub. */
function encryptionSaid(s){
  if(s.data_key.opens===false)return 'The encrypted values do not open with this hub\'s web token.';
  if(!s.on)return 'Off: the secrets this hub stores and its new backups are kept as plain text.';
  const plain=s.secrets&&s.secrets.plain,backups=s.backups?s.recovery_key.saved?'new backups are too':'new backups are plain until the recovery key is written down':'new backups are plain';
  return 'On: '+(plain?`the secrets this hub stores are encrypted, but for ${plain} that ${plain===1?'is':'are'} still plain`:'the secrets this hub stores are encrypted')+', and '+backups+'.';
}
function encryptionMay(op){return typeof portalMay!=='function'||portalMay(op)}
function encryptionBuild(){
  if($('settings-encryption')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-encryption','Encryption','The hub can keep its stored secrets and its backups encrypted. '+ENCRYPTION_WHAT+' Agents and computers keep working the same way. Details: docs/encryption.md.');
  p.lastElementChild.id='encryption-said';const body=el('div');body.id='encryption-body';p.append(body);
  return p;
}
async function encryptionLoad(){
  if(!encryptionBuild()&&!$('settings-encryption'))return;
  const seq=++encryptionSeq,p=$('settings-encryption');
  if(!encryptionMay('atrest_status')){p.hidden=true;return}
  const s=await api('atrest_status').catch(()=>null);
  const f=s&&encryptionMay('fips_status')?await api('fips_status').catch(()=>null):null;
  if(seq!==encryptionSeq)return;
  p.hidden=!s;if(s){encryptionRender(s);if(f)encryptionFips(f)}
}
/* FIPS mode (hub 1.281.0; hubstore/fips.py, docs/fips.md): which module does the hub's cryptography, what to do before a switch to the FIPS
   image and what stops there, and Get ready. It says what the hub sees and never that the hub is compliant. */
function encryptionFips(f){
  const m=f.module||{},on=f.mode==='on'&&m.active,kids=[el('h4','FIPS mode')];
  kids.push(encryptionLine('FIPS mode',on?'on':'off',on?'success':'neutral'));
  if(on)kids.push(el('p',`This hub encrypts, signs and makes its keys in ${m.provider} ${m.version}. `+(m.certificate?`NIST lists that version on certificate ${m.certificate}, active until ${m.until}.`:'That version is not one of the validated ones this hub knows: check it on NIST\'s pages.')+' HTTPS in front of the hub, the disk, the database server and each computer are outside it.','small-note'));
  else kids.push(el('p','This hub uses approved algorithms, but not in a validated module. The FIPS image does: docs/fips.md has the steps. Nothing changes until you switch images.','muted small-note'));
  if(f.before.length)kids.push(el('p','Before you switch: '+f.before.join(' '),'small-note'));
  if(f.stops.length)kids.push(el('p',(on?'Does not work in FIPS mode: ':'Stops in FIPS mode: ')+f.stops.join(' '),'small-note'));
  if(!on&&encryptionMay('fips_prepare')&&(f.password==='scrypt'||f.preparing)){
    const go=el('button',f.preparing?'Stop getting ready':'Get ready','sm');go.type='button';
    go.onclick=busyHandler(go,async()=>{
      await api('fips_prepare',{on:!f.preparing});
      notice(f.preparing?'A new password is kept the usual way again.':'Sign in once with your password, and it is kept in a way FIPS mode accepts.');
      await encryptionLoad();
    });
    kids.push(go);
    if(f.preparing&&f.password==='scrypt')kids.push(el('p','Waiting for your next sign-in with the password.','muted small-note'));
  }
  $('encryption-body').append(...kids);
}
function encryptionLine(label,value,tone){
  const row=el('p','','small-note');row.append(el('span',label+': ','muted'));
  row.append(tone?pill(value,tone):el('strong',value));return row;
}
async function encryptionSave(args,said){
  const r=await api('atrest_set',args);
  notice(said+(r.changed?` ${r.changed} stored value${r.changed===1?' was':'s were'} rewritten.`:''));
  await encryptionLoad();
}
function encryptionRender(s){
  const body=$('encryption-body');if(!body)return;
  const said=$('encryption-said');if(said)said.textContent=encryptionSaid(s)+' '+ENCRYPTION_WHAT+' Agents and computers keep working the same way. Details: docs/encryption.md.';
  const kids=[],may=encryptionMay('atrest_set');
  if(s.data_key.opens===false)kids.push(el('div',s.data_key.error||'The encrypted values do not open with this hub\'s web token.','warn banner banner-warn'));
  kids.push(encryptionLine('Stored secrets',s.on?'encrypted':'not encrypted',s.on?'success':'warn'));
  if(s.secrets&&s.secrets.encrypted!==null)kids.push(el('p',`${s.secrets.encrypted} encrypted, ${s.secrets.plain} plain.`,'muted small-note'));
  kids.push(encryptionLine('New backups',s.on&&s.backups?(s.recovery_key.saved?'encrypted':'plain until the recovery key is written down'):'plain',s.on&&s.backups&&s.recovery_key.saved?'success':'warn'));
  kids.push(el('p',`Kept now: ${s.backups_kept.encrypted} encrypted, ${s.backups_kept.plain} plain.`,'muted small-note'));
  const disk=s.disk||{},diskWord=disk.state==='encrypted'?'encrypted':disk.state==='not encrypted'?'not encrypted':'cannot tell from inside the container';
  kids.push(encryptionLine('Disk under the data folder',diskWord,disk.state==='encrypted'?'success':disk.state==='not encrypted'?'warn':'neutral'));
  if(disk.state!=='encrypted')kids.push(el('p','Files and the database itself sit on that disk as they are. docs/encryption.md has the steps to put the data folder on an encrypted disk.','muted small-note'));
  const seen=(s.transport&&s.transport.plain_seen)||[];
  kids.push(encryptionLine('Keys over plain HTTP (7 days)',seen.length?String(seen.length):'none',seen.length?'warn':'success'));
  for(const t of seen.slice(0,5))kids.push(el('p',`${t.who} from ${t.address||'unknown'} · ${t.count} time${t.count===1?'':'s'} · last ${new Date(t.last*1000).toLocaleString()}`,'muted small-note'));
  // the recovery key
  const keyBox=el('div');keyBox.id='encryption-key';
  const keyLine=el('div',undefined,s.recovery_key.saved?'backup-line':'warn banner banner-warn');keyLine.style.flexWrap='wrap';keyLine.style.alignItems='center';
  if(!s.recovery_key.saved)keyLine.append(icon('alert'));
  const say=el('span',s.recovery_key.saved?'You wrote the recovery key down. It is the same key that opens off-disk copies.':'Write the recovery key down somewhere other than this server before you turn encryption on. It is the same key that opens off-disk copies.');say.style.flex='1 1 16em';keyLine.append(say);
  if(encryptionMay('atrest_recovery_key')){
    const show=el('button','Show the recovery key','sm');show.type='button';
    show.onclick=busyHandler(show,async()=>{
      const k=await api('atrest_recovery_key');
      const shown=el('div',undefined,'backup-line offsite-key-shown');shown.style.flexWrap='wrap';
      const code=el('code',k.recovery_key);code.style.overflowWrap='anywhere';code.style.userSelect='all';
      const saved=document.createElement('input');saved.type='checkbox';saved.checked=k.saved;
      const savedL=el('label');savedL.append(saved,' I wrote it down somewhere other than this server');
      saved.onchange=run(async()=>{await api('offsite_set',{key_saved:saved.checked});await encryptionLoad()});
      const hide=el('button','Hide','sm ghost');hide.type='button';hide.onclick=()=>keyBox.replaceChildren(keyLine);
      shown.append(code,savedL,hide,el('small',`Key ${k.key_id}. If the web token is lost: python -m hubstore.atrest unlock in the hub's container asks for it.`,'muted'));
      keyBox.replaceChildren(keyLine,shown);
    });
    keyLine.append(show);
  }
  keyBox.append(keyLine);kids.push(el('h4','Recovery key'),keyBox);
  if(may){
    kids.push(el('h4','Choices'));
    const onBox=document.createElement('input');onBox.type='checkbox';onBox.checked=s.on;onBox.disabled=!s.on&&!s.recovery_key.saved;
    const onL=el('label');onL.append(onBox,' Encrypt stored secrets');
    onBox.onchange=run(async()=>{
      const on=onBox.checked;   // hub 1.226.0: read before the question, which no longer blocks the page
      if(!on&&!await askYesNo({title:'Turn encryption off?',text:'Every stored secret is written back as plain text, and new backups are plain.',yes:'Turn it off',danger:true})){onBox.checked=true;return}
      await encryptionSave({on},on?'Encryption is on.':'Encryption is off.');
    });
    const bk=document.createElement('input');bk.type='checkbox';bk.checked=s.backups;bk.disabled=!s.on;
    const bkL=el('label');bkL.append(bk,' Encrypt new backups with the recovery key');
    bk.onchange=run(()=>encryptionSave({backups:bk.checked},bk.checked?'New backups are encrypted.':'New backups are plain.'));
    const mode=document.createElement('select');
    for(const [v,t] of [['allow','Allow'],['warn','Allow and alert me'],['refuse','Turn them away']])mode.append(new Option(t,v));
    mode.value=s.transport.plain_http;
    const modeL=el('label');modeL.append('A computer\'s or app\'s key over plain HTTP: ',mode);
    mode.onchange=run(()=>encryptionSave({plain_http:mode.value},'Saved.'));
    const hsts=document.createElement('input');hsts.type='checkbox';hsts.checked=s.transport.hsts;
    const hstsL=el('label');hstsL.append(hsts,' Tell browsers to use only HTTPS for this address (HSTS)');
    hsts.onchange=run(()=>encryptionSave({hsts:hsts.checked},'Saved.'));
    kids.push(onL,bkL,modeL,el('p','The portal, sign-in pages and this server itself are never turned away. Turn them away only once every computer uses an https:// address.','muted small-note'),hstsL,el('p','HSTS covers the whole host name, including other sites on it, for a year. Leave it off unless everything on this name uses HTTPS.','muted small-note'));
    if(!s.on&&!s.recovery_key.saved)kids.push(el('p','Write the recovery key down first to turn encryption on.','muted small-note'));
  }
  body.replaceChildren(...kids);
}
