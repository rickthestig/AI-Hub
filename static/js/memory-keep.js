/* Memory housekeeping (hub 1.215.0, hubstore/memory_keep.py): what keeps a Memories page with hundreds of memories in order.
   - Sort: newest, oldest, by name, or the ones nobody confirmed or used for longest. The choice is remembered and follows the account
     (static/js/prefs-sync.js).
   - A long list draws its first MEMORY_KEEP_STEP cards and a "Show more" button, so the page stays quick.
   - Rename and move: the memory's pop-up has a Name and a "Where it lives" field. Save renames (memory_rename), moves (memory_move) and
     saves the text, in that order, and its button is busy while it runs, so it cannot be pressed twice. Closing the pop-up with unsaved
     changes loses nothing: a message offers "Keep editing", and the changes are still there the next time that memory is opened.
   - Select several: a tick box on each card, "Select all shown", a count, then Still true, Move or Delete (one Undo for the whole batch,
     static/js/undo.js).
   - Export the shown memories as Markdown or JSON (made in the browser), and import such a file: the hub says what would be added and
     what would replace a memory that is there (memory_import dry_run), and nothing is replaced unless it is ticked in that preview.
   Memory text is written by agents: it is only ever shown as text. Every top-level name starts with memoryKeep or MEMORY_KEEP. */
const MEMORY_KEEP_STEP=60,MEMORY_KEEP_SORT_KEY='aihub-memory-sort',MEMORY_KEEP_MAX=500;
const MEMORY_KEEP_SORTS=[['newest','Newest first'],['oldest','Oldest first'],['name','Name'],['untouched','Not confirmed or used for longest']];
let memoryKeepLimit=MEMORY_KEEP_STEP,memoryKeepShownList=[],memoryKeepPageList=[],memoryKeepSkip=false;
const memoryKeepPicked=new Set(),memoryKeepDrafts=typeof wdStore==='function'?wdStore('memory'):new Map();   // 1.305.0: through a reload too (static/js/drafts.js)

/* ---- pure helpers (portal_tests/memory_housekeeping_test.js) ---- */
function memoryKeepKey(m){return (m.hub_wide?'*':m.project_id)+'\n'+m.name}
/** A sorted copy. untouched: the longest since it was saved, found by a search or marked still true comes first. */
function memoryKeepSort(list,how){
  const byName=(a,b)=>a.name.localeCompare(b.name,undefined,{sensitivity:'base',numeric:true})||memoryKeepKey(a).localeCompare(memoryKeepKey(b));
  const t=m=>m.touched||m.updated||0;
  const fn=how==='name'?byName:how==='oldest'?(a,b)=>(a.updated||0)-(b.updated||0)||byName(a,b)
    :how==='untouched'?(a,b)=>t(a)-t(b)||byName(a,b):(a,b)=>(b.updated||0)-(a.updated||0)||byName(a,b);
  return [...list].sort(fn);
}
function memoryKeepSortValue(v){return MEMORY_KEEP_SORTS.some(([k])=>k===v)?v:'newest'}
function memoryKeepIso(t){try{return t?new Date(t*1000).toISOString():''}catch(e){return ''}}
/** The longest run of backticks in a text, so a fence around it can be longer. */
function memoryKeepFence(text){let most=0;for(const m of String(text).matchAll(/`+/g))most=Math.max(most,m[0].length);return '`'.repeat(Math.max(3,most+1))}
/** Memories as a Markdown file: one section each, with where it lives and its text in a fenced block (so any text survives). */
function memoryKeepMarkdown(list,when){
  const out=['# Memories','',`Exported ${memoryKeepIso(when)||'from the hub'}. ${list.length} ${list.length===1?'memory':'memories'}.`,''];
  for(const m of list){
    const line=m.name.replace(/\s+/g,' ').trim(),fence=memoryKeepFence(m.body);
    out.push('## '+line,'');
    if(line!==m.name)out.push('- Exact name: '+JSON.stringify(m.name));
    out.push(m.hub_wide?'- Scope: hub-wide':`- Scope: project ${m.project_id}${m.project_name?' ('+m.project_name.replace(/\s+/g,' ')+')':''}`);
    if(m.updated)out.push('- Saved: '+memoryKeepIso(m.updated));
    if(m.author)out.push('- By: '+String(m.author).replace(/\s+/g,' '));
    out.push('',fence,m.body,fence,'');
  }
  return out.join('\n');
}
function memoryKeepJson(list,when){
  return JSON.stringify({format:'ai-hub-memories',version:1,exported:memoryKeepIso(when),memories:list.map(m=>({name:m.name,body:m.body,hub_wide:!!m.hub_wide,
    project_id:m.hub_wide?'':m.project_id,project_name:m.hub_wide?'':(m.project_name||''),updated:m.updated||null,author:m.author||''}))},null,2)+'\n';
}
function memoryKeepClean(x){
  if(!x||typeof x!=='object')return null;
  const hub=x.hub_wide===true||(!x.project_id&&!x.project_name&&x.hub_wide!==false);
  return {name:typeof x.name==='string'?x.name:'',body:typeof x.body==='string'?x.body:'',hub_wide:hub,project_id:hub?'':String(x.project_id||''),project_name:hub?'':String(x.project_name||'')};
}
/** A file's text as memories: {items, errors}. JSON as this page exports it (or a bare list), else Markdown as this page exports it. */
function memoryKeepParse(text){
  const src=String(text||'').replace(/^\uFEFF/,''),items=[],errors=[];
  const start=src.trimStart();
  if(start.startsWith('{')||start.startsWith('[')){
    let data;try{data=JSON.parse(src)}catch(e){return {items,errors:['The file is not valid JSON: '+e.message]}}
    const rows=Array.isArray(data)?data:data&&Array.isArray(data.memories)?data.memories:null;
    if(!rows)return {items,errors:['The file has no list of memories.']};
    rows.forEach((r,i)=>{const m=memoryKeepClean(r);if(m&&m.name&&m.body)items.push(m);else errors.push(`Entry ${i+1} has no name or no text.`)});
    return {items,errors};
  }
  const lines=src.split(/\r?\n/);let i=0;
  while(i<lines.length){
    const head=/^## (.+)$/.exec(lines[i]);
    if(!head){i++;continue}
    const m={name:head[1].trim(),body:'',hub_wide:true,project_id:'',project_name:''};i++;
    let fence='';
    for(;i<lines.length;i++){
      const l=lines[i];
      if(/^`{3,}\s*$/.test(l)){fence=l.trim();i++;break}
      if(/^## /.test(l))break;
      let x;
      if((x=/^- Exact name: (.+)$/.exec(l))){try{const n=JSON.parse(x[1]);if(typeof n==='string'&&n)m.name=n}catch(e){}}
      else if(/^- Scope: hub-wide\s*$/i.test(l)){m.hub_wide=true;m.project_id='';m.project_name=''}
      else if((x=/^- Scope: project (\S+)(?: \((.*)\))?\s*$/i.exec(l))){m.hub_wide=false;m.project_id=x[1];m.project_name=x[2]||''}
    }
    if(!fence){errors.push(`"${m.name}" has no text block.`);continue}
    const body=[];let closed=false;
    for(;i<lines.length;i++){if(lines[i].trim()===fence){closed=true;i++;break}body.push(lines[i])}
    if(!closed){errors.push(`The text of "${m.name}" is not closed.`);continue}
    m.body=body.join('\n');
    if(m.body.trim())items.push(m);else errors.push(`"${m.name}" has no text.`);
  }
  if(!items.length&&!errors.length)errors.push('No memories were found in the file. Use a file exported from this page.');
  return {items,errors};
}
/** Point each imported memory at a project of this hub: its id when the hub has it, else the one project with that name. */
function memoryKeepResolve(items,projectList){
  const ids=new Set(projectList.map(p=>p.id));
  return items.map(m=>{
    if(m.hub_wide||ids.has(m.project_id))return m;
    const same=projectList.filter(p=>m.project_name&&p.name===m.project_name);
    return same.length===1?{...m,project_id:same[0].id}:m;
  });
}
function memoryKeepRef(m){return {project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide}}
function memoryKeepFailed(failed){
  if(!failed||!failed.length)return '';
  const f=failed[0];
  return failed.length===1?`"${f.name}" was left as it is: ${f.why}.`:`${failed.length} were left as they are, the first ("${f.name}") because: ${f.why}.`;
}
/** The selection in words; away: how many of them the list does not show now (another scope, the filter, further down). */
function memoryKeepCount(n,away){return !n?'None selected':`${n} selected`+(away?` (${away} not shown below)`:'')}
/** What changed between the memory and the pop-up's fields. */
function memoryKeepChanges(m,name,where,body){
  const at=m.hub_wide?'':m.project_id;
  return {rename:name!==m.name,move:where!==at,text:body!==m.body,any:name!==m.name||where!==at||body!==m.body};
}

/* ---- the list: sort, a first screen, tick boxes ---- */
function memoryKeepSortNow(){
  const s=$('memory-sort');if(s)return memoryKeepSortValue(s.value);
  try{return memoryKeepSortValue(localStorage.getItem(MEMORY_KEEP_SORT_KEY))}catch(e){return 'newest'}
}
/** memories.js renderMemories: the matching memories in the chosen order, cut to what is drawn now. */
function memoryKeepPage(shown){
  memoryKeepTools();
  memoryKeepShownList=memoryKeepSort(shown,memoryKeepSortNow());
  memoryKeepPageList=memoryKeepShownList.slice(0,memoryKeepLimit);
  return memoryKeepPageList;
}
/** memories.js renderMemories: a card with its tick box. The card stays a button of its own, so the box is beside it, not inside. */
function memoryKeepCard(card,m){
  const wrap=el('div',undefined,'memory-pick'),box=document.createElement('input'),key=memoryKeepKey(m);
  box.type='checkbox';box.className='memory-pick-box';box.checked=memoryKeepPicked.has(key);box.dataset.key=key;
  box.setAttribute('aria-label','Select '+m.name+(m.hub_wide?' (hub-wide)':' in '+(m.project_name||m.project_id)));
  box.onchange=()=>{if(box.checked)memoryKeepPicked.add(key);else memoryKeepPicked.delete(key);wrap.classList.toggle('picked',box.checked);memoryKeepBar()};
  wrap.classList.toggle('picked',box.checked);
  wrap.append(box,card);return wrap;
}
/** memories.js renderMemories, once the cards are in: the "Show more" button and the selection bar. */
function memoryKeepAfter(){
  const list=$('memory-list');if(!list)return;
  let more=$('memory-more');
  const left=memoryKeepShownList.length-memoryKeepPageList.length;
  if(left>0){
    if(!more){more=el('div',undefined,'memory-more');more.id='memory-more';list.after(more)}
    const b=el('button',`Show ${Math.min(left,MEMORY_KEEP_STEP)} more`,'ghost');b.type='button';
    b.onclick=()=>{const at=memoryKeepPageList.length;memoryKeepLimit+=MEMORY_KEEP_STEP;renderMemories(false);const next=$('memory-list').children[at];const f=next&&next.querySelector('button.card');if(f)f.focus()};
    more.replaceChildren(el('span',`Showing ${memoryKeepPageList.length} of ${memoryKeepShownList.length}.`,'muted'),b);more.hidden=false;
  }else if(more)more.hidden=true;
  for(const k of [...memoryKeepPicked])if(!memoryList.some(m=>memoryKeepKey(m)===k))memoryKeepPicked.delete(k);   // gone since it was ticked
  memoryKeepBar();
}
function memoryKeepPickedList(){return memoryList.filter(m=>memoryKeepPicked.has(memoryKeepKey(m)))}
function memoryKeepButton(text,cls,fn){const b=el('button',text,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,fn);return b}
/** The row above the list, built once: sort, export, import, and under it the selection bar. */
function memoryKeepTools(){
  if($('memory-tools'))return;
  const list=$('memory-list');if(!list)return;
  const tools=el('div',undefined,'memory-tools');tools.id='memory-tools';
  const sort=document.createElement('select');sort.id='memory-sort';
  for(const [v,t] of MEMORY_KEEP_SORTS){const o=el('option',t);o.value=v;sort.append(o)}
  try{sort.value=memoryKeepSortValue(localStorage.getItem(MEMORY_KEEP_SORT_KEY))}catch(e){}
  sort.onchange=()=>{try{localStorage.setItem(MEMORY_KEEP_SORT_KEY,sort.value)}catch(e){}memoryKeepLimit=MEMORY_KEEP_STEP;renderMemories(false)};
  const sortLabel=el('label','Sort by','memory-sort');sortLabel.append(sort);
  const file=document.createElement('input');file.type='file';file.id='memory-import-file';file.className='pick-file';file.accept='.md,.markdown,.json,.txt,text/markdown,application/json';
  file.tabIndex=-1;file.setAttribute('aria-hidden','true');
  const imp=el('button','Import','sm');imp.type='button';imp.id='memory-import-open';imp.title='Add memories from a Markdown or JSON file exported here. You see what it would add or replace first.';
  imp.setAttribute('aria-haspopup','dialog');imp.onclick=()=>{file.value='';file.click()};
  file.onchange=run(async()=>{const f=file.files&&file.files[0];if(f)await memoryKeepImport(await f.text(),f.name,imp)});
  const md=memoryKeepButton('Export as Markdown','',async()=>memoryKeepExport('md')),js=memoryKeepButton('Export as JSON','',async()=>memoryKeepExport('json'));
  md.id='memory-export-md';js.id='memory-export-json';md.title=js.title='Download the memories shown below (the filter and scope count, every page of them)';
  const files=el('div',undefined,'memory-files'),more=typeof moreMenu==='function'?moreMenu('memory-more-menu','More','More for the library'):null,into=more?more.menu:files;
  into.append(md,js,imp);if(more)files.append(more.wrap);files.append(file);   // 1.291.0: under More
  if(typeof bringInButton==='function'){const b=bringInButton();b.id='memory-bring-in';imp.after(b)}   // 1.250.0 (static/js/bring-in.js)
  tools.append(sortLabel,files);
  const bar=el('div',undefined,'memory-pick-bar');bar.id='memory-pick-bar';bar.setAttribute('role','group');bar.setAttribute('aria-label','Selected memories');
  list.before(tools,bar);
  // A filter or scope change starts again from the first screen; the selection is kept.
  for(const id of ['memory-filter','memory-scope']){const n=$(id);if(n)n.addEventListener(id==='memory-filter'?'input':'change',()=>{memoryKeepLimit=MEMORY_KEEP_STEP},true)}
  addEventListener('aihub-prefs',()=>{   // the choice arrived from another device (static/js/prefs-sync.js)
    try{const v=memoryKeepSortValue(localStorage.getItem(MEMORY_KEEP_SORT_KEY));if(sort.value!==v){sort.value=v;if(typeof currentView!=='undefined'&&currentView==='memories')renderMemories(false)}}catch(e){}
  });
}
/** The selection bar: Select all shown and a count; with something ticked, what to do with it. */
function memoryKeepBar(){
  const bar=$('memory-pick-bar');if(!bar)return;
  const picked=memoryKeepPickedList(),n=picked.length,page=memoryKeepPageList;
  const hadFocus=bar.contains(document.activeElement)?document.activeElement.id:'',hadTo=$('memory-pick-to')?$('memory-pick-to').value:'~';
  const allOn=page.length>0&&page.every(m=>memoryKeepPicked.has(memoryKeepKey(m)));
  const all=el('button',allOn?'Clear the ones shown':'Select all shown','sm ghost');all.type='button';all.id='memory-pick-all';all.disabled=!page.length;
  all.onclick=()=>{for(const m of page){const k=memoryKeepKey(m);if(allOn)memoryKeepPicked.delete(k);else memoryKeepPicked.add(k)}memoryKeepTicks();memoryKeepBar()};
  const shownKeys=new Set(page.map(memoryKeepKey)),away=picked.filter(m=>!shownKeys.has(memoryKeepKey(m))).length;
  const count=el('span',memoryKeepCount(n,away),'memory-pick-count'+(n?'':' muted'));count.id='memory-pick-count';count.setAttribute('aria-live','polite');
  const kids=[all,count];
  if(n){
    const still=memoryKeepButton('Still true','',async()=>memoryKeepBatch('review'));still.id='memory-pick-review';
    still.title='Mark the selected memories as checked, so they are not flagged as not touched lately';
    const to=document.createElement('select');to.id='memory-pick-to';to.setAttribute('aria-label','Move the selected memories to');
    const first=el('option','Move to…');first.value='~';to.append(first);
    const hub=el('option','Hub-wide (every project)');hub.value='';to.append(hub);
    for(const [id,name] of [...new Map(projects.map(p=>[p.id,p.name])).entries()].sort((a,b)=>a[1].localeCompare(b[1]))){const o=el('option',name);o.value=id;to.append(o)}
    to.value=[...to.options].some(o=>o.value===hadTo)?hadTo:'~';   // the place picked stays while more boxes are ticked
    const move=memoryKeepButton('Move','',async()=>{if(to.value==='~')throw Error('Pick where to move them first.');await memoryKeepBatch('move',to.value)});move.id='memory-pick-move';
    const moveBox=el('span',undefined,'memory-pick-move');moveBox.append(to,move);
    const del=memoryKeepButton('Delete','danger',async()=>memoryKeepBatch('delete'));del.id='memory-pick-delete';del.title='Delete the selected memories. You can undo it for a few seconds.';
    const none=el('button','Clear selection','sm ghost');none.type='button';none.id='memory-pick-none';
    none.onclick=()=>{memoryKeepPicked.clear();memoryKeepTicks();memoryKeepBar();const a=$('memory-pick-all');if(a)a.focus()};
    kids.push(still,moveBox,del,none);
  }
  bar.replaceChildren(...kids);
  if(hadFocus&&$(hadFocus))$(hadFocus).focus();
}
function memoryKeepTicks(){
  const list=$('memory-list');if(!list)return;
  for(const b of list.querySelectorAll('input.memory-pick-box')){b.checked=memoryKeepPicked.has(b.dataset.key);if(b.parentNode)b.parentNode.classList.toggle('picked',b.checked)}
}
async function memoryKeepBatch(action,to){
  const items=memoryKeepPickedList().map(memoryKeepRef);
  if(!items.length)return;
  if(items.length>MEMORY_KEEP_MAX)throw Error(`Select at most ${MEMORY_KEEP_MAX} memories at a time.`);
  const args={action,items};
  if(action==='move'){args.to_project_id=to;args.to_hub_wide=!to}
  if(action==='delete')args.undo=true;
  const got=await api('memory_batch',args),n=got.count||0,many=countNoun(n,'memory','memories');
  for(const d of got.done||[])memoryKeepPicked.delete(memoryKeepKey(d));
  const again=()=>memoriesAgain();
  if(n){
    if(action==='delete')undoOffer(n===1?undoText(got.done[0].name):`Deleted ${many}.`,got,again);
    else notice(action==='review'?`Marked ${many} as still true.`:`Moved ${many} to ${to?(projects.find(p=>p.id===to)||{}).name||to:'the hub-wide memories'}.`);
  }
  const why=memoryKeepFailed(got.failed);if(why)notice(why,true);
  await memoriesAgain();
}

/* ---- export and import ---- */
function memoryKeepDownload(name,text,type){
  const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');
  a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function memoryKeepExport(kind){
  const list=memoryKeepShownList;
  if(!list.length)throw Error('There are no memories to export: clear the filter, or pick another scope.');
  const now=Date.now()/1000,day=new Date().toISOString().slice(0,10);
  if(kind==='json')memoryKeepDownload(`memories-${day}.json`,memoryKeepJson(list,now),'application/json');
  else memoryKeepDownload(`memories-${day}.md`,memoryKeepMarkdown(list,now),'text/markdown');
  notice(`Exported ${countNoun(list.length,'memory','memories')}.`);
}
function memoryKeepScopeWords(r){return r.hub_wide?'Hub-wide':((projects.find(p=>p.id===r.project_id)||{}).name||r.project_id||'No project')}
/** Read a file, ask the hub what importing it would do, and show that. Nothing is written until Import is pressed there. */
async function memoryKeepImport(text,fileName,from){
  const parsed=memoryKeepParse(text);
  if(!parsed.items.length)throw Error(parsed.errors[0]||'No memories were found in the file.');
  if(parsed.items.length>MEMORY_KEEP_MAX)throw Error(`The file has ${parsed.items.length} memories. One import takes up to ${MEMORY_KEEP_MAX}: split the file.`);
  const items=memoryKeepResolve(parsed.items,projects);
  const plan=await api('memory_import',{items:items.map(m=>({name:m.name,body:m.body,hub_wide:m.hub_wide,project_id:m.project_id})),dry_run:true});
  const p=popupMake('memory-import','Import memories','Nothing is saved until you press Import. A memory that is already there is only replaced when you tick it.');
  memoryKeepPreview(p,items,plan,parsed.errors,fileName);
  popupOpen('memory-import',from);
}
function memoryKeepPreview(p,items,plan,errors,fileName){
  const rows=plan.items||[],by=o=>rows.map((r,i)=>[r,items[i]]).filter(([r])=>r.outcome===o);
  const add=by('add'),rep=by('replace'),same=by('same'),bad=by('refused');
  const box=el('div',undefined,'memory-import');
  box.append(el('p',`${fileName||'The file'}: ${countNoun(add.length,'memory','memories')} to add, ${rep.length} that would replace one that is there, ${same.length} already there with the same text, ${bad.length+errors.length} that cannot be imported.`,'small-note'));
  const section=(title,note)=>{const s=el('section',undefined,'memory-import-part');s.append(el('h3',title));if(note)s.append(el('p',note,'muted small-note'));box.append(s);return s};
  const line=(r,extra)=>{const d=el('div',undefined,'memory-import-row');d.append(el('strong',r.name),el('span',memoryKeepScopeWords(r),'badge'+(r.hub_wide?' info':'')));if(extra)d.append(extra);return d};
  const ticks=[];
  if(add.length){
    const s=section(`Will be added (${add.length})`);
    for(const [r,m] of add){const d=line(r);d.append(el('p',m.body.length>220?m.body.slice(0,220)+'…':m.body,'memory-import-text'));if(r.warnings)d.append(el('small',r.warnings.join(' '),'muted'));s.append(d)}
  }
  if(rep.length){
    const s=section(`Would replace a memory that is there (${rep.length})`,'Tick the ones to replace. The rest stay as they are.');
    for(const [r,m] of rep){
      const tick=document.createElement('input');tick.type='checkbox';const l=el('label',undefined,'inline');l.append(tick,' Replace it');
      const d=line(r,l),now=memoryList.find(x=>memoryKeepKey(x)===memoryKeepKey(r));
      const cmp=el('div',undefined,'columns');
      const side=(title,text)=>{const c=el('div');c.append(el('small',title,'muted'),el('pre',text,'memory-comparison'));return c};
      cmp.append(side('There now',now?now.body:'(not loaded)'),side('In the file',m.body));
      d.append(cmp);s.append(d);ticks.push([tick,r]);
    }
  }
  if(same.length){const s=section(`Already there with the same text (${same.length})`,'These are skipped.');s.append(el('p',same.map(([r])=>r.name).join(', '),'small-note'))}
  if(bad.length||errors.length){
    const s=section(`Cannot be imported (${bad.length+errors.length})`);
    for(const [r] of bad){const d=line(r);d.append(el('small',r.why||'Refused','muted'));s.append(d)}
    for(const e of errors)s.append(el('p',e,'small-note'));
  }
  const acts=el('div',undefined,'actions start');
  const go=el('button','Import','primary');go.type='button';go.id='memory-import-go';go.disabled=!add.length&&!rep.length;
  const say=()=>{const n=add.length+ticks.filter(([t])=>t.checked).length;go.textContent=n?`Import ${countNoun(n,'memory','memories')}`:'Import';go.disabled=!n};
  for(const [t] of ticks)t.onchange=say;say();
  go.onclick=busyHandler(go,async()=>{
    const replace=ticks.filter(([t])=>t.checked).map(([,r])=>({...memoryKeepRef(r),...(r.base?{base:r.base}:{})}));   // base: refused if it changed after this preview
    const send=[...add,...rep].map(([,m])=>({name:m.name,body:m.body,hub_wide:m.hub_wide,project_id:m.project_id}));
    const got=await api('memory_import',{items:send,replace}),c=got.counts||{};
    popupClose('memory-import');
    const parts=[`Added ${c.added||0}`];if(c.replaced)parts.push(`replaced ${c.replaced}`);if(c.kept)parts.push(`left ${c.kept} as they are`);
    notice(parts.join(', ')+'.');
    const no=(got.items||[]).filter(r=>r.outcome==='refused');
    if(no.length)notice(memoryKeepFailed(no),true);
    await memoriesAgain();
  });
  acts.append(go);box.append(acts);
  p.body.replaceChildren(box);
}

/* ---- the memory's pop-up: rename, move, a Save that cannot run twice, and no lost edits ---- */
function memoryKeepFields(){
  if($('memory-name'))return true;
  const body=$('memory-body'),label=body&&body.closest('label');if(!label)return false;
  const pair=el('div',undefined,'field-pair');pair.id='memory-keep-fields';
  const name=document.createElement('input');name.id='memory-name';name.required=true;name.maxLength=160;name.autocomplete='off';
  const where=document.createElement('select');where.id='memory-where';
  const nl=el('label','Name'),wl=el('label','Where it lives');nl.append(name);wl.append(where);
  pair.append(nl,wl);label.before(pair);
  const note=el('p',undefined,'muted small-note');note.id='memory-keep-note';note.hidden=true;label.after(note);
  const d=$('memory-dialog');
  if(d)d.addEventListener('close',memoryKeepClosed);
  if(d)for(const e of ['input','change'])d.addEventListener(e,memoryKeepTyped);
  return true;
}
/** memories.js showMemory, after it filled the text: the name and scope fields, and any unsaved changes from before. */
function memoryKeepOpen(m){
  if(!memoryKeepFields())return;
  const name=$('memory-name'),where=$('memory-where'),note=$('memory-keep-note');
  const hub=el('option','Hub-wide (every project)');hub.value='';
  const opts=[...new Map(projects.map(p=>[p.id,p.name])).entries()].sort((a,b)=>a[1].localeCompare(b[1])).map(([id,n])=>{const o=el('option',n);o.value=id;return o});
  where.replaceChildren(hub,...opts);
  if(!m.hub_wide&&![...where.options].some(o=>o.value===m.project_id)){const o=el('option',m.project_name||m.project_id);o.value=m.project_id;where.append(o)}
  name.value=m.name;where.value=m.hub_wide?'':m.project_id;
  memoryKeepSkip=false;note.hidden=true;note.replaceChildren();
  const draft=memoryKeepDrafts.get(memoryKeepKey(m));
  if(draft&&draft.saved===m.body){
    name.value=draft.name;if([...where.options].some(o=>o.value===draft.where))where.value=draft.where;$('memory-body').value=draft.body;
    const d=$('memory-dialog');if(d)d._typed=true;   // base.js: a stray click outside no longer closes it
    const again=el('button','Start again from what is saved','link-button');again.type='button';
    again.onclick=()=>{memoryKeepDrafts.delete(memoryKeepKey(m));name.value=m.name;where.value=m.hub_wide?'':m.project_id;$('memory-body').value=m.body;note.hidden=true};
    note.replaceChildren('These are your changes from before, not saved yet. ',again);note.hidden=false;
  }else if(draft&&typeof draft.body==='string'){   // the memory changed on the hub since: its text there shows, and yours is a press away (1.305.0: it was dropped before)
    const mine=el('button','Put mine in the box','link-button'),drop=el('button','Forget mine','link-button');mine.type=drop.type='button';
    mine.onclick=()=>{$('memory-body').value=draft.body;note.replaceChildren('This is what you typed. Saving puts it in place of the newer text.');memoryKeepTyped()};
    drop.onclick=()=>{memoryKeepDrafts.delete(memoryKeepKey(m));note.hidden=true};
    note.replaceChildren('This memory changed since you typed something here. ',mine,' ',drop);note.hidden=false;
  }
}
/** 1.305.0: kept while it is typed, so a page that goes away loses nothing. */
function memoryKeepTyped(){
  const m=openMemory;if(!m||!$('memory-dialog').open)return;
  const name=$('memory-name').value.trim()||m.name,where=$('memory-where').value,body=$('memory-body').value;
  if(memoryKeepChanges(m,name,where,body).any)memoryKeepDrafts.set(memoryKeepKey(m),{name,where,body,saved:m.body});else memoryKeepDrafts.delete(memoryKeepKey(m));
}
/** The pop-up closed. With unsaved changes they are kept for that memory, and a message offers to go on editing. */
function memoryKeepClosed(){
  const m=openMemory;
  if(!m||memoryKeepSkip||!$('memory-name')){memoryKeepSkip=false;return}
  const name=$('memory-name').value.trim()||m.name,where=$('memory-where').value,body=$('memory-body').value;
  if(!memoryKeepChanges(m,name,where,body).any)return;
  memoryKeepDrafts.set(memoryKeepKey(m),{name,where,body,saved:m.body});
  notice(`Your changes to "${m.name}" are not saved yet.`,false,{ms:10000,action:{label:'Keep editing',run:async()=>{
    const now=memoryList.find(x=>memoryKeepKey(x)===memoryKeepKey(m));
    if(!now)throw Error('That memory is no longer there.');
    showMemory(now);
  }}});
}
/** memories.js: the pop-up is closing because the memory was saved, deleted or confirmed, so there is nothing to keep. */
function memoryKeepForget(m){memoryKeepSkip=true;if(m)memoryKeepDrafts.delete(memoryKeepKey(m))}
/** Save in the pop-up: rename, then move, then the text. Each step that worked stays, so a refusal later on says so and loses nothing. */
async function memoryKeepSave(){
  const m=openMemory;if(!m)return;
  if(!memoryKeepFields())throw Error('The memory pop-up is not ready.');
  const name=$('memory-name').value.trim(),where=$('memory-where').value,body=$('memory-body').value;
  if(!name)throw Error('Give the memory a name.');
  const ch=memoryKeepChanges(m,name,where,body),said=[],key=memoryKeepKey(m);
  if(!ch.any){memoryKeepForget(m);shut($('memory-dialog'));return}
  let changed=false;
  try{
    if(ch.rename){
      await api('memory_rename',{...memoryArgs(m),new_name:name});changed=true;
      said.push(`Renamed "${m.name}" to "${name}".`);m.name=name;$('memory-title').textContent=name;
    }
    if(ch.move){
      await api('memory_move',{...memoryArgs(m),to_project_id:where,to_hub_wide:!where});changed=true;
      const pname=where?(projects.find(p=>p.id===where)||{}).name||where:'';
      m.hub_wide=!where;m.project_id=where;m.project_name=pname;
      said.push(where?`Moved it to ${pname}.`:'Moved it to the hub-wide memories.');
    }
    if(ch.text){   // 1.229.0: base names the text the pop-up started from, so what an agent saved meanwhile is not lost (static/js/memory-history.js)
      const got=await api('memory_save',{...memoryArgs(m),body,...(m.base===undefined?{}:{base:m.base})});changed=true;m.body=body;if(got&&got.base)m.base=got.base;if(!said.length)said.push(`Saved ${m.name}.`);else said.push('Saved its text.');
    }
  }catch(e){
    if(changed){memoryKeepDrafts.delete(key);notice(said.join(' '));memoriesAgain().catch(()=>{})}   // what worked is on the hub: say so, and keep the pop-up for the rest
    if(typeof memoryHistoryConflict==='function'&&memoryHistoryIsConflict(e))return memoryHistoryConflict(m,body,memoryKeepSave);
    throw e;
  }
  memoryKeepDrafts.delete(key);memoryKeepForget(m);shut($('memory-dialog'));notice(said.join(' '));await memoriesAgain();
}
