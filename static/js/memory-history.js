/* Memory history (hub 1.229.0, hubstore/memory_history.py, docs/memories.md): what a memory said before, and bringing it back.
   - The memory's pop-up has a History part, read when it is opened: each earlier version with who wrote it, who replaced or deleted it and
     when, what that changed (the same lines as the file comparison in js/history.js) and Restore. A restore keeps the text it replaces.
   - "Recently deleted" beside "Memories to check": the memories deleted in the last 30 days, by anyone, with Restore.
   - A save in the pop-up names the text it started from (base). When an agent saved another text meanwhile the hub refuses, nothing is lost, and
     both texts are shown with "Save mine anyway" and "Use theirs" (memoryKeepSave in js/memory-keep.js calls memoryHistoryConflict).
   Memory text is written by agents: it is only ever shown as text. Every top-level name starts with memoryHistory. */
let memoryHistorySeq=0,memoryHistoryGoneSeq=0;

/* ---- pure helpers (portal_tests/memory_history_test.js) ---- */
/** Who, in words, after "by": the portal or a key's name; nothing when the hub does not know (a project's memory saved before 1.229.0). */
function memoryHistoryBy(w){return w?' by '+(w==='web'?'the portal':w):''}
function memoryHistoryLine(v){return `Saved ${date(v.saved)}${memoryHistoryBy(v.author)}. ${v.how==='replaced'?'Replaced':v.how==='moved'?'Moved away':'Deleted'} ${date(v.replaced)}${memoryHistoryBy(v.by)}.`}
function memoryHistoryIsConflict(e){return /^Conflict:/.test(e&&e.message||'')}
/** The lines of a small diff as rows. A removed line and the added line that took its place have the part that differs marked: a memory is
    often one long line. */
function memoryHistoryDiff(text){
  const pre=el('pre',undefined,'diff memory-history-diff'),rows=diffLines(text+'\n');
  for(let i=0;i<rows.length;){
    let d=i;while(d<rows.length&&rows[d].cls==='dl-del')d++;
    let a=d;while(a<rows.length&&rows[a].cls==='dl-add')a++;
    if(a===i){const r=rows[i++];if(r.cls!=='dl-hunk'||i>1)pre.append(diffRow(r.cls,r.o,r.n,r.cls==='dl-hunk'?'…':r.text));continue}
    const dels=rows.slice(i,d),adds=rows.slice(d,a);
    const line=(r,other)=>{
      if(!other)return diffRow(r.cls,r.o,r.n,r.text);
      const box=diffRow(r.cls,r.o,r.n,' '),all=el('span'),text=el('span');
      diffMarked(text,r.text.slice(1),other.text.slice(1));all.append(r.text[0],text);box.replaceChildren(all);return box;
    };
    dels.forEach((r,k)=>pre.append(line(r,adds[k])));adds.forEach((r,k)=>pre.append(line(r,dels[k])));
    i=a;
  }
  return pre;
}

/* ---- one version: its text and what changed, read when asked for ---- */
function memoryHistoryButton(text,cls,fn){const b=el('button',text,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,fn);return b}
/** A button that shows a version under its row, and hides it again. v: a row of memory_history or memory_deleted; m: its memory. */
function memoryHistoryShow(v,m,holder){
  const b=memoryHistoryButton('Show','',async()=>{
    if(holder.children.length){holder.replaceChildren();b.textContent='Show';b.setAttribute('aria-expanded','false');return}
    const one=(await api('memory_history',{...memoryArgs(m),version:v.id})).version,parts=[];
    if(one.changed)parts.push(el('small',v.how==='moved'?'What changed since':'What replacing it changed','muted'),memoryHistoryDiff(one.changed));
    if(one.against_now&&one.against_now!==one.changed)parts.push(el('small','Compared with the text now (what Restore would take back)','muted'),memoryHistoryDiff(one.against_now));
    parts.push(el('small','The whole text','muted'),el('pre',one.body,'memory-comparison'));
    holder.replaceChildren(...parts);b.textContent='Hide';b.setAttribute('aria-expanded','true');
  });
  b.setAttribute('aria-expanded','false');b.title='Show the whole text of this version and what changed';return b;
}
/** After a restore: say it, with a way back while the message shows. */
function memoryHistoryBack(m,got){
  if(got.unchanged)return notice(`"${m.name}" has that text already.`);
  if(!got.previous)return notice(`Brought back "${m.name}".`);
  return notice(`"${m.name}" has its earlier text again. The one it replaced is in its History.`,false,{ms:10000,action:{label:'Undo',run:async()=>{
    await api('memory_version_restore',{...memoryArgs(m),id:got.previous});notice(`Put back the text "${m.name}" had before.`);await memoriesAgain();
  }}});
}

/* ---- History, in the memory's pop-up ---- */
/** memories.js showMemory: the part under the text, closed and empty until it is opened, and no conflict from the memory before. */
function memoryHistoryOpen(m){
  memoryHistorySeq++;const clash=$('memory-conflict');if(clash){clash.hidden=true;clash.replaceChildren()}
  let d=$('memory-history');
  if(!d){
    const label=$('memory-body')&&$('memory-body').closest('label');if(!label)return;
    d=el('details',undefined,'memory-history');d.id='memory-history';
    const box=el('div');box.id='memory-history-list';d.append(el('summary','History'),box);
    label.parentNode.append(d);
    d.addEventListener('toggle',run(async()=>{if(d.open&&openMemory)await memoryHistoryLoad(openMemory)}));
  }
  d.open=false;$('memory-history-list').replaceChildren();
}
async function memoryHistoryLoad(m){
  const box=$('memory-history-list'),mine=++memoryHistorySeq;
  if(!box.children.length)box.replaceChildren(el('p','Reading…','muted small-note'));
  let h;
  try{h=await api('memory_history',memoryArgs(m))}
  catch(e){if(mine===memoryHistorySeq)box.replaceChildren(el('p',e.message,'muted small-note'));return}
  if(mine!==memoryHistorySeq||m!==openMemory)return;   // another memory was opened meanwhile
  if(!h.versions.length){box.replaceChildren(el('p',`No earlier text. When someone or an agent saves another text over this memory, the old one is kept here (the newest ${h.keeps}).`,'muted small-note'));return}
  const list=el('div',undefined,'tidy-list');list.id='memory-history-rows';
  for(const v of h.versions){
    const row=el('div',undefined,'tidy-item'),shown=el('div',undefined,'memory-history-text'),acts=el('div',undefined,'actions start tidy-actions');
    const back=memoryHistoryButton('Restore','',async()=>{
      if(memoryHistoryTyped(m)&&!await askYesNo({title:'Restore this version?',text:'What you typed in this memory and did not save will be lost.',yes:'Restore'}))return;
      const got=await api('memory_version_restore',{...memoryArgs(m),id:v.id});
      if(typeof memoryKeepForget==='function')memoryKeepForget(m);
      shut($('memory-dialog'));memoryHistoryBack(m,got);await memoriesAgain();
    });
    back.title='Make this the memory\'s text again. The text it has now is kept here.';
    acts.append(memoryHistoryShow(v,m,shown),back);
    row.append(el('small',memoryHistoryLine(v),'muted'),el('p',v.start,'tidy-text'),acts,shown);list.append(row);
  }
  const forget=memoryHistoryButton('Remove earlier versions','danger-ghost',async()=>{if(await memoryHistoryForget(m,`The ${countNoun(h.versions.length,'earlier version')} of "${m.name}" go for good. The memory itself stays.`))await memoryHistoryLoad(m)});
  forget.title='For a text that must not stay on the hub, like a password someone saved';
  box.replaceChildren(list,forget);fold(list,{keep:5,noun:'versions'});
}
/** Whether the pop-up holds changes that are not saved. */
function memoryHistoryTyped(m){
  const name=$('memory-name'),where=$('memory-where'),body=$('memory-body').value;
  return name&&where&&typeof memoryKeepChanges==='function'?memoryKeepChanges(m,name.value.trim()||m.name,where.value,body).any:body!==m.body;
}
async function memoryHistoryForget(m,text){
  if(!await askYesNo({title:'Remove for good?',text:text+' This cannot be undone. Backups made before now still hold it.',yes:'Remove for good',danger:true}))return false;
  const got=await api('memory_history_clear',memoryArgs(m));notice(`Removed ${countNoun(got.cleared,'version')} of "${m.name}".`);return true;
}

/* ---- a save made on an older text ---- */
/** memoryKeepSave: the hub refused the text because the memory changed since the pop-up opened. Nothing typed is lost: both texts are shown, and
    the person picks. again: save once more (with the base set here). */
async function memoryHistoryConflict(m,mineText,again){
  const rows=await api('memory_catalog'),now=rows.find(x=>x.name===m.name&&!!x.hub_wide===!!m.hub_wide&&(m.hub_wide||x.project_id===m.project_id));
  let box=$('memory-conflict');
  if(!box){box=el('section',undefined,'memory-conflict');box.id='memory-conflict';box.tabIndex=-1;box.setAttribute('aria-label','This memory was changed meanwhile');$('memory-body').closest('label').after(box)}
  const acts=el('div',undefined,'actions start');
  const go=memoryHistoryButton(now?'Save mine anyway':'Save it again','primary',async()=>{m.base=now?now.base:'';box.hidden=true;await again()});go.id='memory-conflict-mine';
  acts.append(go);
  if(now){
    const theirs=memoryHistoryButton('Use theirs','',async()=>{
      Object.assign(m,{body:now.body,base:now.base,updated:now.updated,author:now.author});
      $('memory-body').value=now.body;box.hidden=true;box.replaceChildren();$('memory-body').focus();notice('The box now has the text on the hub.');
    });
    theirs.id='memory-conflict-theirs';acts.append(theirs);
    const side=(title,text)=>{const c=el('div');c.append(el('small',title,'muted'),el('pre',text,'memory-comparison'));return c},pair=el('div',undefined,'columns');
    pair.append(side('On the hub now',now.body),side('Yours',mineText));
    box.replaceChildren(el('p',`This memory was changed ${ago(now.updated)}${memoryHistoryBy(now.author)}, after you opened it. Your text is not saved yet.`),pair,acts,
      el('p','Whichever you pick, a text that was saved stays in its History.','muted small-note'));
  }else box.replaceChildren(el('p','This memory was deleted after you opened it. Your text is not saved yet.'),acts);
  box.hidden=false;box.focus();if(box.scrollIntoView)box.scrollIntoView({block:'nearest'});
}

/* ---- Recently deleted ---- */
/** memories(), after each load: the button with how many, hidden when there are none. */
async function memoryHistoryGone(){
  const at=$('memory-tidy-open');if(!at)return;
  const mine=++memoryHistoryGoneSeq;let got;
  try{got=await api('memory_deleted')}catch(e){return}   // an admin role or a demo visitor that may not
  if(mine!==memoryHistoryGoneSeq)return;
  let b=$('memory-gone-open');
  if(!b){
    b=el('button','Recently deleted','sm');b.type='button';b.id='memory-gone-open';b.setAttribute('aria-haspopup','dialog');at.after(b);
    b.onclick=()=>popupOpen('memory-gone',b);
  }
  b.hidden=!got.total;b.textContent='Recently deleted ('+got.total+')';
  memoryHistoryGoneList(got);
}
function memoryHistoryGoneList(got){
  const p=popupMake('memory-gone','Recently deleted memories',`Memories deleted in the last ${got.days} days, by you or by an agent. Restore puts one back where it was.`);
  if(!got.deleted.length){p.body.replaceChildren(el('p','None.','muted'));return}
  const list=el('div',undefined,'tidy-list');list.id='memory-gone-list';
  for(const v of got.deleted){
    const row=el('div',undefined,'tidy-item'),top=el('div',undefined,'tidy-top'),shown=el('div',undefined,'memory-history-text'),acts=el('div',undefined,'actions start tidy-actions');
    top.append(el('strong',v.name,'tidy-name'),el('span',v.hub_wide?'Hub-wide':v.project_name,'badge'+(v.hub_wide?' info':'')));
    if(v.how==='moved')top.append(pill('moved elsewhere','neutral'));
    const back=memoryHistoryButton('Restore','',async()=>{const r=await api('memory_version_restore',{...memoryArgs(v),id:v.id});memoryHistoryBack(v,r);await memoriesAgain()});
    const forget=memoryHistoryButton('Remove for good','danger-ghost',async()=>{if(await memoryHistoryForget(v,`"${v.name}" and its earlier versions go for good.`))await memoryHistoryGone()});
    acts.append(memoryHistoryShow(v,v,shown),back,forget);
    row.append(top,el('small',memoryHistoryLine(v)+(v.until?` Kept until ${date(v.until)}.`:' Kept: a legal hold covers it.'),'muted'),el('p',v.start,'tidy-text'),acts,shown);list.append(row);
  }
  const kids=[list];if(got.total>got.deleted.length)kids.push(el('p',`Showing the newest ${got.deleted.length} of ${got.total}.`,'muted small-note'));
  p.body.replaceChildren(...kids);fold(list,{keep:12,noun:'deleted memories'});
}
