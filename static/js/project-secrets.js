/* Secrets stay on computers (hub 1.99.0, hubstore/project_secrets.py, docs/secrets.md): the project Settings tab's panel, and the hub-wide
   panel on Settings, Security. A project lists the NAMES of the secrets it needs (like OPENAI_API_KEY); each computer keeps the values in its
   own store and fills them in as environment variables when an agent, a deploy or a check runs there. The hub never holds or sends a value.
   Each name shows which computers have it and which are missing it, as the computers report. Who may change the lists: the hub's own account,
   its co-owners and security admins; an auditor reads them. Every top-level name here starts with projectSecrets or PROJECT_SECRETS. */
const PROJECT_SECRETS_USES={tasks:'Tasks',board:'Board work',handoffs:'Handoffs',deploys:'Deploys',checks:'Checks',actions:'Actions',terminal:'Terminal runs'};
function projectSecretsWho(list){return (list||[]).map(p=>p.label||p.computer).join(', ')}
function projectSecretsDescribe(e){
  const bits=[];
  if(e.scope==='hub')bits.push('every project');
  bits.push(e.uses&&e.uses.length?e.uses.map(u=>PROJECT_SECRETS_USES[u]||u).join(', '):'every kind of run');
  if(e.agents&&e.agents.length)bits.push('agents: '+e.agents.join(', '));
  if(e.required)bits.push('required');
  return bits.join(' · ');
}
/* The editor both panels share. `entries` are the ones this panel may change; `fixed` are shown but kept (the hub-wide names in a project). */
function projectSecretsEditor(box,g,prefix,edit,entries,fixed,onSave){
  const list=el('div',undefined,'rows');list.id=prefix+'-list';
  let editing=-1;
  const row=(e,i,mine)=>{
    const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',e.name),el('small',' '+projectSecretsDescribe(e),'muted'));
    if(e.note)info.append(el('small',' · '+e.note,'muted'));
    if(e.ready||e.missing){
      const s=el('small',undefined,'muted');s.style.display='block';
      const parts=[];
      if(e.ready&&e.ready.length)parts.push('Ready on '+projectSecretsWho(e.ready));
      if(e.missing&&e.missing.length)parts.push('Missing on '+projectSecretsWho(e.missing));
      if(!parts.length)parts.push('No computer has reported it yet');
      s.textContent=parts.join('. ')+'.';
      if(e.missing&&e.missing.length)s.className='bad';
      info.append(s);
    }
    if(edit&&mine){
      const ed=el('button','Change','sm');ed.type='button';ed.onclick=()=>{editing=i;fill(e)};
      const x=el('button','Remove','danger-ghost sm');x.type='button';x.onclick=()=>{entries.splice(i,1);if(editing===i){editing=-1;fill(null)}draw()};
      acts.append(ed,x);
    }
    r.append(info,acts);return r;
  };
  const draw=()=>{
    list.replaceChildren();
    if(!entries.length&&!fixed.length)list.append(el('p','No secret names yet.','muted small-note'));
    entries.forEach((e,i)=>list.append(row(e,i,true)));
    if(fixed.length){list.append(el('p','Every project also gets these, set in Settings, Security:','muted small-note'));fixed.forEach(e=>list.append(row(e,-1,false)))}
  };
  draw();box.append(list);
  if(!edit)return;
  const form=el('div',undefined,'live-checks-form');form.id=prefix+'-form';
  const name=document.createElement('input');name.id=prefix+'-name';name.maxLength=64;name.placeholder='OPENAI_API_KEY';name.autocomplete='off';name.spellcheck=false;
  name.oninput=()=>{const v=name.value.toUpperCase().replace(/[^A-Z0-9_]/g,'_');if(v!==name.value)name.value=v};
  const note=document.createElement('input');note.id=prefix+'-note';note.maxLength=200;note.placeholder='What it is for (never the value)';note.autocomplete='off';
  const uses=el('div',undefined,'actions start'),useBoxes={};
  for(const u of g.uses||Object.keys(PROJECT_SECRETS_USES)){const b=document.createElement('input');b.type='checkbox';b.id=`${prefix}-use-${u}`;const l=el('label');l.append(b,' '+(PROJECT_SECRETS_USES[u]||u));useBoxes[u]=b;uses.append(l)}
  const comps=el('div',undefined,'actions start'),compBoxes={};
  for(const c of g.computers||[]){const b=document.createElement('input');b.type='checkbox';b.id=`${prefix}-pc-${c.id}`;const l=el('label');l.append(b,' '+c.label);compBoxes[c.id]=b;comps.append(l)}
  const agents=document.createElement('input');agents.id=prefix+'-agents';agents.placeholder='Any agent, or like claude, codex';agents.autocomplete='off';agents.spellcheck=false;
  const req=document.createElement('input');req.type='checkbox';req.id=prefix+'-required';const reql=el('label');reql.append(req,' Required: the run stops if the computer does not have it');
  const field=(t,c)=>{const l=el('label',t);l.append(c);return l};
  const add=el('button','Add','sm');add.type='button';add.id=prefix+'-add';
  const fill=e=>{
    name.value=e?e.name:'';note.value=e?e.note||'':'';agents.value=e&&e.agents?e.agents.join(', '):'';req.checked=!!(e&&e.required);
    for(const [u,b] of Object.entries(useBoxes))b.checked=!!(e&&e.uses&&e.uses.includes(u));
    for(const [c,b] of Object.entries(compBoxes))b.checked=!!(e&&e.computers&&e.computers.includes(c));
    add.textContent=e?'Keep this change':'Add';
  };
  add.onclick=()=>{
    const n=name.value.trim();if(!n){notice('Type the name the program reads, like OPENAI_API_KEY.');return}
    const one={name:n,note:note.value.trim(),uses:Object.keys(useBoxes).filter(u=>useBoxes[u].checked),computers:Object.keys(compBoxes).filter(c=>compBoxes[c].checked),
      agents:agents.value.split(',').map(x=>x.trim()).filter(Boolean),required:req.checked};
    if(editing>=0)entries[editing]=one;else entries.push(one);
    editing=-1;fill(null);draw();
  };
  form.append(field('Name',name),field('Note',note),el('p','Kinds of run that get it (none ticked: every kind)','muted small-note'),uses);
  if(Object.keys(compBoxes).length)form.append(el('p','Computers that fill it (none ticked: any computer that may open the project)','muted small-note'),comps);
  form.append(field('Agents',agents),reql);
  const a1=el('div',undefined,'actions start');a1.append(add);form.append(a1);
  form.append(el('p','The value never goes into the hub. On each computer that needs it, run: aihub.py secrets set NAME --project PROJECT (it asks for the value and keeps it in that computer\'s keychain).','muted small-note'));
  box.append(form);
  const save=el('button','Save names','primary sm');save.type='button';save.id=prefix+'-save';
  save.onclick=busyHandler(save,async()=>{
    await onSave(entries.map(e=>({name:e.name,note:e.note||'',uses:e.uses||[],computers:e.computers||[],agents:e.agents||[],required:!!e.required})));
  });
  const acts=el('div',undefined,'actions start');acts.append(save);box.append(acts);
}
async function renderProjectSecrets(){
  const box=$('project-secrets'),panel=$('project-secrets-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('project_secrets_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('project_secrets_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('project_secrets_set',w);
  box.replaceChildren();
  const missing=g.names.filter(e=>e.missing&&e.missing.length).length;
  box.append(el('p',g.names.length?`${g.names.length} name${g.names.length===1?'':'s'}`+(missing?`, ${missing} missing on a computer that needs ${missing===1?'it':'them'}.`:'.'):'None: agents here get no secrets from their computers.','small-note'));
  projectSecretsEditor(box,g,'project-secrets',edit,g.names.filter(e=>e.scope==='project').map(e=>({...e})),g.names.filter(e=>e.scope==='hub'),async names=>{
    await api('project_secrets_set',{project_id:project,names});await renderProjectSecrets();notice('Saved. Computers pick up the list the next time they run something here.');
  });
}
/* Settings, Security: the names every project needs. */
async function projectSecretsHubLoad(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('hub-secrets-panel');if(!slot)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('hub_secrets_get',w)){slot.replaceChildren();return}
  const g=await api('hub_secrets_get').catch(()=>null);
  if(!g){slot.replaceChildren();return}
  const box=el('article',undefined,'panel');box.id='hub-secrets-panel';
  box.append(el('h3','Secrets on computers, for every project'),el('p','Names of secrets every project\'s runs get, filled by each computer from its own store. A project that lists the same name uses its own entry instead. The hub never holds a value.','muted small-note'));
  if(g.projects_with_own)box.append(el('p',`${g.projects_with_own} project${g.projects_with_own===1?' has':'s have'} names of its own.`,'muted small-note'));
  const inner=el('div');box.append(inner);
  projectSecretsEditor(inner,g,'hub-secrets',typeof portalMay!=='function'||portalMay('hub_secrets_set',w),g.names.map(e=>({...e})),[],async names=>{
    await api('hub_secrets_set',{names});await projectSecretsHubLoad();notice('Saved.');
  });
  slot.replaceChildren(box);
}
