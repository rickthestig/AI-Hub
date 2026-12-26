/* Search across everything (hubstore/search_all.py, hub 1.33.0): the "Everything" choice of the Projects search, and the "Found in" results of
   Jump to. One query looks through projects, current files, checkpoint notes, memories, skills, handoffs and board tasks, and a click opens the hit where it
   lives. Since 1.91.0 the Projects search shows one ranked list, best first, with a chip per kind to narrow it, and "Also search older
   revisions" adds older versions of files (old_files). Both looks load this script, before projects.js. */
// kind: [group name, icon, word shown before a hit's details in the ranked list ('' when the details already say what it is)]
const SEARCH_GROUPS={projects:['Projects','project','Project'],files:['Files','file','File'],notes:['Checkpoint notes','check','Checkpoint note'],
  memories:['Memories','memory',''],skills:['Skills','skill',''],handoffs:['Handoffs','handoff',''],board:['Board tasks','check',''],people:['Tasks for people','check',''],old_files:['Older file versions','file','']};
/** [title, details] of one hit, for a result row or a Jump to line. */
function searchHitLines(kind,h){
  const status=s=>(typeof PROMPT_STATUS!=='undefined'&&PROMPT_STATUS[s])||s;   // static/js/prompt-handoffs.js
  switch(kind){
    case 'projects':return [h.name,'Revision '+h.revision+(h.archived?' · archived':'')];
    case 'files':return [h.path,h.name+' · revision '+h.revision+(h.line?' · line '+h.line:'')];
    case 'old_files':return [h.path,'Older version · '+h.name+' · revision '+h.revision];
    case 'notes':return h.label?[h.label,`Named revision ${h.revision} of ${h.name}`+(h.summary?' · '+h.summary:'')]:[h.name+' · revision '+h.revision,h.summary||''];   // label: hub 1.243.0, a revision someone named
    case 'memories':return [h.name,h.hub_wide?'Hub-wide memory':'Memory in '+h.project_name];
    case 'skills':return [h.name,'Skill · version '+h.version+(h.uses?' · used '+h.uses+(h.uses===1?' time':' times'):'')];
    case 'board':return [h.title,(h.item?'Board item':'Board task')+' · '+(BOARD_COLS.find(c=>c[0]===h.status)?.[1]||h.status)+(h.name?' · '+h.name:'')];   // hub 1.239.0
    case 'people':return [h.words,'Task for a person · '+({open:'open',back:'came back',done:'done',cancelled:'cancelled'}[h.state]||h.state)+(h.name?' · '+h.name:'')];   // hub 1.259.0
    case 'handoffs':return h.kind==='prompt'?[h.prompt||'Task',`Task from ${h.from_label} · ${status(h.status)}`+(h.taken_by?' · '+h.taken_by:'')]
      :[h.name,`Project handed off from ${h.from_label} · revision ${h.revision} · ${status(h.status)}`];
  }
  return [String(h.name||''),''];
}
function searchHitButton(kind,h,words,sayKind){
  const b=el('button',undefined,'file hit');b.type='button';
  const [title,sub]=searchHitLines(kind,h),line=el('span',undefined,'hit-title');
  const what=sayKind?SEARCH_GROUPS[kind][2]:'',details=[what,sub,h.similarity?searchSimilarWords(h.similarity):''].filter(Boolean).join(' · ');   // search by meaning (hubstore/meaning.py)
  line.append(icon(SEARCH_GROUPS[kind][1],'hit-ico'),el('strong',title));
  if(details)line.append(el('span',' · '+details));
  b.append(line);
  const text=String((kind==='skills'?h.description:h.snippet)||'').trim();
  if(text){
    const code=kind==='files'||kind==='old_files';
    const ex=el(code?'pre':'small',text,code?'hit-excerpt':'muted');
    if(code)codeInto(ex,h.path,text);
    markWords(ex,words);b.append(ex);
  }
  b.title={files:'Preview this file',old_files:'Preview this older version',memories:'Open this memory',skills:'Open this skill',handoffs:'Open this handoff',board:'Open this task on the Board',people:'Open this task'}[kind]||'Open this project';
  b.onclick=run(()=>openSearchHit(kind,h,words));
  return b;
}
/** The rows of an "Everything" search on the Projects view: one list, best first (res.ranked), and a chip per kind that narrows it. */
function everythingResults(res,words){
  const counts=res.counts||{},ranked=res.ranked||[],history=res.history;
  const total=Object.values(counts).reduce((a,b)=>a+b,0);
  const similar=searchSimilarSection(res.similar,words,true);   // 1.169.0: search by meaning, under the word results
  const ask=searchAskThis();
  const talks=res.files_most?[]:[...(typeof qnSearchRows==='function'?qnSearchRows(words.join(' ')):[]),...(window.talkFind?window.talkFind.row():[])];   // 1.280.0: a last row that asks only at a press: static/js/talk-find.js
  if(!total)return [emptyState('ill-search','No matches.','Every word has to appear in a hit: try fewer or shorter words'+(history?'.':', or tick "Also search older revisions".'),true),...(typeof fdNone==='function'?fdNone():[]),...ask,...similar,...talks];
  const many=k=>counts[k]>=(k==='files'&&res.files_most||50)&&(k==='files'||k==='skills');   // those two stop counting at 50
  const rows=ranked.map(r=>{const b=searchHitButton(r.kind,r.hit,words,true);b.dataset.kind=r.kind;return b});
  const note=el('p','','results-note');
  const say=kind=>{
    const shown=rows.filter(b=>!kind||b.dataset.kind===kind).length,n=kind?counts[kind]:total,more=kind?many(kind):Object.keys(counts).some(many);
    note.textContent=(shown<n?`Best ${shown} of ${n}${more?'+':''} matches`:`${n} match${n===1?'':'es'}, best first`)
      +(history?.partial?' · Older revisions: only the newest were read':'')+(typeof fdSaid==='function'?fdSaid(res):'');
  };
  const kinds=Object.keys(counts).filter(k=>counts[k]),chips=el('div',undefined,'toggle-row search-kinds');
  if(kinds.length>1)for(const k of ['',...kinds]){
    const c=el('button',k?`${SEARCH_GROUPS[k][0]} ${counts[k]}${many(k)?'+':''}`:'All','chip');c.type='button';c.setAttribute('aria-pressed',String(!k));
    c.onclick=()=>{for(const x of chips.children)x.setAttribute('aria-pressed',String(x===c));for(const b of rows)b.hidden=!!k&&b.dataset.kind!==k;say(k)};
    chips.append(c);
  }
  say('');
  return [note,...(kinds.length>1?[chips]:[]),...ask,...rows,...similar,...talks];
}
/** Hub 1.252.0: what is typed, as a question to the hub (static/js/hub-answers.js), which looks for any of its words. */
function searchAskThis(){
  if(typeof askHubOpen!=='function'||!askHubOpen.may()||!$('search')||$('search').value.trim().length<3)return [];
  const box=el('p',undefined,'small-note search-ask'),b=el('button','Ask this','sm');b.type='button';b.onclick=()=>askHubOpen($('search').value);
  box.append(b,' ',el('span','Ask the hub looks for any of the words, and an agent can write an answer from what it finds.','muted'));return [box];
}
/* ---- Similar results (hub 1.169.0): what search by meaning (hubstore/meaning.py) finds that the words did not, under the word results of the
   Projects search and of the Skills and Memories filters. Empty, with no heading, while search by meaning is off or finds nothing close. ---- */
function searchSimilarWords(sim){return Math.round(Math.max(0,Math.min(1,sim))*100)+'% similar'}
function searchSimilarHead(n,what){
  const head=el('div',undefined,'similar-head');
  head.append(el('h3',what||'Similar results'),el('span',`${n} about the same thing in other words`,'results-note'));
  return head;
}
/** Nodes for a list of {kind, similarity, hit} from search_everything's `similar` or search_similar: a heading and one row per hit. */
function searchSimilarSection(list,words,sayKind){
  if(!Array.isArray(list)||!list.length)return [];
  const rows=list.filter(r=>SEARCH_GROUPS[r.kind]).map(r=>{const b=searchHitButton(r.kind,{...r.hit,similarity:r.similarity},words,sayKind);b.classList.add('similar-hit');return b});
  return rows.length?[searchSimilarHead(rows.length),...rows]:[];
}
let searchSimilarSeq=0;
/** search_similar for a query, or {on:false, hits:[]} when it may not be asked, the query is short or the hub refuses it. */
async function searchSimilarFetch(query,kinds,limit){
  const q=String(query||'').trim();
  if(q.length<2||(typeof portalMay==='function'&&!portalMay('search_similar')))return {on:false,hits:[]};
  try{return await api('search_similar',{query:q,kinds,limit:limit||12})}catch(e){return {on:false,hits:[]}}
}
/** Fill `box` (a container under a filter's list) with similar results after a short pause; keep(hit) drops what the list already shows,
   card(r) draws one result. A newer call or an empty query clears the box first. */
function searchSimilarInto(box,query,kinds,keep,card,title){
  const mine=++searchSimilarSeq;clearTimeout(searchSimilarInto.timer);
  box.replaceChildren();box.hidden=true;
  if(String(query||'').trim().length<2)return;
  searchSimilarInto.timer=setTimeout(async()=>{
    const res=await searchSimilarFetch(query,kinds);
    if(mine!==searchSimilarSeq)return;
    const hits=(res.hits||[]).filter(keep),cards=hits.map(card).filter(Boolean);
    if(!cards.length)return;
    const grid=el('div',undefined,'grid similar-grid');grid.append(...cards);
    box.replaceChildren(searchSimilarHead(cards.length,title),grid);box.hidden=false;
  },350);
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
  const seen=typeof rfShown==='function'?rfShown(t.files,x=>api('talk_file_read',{id:x})):null;if(seen)body.insertBefore(seen,body.children[2]||null);   // hub 1.241.0: what came with it
  // hub 1.241.0: go on from it, or open the conversation it is in. Only your own quick tasks: not the board's, and not another person's
  const acts=d.querySelector('.actions');acts.querySelector('.found-task-on')?.remove();
  if(typeof promptContinue==='function'&&(typeof portalMay!=='function'||portalMay('talk_links'))){
    const links=await api('talk_links',{handoffs:[id]}).catch(()=>null),talk=links&&links[id];
    const on=links&&promptContinue({id,talk,goes_on:!talk&&!t.talk&&t.from_device==='web'&&!t.project&&!t.board&&!t.background&&['answered','failed'].includes(t.status)});
    if(on){on.classList.add('found-task-on');on.addEventListener('click',()=>shut(d));acts.prepend(on)}
  }
  openDialog(d);
}
/** A checkpoint's notes stand in the project's History, not on the tab that was open last (1.307.0). */
async function openFoundNote(project,revision){await openProject(project,revision);if(typeof current!=='undefined'&&current&&current.id===project&&typeof showPane==='function')showPane('history')}
/** Open a hit where it lives: a project or one of its revisions, the file preview, the memory or skill dialog, or the handoff. */
async function openSearchHit(kind,h,words=[]){
  if(kind==='files'&&h.line&&typeof fdOpen==='function')return fdOpen({...h,find:words.join(' ')});   // 1.300.0: at its line
  if(kind==='files'||kind==='old_files')return openFoundFile(h,words);
  if(kind==='projects')return openProject(h.project);
  if(kind==='notes')return openFoundNote(h.project,h.revision);
  if(kind==='memories'){
    await memoriesLoad();   // static/js/memories.js: a fresh list; 1.301.0: over the page you are on
    const m=memoryList.find(x=>x.name===h.name&&(h.hub_wide?x.hub_wide:!x.hub_wide&&x.project_id===h.project_id));
    if(!m)throw Error('That memory is no longer there.');
    return showMemory(m);
  }
  if(kind==='skills'){$('skills-tab').click();return showSkill(h.name)}
  if(kind==='board')return boardOpen(h.id);
  if(kind==='people')return pplOpen(h.id);   // hub 1.259.0 (static/js/people-tasks.js)
  if(kind==='handoffs')return h.kind==='prompt'?showFoundTask(h.id):openProject(h.project,h.revision);
}
/** Jump to (static/ui/command-palette.js): what a query finds inside the hub, as palette items. */
async function searchEverythingItems(q,kinds){
  const notes=typeof qnJump==='function'?qnJump(q):[];   // 1.292.0: your own quick notes, asked for on their own
  const res=await api('search_everything',{query:q,limit:4,kinds,similar:false}),words=searchWords(q),out=[];
  const cut=(s,n)=>{s=String(s||'').replace(/\s+/g,' ').trim();return s.length>n?s.slice(0,n-1)+'…':s};
  for(const [kind,hits] of Object.entries(res.groups||{}))
    for(const h of hits){
      const [title,sub]=searchHitLines(kind,h);
      out.push({group:'Found in '+SEARCH_GROUPS[kind][0].toLowerCase(),label:cut(title,90),hint:cut(sub,48),run:()=>run(()=>openSearchHit(kind,h,words))()});
    }
  out.push(...await notes);
  return out;
}
