/* Locks (hub 1.30.0, docs/design-teamwork.md subtask 2): which files, folders and sections of the open project are locked, by whom and until
   when. A badge on each locked file in the Files tab (its tooltip says who and what), and a Locks panel in the project's Settings tab, where the
   owner can break a lock (audit-logged; its holder hears about it on their next call). Loaded from files.js so the portal pages need no change;
   files.js calls locksRender each time a project's files are drawn. Every top-level name here starts with locks. Holders, notes and headings
   are written by agents: shown only as text. */
let locksSeq=0;
const locksEnded={released:'released',expired:'expired',broken:'broken',lost:'lost: a save removed all its lines'};
const locksModes={off:'Locks are off: agents cannot take them and saves are not checked.',warn:'A save that touches someone else\'s lock goes through, and its answer says whose lock it touched.',enforce:'A save that touches someone else\'s lock is refused. Your own saves from this portal only get a warning.'};
function locksWhere(l){return l.kind==='section'?`lines ${l.start_line} to ${l.end_line}`+(l.heading?` (${l.heading})`:''):l.folder?'every file in the folder':'whole file'}
function locksWho(l){return[l.holder.label,l.holder.agent,l.holder.session?'session '+l.holder.session:''].filter(Boolean).join(' · ')}
function locksUntil(l){return fmtTime(l.expires)}   // hub 1.217.0: static/js/display.js
function locksPanel(){
  let p=$('project-locks-panel');if(p)return p;
  const home=$('pane-settings');if(!home)return null;
  p=el('article',undefined,'panel');p.id='project-locks-panel';p.hidden=true;
  const head=el('div',undefined,'panel-heading'),titles=el('div');
  const mode=el('p','','muted small-note');mode.id='project-locks-mode';
  titles.append(el('h3','Locks'),mode);
  const ended=el('label','Show ended','inline'),box=document.createElement('input');box.type='checkbox';box.id='project-locks-ended';ended.prepend(box);
  head.append(titles,ended);
  const list=el('div',undefined,'rows');list.id='project-locks-list';
  p.append(head,list);
  const danger=$('project-danger');if(danger)danger.before(p);else home.append(p);
  box.onchange=run(()=>locksRender());
  return p;
}
function locksRow(l){
  const active=l.state==='active',row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  const head=el('span',undefined,'row-title');
  head.append(el('strong',l.path),' ',el('span',locksWhere(l),'muted'),' ',pill(active?'held':l.state,active?'warn':'neutral'));
  const meta=el('small',undefined,'muted');
  meta.append(locksWho(l)+' · ');
  if(active)meta.append('until '+locksUntil(l)+' · taken ',timeEl(l.acquired));
  else meta.append((locksEnded[l.state]||l.state)+(l.state==='broken'&&l.ended_by?' by '+(l.ended_by==='owner'?'the owner':l.ended_by):'')+' ',timeEl(l.ended));
  info.append(head,meta);
  if(l.note)info.append(el('small',l.note,'note'));
  if(!active&&l.end_reason)info.append(el('small','Reason: '+l.end_reason,'muted'));
  row.append(icon('file','row-ico'),info);
  if(active){
    const b=el('button','Break','sm danger');b.type='button';
    b.onclick=busyHandler(b,async()=>{
      const reason=await askText({title:'Break this lock?',text:`The lock on ${l.path} (${locksWhere(l)}) is held by ${locksWho(l)}. Its holder is told on their next call.`,label:'Reason (optional)',yes:'Break the lock',danger:true});
      if(reason===null)return;
      await api('lock_break',{project_id:l.project,lock_id:l.id,reason});
      notice('Lock broken.');await locksRender();
    });
    row.append(b);
  }
  return row;
}
function locksBadges(active){
  const files=$('files');if(!files)return;
  for(const b of files.querySelectorAll('.file[data-path]')){
    const path=b.dataset.path,hits=active.filter(l=>l.path===path||(l.folder&&path.startsWith(l.path)));
    let tag=b.querySelector('.file-lock');
    if(!hits.length){if(tag)tag.remove();continue}
    if(!tag){tag=pill('','warn');tag.classList.add('file-lock');const size=b.querySelector('.file-size');if(size)size.before(tag);else b.append(tag)}
    const sections=hits.filter(l=>l.kind==='section').length;
    tag.textContent=sections===hits.length?(sections===1?'Section locked':sections+' sections locked'):'Locked';
    tag.title=hits.map(l=>`${locksWhere(l)}: ${locksWho(l)}, until ${locksUntil(l)}`+(l.note?` (${l.note})`:'')).join('\n');
  }
}
async function locksRender(){
  if(typeof current==='undefined'||!current)return;
  const id=current.id,seq=++locksSeq,panel=locksPanel();
  let r=null;
  try{r=await api('locks_list',{project_id:id,include_ended:!!(panel&&$('project-locks-ended').checked)})}catch{}   // a hub before 1.30.0 has no locks
  if(seq!==locksSeq||!current||current.id!==id)return;
  locksBadges(r?r.locks.filter(l=>l.state==='active'):[]);
  if(!panel)return;
  panel.hidden=!r;if(!r)return;
  const mode=$('project-locks-mode'),go=el('button','Settings, Teamwork','link-button');
  go.type='button';go.dataset.settingsLink='teamwork';
  mode.replaceChildren((locksModes[r.mode]||'')+' Change it in ',go,'.');
  const list=$('project-locks-list'),rows=r.locks.map(locksRow);
  if(!rows.length)rows.push(el('p',r.mode==='off'?'No locks: they are off for this hub.':'Nothing is locked right now.','muted small-note'));
  list.replaceChildren(...rows);
  fold(list,{keep:6,noun:'locks',key:'project-locks-list'});
}
locksRender();   // a project opened before this script loaded
