/* Search across everything (hubstore/search_all.py, hub 1.33.0): the "Everything" choice of the Projects search, and the "Found in" results of
   Jump to. One query looks through projects, current files, checkpoint notes, memories, skills and handoffs; each group shows its best few and
   how many it found, and a click opens the hit where it lives. Both looks load this script, before projects.js. */
const SEARCH_GROUPS={projects:['Projects','project'],files:['Files','file'],notes:['Checkpoint notes','check'],memories:['Memories','memory'],
  skills:['Skills','skill'],handoffs:['Handoffs','handoff']};
/** [title, details] of one hit, for a result row or a Jump to line. */
function searchHitLines(kind,h){
  const status=s=>(typeof PROMPT_STATUS!=='undefined'&&PROMPT_STATUS[s])||s;   // static/js/prompt-handoffs.js
  switch(kind){
    case 'projects':return [h.name,'Revision '+h.revision+(h.archived?' · archived':'')];
    case 'files':return [h.path,h.name+' · revision '+h.revision];
    case 'notes':return [h.name+' · revision '+h.revision,h.summary||''];
    case 'memories':return [h.name,h.hub_wide?'Hub-wide memory':'Memory in '+h.project_name];
    case 'skills':return [h.name,'Skill · version '+h.version+(h.uses?' · used '+h.uses+(h.uses===1?' time':' times'):'')];
    case 'handoffs':return h.kind==='prompt'?[h.prompt||'Task',`Task from ${h.from_label} · ${status(h.status)}`+(h.taken_by?' · '+h.taken_by:'')]
      :[h.name,`Project handed off from ${h.from_label} · revision ${h.revision} · ${status(h.status)}`];
  }
  return [String(h.name||''),''];
}
function searchHitButton(kind,h,words){
  const b=el('button',undefined,'file hit');b.type='button';
  const [title,sub]=searchHitLines(kind,h),line=el('span',undefined,'hit-title');
  line.append(icon(SEARCH_GROUPS[kind][1],'hit-ico'),el('strong',title));
  if(sub)line.append(el('span',' · '+sub));
  b.append(line);
  const text=String((kind==='skills'?h.description:h.snippet)||'').trim();
  if(text){
    const ex=el(kind==='files'?'pre':'small',text,kind==='files'?'hit-excerpt':'muted');
    if(kind==='files')codeInto(ex,h.path,text);
    markWords(ex,words);b.append(ex);
  }
  b.title={files:'Preview this file',memories:'Open this memory',skills:'Open this skill',handoffs:'Open this handoff'}[kind]||'Open this project';
  b.onclick=run(()=>openSearchHit(kind,h,words));
  return b;
}
/** The rows of an "Everything" search on the Projects view: a heading per group that found something, then its hits. */
function everythingResults(res,words){
  const counts=res.counts||{},groups=res.groups||{};
  const total=Object.values(counts).reduce((a,b)=>a+b,0);
  if(!total)return [emptyState('ill-search','No matches.','Every word has to appear in a hit: try fewer or shorter words.',true)];
  const kinds=Object.keys(groups).filter(k=>(groups[k]||[]).length);
  const out=[el('p',`Found in ${kinds.length} place${kinds.length===1?'':'s'}`,'results-note')];
  for(const kind of kinds){
    const hits=groups[kind],n=counts[kind],capped=n>=50&&(kind==='files'||kind==='skills');
    const head=el('h3',SEARCH_GROUPS[kind][0]+' · '+(n>hits.length?`${hits.length} of ${capped?'50+':n}`:n),'search-group');
    out.push(head,...hits.map(h=>searchHitButton(kind,h,words)));
  }
  return out;
}
/** A file hit (from search_files or search_everything): preview it in the file dialog, as of the revision the match is in. */
async function openFoundFile(r,words){
  const [p,s]=await Promise.all([api('get_project',{project_id:r.project,revision:r.revision,history:false}),
    api('file_sizes',{project_id:r.project,revision:r.revision}).catch(()=>({sizes:{},parts_only:[]}))]);
  if(!p.manifest[r.path])throw Error('That file is no longer in revision '+r.revision+'.');
  await openFileDialog({project_id:r.project,revision:r.revision,path:r.path,hash:p.manifest[r.path],size:s.sizes?.[r.path],parts:(s.parts_only||[]).includes(r.path)},words,true);
}
/** A quick task handed to a computer or app, with its whole prompt and answer. */
async function showFoundTask(id){
  const t=await api('prompt_handoff_read',{id});
  let d=$('found-task-dialog');
  if(!d){
    d=el('dialog',undefined,'wide');d.id='found-task-dialog';d.setAttribute('aria-labelledby','found-task-title');
    const head=el('div',undefined,'dialog-head'),title=el('h2'),meta=el('p',undefined,'muted');title.id='found-task-title';meta.id='found-task-meta';head.append(title,meta);
    const body=el('div',undefined,'dialog-body');body.id='found-task-body';
    const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.onclick=()=>shut(d);acts.append(close);
    d.append(head,body,acts);document.body.append(d);
  }
  const [,sub]=searchHitLines('handoffs',{kind:'prompt',from_label:t.from_label,status:t.status,taken_by:t.claimed_label});
  $('found-task-title').textContent='Task for '+(t.to_label||'a computer or app');
  $('found-task-meta').textContent=sub+' · '+date(t.created);
  const body=$('found-task-body');body.replaceChildren();
  for(const [label,text] of [['Task',t.prompt],[t.status==='failed'?'Why it failed':'Answer',t.reply]]){
    if(!text)continue;
    const pre=el('pre',text,'preview-text');pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';
    body.append(el('h3',label),pre);
  }
  if(!t.reply)body.append(el('p','No answer yet.','muted'));
  openDialog(d);
}
/** Open a hit where it lives: a project or one of its revisions, the file preview, the memory or skill dialog, or the handoff. */
async function openSearchHit(kind,h,words=[]){
  if(kind==='files')return openFoundFile(h,words);
  if(kind==='projects')return openProject(h.project);
  if(kind==='notes')return openProject(h.project,h.revision);
  if(kind==='memories'){
    await memories();   // static/js/memories.js: shows the Memories view with a fresh list
    const m=memoryList.find(x=>x.name===h.name&&(h.hub_wide?x.hub_wide:!x.hub_wide&&x.project_id===h.project_id));
    if(!m)throw Error('That memory is no longer there.');
    return showMemory(m);
  }
  if(kind==='skills'){$('skills-tab').click();return showSkill(h.name)}
  if(kind==='handoffs')return h.kind==='prompt'?showFoundTask(h.id):openProject(h.project,h.revision);
}
/** Jump to (static/ui/command-palette.js): what a query finds inside the hub, as palette items. */
async function searchEverythingItems(q,kinds){
  const res=await api('search_everything',{query:q,limit:4,kinds}),words=searchWords(q),out=[];
  const cut=(s,n)=>{s=String(s||'').replace(/\s+/g,' ').trim();return s.length>n?s.slice(0,n-1)+'…':s};
  for(const [kind,hits] of Object.entries(res.groups||{}))
    for(const h of hits){
      const [title,sub]=searchHitLines(kind,h);
      out.push({group:'Found in '+SEARCH_GROUPS[kind][0].toLowerCase(),label:cut(title,90),hint:cut(sub,48),run:()=>run(()=>openSearchHit(kind,h,words))()});
    }
  return out;
}
