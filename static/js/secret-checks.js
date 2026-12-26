/* Secret checks (hub 1.41.0, hubstore/secret_checks.py): the "Secret checks" panel on Settings, Security (the hub's settings), the panel on a
   project's Settings tab (that project's own mode) and the warning shown when something sent from this portal holds a possible secret
   (base.js calls secretChecksNotice). Saves, memories, scratchpad posts and handoffs are checked for what looks like a key or a password:
   each area warns (stored, with a warning), refuses (nothing stored) or is off. The portal itself is only ever warned. settings-page.js calls
   secretChecksBuild and secretChecksLoad; handoffs.js calls renderSecretChecksProject with the other project Settings panels. Every top-level
   name here starts with secretChecks, SECRET_CHECKS or renderSecretChecks. Findings name a kind, a file or field and a line, never a value. */
const SECRET_CHECKS_MODES=[['warn','Warn: keep it and say what was found'],['refuse','Refuse: keep nothing'],['off','Off: do not look']];
const SECRET_CHECKS_AREAS=[['saves','Saved files and their notes'],['memories','Memories'],['scratchpad','Scratchpad posts'],['handoffs','Handoff notes, quick tasks and replies']];
const SECRET_CHECKS_PEOPLE=[['same','The same as everyone'],['warn','At least warn'],['refuse','Refuse']];
const SECRET_CHECKS_KEYS=['mode','saves','memories','scratchpad','handoffs','guesses','markers','people'];
function secretChecksSelect(id,options){const s=document.createElement('select');s.id=id;for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}return s}
function secretChecksField(text,control){const l=el('label',text);l.append(control);return l}
function secretChecksNotice(result){
  const found=(result&&result.secrets)||[];
  if(!found.length)return;
  const where=found.slice(0,3).map(f=>(f.path||f.field||'')+(f.line?' line '+f.line:'')+' ('+f.kind+')').join(', ');
  notice(`Possible secret${found.length===1?'':'s'} found: ${where}${found.length>3?' and more':''}. It was kept; remove it if it is a real key or password.`,true);
}
function secretChecksBuild(){
  if($('settings-secrets')||!$('settings-pane-security'))return;
  const p=settingsPanel('security','settings-secrets','Secret checks','Agents sometimes paste keys and passwords into files, memories and prompts. The hub looks for known key formats, bearer tokens, passwords in web addresses and settings that look like passwords, and does what you choose here: warn, refuse or nothing. Only what a save adds is checked. What is found is named by kind and place, never shown.');
  const form=el('form');form.id='secret-checks-form';
  const mode=secretChecksSelect('secret-checks-mode',SECRET_CHECKS_MODES);
  const grid=el('div',undefined,'field-pair secret-checks-areas');
  for(const [k,t] of SECRET_CHECKS_AREAS)grid.append(secretChecksField(t,secretChecksSelect('secret-checks-'+k,[['same','Same as above'],...SECRET_CHECKS_MODES])));
  const guesses=secretChecksSelect('secret-checks-guesses',[['on','Yes: also settings named password, secret, token or key'],['off','No: known key formats only']]);
  const markers=secretChecksSelect('secret-checks-markers',[['on','Yes: skip a line marked aihub:allow-secret'],['off','No: check every line']]);
  const people=secretChecksSelect('secret-checks-people',SECRET_CHECKS_PEOPLE);
  const peopleField=secretChecksField('Other people\'s keys (a hub for more than one person)',people);peopleField.id='secret-checks-people-field';peopleField.hidden=true;
  const skip=document.createElement('textarea');skip.id='secret-checks-skip';skip.rows=3;skip.spellcheck=false;skip.placeholder='tests/fixtures/*\ndocs/examples/';
  const save=el('button','Save','primary');save.type='submit';
  const reset=el('button','Use the defaults');reset.id='secret-checks-reset';reset.type='button';
  const acts=el('div',undefined,'actions start');acts.append(save,reset);
  const note=el('p','','muted small-note');note.id='secret-checks-note';
  form.append(secretChecksField('When something looks like a secret',mode),grid,secretChecksField('Look for password settings too',guesses),
    secretChecksField('Allow markers',markers),peopleField,secretChecksField('Files never checked (one pattern a line; * matches any characters)',skip),acts);
  form.onsubmit=busyHandler(save,async()=>{
    const was=form._was||{},changed={};
    for(const k of SECRET_CHECKS_KEYS){const c=$('secret-checks-'+k);if(c&&!(k==='people'&&peopleField.hidden)&&c.value!==was[k])changed[k]=c.value}
    const paths=skip.value.split('\n').map(s=>s.trim()).filter(Boolean);
    if(paths.join('\n')!==(was.skip_paths||[]).join('\n'))changed.skip_paths=paths;
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    secretChecksFill(await api('secret_check_settings_set',{settings:changed}),true);
    notice('Saved the secret checks.');
  });
  reset.onclick=busyHandler(reset,async()=>{
    secretChecksFill(await api('secret_check_settings_set',{settings:Object.fromEntries([...SECRET_CHECKS_KEYS.filter(k=>k!=='people'||!peopleField.hidden),'skip_paths'].map(k=>[k,null]))}),true);
    notice('Secret checks follow the defaults again.');
  });
  p.append(form,note);
  return p;
}
function secretChecksFill(s,saved=false){
  refreshDraftForm($('secret-checks-form'),()=>secretChecksFillFields(s),saved);
}
function secretChecksFillFields(s){
  const form=$('secret-checks-form');if(!form||!s)return;
  const v=s.settings;form._was=Object.assign({},v);
  for(const k of SECRET_CHECKS_KEYS){const c=$('secret-checks-'+k);if(c&&v[k]!==undefined)c.value=v[k]}
  $('secret-checks-skip').value=(v.skip_paths||[]).join('\n');
  $('secret-checks-people-field').hidden=!(s.choices&&s.choices.people);
  const own=s.projects||[],note=$('secret-checks-note');
  note.textContent=own.length?'Projects with their own setting: '+own.map(p=>p.name+' ('+p.mode+')').join(', ')+'. Change one in that project\'s Settings tab.'
    :'A project can have its own setting in its Settings tab. Your own changes from this portal are only ever warned about, never refused.';
}
async function secretChecksLoad(){
  if(!secretChecksBuild()&&!$('settings-secrets'))return;
  secretChecksFill(await api('secret_check_settings'));
}
async function renderSecretChecksProject(){
  const box=$('secret-checks-project'),panel=$('secret-checks-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('secret_check_project_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('secret_check_project_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const words=Object.fromEntries(SECRET_CHECKS_MODES);
  const pick=secretChecksSelect('secret-checks-project-mode',[['','Follow the hub ('+g.hub+')'],...SECRET_CHECKS_MODES]);
  pick.value=g.own;pick.setAttribute('aria-label','Secret checks for this project');
  pick.onchange=run(async()=>{pick.disabled=true;try{await api('secret_check_project_set',{project_id:project,mode:pick.value})}catch(e){pick.value=g.own;throw e}finally{pick.disabled=false}
    notice(pick.value?'This project\'s secret checks: '+(words[pick.value]||pick.value)+'.':'This project follows the hub\'s secret checks again.');await renderSecretChecksProject()});
  box.replaceChildren(secretChecksField('When an agent\'s save, memory or post here looks like it holds a secret',pick),
    el('p','Agents\' saves here meet: '+(words[g.saves]||g.saves)+'.','muted small-note'));
}
