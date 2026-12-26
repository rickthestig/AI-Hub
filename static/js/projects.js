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
},true);   // true: the form is open before the settings answer, so a press after Cancel opens it again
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
const starterLabel=el('label','Starter files');   // 1.197.0 (START-05): starter files, apart from Project configuration (a project's Settings)
starterLabel.append(starter,el('small','','muted'));
const starterHint=starterLabel.querySelector('small');
function projectStarterHint(){   // 1.307.0: the words follow the choice; a blank project saves nothing
  starterHint.textContent=(starter.value?'Creates README.md and AI_CONTEXT.md as the first saved version.':'Starts empty: nothing is saved until you add a file or an agent saves its work.')+' Checks, routing and the environment are set later, in the project\'s Settings under Project configuration.';
}
starter.onchange=projectStarterHint;$('create-form').addEventListener('reset',()=>setTimeout(projectStarterHint));projectStarterHint();
$('create-form').querySelector('.actions').before(starterLabel,creationField);
/* 1.203.0 (UX-12): one project for one intent. Each deliberate Create gets a request id, kept through retries while the form is unchanged;
   the hub answers a repeat with the project it already made. A lost answer leaves the form open as Still checking, with Check status (a
   read that creates nothing) and Send again (safe: the same request). A name match is never taken as proof. */
let projectCreateIntent=null;
function projectCreateId(){const a=new Uint8Array(12);crypto.getRandomValues(a);return 'web-'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
function projectCreateArgs(){
  const args={name:$('name').value,description:$('description').value,...(!creationField.hidden&&creationProfile.value?{environment:creationProfile.value}:{})};
  const key=JSON.stringify([args.name.trim(),args.description,args.environment||'',starter.value]);
  if(!projectCreateIntent||projectCreateIntent.key!==key)projectCreateIntent={key,id:projectCreateId()};
  return {...args,request_id:projectCreateIntent.id};
}
const projectLost=e=>/fetch|network|timed? ?out|connection|abort|failed to load|502|503|504|gateway/i.test(e&&e.message||String(e));
function projectCreateState(kind,text,actions){
  let box=$('create-state');
  if(!box){box=el('div',undefined,'create-state');box.id='create-state';box.setAttribute('role','status');$('create-form').querySelector('.actions').before(box)}
  if(!kind){box.remove();return}
  box.className='create-state create-'+kind;box.replaceChildren(el('strong',{checking:'Still checking',not:'Not created',older:'Cannot confirm'}[kind]||''),el('span',' '+text));
  if(actions)box.append(...actions);
}
async function projectCreated(p,args){
  projectCreateIntent=null;projectCreateState(null);
  const template=projectStarters[starter.value];
  shut($('project-dialog'));
  $('create-form').reset();
  let problem='';
  if(template){
    const encode=text=>btoa(String.fromCharCode(...new TextEncoder().encode(text)));
    const files={'README.md':encode('# '+args.name+'\n\n'+args.description+'\n\n## '+template[1]+'\n'),
               'AI_CONTEXT.md':encode('# '+args.name+'\n\n## Goal\n'+args.description+'\n\n## Current state\n\n## Next steps\n')};
    projectStarterRetry={id:p.id,summary:'Start from '+template[0],files};
    problem=await projectStarterSave(projectStarterRetry);
  }
  await refresh();
  await openProject(p.id);
  projectStarterBanner(problem);
}
$('create-form').onsubmit=busyHandler($('create-form').querySelector('.primary'),async()=>{
  const args=projectCreateArgs();
  let p;
  try{p=await api('create_project',args)}
  catch(error){
    if(!projectLost(error)){projectCreateState('not','The Hub said no: '+(error.message||error)+' Change what it asks and create again.');throw error}
    return projectCreateCheck(args,true);
  }
  await projectCreated(p,args);
});
// After a lost answer: ask the Hub about this request only, and say which of the three it is.
async function projectCreateCheck(args,first){
  const check=el('button','Check status','sm');check.type='button';
  check.onclick=busyHandler(check,()=>projectCreateCheck(args,false));
  projectCreateState('checking',first?'We lost the connection after you sent it. The form stays as it is while we ask the Hub about this request.':'Asking the Hub about this request…',[check]);
  let got;
  try{got=await api('create_project',{...args,check_only:true})}
  catch(e){
    if(/unexpected keyword|check_only|request_id/i.test(e.message||'')){
      const open=el('button','Open Projects','sm');open.type='button';open.onclick=()=>{shut($('project-dialog'));$('projects-tab').click()};
      projectCreateState('older','This Hub cannot confirm a single request. Look in Projects for a project made in the last few minutes before you create it again.',[open]);return;
    }
    projectCreateState('checking','The Hub cannot be reached yet. Nothing is sent again until you check.',[check]);return;
  }
  if(got.state==='created'){notice('The Hub received it: '+got.name+' was created once.');return projectCreated(got,args)}
  const again=el('button','Send again','sm primary');again.type='button';
  again.onclick=busyHandler(again,()=>$('create-form').requestSubmit());
  projectCreateState('not','The Hub has no project for this request, so nothing was saved. Send again makes it once.',[again]);
}
$('cancel-project').addEventListener('click',()=>{projectCreateIntent=null;projectCreateState(null)});
/* Starter files are a second step on the confirmed project. Before writing, read the project: if the files are already there (an answer
   lost on the way back), finish; if someone saved since, write nothing and say so; a write whose answer is lost is never repeated blind. */
async function projectStarterSha(b64){const bytes=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('')}
async function projectStarterSave(r){
  let now;
  try{now=await api('get_project',{project_id:r.id,history:false})}
  catch(e){return 'Project created. The starter files are not saved yet: '+(e.message||e)}
  if(now.revision>0){
    const want=Object.entries(r.files),have=now.manifest||{};
    const same=(await Promise.all(want.map(async([path,b64])=>have[path]===await projectStarterSha(b64)))).every(Boolean);
    projectStarterRetry=null;
    return same?'':'The project already has a saved version, so the starter files were not added. Nothing was overwritten.';
  }
  try{await api('checkpoint',{project_id:r.id,base_revision:0,summary:r.summary,device:'Web browser',model:'Manual',files:r.files});projectStarterRetry=null;return ''}
  catch(e){
    if(projectLost(e))return 'Project created. We lost the answer while saving the starter files: Retry checks whether they were saved before it writes.';
    return 'Project created. The starter files were not saved: '+(e.message||e);
  }
}
/* 1.197.0 (START-06): a project made without its starter files says so on its page, with Retry starter files. The retry saves on revision 0
   only, so it never makes a second project or writes over a save made since; it reads the project first and says when one was made. */
let projectStarterRetry=null;
function projectStarterBanner(problem){
  let b=$('starter-retry');
  if(!problem||!projectStarterRetry||!current||current.id!==projectStarterRetry.id){b?.remove();return}
  if(!b){b=el('div',undefined,'banner banner-warn starter-retry');b.id='starter-retry';b.setAttribute('role','alert');$('historical-banner').before(b)}
  const retry=el('button','Retry starter files','sm');retry.type='button';
  retry.onclick=busyHandler(retry,async()=>{
    const r=projectStarterRetry;if(!r)return b.remove();
    const left=await projectStarterSave(r);   // 1.203.0: reads first; writes only on revision 0
    if(left){if(!projectStarterRetry)b.replaceChildren(el('span',left));else b.firstChild.textContent=left+' ';return}
    b.remove();notice('Starter files saved.');await openProject(r.id);
  });
  b.replaceChildren(el('span',problem+' '),retry);
}
$('projects-tab').onclick=run(async()=>{view('projects');await refresh()});
$('back').onclick=$('projects-tab').onclick;
$('refresh').onclick=run(refresh);
$('connections-tab').onclick=run(connections);
$('checkpoint-form').onsubmit=run(()=>withBusy($('checkpoint-form').querySelector('button'),async()=>{const id=current.id,still=projectStill(),name=current.name,sent={summary:$('summary').value,prompt:$('prompt').value,'next-steps':$('next-steps').value};await api('checkpoint',{project_id:id,base_revision:current.selected_revision,summary:$('summary').value,prompt:$('prompt').value,next_steps:$('next-steps').value,device:'Web browser',model:'Manual'});if(still()){$('checkpoint-form').reset();if(typeof polishDraftKeep==='function')polishDraftKeep();await projectReload(id);notice('Checkpoint saved.')}else{projectDraftSent(id,sent);notice(`Checkpoint saved in "${name}".`)}}));   // 1.231.0: what was typed on another project meanwhile stays
async function sha256(buffer){return[...new Uint8Array(await crypto.subtle.digest('SHA-256',buffer))].map(b=>b.toString(16).padStart(2,'0')).join('')}
// 1.219.0: the picked files go to the preview first (static/js/drop-upload.js): what is new, what would be replaced, what is refused. Nothing is sent from here.
$('upload').onchange=run(()=>{const picked=[...$('upload').files];$('upload').value='';return duPicked(picked,'button')});
/* ---- Projects list ---- */
let showArchived=false;
/* A filter by name above the cards, from nine projects on, and in the default look the sort menu too (hub 1.231.0; the Animated look has its own,
   ui/project-order.js, and both keep the choice under the same key). The filter reads name, id and description and is not kept; the search box
   above still looks through everything on the hub. */
const PROJECT_FILTER_FROM=9,PROJECT_SORT_KEY='aihub-project-sort',PROJECT_SORTS=[['updated','Last updated'],['name','Name'],['saves','Most saves']];
let projectFilter='',projectSort=(()=>{try{const v=JSON.parse(localStorage.getItem(PROJECT_SORT_KEY));return PROJECT_SORTS.some(([k])=>k===v)?v:'updated'}catch(e){return 'updated'}})();
function projectMatch(p){const text=[p.name,p.id,p.description].join(' ').toLowerCase();return projectFilter.toLowerCase().split(/\s+/).every(w=>text.includes(w))}
function projectSorted(list){   // Last updated is the hub's own order
  if($('project-order')||projectSort==='updated')return list;
  const by=projectSort==='name'?(a,b)=>String(a.name).localeCompare(String(b.name),undefined,{sensitivity:'base',numeric:true}):(a,b)=>(b.revision||0)-(a.revision||0)||(b.updated||0)-(a.updated||0);
  return [...list].sort(by);
}
function projectTools(count,all){
  let box=$('project-list-tools');   // 1.261.2: not project-tools, which is the Tools button of a project's page (project-tools.js): a project opened by its link had that one first
  if(!box){
    box=el('div',undefined,'list-tools');box.id='project-list-tools';box.setAttribute('role','search');box.setAttribute('aria-label','Projects on this page');
    const f=el('input');f.type='search';f.id='project-filter';f.placeholder='Filter by name or description';f.setAttribute('aria-label','Filter');f.autocomplete='off';f.spellcheck=false;
    f.oninput=()=>{projectFilter=f.value.trim();renderProjects(false)};
    const fl=el('label');fl.append(f);
    const n=el('span','','muted small-note');n.id='project-filter-count';n.setAttribute('role','status');
    const s=el('select');s.id='project-sort-plain';
    for(const [k,t] of PROJECT_SORTS){const o=el('option',t);o.value=k;s.append(o)}
    s.value=projectSort;s.onchange=()=>{projectSort=s.value;try{localStorage.setItem(PROJECT_SORT_KEY,JSON.stringify(projectSort))}catch(e){}renderProjects(false)};
    const sl=el('label','Sort ');sl.append(s);
    box.append(fl,n,sl);
    const row=document.querySelector?.('#projects-view>.toggle-row');if(row)row.append(box);else $('project-list').before(box);   // hub 1.291.0: one row with List and Explorer
  }
  box.hidden=all<PROJECT_FILTER_FROM&&!projectFilter;
  $('project-sort-plain').parentNode.hidden=!!$('project-order');
  box.classList.toggle('fx-off',$('project-list').classList.contains('fx-off'));   // the Explorer shows instead (file-explorer.js)
  $('project-filter-count').textContent=projectFilter?`${count} of ${all}`:'';
}
function renderProjects(animate){
  const list=$('project-list');
  list.replaceChildren();
  const archivedCount=projects.filter(p=>p.archived).length;
  const toggle=$('toggle-archived');
  toggle.hidden=!archivedCount;
  toggle.textContent=(showArchived?'Hide archived (':'Show archived (')+archivedCount+')';
  toggle.setAttribute('aria-pressed',String(showArchived));
  const all=projects.filter(p=>showArchived||!p.archived),shown=projectSorted(projectFilter?all.filter(projectMatch):all);
  projectTools(shown.length,all.length);
  const cards=[];
  for(const p of shown){
    const card=el('button',undefined,'card'+(p.archived?' is-archived':''));card.type='button';card.dataset.pid=p.id;   // 1.75.0: static/js/removal-guard-bulk.js marks guarded cards
    const top=el('div',undefined,'card-top');
    const badges=el('span',undefined,'badges');
    if(p.archived)badges.append(pill('archived'));
    badges.append(el('span','Revision '+p.revision,'badge'));
    top.append(typeof pgMark==='function'&&(pgLook(p.id).mark||pgLook(p.id).colour)?pgMark(p.id,true):icon('project','card-ico'),badges);   // 1.295.0: its own mark (static/js/project-groups.js)
    card.append(top,el('h2',p.name),el('p',p.description||'Ready for files, prompts, and your next idea.'));
    const last=p.last||{};
    if(last.summary){
      const who=[last.model,last.device].filter(Boolean).join(' · ');
      const latest=el('small',undefined,'latest');latest.append(el('span','Latest'+(last.revision&&last.revision!==p.revision?', in revision '+last.revision:'')+': '+last.summary+(who?' ('+who+')':'')));card.append(latest);   // 1.210.2: the two-line cut is on the inner span, so a third line no longer shows through the box's padding
    }
    const foot=el('small',undefined,'card-foot');foot.append(timeEl(p.updated,'','Updated '));
    card.append(foot);
    card.onclick=run(()=>openProject(p.id));
    cards.push(card);
  }
  const parts=typeof pgParts==='function'?pgParts(shown):null;   // 1.295.0: in groups, once there is one
  list.append(...(parts?pgDraw(parts,new Map(shown.map((p,i)=>[p.id,cards[i]])),!!projectFilter):cards));if(typeof pgTools==='function')pgTools();
  if(animate)reveal(cards);
  if(typeof removalBulkMark==='function')removalBulkMark();
  const stored=projectFilter&&!showArchived?projects.filter(p=>p.archived&&projectMatch(p)).length:0;
  if(projectFilter&&(stored||!shown.length)){   // nothing by that name here: where else it may be
    const line=el('div',undefined,'actions start list-none');
    if(!shown.length)line.append(el('span','No project here is called that.'));
    if(stored){const b=el('button',`Show ${stored} in archived`,'sm');b.type='button';b.onclick=()=>{showArchived=true;renderProjects(false)};line.append(b)}
    if(!shown.length){const b=el('button',`Search everything for "${projectFilter}"`,'sm');b.type='button';b.onclick=busyHandler(b,async()=>{$('search').value=projectFilter;$('search-kind').value='search_everything';$('search-history-row').hidden=false;$('search').focus();await runSearch(false)});line.append(b)}
    list.append(line);
  }else if(!shown.length){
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
  if(typeof fdSearching==='function')fdSearching(q,live);   // 1.300.0: its address, its filters, earlier searches (static/js/search-narrow.js)
  const older=kind==='search_everything'&&$('search-history').checked,key=kind+'\n'+older+'\n'+q;
  if(!results.children.length)results.append(...skelRows(2,'skel-row slim'));
  let rows;
  try{rows=await (typeof fdAsk==='function'&&fdAsk(kind,q,older)||api(kind,kind==='search_everything'?{query:q,top:40,history:older}:{query:q}))}
  catch(e){
    if(mine!==searchSeq)return;
    results.replaceChildren();
    if(!live)throw e;
    results.append(el('p','Cannot search for that yet: '+e.message,'results-note'));return;   // typing: no pop-up for a half-typed query
  }
  if(mine!==searchSeq)return;   // a newer search (or a cleared box) came after this one
  const hits=[],words=searchWords(q);
  if(kind==='search_everything'||rows.ranked){   // static/js/search-all.js: one ranked list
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
    }else b.onclick=run(()=>openFoundNote(r.project,r.revision));
    hits.push(b);
  }
  const fresh=!searchShown;   // animate only when results first appear, not on every key
  searchShown=key;
  results.replaceChildren();
  if(hits.length){results.append(el('p',`${hits.length} match(es)`,'results-note'),...hits);if(fresh)reveal(hits)}
  if(!rows.length)results.append(emptyState('ill-search','No matches.','Try another word from a summary, prompt or file, or search Everything.',true));
  if(kind==='search_files'){   // 1.169.0: files about the same thing in other words, under the word matches (static/js/search-all.js)
    const sim=await searchSimilarFetch(q,['files']);
    if(mine!==searchSeq)return;
    const have=new Set(rows.map(r=>r.project+'\n'+r.path));
    results.append(...searchSimilarSection((sim.hits||[]).filter(r=>!have.has(r.hit.project+'\n'+r.hit.path)),words,false));
  }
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
  if(document.querySelector('dialog[open]:not(.bs-held)'))return;
  const field=currentView==='projects'?$('search'):currentView==='skills'?$('skill-filter'):currentView==='memories'?$('memory-filter'):null;
  if(field){e.preventDefault();if(typeof revealIn==='function')revealIn(field);field.focus();field.select()}   // a view tab may hide it
});
