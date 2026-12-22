/* The agent scratchpad (hub 1.31.0, docs/design-teamwork.md subtask 3): what the agents working in the open project said they are about to
   change (intents), and their notes, questions, answers and done posts, newest first, in a Scratchpad panel in the project's Settings tab. The
   owner can close an open intent or question (audit-logged; its author hears about it on their next call). Loaded from files.js so the portal
   pages need no change; files.js calls scratchRender each time a project's files are drawn. Every top-level name here starts with scratch.
   Entries are written by agents: shown only as text. */
let scratchSeq=0;
const scratchKinds={intent:['Intent','file'],note:['Note','memory'],question:['Question','alert'],answer:['Answer','check'],done:['Done','check']};
const scratchStates={open:['open','warn'],closed:['closed','neutral'],expired:['expired','neutral'],answered:['answered','success']};
const scratchClosed={save:'closed when its author saved',done:'closed by its author',expired:'ran out of time','agent stopped':'closed when its agent stopped',owner:'closed by the owner',answered:'answered'};
function scratchWho(e){return[e.author.label,e.author.agent,e.author.session?'session '+e.author.session:''].filter(Boolean).join(' · ')}
function scratchWhere(i){return i.start_line?`${i.path} lines ${i.start_line} to ${i.end_line}`+(i.heading?` (${i.heading})`:''):i.path}
function scratchTime(ts){return fmtTime(ts)}   // hub 1.217.0: static/js/display.js
function scratchPanel(){
  let p=$('project-scratch-panel');if(p)return p;
  const home=$('pane-settings');if(!home)return null;
  p=el('article',undefined,'panel');p.id='project-scratch-panel';p.hidden=true;
  const head=el('div',undefined,'panel-heading'),titles=el('div');
  const mode=el('p','','muted small-note');mode.id='project-scratch-mode';
  titles.append(el('h3','Agent scratchpad'),mode);
  const open=el('label','Open only','inline'),box=document.createElement('input');box.type='checkbox';box.id='project-scratch-open';open.prepend(box);
  head.append(titles,open);
  const list=el('div',undefined,'rows');list.id='project-scratch-list';
  p.append(head,list);
  const danger=$('project-danger');if(danger)danger.before(p);else home.append(p);
  box.onchange=run(()=>scratchRender());
  return p;
}
function scratchRow(e,project){
  const [kind,ico]=scratchKinds[e.kind]||[e.kind,'file'],row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  const head=el('span',undefined,'row-title');head.append(el('strong',kind));
  const st=scratchStates[e.state];if(st)head.append(' ',pill(st[0],st[1]));
  const meta=el('small',undefined,'muted');
  meta.append(scratchWho(e)+' · ',timeEl(e.created));
  if(e.state==='open'&&e.expires)meta.append(' · until '+scratchTime(e.expires));
  info.append(head,meta,el('small',e.text,'note'));
  if(e.paths&&e.paths.length)info.append(el('small',e.paths.map(scratchWhere).join(', '),'muted'));
  if(e.state!=='open'&&e.closed_by)info.append(el('small',(scratchClosed[e.closed_by]||e.closed_by)+(e.close_note&&e.closed_by!=='answered'?': '+e.close_note:''),'muted'));
  row.append(icon(ico,'row-ico'),info);
  if(e.state==='open'&&(e.kind==='intent'||e.kind==='question')){
    const b=el('button','Close','sm');b.type='button';
    b.onclick=busyHandler(b,async()=>{
      const reason=await askText({title:`Close this ${kind.toLowerCase()} by ${scratchWho(e)}?`,text:'Its author is told on their next call.',label:'Reason (optional)',yes:'Close it'});
      if(reason===null)return;
      await api('scratchpad_close',{project_id:project,entry_id:e.id,reason});
      notice(kind+' closed.');await scratchRender();
    });
    row.append(b);
  }
  return row;
}
async function scratchRender(){
  if(typeof current==='undefined'||!current)return;
  const id=current.id,seq=++scratchSeq,panel=scratchPanel();
  if(!panel)return;
  let r=null;
  try{r=await api('scratchpad_read',{project_id:id,open_only:!!$('project-scratch-open').checked,limit:60})}catch{}   // a hub before 1.31.0 has no scratchpad
  if(seq!==scratchSeq||!current||current.id!==id)return;
  panel.hidden=!r;if(!r)return;
  const mode=$('project-scratch-mode'),go=el('button','Settings, Teamwork','link-button');
  go.type='button';go.dataset.settingsLink='teamwork';
  mode.replaceChildren((r.enabled?'Agents post what they are about to change here, and check for collisions before saving.':'The scratchpad is off: agents cannot post.')+' Change it in ',go,'.');
  const list=$('project-scratch-list'),rows=r.entries.map(e=>scratchRow(e,id));
  if(!rows.length)rows.push(el('p',$('project-scratch-open').checked?'Nothing open right now.':'No entries yet.','muted small-note'));
  list.replaceChildren(...rows);
  fold(list,{keep:6,noun:'entries',key:'project-scratch-list'});
}
scratchRender();   // a project opened before this script loaded
