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
let historyShowAuto=false;   // hub 1.155.0: the hub's own start page saves are folded until asked for
function renderHistory(){
  const box=$('history');
  box.replaceChildren();
  const all=historyRows(),auto=all.filter(h=>h.automated&&h.revision!==current.revision&&h.revision!==current.selected_revision);
  const rows=historyShowAuto?all:all.filter(h=>!auto.includes(h));
  const note=$('history-note');
  note.textContent=`${countNoun(current.history_total,'revision')} kept`+(current.pruned_total?`, ${current.pruned_total} pruned`:'')+(current.history.length<current.history_total+current.pruned_total?` · showing the newest ${current.history.length}`:'');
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
    if(m.restored_from)head.append(pill((m.restored_files?`restored ${m.restored_files} file${m.restored_files===1?'':'s'} from `:'restored from ')+m.restored_from,'info'));
    if(h.provenance&&typeof provenancePill==='function'){const mark=provenancePill(h.provenance);if(mark)head.append(mark)}   // hub 1.128.0: signed provenance (static/js/provenance.js)
    if(!h.pruned){
      const c=el('button','Changes','sm ghost changes');c.type='button';
      c.title='What changed compared with the previous kept revision';
      c.onclick=busyHandler(c,()=>showDiff(previousKept(all,h),h.revision));
      head.append(c);
      if(h.provenance&&typeof provenanceShow==='function'){
        const pv=el('button','Provenance','sm ghost');pv.type='button';pv.title='Who made this save, as the hub verified and signed it';
        pv.onclick=busyHandler(pv,()=>provenanceShow(current.id,h.revision,pv));
        head.append(pv);
      }
    }
    if(h.readable){   // hub 1.155.0: a worker's save named by its board task and what changed; the worker's own title stays in the details
      n.append(head,el('p',h.readable.title));
      const w=el('small',h.readable.worker+(h.readable.handoff?' · hand-off '+h.readable.handoff:''),'muted');n.append(w,el('br'));
    }else n.append(head,el('p',m.summary||''));
    const meta=el('small');meta.append(timeEl(h.created,'both'));
    const bits=[m.model?'Agent '+m.model:(h.pruned?'':'Agent unspecified'),m.device&&'Device '+m.device];
    if(m.auth&&!h.pruned)bits.push('Key: '+m.auth);
    const rest=bits.filter(Boolean).join(' · ');
    if(rest)meta.append(' · '+rest);
    n.append(meta);
    box.append(n);
  }
  fold(box,{keep:3,noun:'revisions',pin:r=>r.classList.contains('selected')});
  if(auto.length){
    const t=el('button',historyShowAuto?`Hide the ${auto.length} automated start page update${auto.length===1?'':'s'}`:`Show ${auto.length} automated start page update${auto.length===1?'':'s'}`,'link-button');
    t.type='button';t.onclick=()=>{historyShowAuto=!historyShowAuto;renderHistory()};box.append(t);
  }
}
/* ---- Diff dialog ----
   Unified or side by side (hub 1.35.0: the choice is remembered; narrow windows always get unified), and the restore preview: restoring a revision
   first shows what the restore would bring back, take away and change compared with the latest files, with the Restore button in the dialog.
   Hub 1.68.0: each file in the preview has its own Restore (Remove for a file that revision did not have), which saves just that file as a new
   revision and keeps the preview open on what is left. */
let diffState=null;
let diffSideBySide=(()=>{try{return localStorage.getItem('aihub-diff-side')==='1'}catch(e){return false}})();
const diffNarrow=matchMedia('(max-width:760px)');
function diffRow(cls,o,n,text){const r=el('span',text||' ','dl '+cls);r.dataset.o=o;r.dataset.n=n;return r}
async function showDiff(a,b,restore){
  const d=await api('diff_revisions',{project_id:current.id,a,b});
  diffState={a:d.a,b:d.b,restore:restore||null};
  const words=restore?{added:'comes back',removed:'removed',changed:'changed back'}:{added:'added',removed:'removed',changed:'changed'};
  $('diff-title').textContent=restore?`Restore revision ${restore}?`:`Changes: revision ${d.a} → ${d.b}`;
  $('diff-summary').replaceChildren(pill(d.added.length+' '+(restore?'come back':'added'),'success'),pill(d.removed.length+' removed','danger'),pill(d.changed.length+' '+words.changed,'info'),pill(d.unchanged+' unchanged'));
  if(restore)$('diff-summary').append(el('span',` The files of revision ${restore} become a new revision on top of ${d.a}. Nothing leaves the history. Open a file to see what it changes, or restore just that file with its own button.`,'restore-note'));
  const box=$('diff-paths');
  box.replaceChildren();
  for(const kind of ['added','removed','changed']){
    for(const path of d[kind]){
      const btn=el('button',undefined,'file diff-'+kind);btn.type='button';
      btn.append(el('span',words[kind],'diff-kind'),el('span',path,'file-name'));
      btn.onclick=busyHandler(btn,async()=>{for(const x of box.querySelectorAll('.file'))x.classList.toggle('selected',x===btn);await loadFileDiff(path)});
      box.append(restore?diffRestoreRow(btn,kind,path,restore):btn);
    }
  }
  if(!d.added.length&&!d.removed.length&&!d.changed.length)box.append(emptyState('ill-search',restore?'Revision '+restore+' already matches the latest files.':'No file differences between these revisions.','',true));
  $('diff-file').hidden=true;
  $('diff-file').replaceChildren();
  const go=diffRestoreButton();
  go.hidden=!restore;go.disabled=!!restore&&!d.added.length&&!d.removed.length&&!d.changed.length;
  if(restore)go.textContent=`Restore revision ${restore}`;
  if(!$('diff-dialog').open)openDialog($('diff-dialog'));
}
function diffRestoreButton(){return $('diff-restore')}
/** A restore preview row: the file (opens its diff) and a button that restores just that file from the revision (removes it when that revision had none). */
function diffRestoreRow(btn,kind,path,from){
  const row=el('div',undefined,'diff-row');
  const gone=kind==='removed';
  const one=el('button',gone?'Remove':'Restore','sm ghost diff-one');one.type='button';
  one.title=gone?`Remove ${path}: revision ${from} did not have it. It stays in the history.`:`Bring back ${path} as it was in revision ${from}, and nothing else`;
  one.setAttribute('aria-label',gone?`Remove ${path}`:`Restore ${path} from revision ${from}`);
  one.onclick=busyHandler(one,()=>restoreOneFile(path,from,gone));
  row.append(btn,one);
  return row;
}
async function restoreOneFile(path,from,gone){
  if(!diffState||diffState.restore!==from)return;
  if(gone){   // hub 1.226.0: the portal's own question does not block the page, so afterwards check that this preview is still the one showing
    const id=current.id;
    if(!await askYesNo({title:`Remove ${path}?`,text:`Revision ${from} did not have it. It stays in the history, so it can be brought back.`,yes:'Remove file',danger:true}))return;
    if(!diffState||diffState.restore!==from||current.id!==id)throw Error('The preview changed while the question was open, so nothing was removed.');
  }
  const r=await api('restore_revision',{project_id:current.id,revision:from,base_revision:diffState.a,paths:[path]});
  await openProject(current.id,from);   // stay on the revision being restored from: the latest moved on by one
  await showDiff(current.revision,from,from);
  notice(r.unchanged?`${path} already matches revision ${from}; nothing to restore.`:gone?`Removed ${path} as new revision ${r.revision}.`:`Restored ${path} from revision ${from} as new revision ${r.revision}.`);
}
$('diff-restore').onclick=busyHandler($('diff-restore'),async()=>{
  const from=diffState&&diffState.restore;
  if(!from)return;
  const r=await api('restore_revision',{project_id:current.id,revision:from,base_revision:diffState.a});
  shut($('diff-dialog'));
  await openProject(current.id);
  notice(r.unchanged?`Revision ${from} already matches the latest files; nothing to restore.`:`Restored revision ${from} as new revision ${r.revision}.`);
});
/** The unified diff as rows of {cls, o, n, text}: the line numbers on each side and the line itself. */
function diffLines(diff){
  const lines=diff.split('\n'),rows=[];
  let o=0,n=0;
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if(line===''&&i===lines.length-1)break;
    if(line.startsWith('+++')||line.startsWith('---'))rows.push({cls:'dl-head',o:'',n:'',text:line});
    else if(line.startsWith('@@')){const m=/^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);if(m){o=+m[1];n=+m[2]}rows.push({cls:'dl-hunk',o:'…',n:'…',text:line})}
    else if(line.startsWith('+'))rows.push({cls:'dl-add',o:'',n:n++,text:line});
    else if(line.startsWith('-'))rows.push({cls:'dl-del',o:o++,n:'',text:line});
    else if(line.startsWith('\\'))rows.push({cls:'dl-meta',o:'',n:'',text:line});
    else rows.push({cls:'dl-ctx',o:o++,n:n++,text:line});
  }
  return rows;
}
/** A changed line pair with the part that differs marked: the common start and end stay plain. */
function diffMarked(cell,text,other){
  let p=0;while(p<text.length&&p<other.length&&text[p]===other[p])p++;
  let e=0;while(e<text.length-p&&e<other.length-p&&text[text.length-1-e]===other[other.length-1-e])e++;
  const mid=text.slice(p,text.length-e);
  if(!mid||mid.length>text.length*0.8){cell.textContent=text||' ';return}
  cell.append(text.slice(0,p),el('mark',mid),text.slice(text.length-e));
}
function diffSideRows(rows){
  const out=[];
  const cell=(cls,text)=>el('span',text,cls);
  let dels=[],adds=[];
  const flush=()=>{
    for(let i=0;i<Math.max(dels.length,adds.length);i++){
      const a=dels[i],b=adds[i],left=el('span',undefined,a?'sd':'sx'),right=el('span',undefined,b?'sa':'sx');
      if(a&&b){diffMarked(left,a.text.slice(1),b.text.slice(1));diffMarked(right,b.text.slice(1),a.text.slice(1))}
      else{if(a)left.textContent=a.text.slice(1)||' ';if(b)right.textContent=b.text.slice(1)||' '}
      out.push(cell('sn',a?String(a.o):''),left,cell('sn',b?String(b.n):''),right);
    }
    dels=[];adds=[];
  };
  for(const r of rows){
    if(r.cls==='dl-del'){if(adds.length)flush();dels.push(r);continue}
    if(r.cls==='dl-add'){adds.push(r);continue}
    flush();
    if(r.cls==='dl-ctx'){const t=r.text.slice(1)||' ';out.push(cell('sn',String(r.o)),cell('sc',t),cell('sn',String(r.n)),cell('sc',t))}
    else if(r.cls!=='dl-head')out.push(cell('sh',r.text));
  }
  flush();
  const grid=el('div',undefined,'sbs');grid.append(...out);
  return grid;
}
async function loadFileDiff(path){
  const d=await api('diff_revisions',{project_id:current.id,a:diffState.a,b:diffState.b,path});
  diffState.path=path;diffState.file=d.file||{};
  paintFileDiff();
}
function paintFileDiff(){
  const pre=$('diff-file'),f=diffState.file||{},path=diffState.path;
  pre.replaceChildren();
  pre.hidden=false;
  pre.classList.remove('plain');
  if(f.binary){pre.classList.add('plain');pre.textContent=path+': binary or too large to show as text.';return}
  if(!f.diff){pre.classList.add('plain');pre.textContent=path+': no textual difference.';return}
  const rows=diffLines(f.diff),adds=rows.filter(r=>r.cls==='dl-add').length,dels=rows.filter(r=>r.cls==='dl-del').length;
  const side=diffSideBySide&&!diffNarrow.matches;
  const head=el('span',undefined,'diff-head');
  head.append(icon('file','file-ico'),el('span',path,'diff-path'),el('span','+'+adds,'diff-adds'),el('span','−'+dels,'diff-dels'));
  if(!diffNarrow.matches){
    const flip=el('button',side?'Unified':'Side by side','sm ghost diff-flip');flip.type='button';
    flip.title=side?'Show the changes as one column':'Show the old and new lines next to each other';
    flip.onclick=()=>{diffSideBySide=!diffSideBySide;try{localStorage.setItem('aihub-diff-side',diffSideBySide?'1':'0')}catch(e){}paintFileDiff()};
    head.append(flip);
  }
  pre.append(head);
  if(side)pre.append(diffSideRows(rows));
  else pre.append(...rows.map(r=>diffRow(r.cls,r.o,r.n,r.text)));
  if(f.truncated)pre.append(diffRow('dl-hunk','','','… diff truncated'));
  pre.scrollTop=0;
  anim(pre,[{opacity:0},{opacity:1}],{duration:180});
}
$('close-diff').onclick=()=>shut($('diff-dialog'));
