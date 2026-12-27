/* Portable profiles (hub 1.151.0, hubstore/profiles.py, docs/profiles.md): Settings, General, Profiles. Owners only.
   - Starter profiles (personal, development team, research, offline): Preview shows what each would change on this hub.
   - Export this hub's board, routing and local AI settings as one file, with computers named by hostname and no keys or device ids.
   - Check a profile file: what would change, what is skipped and why, and the computers it names that this hub does not have, each with
     a box to name one of yours instead. Load it (a fresh sign-in; all at once, or nothing changes).
   - Loaded versions, each with Roll back (puts the settings back as they were just before it, also a fresh sign-in).
   Every top-level name starts with profiles or PROFILES. */
const PROFILES_NAMES={board:'Board',routing:'Routing',local_ai:'Local AI limits',all:'All'};
const PROFILES_STATE={source:null,checked:null};
function profilesButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function profilesWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function profilesShort(v){
  if(v===undefined||v===null)return 'not set';
  const s=typeof v==='string'?v:JSON.stringify(v);
  return s.length>160?s.slice(0,157)+'...':s;
}
function profilesDownload(text,name){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
}
function profilesMap(){
  const out={};
  for(const i of document.querySelectorAll('#profiles-result [data-host]'))if(i.value.trim())out[i.dataset.host]=i.value.trim();
  return out;
}
async function profilesCheck(source){
  if(JSON.stringify(source)!==JSON.stringify(PROFILES_STATE.source))$('profiles-result').replaceChildren();   // 1.329.0: another profile: the computers named for the last one do not count
  PROFILES_STATE.source=source;
  profilesResult(await api('profile_check',{...source,map:profilesMap()}));
}
function profilesResult(k){
  const box=$('profiles-result');const kept=profilesMap();box.replaceChildren();PROFILES_STATE.checked=k;
  const head=el('p','','small-note');
  const refused=k.refused||[];
  head.append(el('strong',refused.length?'This profile cannot be loaded yet.':k.unchanged?'This hub already works this way: loading it changes nothing.':`${k.changes.length} ${k.changes.length===1?'setting':'settings'} would change.`));
  head.append(el('span',' Sections: '+k.sections.map(s=>PROFILES_NAMES[s]||s).join(', ')+'.'));
  box.append(head);
  for(const t of refused)box.append(el('p',t,'small-note'));
  const hosts=[...new Set([...Object.keys(kept),...k.missing_hosts.map(h=>h.replace(/ \(as .*\)$/,''))])];   // 1.329.0: a computer already named stays on the page, so that loading uses it as the check did
  if(hosts.length){
    box.append(el('h4','Computers this hub does not have'));
    box.append(el('p','Name one of your computers for each, then Check again. Left empty, what the profile sets for it is skipped.','muted small-note'));
    const list=el('datalist');list.id='profiles-hosts';for(const h of k.hosts){const o=el('option');o.value=h;list.append(o)}
    box.append(list);
    for(const h of hosts){
      const i=el('input');i.type='text';i.dataset.host=h;i.setAttribute('list','profiles-hosts');i.placeholder='one of your computers';i.value=kept[h.toLowerCase()]||kept[h]||'';
      box.append(settingsField(h+' is ',i));
    }
    const again=el('div',undefined,'row-actions');again.append(profilesButton('Check again','',()=>profilesCheck(PROFILES_STATE.source)));box.append(again);
  }
  if(k.warnings.length){box.append(el('h4','Skipped or kept'));for(const w of k.warnings)box.append(el('p',(PROFILES_NAMES[w.section]||w.section)+': '+w.text,'small-note'))}
  if(k.changes.length){
    box.append(el('h4','What would change'));
    const l=el('div',undefined,'rows');
    for(const s of k.changes){
      const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
      i.append(el('strong',s.what));
      const b=el('p','','muted small-note');b.append(el('span','Now '),el('code',profilesShort(s.before)),el('span',' → '),el('code',profilesShort(s.after)));
      i.append(b);r.append(i);l.append(r);
    }
    box.append(l);
  }
  if(!k.unchanged&&!refused.length){
    const note=el('input');note.type='text';note.maxLength=300;note.placeholder='Why (kept with the version)';
    const acts=el('div',undefined,'row-actions');
    acts.append(note,profilesButton('Load this profile','primary',async()=>{
      if(!await askYesNo({title:'Load this profile?',text:`${k.changes.length} ${k.changes.length===1?'setting changes':'settings change'} at once; if one fails, nothing changes. You can roll it back from Loaded versions. Loading needs a recent sign-in.`,yes:'Load profile'}))return;
      const out=await api('profile_apply',{...PROFILES_STATE.source,map:profilesMap(),expect_sha256:k.sha256,note:note.value});
      notice(`Loaded as profile version ${out.version}.`);
      box.replaceChildren(el('p',`Loaded as version ${out.version}: ${out.sections.map(s=>PROFILES_NAMES[s]||s).join(', ')}.`,'small-note'));
      PROFILES_STATE.checked=null;await profilesVersions();
    }));
    box.append(acts);
  }
}
async function profilesVersions(){
  const list=$('profiles-versions');if(!list)return;
  const v=await api('profile_versions',{limit:20});
  list.replaceChildren();
  for(const x of v.versions){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong',(x.kind==='rollback'?'Rollback ':'Version ')+x.version+' '),el('small',[profilesWhen(x.at),x.by&&'by '+x.by,x.source,`${x.changes} ${x.changes===1?'change':'changes'}`].filter(Boolean).join(' · ')));
    if(x.note)i.append(el('p',x.note,'small-note'));
    if(x.what.length)i.append(el('p',x.what.join('; '),'muted small-note'));
    const a=el('div',undefined,'row-actions');
    a.append(profilesButton('Roll back','',async()=>{
      if(!await askYesNo({title:`Roll back to before ${x.kind==='rollback'?'rollback':'version'} ${x.version}?`,text:`The board, routing and local AI settings are put back as they were just before ${x.kind==='rollback'?'rollback':'version'} ${x.version}. This needs a recent sign-in.`,yes:'Roll back',danger:true}))return;
      const out=await api('profile_rollback',{version:x.version});
      notice(`Rolled back: kept as version ${out.version}.`);await profilesVersions();
    }));
    r.append(i,a);list.append(r);
  }
  if(!v.versions.length)list.append(el('p','No profile has been loaded on this hub yet.','muted small-note'));
}
function profilesBuild(){
  if($('settings-profiles')||!$('settings-pane-general'))return null;
  if(typeof portalMay==='function'&&!portalMay('profile_export'))return null;
  const p=settingsPanel('general','settings-profiles','Profiles',
    'Start from a profile for how you work, or move this hub\'s setup to another hub: board, routing and local AI settings in one file, with computers named by hostname and no keys or device ids. Check shows what would change before anything loads, and any load can be rolled back. Your own look stays yours and is never in a profile.');
  const body=el('div');body.id='profiles-body';p.append(body);
  return p;
}
async function profilesLoad(){
  if(!profilesBuild()&&!$('settings-profiles'))return;
  const p=$('settings-profiles'),body=$('profiles-body');
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('profile_export',w)){p.hidden=true;return}
  p.hidden=false;
  const s=await api('profile_starters');
  const starters=el('div',undefined,'rows');
  for(const x of s.starters){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong',x.title),el('p',x.text,'muted small-note'));
    const a=el('div',undefined,'row-actions');a.append(profilesButton('Preview','',()=>profilesCheck({starter:x.id})));
    r.append(i,a);starters.append(r);
  }
  const exp=el('div',undefined,'row-actions');
  exp.append(profilesButton('Export this hub\'s profile','',async()=>{
    const out=await api('profile_export',{});profilesDownload(out.text,out.name);
    notice('Exported.'+(out.warnings.length?' Left out: '+out.warnings.join('; '):''),out.warnings.length>0);
  }));
  const text=el('textarea');text.id='profiles-text';text.rows=6;text.placeholder='Paste a profile file here, or open one';text.spellcheck=false;
  const file=el('input');file.type='file';file.accept='.json,application/json';
  file.onchange=run(async()=>{const f=file.files[0];if(!f)return;if(f.size>256*1024)throw new Error('A profile is at most 256 KiB.');text.value=await f.text()});
  const chk=el('div',undefined,'row-actions');
  chk.append(file,profilesButton('Check','primary',async()=>{
    if(!text.value.trim())throw new Error('Paste a profile file or open one.');
    await profilesCheck({text:text.value});
  }));
  const result=el('div');result.id='profiles-result';
  const versions=el('div',undefined,'rows');versions.id='profiles-versions';
  body.replaceChildren(el('h4','Starter profiles'),starters,el('h4','Move a setup'),exp,text,chk,result,el('h4','Loaded versions'),versions);
  await profilesVersions();
}
