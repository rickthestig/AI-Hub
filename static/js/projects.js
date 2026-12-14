/* Projects list, create project, navigation, search and the '/' shortcut. */
/* ---- Create project, navigation ---- */
const developmentProfiles=[
  ['base','General · Debian'],['python','Python 3.12'],['node','Node.js 22'],
  ['java','Java 21'],['go','Go 1.24']
];
function developmentSelect(id,options){
  const input=el('select');
  input.id=id;
  for(const [value,label] of options)input.append(new Option(label,value));
  return input;
}
const creationProfile=developmentSelect('new-environment',[['','Hub default · controller may choose'],...developmentProfiles]);
const creationField=el('label','Docker environment');
creationField.append(creationProfile);
creationField.hidden=true;
$('new-project').onclick=run(async()=>{
  creationField.hidden=true;
  creationProfile.value='';
  openDialog($('project-dialog'));
  if(!portalMay('environment_defaults'))return;
  const policy=await api('environment_defaults').catch(()=>null);
  creationField.hidden=!(policy?.enabled&&policy.controller);
});
$('cancel-project').onclick=()=>shut($('project-dialog'));
const projectStarters={
  software:['Software project','Setup\n\n## Architecture\n\n## Tests\n\n## Release checklist'],
  research:['Research','Research question\n\n## Methodology\n\n## Experiments\n\n## Findings\n\n## References'],
  course:['Coursework','Requirements\n\n## Approach\n\n## Results\n\n## Submission checklist']
};
const starter=el('select');
starter.id='project-starter';
starter.append(new Option('Blank project',''));
for(const [key,[name]] of Object.entries(projectStarters))starter.append(new Option(name,key));
const starterLabel=el('label','Template');
starterLabel.append(starter,el('small','Templates create README.md and AI_CONTEXT.md in the first checkpoint.','muted'));
$('create-form').querySelector('.actions').before(starterLabel,creationField);
$('create-form').onsubmit=busyHandler($('create-form').querySelector('.primary'),async()=>{
  const name=$('name').value,description=$('description').value,template=projectStarters[starter.value];
  const p=await api('create_project',{name,description,...(!creationField.hidden&&creationProfile.value?{environment:creationProfile.value}:{})});
  shut($('project-dialog'));
  $('create-form').reset();
  let problem='';
  if(template){
    const encode=text=>btoa(String.fromCharCode(...new TextEncoder().encode(text)));
    try{
      await api('checkpoint',{project_id:p.id,base_revision:0,summary:'Start from '+template[0],device:'Web browser',model:'Manual',
        files:{'README.md':encode('# '+name+'\n\n'+description+'\n\n## '+template[1]+'\n'),
               'AI_CONTEXT.md':encode('# '+name+'\n\n## Goal\n'+description+'\n\n## Current state\n\n## Next steps\n')}});
    }catch(error){problem='Project created. Could not confirm the template checkpoint. '+error.message}
  }
  await refresh();
  await openProject(p.id);
  if(problem)notice(problem,true);
});
$('projects-tab').onclick=run(async()=>{view('projects');await refresh()});
$('back').onclick=$('projects-tab').onclick;
$('refresh').onclick=run(refresh);
$('connections-tab').onclick=run(connections);
$('checkpoint-form').onsubmit=run(()=>withBusy($('checkpoint-form').querySelector('button'),async()=>{await api('checkpoint',{project_id:current.id,base_revision:current.selected_revision,summary:$('summary').value,prompt:$('prompt').value,next_steps:$('next-steps').value,device:'Web browser',model:'Manual'});$('checkpoint-form').reset();await openProject(current.id);notice('Checkpoint saved.')}));
async function sha256(buffer){return[...new Uint8Array(await crypto.subtle.digest('SHA-256',buffer))].map(b=>b.toString(16).padStart(2,'0')).join('')}
$('upload').onchange=run(async()=>{const hashes={};let total=0;const picked=[...$('upload').files];try{for(const f of picked){total+=f.size;if(f.size>20*1024*1024||total>50*1024*1024)throw Error('Limit: 20 MiB per file, 50 MiB per upload.')}let n=0;for(const f of picked){notice(`Uploading ${++n} of ${picked.length}: ${f.name}`);const bytes=await f.arrayBuffer(),h=await sha256(bytes);const r=await fetch('api/blob/'+h,{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-AI-Request':'1'},body:bytes});if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'Upload failed for '+f.name);hashes[f.name]=h}if(picked.length){await api('checkpoint',{project_id:current.id,base_revision:current.selected_revision,summary:'Uploaded '+Object.keys(hashes).join(', '),hashes,device:'Web browser'});await openProject(current.id);notice('Files uploaded and versioned.')}}finally{$('upload').value=''}});
/* ---- Projects list ---- */
let showArchived=false;
function renderProjects(animate){
  const list=$('project-list');
  list.replaceChildren();
  const archivedCount=projects.filter(p=>p.archived).length;
  const toggle=$('toggle-archived');
  toggle.hidden=!archivedCount;
  toggle.textContent=(showArchived?'Hide archived (':'Show archived (')+archivedCount+')';
  toggle.setAttribute('aria-pressed',String(showArchived));
  const shown=projects.filter(p=>showArchived||!p.archived);
  const cards=[];
  for(const p of shown){
    const card=el('button',undefined,'card'+(p.archived?' is-archived':''));card.type='button';card.dataset.pid=p.id;   // 1.75.0: static/js/removal-guard-bulk.js marks guarded cards
    const top=el('div',undefined,'card-top');
    const badges=el('span',undefined,'badges');
    if(p.archived)badges.append(pill('archived'));
    badges.append(el('span','Revision '+p.revision,'badge'));
    top.append(icon('project','card-ico'),badges);
    card.append(top,el('h2',p.name),el('p',p.description||'Ready for files, prompts, and your next idea.'));
    const last=p.last||{};
    if(last.summary){
      const who=[last.model,last.device].filter(Boolean).join(' · ');
      card.append(el('small','Latest: '+last.summary+(who?' ('+who+')':''),'latest'));
    }
    const foot=el('small',undefined,'card-foot');foot.append(timeEl(p.updated,'','Updated '));
    card.append(foot);
    card.onclick=run(()=>openProject(p.id));
    cards.push(card);
  }
  list.append(...cards);
  if(animate)reveal(cards);
  if(typeof removalBulkMark==='function')removalBulkMark();
  if(!shown.length){
    if(projects.length)list.append(emptyState('ill-projects','Everything is archived.','Use "Show archived" to see archived projects.'));
    else list.append(emptyState('ill-projects','Your next session starts here.','Create a project, connect a device, and keep your progress between assistants.'));
  }
}
$('toggle-archived').onclick=()=>{showArchived=!showArchived;renderProjects(true)};
/* ---- Search: results follow the box as you type (after a short pause), and an empty box clears them ---- */
let searchSeq=0,searchTimer=0,searchShown='';
function clearSearch(){clearTimeout(searchTimer);++searchSeq;searchShown='';$('search-results').replaceChildren()}
async function runSearch(live){
  clearTimeout(searchTimer);
  const q=$('search').value.trim(),kind=$('search-kind').value,results=$('search-results'),mine=++searchSeq;
  if(!q)return clearSearch();
  const older=kind==='search_everything'&&$('search-history').checked,key=kind+'\n'+older+'\n'+q;
  if(!results.children.length)results.append(...skelRows(2,'skel-row slim'));
  let rows;
  try{rows=await api(kind,kind==='search_everything'?{query:q,top:40,history:older}:{query:q})}
  catch(e){
    if(mine!==searchSeq)return;
    results.replaceChildren();
    if(!live)throw e;
    results.append(el('p','Cannot search for that yet: '+e.message,'results-note'));return;   // typing: no pop-up for a half-typed query
  }
  if(mine!==searchSeq)return;   // a newer search (or a cleared box) came after this one
  const hits=[],words=searchWords(q);
  if(kind==='search_everything'){   // static/js/search-all.js: one ranked list
    const nodes=everythingResults(rows,words),fresh=!searchShown;
    searchShown=key;results.replaceChildren(...nodes);
    if(fresh)reveal(nodes.filter(n=>n.tagName==='BUTTON'));
    return;
  }
  for(const r of rows){
    const name=projects.find(p=>p.id===r.project)?.name||r.project;
    const b=el('button',undefined,'file hit');b.type='button';
    const line=el('span',undefined,'hit-title');
    if(r.path){
      line.append(icon('file','hit-ico'),el('strong',r.path),el('span',` · ${name} · revision ${r.revision}`));
    }else line.append(el('strong',name),el('span',` · Revision ${r.revision} · ${(r.metadata?.summary||'').slice(0,120)}`));
    b.append(line);
    if(r.snippet){
      // Preview of the match: the excerpt with the query words highlighted (text nodes only).
      const ex=el(r.path?'pre':'small',r.snippet.trim(),r.path?'hit-excerpt':'muted');if(r.path)codeInto(ex,r.path,r.snippet.trim());markWords(ex,words);b.append(ex);
    }
    if(r.path){
      b.title='Preview this file';
      b.onclick=run(()=>openFoundFile(r,words));
    }else b.onclick=run(()=>openProject(r.project,r.revision));
    hits.push(b);
  }
  const fresh=!searchShown;   // animate only when results first appear, not on every key
  searchShown=key;
  results.replaceChildren();
  if(hits.length){results.append(el('p',`${hits.length} match(es)`,'results-note'),...hits);if(fresh)reveal(hits)}
  if(!rows.length)results.append(emptyState('ill-search','No matches.','Try another word from a summary, prompt or file, or search Everything.',true));
}
$('search-button').onclick=busyHandler($('search-button'),()=>runSearch(false));
$('search').oninput=()=>{
  clearTimeout(searchTimer);
  const q=$('search').value.trim();
  if(!q)return clearSearch();
  if(q.length<2)return;
  searchTimer=setTimeout(run(()=>runSearch(true)),300);
};
$('search').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('search-button').click()}};
$('search-kind').onchange=run(()=>{$('search-history-row').hidden=$('search-kind').value!=='search_everything';return $('search').value.trim()?runSearch(true):undefined});
$('search-history').onchange=run(()=>$('search').value.trim()?runSearch(true):undefined);   // 1.91.0: also search older versions of files
/* ---- Keyboard shortcuts: "/" focuses the visible search or filter field ---- */
document.addEventListener('keydown',e=>{
  if(e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey)return;
  const t=e.target;
  if(t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))return;
  if(document.querySelector('dialog[open]'))return;
  const field=currentView==='projects'?$('search'):currentView==='skills'?$('skill-filter'):currentView==='memories'?$('memory-filter'):null;
  if(field){e.preventDefault();if(typeof revealIn==='function')revealIn(field);field.focus();field.select()}   // a view tab may hide it
});
