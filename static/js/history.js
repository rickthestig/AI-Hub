/* Project detail: history and the diff dialog. */
/* ---- Project detail: history ---- */
function historyRows(){
  return [...current.history].sort((a,b)=>b.revision-a.revision);
}
function previousKept(rows,h){
  const next=rows.find(x=>x.revision<h.revision&&!x.pruned);
  if(next)return next.revision;
  const shownAll=current.history.length>=current.history_total+current.pruned_total;
  return shownAll?0:h.revision-1;
}
function renderHistory(){
  const box=$('history');
  box.replaceChildren();
  const rows=historyRows();
  const note=$('history-note');
  note.textContent=`${current.history_total} revision(s) kept`+(current.pruned_total?`, ${current.pruned_total} pruned`:'')+(current.history.length<current.history_total+current.pruned_total?` · showing the newest ${current.history.length}`:'');
  for(const h of rows){
    const m=h.metadata||{};
    const n=el('div',undefined,'history-item'+(h.pruned?' pruned':'')+(h.revision===current.selected_revision?' selected':''));
    const head=el('div',undefined,'history-head');
    const b=el('button','Revision '+h.revision,'rev-link');b.type='button';
    if(h.pruned){
      b.disabled=true;
      b.title='Pruned: only the summary is kept';
    }else{
      b.onclick=run(()=>openProject(current.id,h.revision));
    }
    head.append(b);
    if(h.revision===current.revision)head.append(pill('latest','success'));
    if(h.revision===current.selected_revision&&h.revision!==current.revision)head.append(pill('viewing','warn'));
    if(h.pruned)head.append(pill('pruned'));
    if(m.restored_from)head.append(pill('restored from '+m.restored_from,'info'));
    if(!h.pruned){
      const c=el('button','Changes','sm ghost changes');c.type='button';
      c.title='What changed compared with the previous kept revision';
      c.onclick=busyHandler(c,()=>showDiff(previousKept(rows,h),h.revision));
      head.append(c);
    }
    n.append(head,el('p',m.summary||''));
    const meta=el('small');meta.append(timeEl(h.created,'both'));
    const bits=[m.model||(h.pruned?'':'Web'),m.device||(h.pruned?'':'Browser')];
    if(m.auth&&!h.pruned)bits.push('written by '+m.auth);
    const rest=bits.filter(Boolean).join(' · ');
    if(rest)meta.append(' · '+rest);
    n.append(meta);
    box.append(n);
  }
  fold(box,{keep:3,noun:'revisions',pin:r=>r.classList.contains('selected')});
}
/* ---- Diff dialog ---- */
let diffState=null;
function diffRow(cls,o,n,text){const r=el('span',text||' ','dl '+cls);r.dataset.o=o;r.dataset.n=n;return r}
async function showDiff(a,b){
  const d=await api('diff_revisions',{project_id:current.id,a,b});
  diffState={a:d.a,b:d.b};
  $('diff-title').textContent=`Changes: revision ${d.a} → ${d.b}`;
  $('diff-summary').replaceChildren(pill(d.added.length+' added','success'),pill(d.removed.length+' removed','danger'),pill(d.changed.length+' changed','info'),pill(d.unchanged+' unchanged'));
  const box=$('diff-paths');
  box.replaceChildren();
  const groups=[['added','added',d.added],['removed','removed',d.removed],['changed','changed',d.changed]];
  for(const [kind,label,paths] of groups){
    for(const path of paths){
      const btn=el('button',undefined,'file diff-'+kind);btn.type='button';
      btn.append(el('span',label,'diff-kind'),el('span',path,'file-name'));
      btn.onclick=busyHandler(btn,async()=>{for(const x of box.children)x.classList.toggle('selected',x===btn);await loadFileDiff(path)});
      box.append(btn);
    }
  }
  if(!d.added.length&&!d.removed.length&&!d.changed.length)box.append(emptyState('ill-search','No file differences between these revisions.','',true));
  $('diff-file').hidden=true;
  $('diff-file').replaceChildren();
  if(!$('diff-dialog').open)openDialog($('diff-dialog'));
}
async function loadFileDiff(path){
  const d=await api('diff_revisions',{project_id:current.id,a:diffState.a,b:diffState.b,path});
  const pre=$('diff-file');
  pre.replaceChildren();
  pre.hidden=false;
  pre.classList.remove('plain');
  const f=d.file||{};
  if(f.binary){
    pre.classList.add('plain');
    pre.textContent=path+': binary or too large to show as text.';
    return;
  }
  if(!f.diff){
    pre.classList.add('plain');
    pre.textContent=path+': no textual difference.';
    return;
  }
  const lines=f.diff.split('\n'),rows=[];
  let o=0,n=0,adds=0,dels=0;
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if(line===''&&i===lines.length-1)break;
    if(line.startsWith('+++')||line.startsWith('---'))rows.push(diffRow('dl-head','','',line));
    else if(line.startsWith('@@')){const m=/^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);if(m){o=+m[1];n=+m[2]}rows.push(diffRow('dl-hunk','…','…',line))}
    else if(line.startsWith('+')){rows.push(diffRow('dl-add','',n++,line));adds++}
    else if(line.startsWith('-')){rows.push(diffRow('dl-del',o++,'',line));dels++}
    else if(line.startsWith('\\'))rows.push(diffRow('dl-meta','','',line));
    else rows.push(diffRow('dl-ctx',o++,n++,line));
  }
  const head=el('span',undefined,'diff-head');
  head.append(icon('file','file-ico'),el('span',path,'diff-path'),el('span','+'+adds,'diff-adds'),el('span','−'+dels,'diff-dels'));
  pre.append(head,...rows);
  if(f.truncated)pre.append(diffRow('dl-hunk','','','… diff truncated'));
  pre.scrollTop=0;
  anim(pre,[{opacity:0},{opacity:1}],{duration:180});
}
$('close-diff').onclick=()=>shut($('diff-dialog'));
