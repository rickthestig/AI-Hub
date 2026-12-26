/* Take this work back out (hub 1.271.0; hubstore/take_out.py, docs/take-work-back-out.md): on a finished task's pop-up, its Work Log page and a revision's Changes. One window
   shows what goes, what stays, where later work stands on the same lines with the three ways on, and what built on it; its button makes a proposed change and opens it, so
   nothing is saved before a yes. When the project moved on and it looks different by the time of the press, the new look is shown and nothing is made. Text of files is
   shown as text. Every top-level name here starts with takeOut or TAKE_OUT. Nothing here uses innerHTML. */
const TAKE_OUT_ACT={changed:'changed back',goes:'removed',back:'comes back',renamed:'gets its old name back'};
const TAKE_OUT_WHY={lines:'Later work changed the same lines.',whole:'It was changed later, and it can only be taken as a whole.',added:'This work added the file, and it was changed later.',
  stands:'Another file stands in its place now.',moved:'Its lines were moved and changed later, so the hub can\'t tell what is left of them.',blocked:'It can\'t come back where it was: a file or folder with that name stands in the way.'};
let takeOutSeq=0,takeOutNow=null;
function takeOutMay(){return typeof portalMay!=='function'||portalMay('take_out_make')}
function takeOutButton(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
async function takeOutTask(id){const d=$('take-out-dialog');if(d)shut(d);await boardOpen(id)}   // a task opens beside the board, so not under this window
async function takeOutChange(change){if(typeof approvalsDecisionOpen==='function')await approvalsDecisionOpen(change)}
/* On a card: only the mark. */
function takeOutCard(t){return t.taken_out?el('small','Taken back out in revision '+t.taken_out.revision,'board-note take-out-card'):null}
/* In the pop-up and on the Work Log page. t: {id, kind, status, take_out}. after(): draw the place again. */
function takeOutPart(t,after){
  const v=t.take_out;if(!v)return [];
  const p=el('p',undefined,'small-note take-out-line'),row=el('div',undefined,'actions start take-out-acts'),may=takeOutMay(),out=[];
  if(v.out){p.append('Taken back out in revision '+v.out.revision+', ',timeEl(v.out.at),'.');out.push(p)}
  if(v.waits){
    const w=el('p',undefined,'small-note take-out-line');w.append(v.waits.back?'A change that puts it back waits for a yes. ':'A change that takes it back out waits for a yes. ');
    const go=takeOutButton('Open it','link-button',()=>takeOutChange(v.waits.change));go.setAttribute('aria-label','Open the change that waits');w.append(go);out.push(w);
  }
  if(v.agent&&typeof boardOpen==='function'){const w=el('p',undefined,'small-note take-out-line');w.append('An agent does the files where later work stands on the same lines. ',takeOutButton('Open its task','link-button',()=>boardOpen(v.agent)));out.push(w)}
  if(v.lead&&may&&['done','review'].includes(t.status)&&typeof boardOpen==='function'){const w=el('p',undefined,'muted small-note take-out-line');w.append('Its work was saved together with ',takeOutButton(v.lead.title,'link-button',()=>boardOpen(v.lead.id)),'. Take that one back out to undo both.');out.push(w)}
  if(may&&!v.waits){
    if(v.out)row.append(takeOutButton('Put it back','sm',()=>takeOutOpen({back:v.out.id},after)));
    else if(v.saved&&['done','review','needs_you','cancelled'].includes(t.status))row.append(takeOutButton(t.kind==='product'?'Take the whole item back out':'Take this work back out','sm ghost',()=>takeOutOpen({task:t.id},after)));
    if(row.children.length)out.push(row);
  }
  return out;
}
/* In the window that compares two revisions of a project: for one revision against the one before it. */
function takeOutDiff({project,a,b,restore}){
  const old=$('diff-take-out');if(old)old.remove();
  if(restore||b-a!==1||b<2||!takeOutMay()||typeof current==='undefined'||!current||current.id!==project)return;
  const h=(current.history||[]).find(x=>x.revision===b)||{},did=h.takes_out&&!h.takes_out.back?h.takes_out:null;
  const after=async()=>{shut($('diff-dialog'));if(typeof projectReload==='function')await projectReload(project)};
  let n;
  if(h.taken_out)n=el('span','Taken back out in revision '+h.taken_out,'muted small-note');
  else n=takeOutButton(did?'Put it back':'Take this revision back out','sm ghost',()=>takeOutOpen(did?{back:did.id}:{project_id:project,revision:b},after));
  n.id='diff-take-out';$('close-diff').before(n);
}

function takeOutDialog(){
  let d=$('take-out-dialog');if(d)return d;
  d=el('dialog',undefined,'wide');d.id='take-out-dialog';d.setAttribute('aria-labelledby','take-out-title');
  const head=el('div',undefined,'dialog-head'),title=el('h2'),meta=el('p',undefined,'muted'),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');
  title.id='take-out-title';title.tabIndex=-1;meta.id='take-out-meta';head.append(title,meta);body.id='take-out-body';acts.id='take-out-actions';
  d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{takeOutSeq++;takeOutNow=null});
  document.body.append(d);return d;
}
/* what: {task}, {project_id, revision} or {back}. */
async function takeOutOpen(what,after){
  const seq=++takeOutSeq,d=takeOutDialog(),body=$('take-out-body');takeOutNow={what,after,picks:{},view:null,sent:false};
  $('take-out-title').textContent=what.back?'Put it back':'Take this work back out';$('take-out-meta').textContent='';
  const wait=el('p','Looking at what it changed…','muted small-note');wait.setAttribute('role','status');body.replaceChildren(wait);$('take-out-actions').replaceChildren(takeOutClose());
  if(!d.open)openDialog(d);$('take-out-title').focus({preventScroll:true});
  let v;
  try{v=await api('take_out_look',what)}
  catch(e){if(seq!==takeOutSeq)return;const p=el('p',e.message||'It could not be looked at.','note');p.setAttribute('role','alert');body.replaceChildren(p);return}
  if(seq===takeOutSeq)takeOutDraw(v);
}
function takeOutClose(){return takeOutButton('Close','sm',()=>shut($('take-out-dialog')))}
function takeOutLines(f){return f.minus==null?'':`${f.minus?countNoun(f.minus,'line')+' '+(f.minus===1?'goes':'go'):''}${f.minus&&f.plus?', ':''}${f.plus?countNoun(f.plus,'line')+' '+(f.plus===1?'comes':'come')+' back':''}`}
function takeOutAlso(f){return (f.also||[]).map(x=>el('p',`And ${x.path}: ${TAKE_OUT_ACT[x.what]}.`,'small-note'))}
function takeOutBody(f){
  if(f.diff)return typeof rvDiffBody==='function'?rvDiffBody(f.diff,'unified'):el('pre',f.diff,'diff');
  return el('p',f.cut?'Too much to show here. The proposed change shows it.':f.minus==null?'Not a text file, or a very large one: it is changed as a whole.':'','muted small-note');
}
function takeOutBy(by){
  const p=el('p',undefined,'small-note');p.append('Changed later in ');
  by.forEach((b,i)=>{
    p.append((i?', ':'')+'revision '+b.revision);
    if(b.title&&typeof boardOpen==='function')p.append(' by ',takeOutButton(b.title,'link-button',()=>takeOutTask(b.task)));
    else if(b.title||b.by)p.append(' by '+(b.title||(b.by==='web'?'the portal':b.by)));
  });
  p.append('.');return p;
}
function takeOutSides(r,putting){
  const box=el('div',undefined,'take-out-sides');
  for(const [name,text] of [['Now',r.now],[putting?'Put back':'Before this work',r.before]]){
    const c=el('div');c.append(el('h4',name));const pre=el('pre',text||'(nothing)','diff take-out-side');pre.tabIndex=0;pre.setAttribute('role','region');pre.setAttribute('aria-label',name);c.append(pre);box.append(c);
  }
  return box;
}
function takeOutClash(f,i,s,again){
  const box=el('fieldset',undefined,'take-out-clash'),leg=el('legend',f.path),putting=s.view.kind==='back';box.append(leg);
  box.append(...takeOutAlso(f));
  for(const k of f.clash){
    box.append(el('p',TAKE_OUT_WHY[k.kind]||'Later work changed it.'));if(k.by.length)box.append(takeOutBy(k.by));
    for(const r of (k.regions||[]).slice(0,6))box.append(takeOutSides(r,putting));
    if((k.regions||[]).length>6)box.append(el('p',`And ${countNoun(k.regions.length-6,'more place','more places')}.`,'muted small-note'));
  }
  const ways=[['leave','Leave this file as it is'],['old',f.what==='goes'?'Remove it all the same':putting?'Put the lines back all the same':'Take the old lines back all the same'],['agent','Let an agent do this file (a task on the board)']];
  for(const [v,words] of ways){
    const l=el('label',undefined,'inline take-out-way'),r=el('input');r.type='radio';r.name='take-out-'+i;r.value=v;r.checked=s.picks[f.path]===v;r.disabled=v==='old'&&f.old===false;
    r.onchange=()=>{if(r.checked){s.picks[f.path]=v;again()}};l.append(r,' '+words+(r.disabled?' (not possible here)':''));box.append(l);
  }
  return box;
}
function takeOutDraw(v,moved){
  const s=takeOutNow,body=$('take-out-body'),putting=v.kind==='back';if(!s)return;s.view=v;s.sent=false;
  const clash=v.files.filter(f=>f.clash),clean=v.files.filter(f=>!f.clash);for(const p of Object.keys(s.picks))if(!clash.some(f=>f.path===p&&(f.old!==false||s.picks[p]!=='old')))delete s.picks[p];
  $('take-out-title').textContent=putting?'Put it back':v.kind==='item'?'Take the whole item back out':v.kind==='revision'?'Take this revision back out':'Take this work back out';
  $('take-out-meta').textContent=[v.title,v.project_name,v.kind==='revision'||putting?'':'saved in revision '+v.revisions.slice(-8).join(', ')].filter(Boolean).join(' · ');
  const out=[],say=(text,cls)=>{const p=el('p',text,cls||'small-note');out.push(p);return p};
  if(moved)say('The project moved on since you looked, and this looks different now. Nothing was made. Look at it again.','note').setAttribute('role','alert');
  const go=[takeOutClose()];
  if(v.waits){const p=say('A change for this waits for a yes already. ');p.append(takeOutButton('Open it','link-button',()=>{shut($('take-out-dialog'));return takeOutChange(v.waits)}))}
  if(v.nothing)say(v.out?`It was taken back out in revision ${v.out}. Nothing of it is left.`:putting?'It is all there already, so there is nothing to put back.':'Nothing of it is left: it was taken out already, or later work replaced all of it. No change is made.');
  else{
    say(putting?'What was taken out comes back, on top of everything saved since. You get it as a change to look at first.':'What this work changed goes, and everything saved after it stays. You get it as a change to look at first, and nothing is saved before your yes.');
    if(clash.length){
      out.push(el('h3',countNoun(clash.length,'file')+(clash.length===1?' needs':' need')+' your choice'));
      if(clash.length>1){const row=el('div',undefined,'actions start');row.append(takeOutButton('Leave all of them as they are','sm ghost',()=>{for(const f of clash)s.picks[f.path]='leave';takeOutDraw(v)}),takeOutButton('Let an agent do all of them','sm ghost',()=>{for(const f of clash)s.picks[f.path]='agent';takeOutDraw(v)}));out.push(row)}
    }
    const make=takeOutButton('Make the change','sm primary',()=>takeOutMake()),left=el('p','','muted small-note');left.id='take-out-left';left.setAttribute('role','status');
    const again=()=>{const open=clash.filter(f=>!s.picks[f.path]).length,stay=!clean.length&&clash.every(f=>s.picks[f.path]==='leave');make.disabled=!!open||stay||!!v.waits;
      left.textContent=open?`Choose for ${countNoun(open,'more file')} first.`:stay?'Every file stays as it is, so there is nothing to change.':''};
    clash.forEach((f,i)=>out.push(takeOutClash(f,i,s,again)));
    if(clean.length){
      out.push(el('h3',putting?'What comes back':'What goes'));const list=el('div',undefined,'take-out-files');
      for(const f of clean.slice(0,60)){const det=el('details'),sum=el('summary');sum.append(el('span',f.path,'file-name'),el('span',' '+[f.what==='renamed'?`${TAKE_OUT_ACT.renamed} (now ${f.now})`:TAKE_OUT_ACT[f.what],takeOutLines(f)].filter(Boolean).join(', '),'muted'));
        det.append(sum);for(const n of f.notes||[])det.append(el('p',n+'.','small-note'));det.append(...takeOutAlso(f),takeOutBody(f));list.append(det)}
      if(clean.length>60)list.append(el('p',`And ${countNoun(clean.length-60,'more file')}: ${clean.slice(60,90).map(f=>f.path).join(', ')}${clean.length>90?' and others':''}.`,'muted small-note'));
      out.push(list);
    }
    out.push(left);go.unshift(make);again();
  }
  const facts=el('ul',undefined,'take-out-facts'),fact=t=>{const li=el('li');li.append(...[].concat(t));facts.append(li)};
  if(!v.nothing){
    if(v.stays.saves)fact(`${countNoun(v.stays.saves,'later save')} ${v.stays.saves===1?'stays':'stay'}${v.stays.same_files?`, ${v.stays.same_files} of them in the same files`:''}.`);
    if(v.later_tasks){const bits=[`${countNoun(v.later_tasks,'later task')} changed the same files: `];v.later.slice(0,6).forEach((t,i)=>{if(i)bits.push(', ');bits.push(typeof boardOpen==='function'?takeOutButton(t.title,'link-button',()=>takeOutTask(t.id)):t.title)});if(v.later_tasks>6)bits.push(' and others');bits.push('. They may need what goes here.');fact(bits)}
    for(const u of v.uses||[])fact('Used elsewhere: '+u);
  }
  if(v.together.length)fact('Done in the same run, so it goes too: '+v.together.join(', ')+'.');
  if(v.unknown.length)fact('The hub knows no save of: '+v.unknown.join(', ')+'. If it changed files, they stay.');
  for(const k of v.kept||[])fact(k.path+': '+k.text+'.');
  if(!v.nothing)fact('Not covered: what is deployed already, data in databases, and messages that were sent.');
  if(facts.children.length)out.push(el('h3','Good to know'),facts);
  body.replaceChildren(...out);$('take-out-actions').replaceChildren(...go);
}
async function takeOutMake(){
  const s=takeOutNow;if(!s||!s.view||s.sent)return;s.sent=true;const seq=takeOutSeq;let r;
  try{r=await api('take_out_make',{...s.what,look:s.view.look,choices:{...s.picks}})}catch(e){s.sent=false;throw e}
  if(r.changed){if(seq===takeOutSeq){takeOutDraw(r.view,true);$('take-out-title').focus({preventScroll:true})}else notice('The project moved on, so no change was made. Look at it again.');return}
  const said=[r.change?'The change is made and waits for your yes.':'',r.task?'An agent gets the rest as a task on the board.':'',r.task_error?'The task for the agent could not be added: '+r.task_error:''].filter(Boolean).join(' ');
  const here=seq===takeOutSeq;if(here)shut($('take-out-dialog'));notice(said,!!r.task_error);   // closed meanwhile: only the notice
  if(s.after)try{await s.after()}catch(e){}   // drawing the place again is not what was asked
  if(r.change&&here)await takeOutChange(r.change);
}
