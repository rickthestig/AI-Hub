/* Project templates (hub 1.158.0, hubstore/project_templates.py, docs/project-templates.md): the project Settings tab's Template panel.
   Pick a starter (web app, API, mobile, research, infrastructure) or a kept template, or paste one; Preview lists every change to the
   checks, routing and Docker environment (and what it loosens) before Apply makes exactly those changes. Each apply can be rolled back.
   Keep this project's setup as a template, or export one to load on another hub. Templates never hold secrets. */
async function renderProjectTemplates(){
  const box=$('project-templates'),panel=$('project-templates-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('project_templates',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const [list,hist]=await Promise.all([api('project_templates').catch(()=>null),api('project_template_history',{project_id:project}).catch(()=>null)]);
  if(!current||current.id!==project)return;
  if(!list){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const may=op=>typeof portalMay!=='function'||portalMay(op,w);
  const pick=document.createElement('select');pick.id='project-template-pick';pick.setAttribute('aria-label','Template');
  for(const t of list.templates)pick.append(new Option(t.name+(t.starter?'':' (kept here)'),t.id));
  const about=el('p','','muted small-note');const describe=()=>{const t=list.templates.find(x=>x.id===pick.value);about.textContent=t?t.text:''};pick.onchange=describe;describe();
  const paste=document.createElement('textarea');paste.rows=3;paste.placeholder='Or paste a template exported here or on another hub';paste.setAttribute('aria-label','Pasted template');
  const out=el('div');out.setAttribute('aria-live','polite');
  const args=()=>paste.value.trim()?{project_id:project,text:paste.value}:{project_id:project,template:pick.value};
  const preview=el('button','Preview','sm');preview.type='button';
  preview.onclick=busyHandler(preview,async()=>{
    const a=args(),p=await api('project_template_preview',a);out.replaceChildren();
    if(p.unchanged){out.append(el('p',`${p.template} would change nothing in this project.`,'small-note'))}
    else{
      out.append(el('p',`${p.template} would make ${p.changes.length} change${p.changes.length===1?'':'s'}:`,'small-note'));
      const ul=el('ul');
      for(const c of p.changes){const li=el('li');li.append(el('strong',c.what),' '+(c.before===null||c.before===undefined?'':`from ${c.before} `)+`to ${c.after}`);if(c.loosens)li.append(' ',pill('loosens','warn'));ul.append(li)}
      out.append(ul);
    }
    if(p.warnings.length){const ul=el('ul','', 'muted small-note');for(const x of p.warnings)ul.append(el('li',x));out.append(ul)}
    if(!p.unchanged&&may('project_template_apply')){
      const go=el('button',p.loosens?'Apply, loosening included':'Apply these changes','primary sm');go.type='button';
      go.onclick=busyHandler(go,async()=>{const r=await api('project_template_apply',{...a,expect_sha256:p.sha256});await renderProjectTemplates();
        notice(`Applied ${r.changes.length} change${r.changes.length===1?'':'s'}. Roll back from the list below if you change your mind.`)});
      const act=el('div',undefined,'actions start');act.append(go);out.append(act);
    }
  });
  const acts=el('div',undefined,'actions start');acts.append(pick,preview);
  if(may('project_template_save')){
    const keep=el('button','Keep this project\'s setup as a template','sm');keep.type='button';
    const name=document.createElement('input');name.type='text';name.maxLength=80;name.value=`Like ${current.name}`;name.setAttribute('aria-label','Name for the kept template');
    keep.onclick=busyHandler(keep,async()=>{if(!name.value.trim())return notice('Name the template first',true);
      const r=await api('project_template_save',{project_id:project,name:name.value.trim()});await renderProjectTemplates();
      notice('Kept as '+r.name+'.'+(r.warnings.length?' '+r.warnings.join(' '):''))});
    acts.append(name,keep);
    const keepPaste=el('button','Keep the pasted template','sm');keepPaste.type='button';
    keepPaste.onclick=busyHandler(keepPaste,async()=>{if(!paste.value.trim())return notice('Paste a template first',true);
      const r=await api('project_template_save',{text:paste.value});paste.value='';await renderProjectTemplates();notice('Kept as '+r.name+'.')});
    acts.append(keepPaste);
  }
  const exp=el('button','Export','sm');exp.type='button';
  exp.onclick=busyHandler(exp,async()=>{const r=await api('project_template_export',{template:pick.value});paste.value=r.text;notice('The template is in the box: copy it to keep it or load it on another hub.')});
  acts.append(exp);
  if(list.templates.some(x=>!x.starter)&&may('project_template_remove')){
    const rm=el('button','Remove this template','sm');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{const id=pick.value;if(id.startsWith('starter:'))return notice('Starters stay: pick a template kept here',true);
      await api('project_template_remove',{template:id});await renderProjectTemplates();notice('Removed. Projects keep the settings it gave them.')});
    acts.append(rm);
  }
  box.replaceChildren(about,acts,paste,out);
  const h=(hist&&hist.history)||[];
  if(h.length){
    const rows=el('div',undefined,'rows');rows.id='project-template-history';rows.append(el('h4','Applied here'));
    for(const x of h){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('strong',x.kind==='rollback'?'Rolled back':x.template),el('small',' '+[x.by,new Date(x.at*1000).toLocaleString(),x.changes.join('; ')].filter(Boolean).join(' · '),'muted'));
      row.append(info);
      if(may('project_template_rollback')){const b=el('button','Roll back','sm');b.type='button';
        b.onclick=busyHandler(b,async()=>{await api('project_template_rollback',{project_id:project,apply_id:x.id});await renderProjectTemplates();
          if(typeof renderLiveChecks==='function')renderLiveChecks();notice('The checks, routing and Docker environment are back as they were before it.')});row.append(b)}
      rows.append(row);
    }
    box.append(rows);
  }
}
