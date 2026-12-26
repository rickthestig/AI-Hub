/* Canvas, changing it (hub 1.294.0, docs/canvas.md): the large pop-up that shows a canvas and lets you change it with a mouse, by touch and with the keys.
   - cvE is the open one. Every change makes a new document (canvas-core.js); cvE.past and cvE.future hold the older and undone ones.
   - Touch: a finger moves the view, and moves a card once it is chosen; two fingers move and zoom; hold a card to choose several.
   - Saving: the newest version is read and merged by card and field (cvMerge), then saved with patch_files on exactly that revision; if somebody was
     faster the same is done again. The hub's own merge by lines is not used: it could mix the lines of two JSON lists. An answer that was lost is asked
     for again under the same event id, so nothing is saved twice. Roles, locks, change review and the other rules of a save are the hub's.
   - What another person or an agent saves meanwhile comes in by itself, into the steps back too. A draft stays in this browser until it is saved.
   Words people wrote are only ever text nodes or the value of a field. */
const CV_STEPS=200,CV_POLL=12000,CV_DRAFT='aihub.canvas.draft|',CV_DRAFT_MAX=1500000,CV_MIN=[60,40];
let cvE=null,cvOpening=0;
/* ---- drafts in this browser ---- */
function cvDraftKey(project,path){return prefKey(CV_DRAFT+project+'|'+path)}
function cvDraftGet(project,path){try{const d=JSON.parse(localStorage.getItem(cvDraftKey(project,path))||'null');return d&&typeof d.doc==='string'&&typeof d.base==='string'?d:null}catch(e){return null}}
function cvDraftDrop(project,path){try{localStorage.removeItem(cvDraftKey(project,path))}catch(e){}}
function cvDrafts(project){   // what was started and never saved
  const out=[],start=CV_DRAFT+project+'|',end=prefKey('');
  try{for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(!k||!k.startsWith(start)||!k.endsWith(end))continue;const path=k.slice(start.length,k.length-end.length);if(cvDraftGet(project,path))out.push({path})}}catch(e){}
  return out;
}
function cvDraftKeep(st){
  clearTimeout(st.draftTimer);st.draftTimer=0;if(!st.edit)return;
  if(!cvDirty(st)){if(st.drafts)cvDraftDrop(st.project.id,st.path);st.drafts=false;return}   // only a draft of this pop-up: another tab may keep one of its own
  const text=JSON.stringify({base:cvWrite(st.base),doc:cvWrite(st.bd.doc),at:Date.now()});
  try{if(text.length>CV_DRAFT_MAX)throw Error('large');localStorage.setItem(cvDraftKey(st.project.id,st.path),text);st.drafted=st.drafts=true}
  catch(e){st.drafted=false;if(!st.draftTold){st.draftTold=true;notice('This browser cannot keep a draft of this canvas. Save it now and then.',true)}}
}
/* ---- opening ---- */
/** A canvas large. look: to look at first (Edit is one press away). fresh: a document to start a new file with. */
async function cvOpen(file,{look=false,fresh=null,still=null}={}){   // still: from an address (1.298.0), false once somebody went on to another page
  if(cvE&&!await cvLeave())return;
  const turn=++cvOpening,gone=()=>turn!==cvOpening||!!still&&!still();   // pressed twice while the first is on its way: the last one opens
  const project=await fxLoadProject(file.project_id),path=file.path,hash=project.manifest[path]||'',access=await edAccess(project.id,true).catch(()=>null);
  if(gone())return;
  if(!hash&&!fresh&&!file.hash){notice(path+' is not in '+project.name+' any more.',true);return}
  const old=look&&!!file.hash&&file.hash!==hash,at=old?file.revision:project.revision;
  let doc=fresh&&!hash?cvEmpty():null,text='';
  if(!doc){
    const r=await api('read_file',{project_id:project.id,path,revision:at,include_base64:false});text=r.text??'';if(gone())return;
    try{doc=cvParse(r.text)}catch(e){if(await askYesNo({title:'Open it as text?',text:e.message+' You can put it right as text.',yes:'Open as text'}))await edOpen({...file,revision:project.revision,hash,size:project.sizes[path]},false,true);return}
  }
  const many=cvLook(doc).more>0,big=access&&text.length>access.edit_max,may=!!(access&&access.may_edit&&!access.archived&&!old&&!many&&!big);
  const st=cvE={project,path,file,access,may,old,why:old?'An older version, from revision '+at+'.':many?'Too large to change here.':big?`Larger than ${fmtBytes(access.edit_max)}: change it from a computer.`:access&&!access.may_edit?access.why:access&&access.archived?'This project is archived.':'',
    base:doc,hash,revision:at,fresh:!hash,past:[],future:[],session:edSession().replace('edit','canvas'),edit:false,clip:null,saved:0,lock:false,joining:'',many:false,news:null};
  cvBuild(st);
  if(fresh&&!hash&&fresh.nodes.length)st.first=fresh;
  cvMode(st,!!(may&&(!look||fresh)));
  openDialog(st.dialog);if(typeof fileLinkCanvas==='function')fileLinkCanvas(st);st.bd.fit();st.bd.draw();st.bd.node.focus({preventScroll:true});
  st.poll=setInterval(()=>{if(cvE!==st){clearInterval(st.poll);return}if(!document.hidden&&!st.old)cvTakeIn(st).catch(()=>{})},CV_POLL);
  return st;
}
/** Ask for a name and what to start from, then open it. Answers false when it was cancelled. */
async function cvNew(project,{from=''}={}){
  const p=project.manifest?project:await fxLoadProject(project.id),free=n=>!p.manifest[n]&&!cvDraftGet(p.id,n);let name='Canvas.canvas';for(let i=2;!free(name);i++)name=`Canvas ${i}.canvas`;
  const clean=v=>{const s=v.trim().replace(/^\/+/,'');return !s||cvIs(s)?s:s+'.canvas'},got=await askForm({title:'New canvas in '+p.name,yes:'Start',fields:[
    {name:'path',label:'Its name (folders with /)',value:name,check:v=>{const s=clean(v);return !s||s==='.canvas'||s.split('/').some(x=>!x||x==='.'||x==='..')?'Give it a name, like notes/Plan.canvas.':p.manifest[s]?'There is one with this name already.':''}},
    {name:'from',label:'Start with',type:'radio',value:from||'empty',options:[{value:'empty',label:'An empty canvas'},{value:'project',label:'A map of this project',hint:'Its README, folders and open tasks, to go on from'}]}]});
  if(!got)return false;
  const fresh=got.from==='project'?await cvMapOf(p):cvEmpty();
  await cvOpen({project_id:p.id,path:clean(got.path)},{fresh});return true;
}
async function cvMapOf(p){   // no model: what the hub already knows
  const readme=Object.keys(p.manifest).find(x=>/^readme(\.(md|txt|rst))?$/i.test(x)),ctx=cvCtx(p,''),may=op=>typeof portalMay!=='function'||portalMay(op);
  const [text,board,links]=await Promise.all([readme?cvPeek(ctx,readme).then(g=>g.text||''):'',may('board_list')?api('board_list',{project_id:p.id,done:0}).catch(()=>null):null,may('impact_map')?api('impact_map',{project_id:p.id}).catch(()=>null):null]);
  const about=text.split(/\n{2,}/).map(x=>x.replace(/^#.*$/gm,'').replace(/^[!\[<|].*$/gm,'').trim()).find(x=>x.length>20&&!x.startsWith('```'))||'',open=board?hcOpenTasks(board).filter(t=>!['done','cancelled'].includes(t.status)):[],linked=[...new Set([...(links?links.uses||[]:[]),...(links?links.used_by||[]:[])].map(x=>x&&x.project).filter(x=>typeof x==='string'&&x&&x!==p.id))];
  return cvMap({name:p.name,about:about.replace(/\s*\n\s*/g,' '),paths:Object.keys(p.manifest).sort(),sizes:p.sizes,start:['AI_CONTEXT.md','AGENTS.md','CLAUDE.md'].find(x=>p.manifest[x])||'',tasks:open.map(t=>({url:cvHubUrl('task',t.id)})),linked:linked.map(id=>({url:cvHubUrl('project',id)}))});
}
/* ---- the pop-up ---- */
function cvBuild(st){
  $('cv-dialog')?.remove();
  const d=el('dialog',undefined,'cv-dialog'),head=el('div',undefined,'cv-head'),title=el('h2',st.path),state=el('span','','muted small-note cv-state'),acts=el('div',undefined,'actions'),main=el('div',undefined,'cv-main'),news=el('div',undefined,'cv-news'),said=el('div',undefined,'sr-only');
  d.id='cv-dialog';d.setAttribute('aria-labelledby','cv-title');title.id='cv-title';state.setAttribute('role','status');news.setAttribute('role','status');news.hidden=true;said.setAttribute('aria-live','polite');
  const go=el('button','Save','primary'),close=el('button','Close','ghost');go.type=close.type='button';if(typeof copyButton==='function'){st.link=copyButton(fileLinkUrl,'link to this canvas','Copy link');st.link.hidden=true;acts.append(st.link)}acts.append(close,go);   // 1.298.0: while you look; when you change it, it is under More

  const words=el('div',undefined,'cv-headwords');words.append(title,state);head.append(words,acts);d.append(head,news,main,said);document.body.append(d);
  Object.assign(st,{dialog:d,main,state,news,said,go});
  close.onclick=()=>{cvLeave().catch(e=>notice(e.message,true))};
  go.onclick=busyHandler(go,()=>st.edit?cvSave(st):st.old?cvOpen({project_id:st.project.id,path:st.path},{look:true}):cvMode(st,true));
  d.addEventListener('cancel',e=>{e.preventDefault();cvLeave().catch(x=>notice(x.message,true))});
  d.addEventListener('close',()=>{if(cvE===st)cvDone(st)});   // the browser closed it by itself: what was changed stays as a draft
  d.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='s'){e.preventDefault();if(st.edit&&!go.disabled)go.click()}});
  st.clips=['copy','cut','paste'].map(t=>[t,e=>cvClipboard(st,e,t)]);for(const [t,f] of st.clips)document.addEventListener(t,f);   // on the page: with nothing marked a browser may send these to the body
}
function cvMode(st,edit){
  cvWriteEnd(st);
  const had=st.bd,ctx=cvCtx(st.project,st.path,st.open=p=>openFileDialog(ctx.at(p))),bd=cvBoard({ctx,edit,label:edit?'Canvas. Tab goes through the cards, Enter changes one, N adds one. More, Keys has the rest.':'Canvas. The arrow keys move it, plus and minus zoom.'});
  bd.doc=had?had.doc:st.base;if(had){bd.cam=had.cam;bd.own=had.own}
  st.bd=bd;st.edit=edit;st.list=null;
  const over=st.over=el('div',undefined,'cv-over');over.setAttribute('aria-hidden','true');bd.node.append(over);
  if(edit){
    const d=cvDraftGet(st.project.id,st.path);
    if(d){   // changes from before that were not saved
      st.drafts=true;try{const mine=cvParse(d.doc),got=cvMerge(cvParse(d.base),mine,st.base).doc;if(cvWrite(got)!==cvWrite(st.base)||st.fresh&&got.nodes.length){st.past=[st.base];bd.doc=got;st.first=null;cvNews(st,`Your changes from ${fmtDateTime(d.at/1000)}, not saved yet, are back.`,[['Leave them out',()=>{cvChange(st,st.base);cvNews(st)}]])}}catch(e){cvDraftDrop(st.project.id,st.path)}
    }
    if(st.first){bd.doc=st.first;st.past=[st.base];st.first=null;cvDraftKeep(st)}
    cvFrames(st);cvTools(st);st.hands=cvHands(bd,{start:(e,p)=>cvPress(st,e,p)});bd.after=()=>cvOverlay(st);
    bd.node.addEventListener('keydown',e=>cvKey(st,e));bd.node.addEventListener('keyup',e=>{if(e.key===' '){bd.space=false;bd.node.classList.remove('cv-space')}});
    // after a tap a phone sends a press of a mouse too, which would take the focus from the words just opened
    bd.node.addEventListener('touchend',e=>{if(e.cancelable&&!(e.target.closest&&e.target.closest('.cv-ui,.cv-write')))e.preventDefault()},{passive:false});
    bd.node.addEventListener('blur',()=>{bd.space=false;bd.node.classList.remove('cv-space')});
    bd.node.addEventListener('pointermove',e=>cvHover(st,e));bd.node.addEventListener('pointerleave',()=>{if(st.near){st.near='';bd.soon()}});
  }else{st.hands=cvHands(bd);bd.node.addEventListener('keydown',e=>{if(e.target===bd.node)cvLookKeys(bd,e)});bd.node.append(cvZoomBar(bd))}
  st.main.replaceChildren(bd.node);if(st.dialog.open){if(!had)bd.fit();bd.draw();bd.node.focus({preventScroll:true})}
  st.live=cvWatchLive(bd,st.project.id);cvState(st);
}
function cvDirty(st){const d=st.bd.doc;return st.edit&&(st.fresh?d.nodes.length>0||d!==st.base:d!==st.base&&cvWrite(d)!==cvWrite(st.base))}
function cvState(st){
  st.dialog._typed=cvDirty(st);   // Back in the browser stays here then (static/js/route.js)
  const go=st.go,propose=st.access&&st.access.review==='propose';
  if(st.link)st.link.hidden=st.edit||!st.linked||st.old||st.fresh;
  go.hidden=!st.may&&!(st.old&&st.project.manifest[st.path]);go.textContent=st.old?'Show the newest':!st.edit?'Edit':propose?'Send for review':'Save';
  st.state.textContent=!st.edit?st.why||(st.may?'':'To look at only.'):st.saving?'Saving…':cvDirty(st)?st.fresh?'New, not saved yet':'Not saved yet':st.fresh?'New':'Saved';
}
function cvNews(st,text='',buttons=[]){
  if(!text){st.news.hidden=true;st.news.replaceChildren();return}
  const row=el('span',undefined,'cv-news-acts');
  for(const [label,fn] of [...buttons,['Dismiss',()=>cvNews(st)]]){const b=el('button',label,'sm ghost');b.type='button';b.onclick=run(async()=>{await fn();st.bd.node.focus({preventScroll:true})});row.append(b)}
  st.news.replaceChildren(el('span',text),row);st.news.hidden=false;
}
function cvTell(st,text){st.said.textContent=st.said.textContent===text?text+' ':text}
/* ---- changes and steps ---- */
function cvChange(st,doc,join){   // join: part of the step before
  const bd=st.bd;if(doc===bd.doc)return false;
  if(!join){st.past.push(bd.doc);if(st.past.length>CV_STEPS)st.past.shift()}
  st.future=[];bd.set(doc);cvTouched(st);return true;
}
function cvTouched(st){
  const bd=st.bd,by=bd.look().by;
  for(const id of [...bd.chosen])if(!by.has(id))bd.chosen.delete(id);
  if(bd.line&&!bd.look().lineBy.has(bd.line))bd.line='';
  clearTimeout(st.draftTimer);st.draftTimer=setTimeout(()=>{if(cvE===st)cvDraftKeep(st)},700);
  cvState(st);cvStrip(st);cvLockUp(st);if(st.list)st.list();bd.soon();
}
function cvStep(st,back){
  cvWriteEnd(st);const from=back?st.past:st.future,to=back?st.future:st.past;
  if(!from.length){cvTell(st,back?'Nothing to undo':'Nothing to redo');return}
  to.push(st.bd.doc);st.bd.set(from.pop());cvTouched(st);cvTell(st,back?'Undone':'Done again');
}
function cvPick(st,ids,line=''){const bd=st.bd;bd.chosen=new Set(ids);bd.line=line;if(!bd.chosen.size)st.many=false;cvStrip(st);bd.soon()}
/* ---- a lock while there are changes, as the code editor does ---- */
async function cvLockUp(st){
  if(st.lock||!st.access||st.access.locks==='off'||st.fresh||!cvDirty(st))return;
  st.lock=true;const ask=()=>api('lock_files',{project_id:st.project.id,locks:[{path:st.path,note:'Editing the canvas in the portal'}],minutes:ED_LOCK_MINUTES,session:st.session,agent:'portal editor'});
  try{
    const r=await ask();
    if(!r.ok){const l=(r.blocked||[])[0]||{},who=l.held_by&&(l.held_by.label||l.held_by.agent)||'Somebody';if(cvE===st)cvNews(st,`${who} holds a lock on this file.`+(st.access.locks==='enforce'?' Saving waits until it ends.':' You can still save, and both your changes come together.'))}
    else if(cvE===st)st.renew=setInterval(()=>{ask().catch(()=>{})},ED_RENEW_MS);else cvUnlock(st);
  }catch(e){}   // a lock is a courtesy: the save itself follows the hub's rules
}
function cvUnlock(st){clearInterval(st.renew);if(st.lock){st.lock=false;api('unlock_files',{project_id:st.project.id,session:st.session}).catch(()=>{})}}
/* ---- somebody else's changes ---- */
function cvCalm(st){return !st.writing&&!(st.hands&&st.hands.busy())}
async function cvTakeIn(st,must){
  if(!must&&(st.saving||!cvCalm(st)||st.taking))return;
  if(st.taking)await st.taking.catch(()=>{});
  const still=async()=>{while(cvE===st&&st.hands.busy())await new Promise(r=>setTimeout(r,60))};   // what is being dragged is put down first: it ends on the document it began with
  return st.taking=(async()=>{
    const v=await api('file_versions',{project_id:st.project.id,paths:[st.path]}),hash=(v.files[st.path]||{}).hash||'';
    if(cvE!==st)return;
    if(hash===st.hash){st.revision=v.revision;return}
    if(!hash){st.revision=v.revision;st.hash='';st.fresh=true;cvNews(st,'This file was removed from the project meanwhile.'+(st.edit?' Saving puts it back.':''));cvState(st);return}
    const [r,h]=await Promise.all([api('read_file',{project_id:st.project.id,path:st.path,revision:v.revision,include_base64:false}),api('file_history',{project_id:st.project.id,path:st.path,limit:5}).catch(()=>null)]);
    if(must)await still();if(cvE!==st||!must&&!cvCalm(st))return;
    let theirs;try{theirs=cvParse(r.text)}catch(e){const text='The newest version of this file is not a canvas that can be read. Your changes stay here as a draft.';if(must)throw Error(text);if(st.bad!==hash){st.bad=hash;cvNews(st,text)}return}
    const since=h?h.versions.filter(x=>x.revision>st.revision):[],own=st.pending&&(r.text===st.pending.text||since.some(x=>x.session===st.session));
    const base=own?st.pending.doc:st.base,was=st.bd.doc;theirs=cvShare(base,theirs);const got=cvMerge(base,was,theirs),again=d=>cvMerge(base,d,theirs).doc;
    if(own)st.pending=null;
    st.past=st.past.map(again);st.future=st.future.map(again);st.base=theirs;st.hash=hash;st.revision=v.revision;st.fresh=false;
    st.bd.chosen=new Set([...st.bd.chosen].map(id=>got.renamed.get(id)||id));st.bd.set(cvSame(got.doc.nodes,was.nodes)&&cvSame(got.doc.edges,was.edges)&&cvSame(got.doc.top,was.top)?was:got.doc);
    if(!cvDirty(st))st.bd.set(theirs);
    fxLoadProject(st.project.id).then(p=>{if(cvE===st){st.project=p;Object.assign(st.bd.how.ctx,cvCtx(p,st.path,st.open));st.bd.soon()}},()=>{});
    cvTouched(st);
    if(!cvDiffers(got.came))return;
    const by=[...new Set(since.filter(x=>x.session!==st.session).map(x=>x.by).filter(Boolean))].slice(0,3).join(' and ')||'Somebody',look=cvLook(theirs).by,both=got.clashes.filter(i=>look.has(i)).slice(0,3).map(i=>`"${cvCut(cvTitle(look.get(i).raw),40)}"`);
    const ids=[...got.came.added,...got.came.changed,...got.came.moved],show=()=>{const l=st.bd.look(),on=ids.filter(i=>l.by.has(i));if(!on.length)return;if(st.edit)cvPick(st,on);st.bd.fit(on.map(i=>l.by.get(i)))};
    cvNews(st,`${by} changed this canvas: ${cvSays(got.came)}.`+(both.length?` You both changed ${both.join(', ')}: yours is kept.`:''),[...(ids.length?[['Show',show]]:[]),...(both.length?[['Use theirs',()=>{cvChange(st,cvMerge(base,theirs,st.bd.doc).doc);cvNews(st)}]]:[])]);
  })().finally(()=>{st.taking=null});
}
/* ---- saving ---- */
function cvSummary(st,doc){return cvCut((st.fresh?'Add ':'Change ')+st.path+(st.fresh?'':': '+cvSays(cvDiff(st.base,doc))),ED_SUMMARY_MAX)}
function cvSave(st){
  if(st.saving)return st.saving;
  cvWriteEnd(st);st.nudgeDoc=null;
  st.saving=cvSaveNow(st).finally(()=>{st.saving=null;if(cvE===st)cvState(st)});cvState(st);return st.saving;
}
async function cvSaveNow(st){
  for(let n=0;n<6;n++){
    if(!(st.pending&&st.pending.text===cvWrite(st.bd.doc)))await cvTakeIn(st,true);   // an answer that was lost: the same again first, the hub knows its event
    if(cvE!==st)return false;
    const doc=st.bd.doc,text=cvWrite(doc),base={project_id:st.project.id,base_revision:st.revision,edits:[{path:st.path,content:text}],session:st.session};
    if(!st.fresh&&text===cvWrite(st.base)&&!st.pending){cvDraftKeep(st);notice('Everything is saved.');return true}
    if(text.length>st.access.edit_max)throw Error(`This canvas is larger than ${fmtBytes(st.access.edit_max)}. Take some cards out to save it.`);
    if(!st.pending||st.pending.text!==text)st.pending={text,doc,event:edSession().replace('edit','canvas')+'-'+Date.now().toString(36)};
    const sent=st.pending;let r;
    try{
      if(st.access.review==='propose'){
        const title=cvSummary(st,doc),there=sent.asked&&((await api('proposals_mine',{project_id:st.project.id})).proposals||[]).some(x=>x.session===st.session&&x.title===title);
        if(!there){sent.asked=true;await api('propose_change',{...base,title,body:'Changed on the canvas in the portal.'})}st.pending=null;   // asked before and the answer was lost: is it there?
        cvDraftDrop(st.project.id,st.path);st.base=doc;st.fresh=false;cvDone(st);notice(`Sent your change to ${st.path} for review. It lands when the owner or a maintainer approves it in Approvals.`);return true;
      }
      r=await api('patch_files',{...base,summary:cvSummary(st,doc),merge:false,device:'Portal canvas',event_id:sent.event});
    }catch(e){
      if(cvE!==st)throw e;
      if(e.unreachable)throw Error('The hub did not answer, so it is not known yet whether this was saved. Press Save again: it is never saved twice.');
      st.pending=null;
      if(/^Conflict: server revision/.test(e.message))continue;   // somebody was faster
      if(/^Review:/.test(e.message)&&st.access.review!=='propose'){st.access.review='propose';cvState(st);throw Error('This project now makes your changes wait for review. Press Send for review to propose them.')}
      throw e;
    }
    if(cvE!==st)return true;
    st.pending=null;st.base=doc;st.revision=r.revision;st.hash=r.hashes&&r.hashes[st.path]||'?';st.fresh=false;st.saved=r.revision;
    if(typeof fileLinkWrite==='function')fileLinkWrite();   // a new one has an address from its first save
    cvDraftKeep(st);edAccessCache.delete(st.project.id);if(!cvDirty(st))cvUnlock(st);
    const warned=(r.warnings||[]).join(' ');notice(`Saved ${st.path} as revision ${r.revision}.${warned?' '+warned:''}`,!!warned);cvTell(st,'Saved');
    fxLoadProject(st.project.id).then(p=>{if(cvE===st){st.project=p;Object.assign(st.bd.how.ctx,cvCtx(p,st.path,st.open))}},()=>{});
    edDeployNote(st.project.id,r.revision);return true;
  }
  throw Error('Others are saving to this project right now. Your changes are kept here: press Save again in a moment.');
}
/* ---- leaving ---- */
let cvLeaving=null;
function cvLeave(){
  const st=cvE;if(!st)return Promise.resolve(true);
  if(cvLeaving)return cvLeaving;
  cvWriteEnd(st);
  return cvLeaving=(async()=>{
    if(cvDirty(st)){
      cvDraftKeep(st);
      const what=await askChoice({title:'Close with changes that are not saved?',label:'Your changes to '+st.path,yes:'Close',no:'Go on editing',value:'save',options:[{value:'save',label:st.access.review==='propose'?'Send them for review':'Save them'},...(st.drafted?[{value:'keep',label:'Keep them as a draft',hint:'In this browser. They are back when you open it again.'}]:[]),{value:'drop',label:'Throw them away'}]});
      if(cvE!==st)return true;
      if(what===null)return false;
      if(what==='save'){if(!await cvSave(st))return false;if(cvE===st&&cvDirty(st))return false}
      else if(what==='drop'){clearTimeout(st.draftTimer);cvDraftDrop(st.project.id,st.path);st.dropped=true}
    }
    if(cvE===st)cvDone(st);return true;
  })().finally(()=>{cvLeaving=null});
}
function cvDone(st){
  if(!st.dropped){cvWriteEnd(st);cvDraftKeep(st)}clearTimeout(st.draftTimer);clearInterval(st.poll);cvUnlock(st);cvE=null;for(const [t,f] of st.clips)document.removeEventListener(t,f);
  if(st.dialog.open)shut(st.dialog);setTimeout(()=>{if(!st.dialog.open)st.dialog.remove()},600);
  if(st.saved){edAfterSave({project_id:st.project.id,path:st.path});cvHome.at=0;if(typeof homePaint==='function'&&currentView==='home')homePaint()}
  if(typeof fileLinkWrite==='function')fileLinkWrite();   // 1.298.0
}
/* ---- what lies over the canvas: frames, dots to join from, guides ---- */
function cvFrames(st){
  const dots=n=>{for(const s of CV_SIDES){const d=el('i',undefined,'cv-dot cv-dot-'+s);d.dataset.side=s;n.append(d)}return n};
  st.frame=dots(el('div',undefined,'cv-frame'));for(const h of ['nw','ne','sw','se']){const n=el('i',undefined,'cv-grip cv-grip-'+h);n.dataset.h=h;st.frame.append(n)}
  st.nearFrame=dots(el('div',undefined,'cv-frame cv-frame-near'));st.guides=el('div');st.box=el('div',undefined,'cv-marquee');st.frame.hidden=st.nearFrame.hidden=st.box.hidden=true;
  st.over.replaceChildren(st.guides,st.nearFrame,st.frame,st.box);
}
function cvLay(st,n,b){const p=st.bd.to(b.x,b.y),z=st.bd.cam.z,t=n.style;t.left=p.x+'px';t.top=p.y+'px';t.width=b.w*z+'px';t.height=b.h*z+'px'}
function cvOverlay(st){
  const bd=st.bd,look=bd.look(),on=[...bd.chosen].map(i=>look.by.get(i)).filter(Boolean),one=on.length===1,f=st.frame;
  f.hidden=!on.length||!!st.writing;f.classList.toggle('cv-several',!one);
  if(on.length){f.dataset.id=one?on[0].id:'';cvLay(st,f,one?on[0]:cvBounds(on))}
  const near=st.near&&!(one&&on[0].id===st.near)&&!st.writing&&!(st.hands&&st.hands.busy())?look.by.get(st.near):null;
  st.nearFrame.hidden=!near;if(near){st.nearFrame.dataset.id=near.id;cvLay(st,st.nearFrame,near)}
  st.guides.replaceChildren(...(st.lines||[]).map(g=>{const n=el('i',undefined,'cv-guide');cvLay(st,n,g);return n}));
  st.box.hidden=!st.sweep;if(st.sweep)cvLay(st,st.box,st.sweep);
  if(st.percent){const t=Math.round(bd.cam.z*100)+'%';if(st.percent.textContent!==t)st.percent.textContent=t}
  if(st.undo){st.undo.disabled=!st.past.length;st.redo.disabled=!st.future.length}
  if(st.hint)st.hint.hidden=!!look.boxes.length;
}
function cvHover(st,e){
  if(e.pointerType!=='mouse'||e.buttons)return;
  const t=e.target.closest?e.target.closest('.cv-card,.cv-frame-near,.cv-frame'):null,b=!t&&st.near&&st.bd.look().by.get(st.near),w=b&&st.bd.at(...Object.values(st.bd.point(e))),m=34/st.bd.cam.z;
  if(b&&w.x>b.x-m&&w.x<b.x+b.w+m&&w.y>b.y-m&&w.y<b.y+b.h+m)return;   // on the way to its dots
  const id=t&&t.dataset.id||'';
  if(id!==st.near){st.near=id;st.bd.soon()}
}
/* ---- presses: what a pointer begins ---- */
function cvPress(st,e,p){
  const bd=st.bd,t=e.target.closest?e.target:null,touch=e.pointerType==='touch',at=s=>t&&t.closest(s),look=(cvWriteEnd(st),bd.look());
  const grip=at('.cv-grip'),dot=at('.cv-dot'),frame=at('.cv-frame'),cardNode=at('.cv-card'),group=at('.cv-label-group'),lineNode=at('[data-line]');
  if(dot&&frame&&look.by.has(frame.dataset.id))return cvJoinDrag(st,look.by.get(frame.dataset.id),dot.dataset.side);
  if(grip&&frame&&look.by.has(frame.dataset.id))return cvSizeDrag(st,look.by.get(frame.dataset.id),grip.dataset.h);
  const id=cardNode?cardNode.dataset.id:group?group.closest('.cv-group').dataset.id:'';
  if(id&&look.by.has(id)){
    if(st.joining){const from=st.joining;return {tap(){cvJoin(st,from,id)},...cvPanning(st,p)}}
    const was=bd.chosen.has(id),add=e.shiftKey||e.ctrlKey||e.metaKey||st.many;let held=0;
    if(!touch&&!was&&!add)cvPick(st,[id]);
    const drag=!touch||was?cvMoveDrag(st,p,()=>{if(!bd.chosen.has(id))cvPick(st,add?[...bd.chosen,id]:[id])}):cvPanning(st,p);
    if(touch)held=setTimeout(()=>{held=-1;st.many=true;const s=new Set(bd.chosen);s.add(id);cvPick(st,s);cvTell(st,'Tap more cards to choose them too')},480);
    const quiet=()=>{if(held>0)clearTimeout(held)};
    return {...drag,leave:quiet,pull(x){quiet();if(held!==-1||was)drag.pull&&drag.pull(x)},cancel(){quiet();drag.cancel&&drag.cancel()},
      tap(x){quiet();if(held===-1)return;if(add){const s=new Set(bd.chosen);if(s.has(id))s.delete(id);else s.add(id);cvPick(st,s);return}cvPick(st,[id]);if(cvTwice(st,x,id))cvWriteOn(st,id)}};
  }
  const lineId=lineNode?lineNode.dataset.line:'',sweep=touch?cvPanning(st,p):cvSweepDrag(st,e);
  return {...sweep,tap(x){
    if(st.joining){cvJoinStop(st);return}
    if(lineId){cvPick(st,[],lineId);if(cvTwice(st,x,lineId))cvWriteLabel(st,lineId);return}
    if(cvTwice(st,x,'')){const w=bd.at(...Object.values(bd.point(x)));cvAddCard(st,{x:w.x-125,y:w.y-30});return}
    cvPick(st,[]);bd.node.focus({preventScroll:true});
  }};
}
function cvTwice(st,e,id){const was=st.tapped,now={at:Date.now(),x:e.clientX,y:e.clientY,id};const yes=!!was&&was.id===id&&now.at-was.at<380&&Math.hypot(now.x-was.x,now.y-was.y)<24;st.tapped=yes?null:now;return yes}
function cvPanning(st,p){const bd=st.bd,c={...bd.cam};return {pull(){bd.node.classList.add('cv-moving')},move(q){bd.move(c.x+q.x-p.x,c.y+q.y-p.y)},end(){bd.node.classList.remove('cv-moving')},cancel(){bd.node.classList.remove('cv-moving')}}}
/* While something is held near the edge the view goes along. */
function cvAlong(st,move){
  let last=null,on=true;const bd=st.bd,step=()=>{
    if(!on)return;if(last){const s=bd.size(),v=(a,all)=>a<28?1:a>all-28?-1:0,x=v(last[0].x,s.w),y=v(last[0].y,s.h);if(x||y){bd.move(bd.cam.x+x*9,bd.cam.y+y*9);move(...last)}}
    requestAnimationFrame(step)};
  return {start(){requestAnimationFrame(step)},at(p,e){last=[p,{altKey:e.altKey,shiftKey:e.shiftKey}];move(...last)},stop(){on=false}};
}
function cvMoveDrag(st,p,first){
  const bd=st.bd,z0=bd.at(p.x,p.y);let was=null,boxes=[],all=null,others=[];
  const go=cvAlong(st,(q,e)=>{
    const w=bd.at(q.x,q.y);let dx=w.x-z0.x,dy=w.y-z0.y;st.lines=[];
    if(!e.altKey){const s=cvSnap({x:all.x+dx,y:all.y+dy,w:all.w,h:all.h},others,6/bd.cam.z);dx+=s.dx;dy+=s.dy;st.lines=s.guides}
    bd.set(cvSet(was,new Map(boxes.map(b=>[b.id,{x:Math.round(b.x+dx),y:Math.round(b.y+dy)}]))));
  });
  const over=()=>{go.stop();st.lines=[];bd.node.classList.remove('cv-moving');bd.soon()};
  return {pull(){
    first();const look=bd.look(),ids=cvWith(look,bd.chosen),s=bd.size(),a=bd.at(0,0),seen={x:a.x,y:a.y,w:s.w/bd.cam.z,h:s.h/bd.cam.z};
    was=bd.doc;boxes=look.boxes.filter(b=>ids.has(b.id));all=cvBounds(boxes);others=look.boxes.filter(b=>!ids.has(b.id)&&cvMeets(b,seen)).slice(0,300);bd.node.classList.add('cv-moving');go.start();
  },move(q,e){go.at(q,e)},end(){over();const now=bd.doc;bd.doc=was;cvChange(st,now)||bd.soon()},cancel(){over();bd.set(was)}};
}
function cvSizeDrag(st,b,h){
  const bd=st.bd,min=b.type==='group'?[120,80]:CV_MIN;let was=bd.doc,others=[];
  const go=cvAlong(st,(q,e)=>{
    let w=bd.at(q.x,q.y);st.lines=[];if(!e.altKey){const s=cvSnap({x:w.x,y:w.y,w:0,h:0},others,6/bd.cam.z);w={x:w.x+s.dx,y:w.y+s.dy};st.lines=s.guides}
    const right=b.x+b.w,low=b.y+b.h,left=h.includes('w')?Math.min(w.x,right-min[0]):b.x,top=h.includes('n')?Math.min(w.y,low-min[1]):b.y,r=h.includes('e')?Math.max(w.x,b.x+min[0]):right,d=h.includes('s')?Math.max(w.y,b.y+min[1]):low;
    bd.set(cvSet(was,new Map([[b.id,{x:Math.round(left),y:Math.round(top),width:Math.round(r)-Math.round(left),height:Math.round(d)-Math.round(top)}]])));
  });
  const over=()=>{go.stop();st.lines=[];bd.soon()};
  return {tap(){},pull(){was=bd.doc;b=bd.look().by.get(b.id)||b;others=bd.look().boxes.filter(o=>o!==b).slice(0,300);go.start()},move(q,e){go.at(q,e)},end(){over();const now=bd.doc;bd.doc=was;cvChange(st,now)||bd.soon()},cancel(){over();bd.set(was)}};
}
function cvSweepDrag(st,e){
  const bd=st.bd,from=bd.at(...Object.values(bd.point(e))),keep=e.shiftKey?new Set(bd.chosen):new Set();
  const go=cvAlong(st,q=>{const w=bd.at(q.x,q.y),r=st.sweep={x:Math.min(from.x,w.x),y:Math.min(from.y,w.y),w:Math.abs(w.x-from.x),h:Math.abs(w.y-from.y)};
    const ids=new Set(keep);for(const b of bd.look().boxes)if(b.type==='group'?b.x>=r.x&&b.y>=r.y&&b.x+b.w<=r.x+r.w&&b.y+b.h<=r.y+r.h:cvMeets(b,r))ids.add(b.id);bd.chosen=ids;bd.line='';bd.soon()});
  const over=()=>{go.stop();st.sweep=null;cvStrip(st);bd.soon();if(bd.chosen.size)cvTell(st,countNoun(bd.chosen.size,'card')+' chosen')};
  return {pull(){go.start()},move(q,x){go.at(q,x)},end:over,cancel(){bd.chosen=keep;over()}};
}
function cvUnder(st,w,not){   // the card under a point, or the group whose edge is there
  const l=st.bd.look().boxes,room=14/st.bd.cam.z,inside=(b,m)=>w.x>=b.x-m&&w.x<=b.x+b.w+m&&w.y>=b.y-m&&w.y<=b.y+b.h+m;
  for(let i=l.length-1;i>=0;i--)if(l[i].type!=='group'&&l[i].id!==not&&inside(l[i],4/st.bd.cam.z))return l[i];
  for(let i=l.length-1;i>=0;i--)if(l[i].type==='group'&&l[i].id!==not&&inside(l[i],room)&&!inside(l[i],-room))return l[i];
  return null;
}
function cvJoinDrag(st,b,side){
  const bd=st.bd,line=cvSvg('path',{class:'cv-line cv-line-new'});let to=null,at=null;
  const go=cvAlong(st,q=>{
    const w=at=bd.at(q.x,q.y);to=cvUnder(st,w,b.id);bd.hot=to?to.id:'';
    const s=to?cvNear(to,w.x,w.y):'',end=to?cvPoint(to,s):[w.x,w.y,...({right:[-1,0],left:[1,0],top:[0,1],bottom:[0,-1]})[side]];line.setAttribute('d',cvCurve(cvPoint(b,side),end).d);bd.soon()});
  const over=()=>{go.stop();line.remove();bd.hot='';bd.soon()};
  return {tap(){cvNext(st,b.id,side)},pull(){bd.world.querySelector('.cv-lines').append(line);go.start()},move(q,e){go.at(q,e)},cancel:over,end(){
    over();if(to){cvJoin(st,b.id,to.id,side,cvNear(to,at.x,at.y));return}
    if(!at||at.x>b.x&&at.x<b.x+b.w&&at.y>b.y&&at.y<b.y+b.h)return;
    const w=250,h=60,x=side==='right'?at.x:side==='left'?at.x-w:at.x-w/2,y=side==='bottom'?at.y:side==='top'?at.y-h:at.y-h/2;cvAddCard(st,{x,y,from:b.id,side});
  }};
}
/* ---- adding and joining ---- */
const CV_ACROSS={right:'left',left:'right',top:'bottom',bottom:'top'};
function cvMiddle(st,w,h){   // a free place: beside what is chosen, else in the middle of the view
  const bd=st.bd,look=bd.look(),s=bd.size(),on=[...bd.chosen].map(i=>look.by.get(i)).filter(Boolean),c=bd.at(s.w/2,s.h/2),b=on.length===1&&on[0].type!=='group'?on[0]:null,at=b?{x:b.x,y:b.y+b.h+CV_GAP,w,h}:{x:Math.round(c.x-w/2),y:Math.round(c.y-h/2),w,h};
  const hard=look.boxes.filter(o=>o.type!=='group');for(let n=0;n<200;n++){const o=hard.find(o=>cvMeets(o,at));if(!o)break;at.y=o.y+o.h+CV_GAP/2}
  return at;
}
function cvPutNode(st,fields,{x,y,w=250,h=60,from='',side='right'}={}){
  const bd=st.bd,at=x===undefined?cvMiddle(st,w,h):{x,y},id=cvNewId(bd.doc),{type,...rest}=fields,node={id,type,...rest,x:Math.round(at.x),y:Math.round(at.y),width:w,height:h};
  let doc=cvAdd(bd.doc,[node]);if(from)doc=cvAdd(doc,[],[{id:cvNewId(doc),fromNode:from,fromSide:side,toNode:id,toSide:CV_ACROSS[side]}]);
  cvChange(st,doc);cvPick(st,[id]);bd.reveal(bd.look().by.get(id));return id;
}
function cvAddCard(st,at={}){const id=cvPutNode(st,{type:'text',text:''},at);cvWriteOn(st,id,true)}
function cvNext(st,from,side='right'){   // a new card joined from this one, on a free place to that side
  const look=st.bd.look(),b=look.by.get(from);if(!b)return;const far=80,w=250,h=60,at={x:side==='right'?b.x+b.w+far:side==='left'?b.x-w-far:b.x+b.w/2-w/2,y:side==='bottom'?b.y+b.h+far:side==='top'?b.y-h-far:b.y+b.h/2-h/2,w,h},hard=look.boxes.filter(o=>o.type!=='group');
  const flat=side==='left'||side==='right';for(let n=0;n<200;n++){const o=hard.find(o=>cvMeets(o,at));if(!o)break;if(flat)at.y=o.y+o.h+CV_GAP/2;else at.x=o.x+o.w+CV_GAP/2}
  cvAddCard(st,{x:at.x,y:at.y,from,side});
}
function cvJoin(st,from,to,fromSide,toSide){
  const bd=st.bd,look=bd.look(),a=look.by.get(from),b=look.by.get(to);cvJoinStop(st);if(!a||!b||a===b)return;
  if(look.lines.some(l=>l.from===a&&l.to===b)){notice('These two are joined already.');cvPick(st,[to]);return}
  const s=fromSide?[fromSide,toSide]:cvFacing(a,b),id=cvNewId(bd.doc);cvChange(st,cvAdd(bd.doc,[],[{id,fromNode:from,fromSide:s[0],toNode:to,toSide:s[1]}]));
  cvPick(st,[],id);cvTell(st,`${cvBoxTitle(a)} leads to ${cvBoxTitle(b)}`);
}
function cvJoinStart(st){
  const [from]=st.bd.chosen;if(!from||st.bd.chosen.size!==1)return;st.joining=from;st.bd.node.classList.add('cv-joining');cvStrip(st);cvTell(st,'Choose the card it leads to with Tab, then press Enter. Escape stops.');st.bd.focus(from);
}
function cvJoinStop(st){if(!st.joining)return;st.joining='';st.bd.hot='';st.bd.node.classList.remove('cv-joining');cvStrip(st);st.bd.soon()}
/* ---- writing in place ---- */
function cvWriteEnd(st,keep=true){if(st.writing)st.writing(keep)}
function cvWriteOn(st,id,fresh){
  const bd=st.bd,b=bd.look().by.get(id);if(!b||st.writing)return;
  if(b.type==='file')return void cvChooseFile(st,id);
  if(b.type==='link')return void cvChooseLink(st,id);
  if(b.type!=='text'&&b.type!=='group')return;
  if(bd.cam.z<.75){const s=bd.size();bd.move(s.w/2-(b.x+b.w/2),s.h/2-(b.y+Math.min(b.h,200)/2),1)}
  const phone=bd.size().w<600;if(phone&&b.type==='text')bd.move(bd.size().w/2-(b.x+b.w/2)*bd.cam.z,70-b.y*bd.cam.z);else bd.reveal(b);   // on a phone it goes to the top, clear of the keyboard
  bd.hold=id;bd.draw();const node=bd.card(id);if(!node)return void(bd.hold=null);
  const group=b.type==='group',f=el(group?'input':'textarea',undefined,'cv-write'),was=cvStr(group?b.raw.label:b.raw.text,CV_DRAFT_MAX);f.value=was;f.setAttribute('aria-label',group?'Name of this group':'Words on this card, in Markdown');f.spellcheck=true;if(!group)f.placeholder='Write something';
  let high=b.h;const grow=()=>{if(group)return;f.style.height='0';high=Math.max(b.h,Math.min(1200,(f.scrollHeight||0)+4));f.style.height='';node.style.height=high+'px'};
  cvField(st,f,node,grow,(keep,by)=>{
    bd.hold=null;bd.forget(id);const e=node.style;e.height=b.h+'px';
    if(fresh&&(!keep||!f.value.trim())){bd.doc=st.past.pop()||bd.doc;cvPick(st,[]);cvTouched(st);bd.node.focus({preventScroll:true});return}
    if(keep&&f.value!==was){cvChange(st,cvSet(bd.doc,new Map([[id,group?{label:f.value.trim()||undefined}:{text:f.value,...(high>b.h?{height:Math.round(high)}:{})}]])),fresh);if(!group)cvFitHeight(st,id)}
    if(by==='key')bd.focus(id);else bd.soon();
  });
}
function cvFitHeight(st,id){   // as high as what it says, up to a point
  const bd=st.bd;bd.draw();const n=bd.card(id),inside=n&&n.querySelector('.cv-in'),b=bd.look().by.get(id);if(!inside||!b||bd.cam.z<CV_NEAR)return;
  const need=Math.min(600,Math.ceil((inside.scrollHeight||0)+(n.offsetHeight-n.clientHeight||0)));if(need>b.h+2)cvChange(st,cvSet(bd.doc,new Map([[id,{height:need}]])),true);
}
function cvWriteLabel(st,id){
  const bd=st.bd,l=bd.look().lineBy.get(id);if(!l||st.writing)return;const p=cvPath(l),was=cvStr(l.raw.label,400),f=el('input',undefined,'cv-write cv-write-label');
  f.value=was;f.maxLength=200;f.setAttribute('aria-label','Words on this arrow');bd.reveal({x:p.mid[0]-100,y:p.mid[1]-20,w:200,h:40});bd.hold=id;bd.draw();
  const host=bd.world.querySelector('.cv-labels');f.style.left=p.mid[0]+'px';f.style.top=p.mid[1]+'px';
  cvField(st,f,host,()=>{},(keep,by)=>{bd.hold=null;f.remove();if(keep&&f.value!==was)cvChange(st,cvSet(bd.doc,null,new Map([[id,{label:f.value.trim()||undefined}]])));if(by==='key')bd.node.focus({preventScroll:true});bd.soon()},true);
}
function cvField(st,f,host,grow,done,beside){
  if(beside)host.append(f);else host.replaceChildren(f);
  let over=false;const end=(keep,by)=>{if(over)return;over=true;st.writing=null;done(keep,by)};
  st.writing=keep=>end(keep,'');
  f.addEventListener('input',grow);f.addEventListener('blur',()=>end(true,''));
  f.addEventListener('keydown',e=>{
    e.stopPropagation();if(e.isComposing)return;
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();end(true,'key');if(!st.go.disabled)st.go.click();return}
    if(e.key==='Escape'||e.key==='Tab'||e.key==='Enter'&&(f.tagName!=='TEXTAREA'||e.ctrlKey||e.metaKey)){e.preventDefault();end(true,'key')}
  });
  grow();f.focus({preventScroll:true});if(f.setSelectionRange)f.setSelectionRange(f.value.length,f.value.length);st.bd.soon();
}
/* ---- choosing a file, a link or a task ---- */
function cvChooser({title,rows,none}){   // a list to search: resolves the row's value, or null
  return new Promise(done=>{
    const d=el('dialog',undefined,'cv-chooser'),h=el('h2',title),find=el('input'),list=el('div',undefined,'cv-choices'),acts=el('div',undefined,'actions'),no=el('button','Cancel','ghost');let got=null;
    h.id='cv-chooser-title';d.setAttribute('aria-labelledby',h.id);find.type='search';find.placeholder='Search';find.setAttribute('aria-label','Search');no.type='button';no.onclick=()=>shut(d);acts.append(no);
    const draw=()=>{const q=find.value.trim().toLowerCase().split(/\s+/),hit=rows.filter(r=>q.every(w=>(r.label+' '+(r.sub||'')).toLowerCase().includes(w)));
      list.replaceChildren(...hit.slice(0,100).map(r=>{const b=el('button',undefined,'cv-choice ghost');b.type='button';b.append(el('span',r.label));if(r.sub)b.append(el('small',r.sub,'muted'));b.onclick=()=>{got=r.value;shut(d)};return b}),...(hit.length?hit.length>100?[el('p',`${hit.length-100} more: search to find them.`,'muted small-note')]:[]:[el('p',rows.length?'Nothing has that in its name.':none,'muted')]))};
    find.oninput=draw;find.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();list.querySelector('button')?.click()}else if(e.key==='ArrowDown'){e.preventDefault();list.querySelector('button')?.focus()}};
    list.onkeydown=e=>{const all=[...list.querySelectorAll('button')],i=all.indexOf(document.activeElement);if(e.key==='ArrowDown'){e.preventDefault();all[Math.min(all.length-1,i+1)]?.focus()}else if(e.key==='ArrowUp'){e.preventDefault();(i>0?all[i-1]:find).focus()}};
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{d.remove();done(got)},{once:true});
    d.append(h,find,list,acts);document.body.append(d);draw();openDialog(d);find.focus();
  });
}
async function cvChooseFile(st,id=''){
  const p=st.project,path=await cvChooser({title:id?'Another file':'Add a file',none:'This project has no files yet.',rows:Object.keys(p.manifest).filter(x=>x!==st.path).sort().map(x=>({label:x.split('/').pop(),sub:x,value:x}))});
  if(path===null||cvE!==st)return;
  if(id)cvChange(st,cvSet(st.bd.doc,new Map([[id,{file:path,subpath:undefined}]])));
  else cvPutNode(st,{type:'file',file:path},IMAGE_TYPES[fileExt(path)]?{w:300,h:220}:mdIs(path)?{w:320,h:240}:{w:260,h:60});
  st.bd.node.focus({preventScroll:true});
}
async function cvChooseLink(st,id=''){
  const raw=id&&st.bd.look().by.get(id)?.raw,url=await askText({title:id?'Change the link':'Add a link',label:'Address',value:raw?cvStr(raw.url,4000):'',placeholder:'https://',yes:id?'Change':'Add',check:v=>cvWeb(cvUrl(v))||cvHubLink(v)?'':'Enter an address that starts with https:// or http://.'});
  if(url===null||cvE!==st)return;const to=cvUrl(url);
  if(id)cvChange(st,cvSet(st.bd.doc,new Map([[id,{url:to}]])));else cvPutNode(st,{type:'link',url:to},{w:280,h:80});
  st.live();st.bd.node.focus({preventScroll:true});
}
function cvUrl(v){const s=v.trim();return /^[\w-]+(\.[\w-]+)+([/?#]|$)/.test(s)?'https://'+s:s}
async function cvChooseTask(st){
  const board=await api('board_list',{project_id:st.project.id,done:30}),rows=[...hcOpenTasks(board)].map(t=>({label:cvStr(t.title,300),sub:typeof bvStatus==='function'?bvStatus(t).text:cvStr(t.status),value:t.id}));
  const id=await cvChooser({title:'Add a task',rows,none:'No tasks in this project yet. Write them as cards, then use Make tasks.'});
  if(id===null||cvE!==st)return;cvPutNode(st,{type:'link',url:cvHubUrl('task',id)},{w:280,h:96});st.live();st.bd.node.focus({preventScroll:true});
}
function cvGroup(st){
  const bd=st.bd,look=bd.look(),on=[...cvWith(look,bd.chosen)].map(i=>look.by.get(i)).filter(Boolean),b=cvBounds(on),room=CV_PAD;
  const id=cvPutNode(st,{type:'group',label:'Group'},b?{x:b.x-room,y:b.y-room,w:b.w+2*room,h:b.h+2*room}:{w:420,h:300});cvWriteOn(st,id);
}
/* ---- deeds on what is chosen ---- */
function cvDelete(st){
  const bd=st.bd,n=bd.chosen.size,title=n===1?cvBoxTitle(bd.look().by.get([...bd.chosen][0])):'';if(!n&&!bd.line)return;
  const order=cvReading(bd.look().boxes),i=order.findIndex(b=>bd.chosen.has(b.id));
  cvChange(st,cvRemove(bd.doc,bd.chosen,new Set(bd.line?[bd.line]:[])));cvPick(st,[]);cvTell(st,n?(n===1?title:countNoun(n,'card'))+' deleted. Control Z brings it back.':'Arrow deleted');
  const next=cvReading(bd.look().boxes)[Math.max(0,i-1)];if(n&&next&&st.keyed){cvPick(st,[next.id]);bd.focus(next.id)}else bd.node.focus({preventScroll:true});
}
function cvPaint(st,colour){
  const bd=st.bd,v={color:colour||undefined};cvChange(st,cvSet(bd.doc,new Map([...bd.chosen].map(i=>[i,v])),bd.line?new Map([[bd.line,v]]):null));
}
function cvPasteIn(st,clip,at){
  const b=cvBounds(cvLook({...cvEmpty(),nodes:clip.nodes,edges:[]}).boxes);if(!b)return;
  const s=st.bd.size(),c=st.bd.at(s.w/2,s.h/2),d=at||{x:Math.round(c.x-b.x-b.w/2),y:Math.round(c.y-b.y-b.h/2)};
  let {x,y}=d;const look=st.bd.look();while(look.boxes.some(o=>o.x===b.x+x&&o.y===b.y+y)){x+=30;y+=30}
  const got=cvPaste(st.bd.doc,clip,x,y);if(cvChange(st,got.doc)){cvPick(st,got.ids);cvTell(st,countNoun(got.ids.length,'card')+' put in')}
}
function cvClip(st){const bd=st.bd;return bd.chosen.size?cvCopy(bd.doc,cvWith(bd.look(),bd.chosen)):null}
function cvDouble(st){const c=cvClip(st);if(c)cvPasteIn(st,c,{x:30,y:30})}
function cvClipboard(st,e,what){
  const at=document.activeElement;if(!st.edit||st.writing||st.list||!at||at!==st.dialog&&!st.bd.node.contains(at))return;
  if(what!=='paste'){const c=cvClip(st);if(!c)return;e.preventDefault();st.clip=c;e.clipboardData.setData('text/plain',JSON.stringify(c));if(what==='cut')cvDelete(st);else cvTell(st,countNoun(c.nodes.length,'card')+' copied');return}
  const text=e.clipboardData.getData('text/plain');if(!text.trim())return;e.preventDefault();
  if(/^\s*\{/.test(text)){try{const d=cvParse(text);if(cvLook(d).boxes.length)return void cvPasteIn(st,d)}catch(x){}}
  if(cvWeb(text)&&!/\s/.test(text.trim()))cvPutNode(st,{type:'link',url:text.trim()},{w:280,h:80});
  else{const id=cvPutNode(st,{type:'text',text:text.replace(/\r\n?/g,'\n').slice(0,20000)},{w:300,h:60});cvFitHeight(st,id)}
}
function cvNeat(st){const bd=st.bd;if(!bd.doc.nodes.length)return;if(cvChange(st,cvTidy(bd.doc)))cvTell(st,'Tidied up');bd.fit()}
/* ---- the toolbar and the strip ---- */
function cvMenu(id,label,name,items,cls=''){
  const m=moreMenu(id,label,name);m.button.className='sm ghost';if(cls)m.wrap.classList.add(cls);
  for(const [text,fn,danger] of items){const b=el('button',text,danger?'danger':'');b.type='button';b.onclick=run(fn);m.menu.append(b)}return m;
}
function cvTools(st){
  const bd=st.bd,bar=el('div',undefined,'cv-ui cv-tools');bar.setAttribute('role','toolbar');bar.setAttribute('aria-label','Canvas');const back=fn=>()=>{fn();bd.node.focus({preventScroll:true})};
  const may=op=>typeof portalMay!=='function'||portalMay(op),add=cvMenu('cv-add','Add','Add to the canvas',[['Card',()=>cvAddCard(st)],['File',()=>cvChooseFile(st)],['Link',()=>cvChooseLink(st)],...(may('board_list')?[['Task',()=>cvChooseTask(st)]]:[]),['Group',()=>cvGroup(st)]],'cv-menu-left');
  st.undo=cvButton('undo','Undo',back(()=>cvStep(st,true)));st.redo=cvButton('redo','Redo',back(()=>cvStep(st,false)));
  st.percent=el('button','100%','sm ghost cv-percent');st.percent.type='button';st.percent.title='Back to 100%';st.percent.onclick=back(()=>bd.zoom(1/bd.cam.z));
  const more=cvMenu('cv-more','More','More for this canvas',[['Tidy up',()=>cvNeat(st)],...(may('board_task_add')?[['Make tasks',()=>cvMake(st)],['Ask an agent',()=>cvAsk(st)]]:[]),['Choose all',()=>{cvPick(st,bd.look().boxes.map(b=>b.id));bd.node.focus({preventScroll:true})}],['As a list',()=>cvListOver(st)],...(typeof fileLinkUrl==='function'?[['Copy link',()=>cvCopyLink(st)]]:[]),['Show on Home',()=>cvOnHome(st)],['Keys',()=>cvKeysShow()],['Edit as text',()=>cvAsText(st)]]);
  bar.append(add.wrap,st.undo,st.redo,cvButton('less','Zoom out',back(()=>bd.zoom(1/1.25)),'sm ghost cv-wide'),st.percent,cvButton('add','Zoom in',back(()=>bd.zoom(1.25)),'sm ghost cv-wide'),cvButton('fit','Show all of it',back(()=>bd.fit())),more.wrap);
  st.strip=el('div',undefined,'cv-ui cv-strip');st.strip.setAttribute('role','toolbar');st.strip.hidden=true;st.stripFor=null;
  st.hint=el('p','Double-press anywhere to write a card, or use Add. Pull from a side of a card to join it to another.','cv-hint muted');st.hint.hidden=true;
  bd.node.append(st.hint,st.strip,bar);cvStrip(st);
}
function cvStrip(st){
  const bd=st.bd,s=st.strip;if(!s||!st.edit)return;
  const look=bd.look(),on=[...bd.chosen].map(i=>look.by.get(i)).filter(Boolean),line=bd.line&&look.lineBy.get(bd.line),b=on.length===1?on[0]:null;
  const key=st.joining?'join':line?'line '+line.id+line.flow:b?b.id+b.type:on.length?'many '+on.length+on.filter(x=>x.type==='text').length:'';
  if(key===st.stripFor)return;st.stripFor=key;s.hidden=!key;if(!key){s.replaceChildren();return}
  const press=(label,fn,cls='')=>{const n=el('button',label,'sm ghost '+cls);n.type='button';n.onclick=run(async()=>{st.keyed=false;await fn();if(!st.writing&&!document.querySelector('dialog.ask-dialog[open],dialog.cv-chooser[open]'))bd.node.focus({preventScroll:true})});return n};
  if(st.joining){s.setAttribute('aria-label','Joining');s.replaceChildren(el('span','Press the card it leads to','cv-strip-says'),press('Stop',()=>cvJoinStop(st)));return}
  const may=op=>typeof portalMay!=='function'||portalMay(op),items=[],more=[],texts=on.filter(x=>x.type==='text');
  const colour=moreMenu('cv-colour','Colour');colour.button.className='sm ghost';colour.menu.classList.add('cv-colours');
  for(const [v,name] of [['','No colour'],...CV_COLOURS.map((n,i)=>[String(i+1),n])]){const c=el('button',undefined,v?'cv-c'+v:'');c.type='button';c.append(el('i',undefined,'cv-swatch'),name);c.onclick=()=>{cvPaint(st,v);bd.node.focus({preventScroll:true})};colour.menu.append(c)}
  if(line){
    items.push(press('Words',()=>cvWriteLabel(st,line.id)),colour.wrap);const set=f=>()=>cvChange(st,cvSet(bd.doc,null,new Map([[line.id,f]])));
    more.push(['Turn it round',()=>{const f=cvTurn(line.raw),c={};for(const k of ['fromNode','toNode','fromSide','toSide'])c[k]=f[k];cvChange(st,cvSet(bd.doc,null,new Map([[line.id,c]])))}],line.flow==='both'?['Point one way',set({fromEnd:undefined,toEnd:undefined})]:['Point both ways',set({fromEnd:'arrow',toEnd:undefined})],line.flow==='none'?['With a head',set({fromEnd:undefined,toEnd:undefined})]:['Without a head',set({fromEnd:undefined,toEnd:'none'})]);
  }else{
    if(b){
      if(b.type==='file'&&bd.how.ctx.has(cvStr(b.raw.file)))items.push(press('Open',()=>bd.how.ctx.open(cvStr(b.raw.file))));
      const to=b.type==='link'&&(cvHubLink(b.raw.url)?cvHubLink(b.raw.url).hash:cvWeb(b.raw.url));
      if(to){const a=el('a','Open','button sm ghost');a.href=to[0]==='#'?location.pathname+to:to;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';items.push(a)}
      if(['text','file','link','group'].includes(b.type))items.push(press(b.type==='text'?'Edit':b.type==='group'?'Name':'Change',()=>cvWriteOn(st,b.id)));
    }else items.push(el('span',on.length+' chosen','cv-strip-says'));
    items.push(colour.wrap);if(b)items.push(press('Join',()=>cvJoinStart(st)));else items.push(press('Group',()=>cvGroup(st)));
    more.push(['Duplicate',()=>cvDouble(st)],['To the front',()=>cvChange(st,cvLift(bd.doc,bd.chosen,true))],['To the back',()=>cvChange(st,cvLift(bd.doc,bd.chosen,false))]);
    if(texts.length&&may('board_task_add'))more.push([texts.length===1?'Make a task':'Make tasks',()=>cvMake(st)]);if(may('board_task_add'))more.push(['Ask an agent about it',()=>cvAsk(st)]);
  }
  items.push(press('Delete',()=>cvDelete(st)));const m=cvMenu('cv-strip-more','More','More for what is chosen',more.map(([t,f])=>[t,async()=>{await f();if(cvE===st&&!st.writing&&!document.querySelector('dialog[open]:not(#cv-dialog)'))bd.node.focus({preventScroll:true})}]));items.push(m.wrap);
  s.setAttribute('aria-label',line?'The chosen arrow':b?'The chosen card':'The chosen cards');s.replaceChildren(...items);
}
function cvListOver(st){
  if(st.list){st.list=null;st.main.replaceChildren(st.bd.node);st.bd.draw();st.bd.node.focus({preventScroll:true});return}
  const box=el('div',undefined,'cv-listing'),row=el('div',undefined,'actions start'),back=el('button','Back to the canvas','sm'),copy=el('button','Copy as text','sm ghost');back.type=copy.type='button';
  cvWriteEnd(st);st.list=()=>box.lastChild.replaceWith(cvList(st.bd.doc,st.bd.how.ctx));back.onclick=()=>cvListOver(st);copy.onclick=run(async()=>{await navigator.clipboard.writeText(cvOutlineText(st.bd.doc));notice('The list is copied.')});row.append(back,copy);box.append(row,cvList(st.bd.doc,st.bd.how.ctx));st.main.replaceChildren(box);back.focus();
}
async function cvCopyLink(st){if(st.fresh)throw Error('Save this canvas first.');const url=fileLinkUrl();if(!url||!await copyText(url))throw Error('The link could not be copied.');notice('The link is copied.');cvTell(st,'The link is copied')}   // 1.298.0
function cvOnHome(st){if(st.fresh)throw Error('Save this canvas first.');cvHomeSet(st.project.id,st.path);notice('Home shows this canvas where its widget Canvas stands. Add widget on Home puts it there.')}
async function cvAsText(st){const f={project_id:st.project.id,path:st.path};if(st.fresh)throw Error('Save this canvas first.');if(await cvLeave()){const p=await fxLoadProject(f.project_id);await edOpen({...f,revision:p.revision,hash:p.manifest[f.path],size:p.sizes[f.path],parts:p.parts.has(f.path)},false,true)}}
function cvKeysShow(){
  const c=typeof shortcutsMac==='function'&&shortcutsMac()?'⌘':'Ctrl';
  return tell({title:'Keys on a canvas',lines:['Tab and Shift+Tab: the next card and the one before. Esc, then Tab: on to the toolbar','Enter: write on the card. Esc or '+c+'+Enter: done writing','N: a new card. Shift+Enter: a new card joined from this one','J: join this card to another. A: the arrows of this card, one after the other','Arrow keys: move the card, 1 at a time with '+c+'. With Shift: make it larger or smaller','Nothing chosen: the arrow keys move the view. Plus and minus zoom, 0 is 100%, 1 shows all of it','Space with a drag, or two fingers: move the view. Alt while dragging: no snapping',c+'+Z and '+c+'+Shift+Z: undo and redo',c+'+C, X, V, D and A: copy, cut, paste, duplicate, choose all',c+'+G: group. ] and [: to the front and to the back. Delete: delete',c+'+S: save']});
}
/* ---- the keys ---- */
function cvKey(st,e){
  const bd=st.bd,t=e.target;if(t.closest&&t.closest('.cv-ui,.cv-write'))return;
  st.keyed=true;const mod=e.ctrlKey||e.metaKey,k=e.key.length===1?e.key.toLowerCase():e.key,look=bd.look(),one=bd.chosen.size===1?look.by.get([...bd.chosen][0]):null,used=()=>{e.preventDefault();e.stopPropagation()};
  if(k==='Escape'){
    if(st.hands.busy()){used();st.hands.stop();return}
    if(st.joining){used();cvJoinStop(st);return}
    if(bd.chosen.size||bd.line){used();cvPick(st,[]);bd.node.focus({preventScroll:true});st.skip=true}return;
  }
  if(k==='Tab'&&!mod&&!e.altKey){
    const order=cvReading(look.boxes);if(!order.length||st.skip&&!e.shiftKey){st.skip=false;return}
    const from=st.joining&&bd.hot?bd.hot:one?one.id:'',i=order.findIndex(b=>b.id===from);let j=i+(e.shiftKey?-1:1);
    if(st.joining){used();j=(j+order.length)%order.length;if(order[j].id===st.joining)j=(j+(e.shiftKey?-1:1)+order.length)%order.length;bd.hot=order[j].id;bd.reveal(order[j]);bd.soon();cvTell(st,cvBoxTitle(order[j]));return}
    if(i<0&&e.shiftKey||j<0||j>=order.length){if(i>=0&&j<0){used();cvPick(st,[]);bd.node.focus({preventScroll:true})}return}   // past the last card: on to the toolbar
    used();cvPick(st,[order[j].id]);bd.focus(order[j].id);return;
  }
  st.skip=false;
  if(mod&&!e.altKey){
    const go={z:()=>cvStep(st,!e.shiftKey),y:()=>cvStep(st,false),a:()=>{cvPick(st,look.boxes.map(b=>b.id));cvTell(st,countNoun(look.boxes.length,'card')+' chosen')},d:()=>cvDouble(st),g:()=>cvGroup(st)}[k];
    if(go){used();go();return}
    if(!/^Arrow/.test(k)||!bd.chosen.size)return;
  }
  if(e.altKey)return;
  if(st.joining&&k==='Enter'){used();if(bd.hot)cvJoin(st,st.joining,bd.hot);return}
  if(/^Arrow/.test(k)&&bd.chosen.size&&!st.joining){
    used();const by=mod?1:20,dx=k==='ArrowLeft'?-by:k==='ArrowRight'?by:0,dy=k==='ArrowUp'?-by:k==='ArrowDown'?by:0,ids=e.shiftKey?bd.chosen:cvWith(look,bd.chosen),c=new Map();
    for(const id of ids){const b=look.by.get(id);if(!b)continue;const min=b.type==='group'?[120,80]:CV_MIN;c.set(id,e.shiftKey?{width:Math.max(min[0],b.w+dx),height:Math.max(min[1],b.h+dy)}:{x:b.x+dx,y:b.y+dy})}
    const now=Date.now(),join=now-(st.nudged||0)<900&&st.nudge===e.shiftKey&&st.nudgeDoc===bd.doc;st.nudged=now;st.nudge=e.shiftKey;cvChange(st,cvSet(bd.doc,c),join);st.nudgeDoc=bd.doc;const b=one&&bd.look().by.get(one.id);if(b){bd.reveal(b);cvTell(st,e.shiftKey?`${b.w} by ${b.h}`:`${b.x}, ${b.y}`)}return;
  }
  if(k===' '){used();if(!bd.space){bd.space=true;bd.node.classList.add('cv-space')}return}
  if((k==='Delete'||k==='Backspace')&&(bd.chosen.size||bd.line)){used();cvDelete(st);return}
  if(k==='Enter'){if(bd.line){used();cvWriteLabel(st,bd.line)}else if(one){used();if(e.shiftKey)cvNext(st,one.id);else cvWriteOn(st,one.id)}return}
  if(k==='n'){used();cvAddCard(st);return}
  if(k==='j'&&one){used();cvJoinStart(st);return}
  if(k==='a'){
    const at=st.arrowOf&&look.by.get(st.arrowOf)&&bd.line?st.arrowOf:one?one.id:'',l=look.lines.filter(x=>x.from.id===at||x.to.id===at);if(!l.length){if(one)cvTell(st,'No arrows on this card');return}
    used();const x=l[(l.findIndex(y=>y.id===bd.line)+1)%l.length];st.arrowOf=at;cvPick(st,[],x.id);cvTell(st,`Arrow from ${cvBoxTitle(x.from)} to ${cvBoxTitle(x.to)}`+(x.raw.label?': '+cvStr(x.raw.label,200):''));return;
  }
  if((k===']'||k==='[')&&bd.chosen.size){used();cvChange(st,cvLift(bd.doc,bd.chosen,k===']'));return}
  if(k==='?'){used();cvKeysShow();return}
  cvLookKeys(bd,e);
}
/* ---- cards become tasks on the board ---- */
function cvMake(st){
  const bd=st.bd,look=bd.look(),texts=[...(bd.chosen.size?cvWith(look,bd.chosen):look.by.keys())].filter(i=>look.by.get(i)?.type==='text'&&cvFirst(look.by.get(i).raw.text)[0]);
  if(!texts.length)throw Error('Choose one or more cards with words first.');
  if(texts.length>40)throw Error(`Choose up to 40 cards: these are ${texts.length}.`);
  const task=u=>{const l=cvHubLink(u);return l&&l.kind==='task'?l.id:''},d=el('dialog',undefined,'cv-make'),h=el('h2',texts.length===1?'Make this a task?':`Make ${texts.length} tasks?`),say=el('p',`They go on the board for ${st.project.name}, and each card becomes a link to its task that shows how it stands.`,'muted'),list=el('div',undefined,'cv-make-list'),note=el('p','','muted small-note'),acts=el('div',undefined,'actions'),no=el('button','Cancel','ghost'),go=el('button','Make tasks','primary');
  const off=new Set(),plan=()=>cvTasks(bd.doc,new Set(texts.filter(i=>!off.has(i))),task);let busy=false;const made=new Map();
  h.id='cv-make-title';d.setAttribute('aria-labelledby',h.id);no.type=go.type='button';note.setAttribute('role','status');
  const draw=()=>{
    const p=plan(),names=new Map(p.tasks.map(t=>[t.id,t.title]));go.disabled=!p.tasks.length;go.textContent=p.tasks.length===1?'Make 1 task':`Make ${p.tasks.length} tasks`;note.textContent=p.round?'Some arrows go round in a circle: one of them does not count.':'';
    for(const n of list.children){const t=p.tasks.find(x=>x.id===n.dataset.id),waits=t?[...t.after.map(i=>names.get(i)),...t.waits.map(i=>{const v=cvLives.task.get(i);return v?v.title:'a task on the board'})]:[];n.lastChild.lastChild.textContent=waits.length?'Waits for '+waits.join(', '):''}
  };
  for(const t of plan().tasks){const l=el('label',undefined,'cv-make-row'),c=el('input'),w=el('span');c.type='checkbox';c.checked=true;l.dataset.id=t.id;w.append(el('strong',t.title),el('small',cvCut(t.detail.replace(/\s+/g,' '),140),'muted'),el('small',''));c.onchange=()=>{if(c.checked)off.delete(t.id);else off.add(t.id);draw()};l.append(c,w);list.append(l)}
  no.onclick=()=>{if(!busy)shut(d)};d.addEventListener('cancel',e=>{e.preventDefault();if(!busy)shut(d)});d.addEventListener('close',()=>{d.remove();st.bd.node.focus({preventScroll:true})},{once:true});
  go.onclick=run(async()=>{
    if(busy)return;busy=true;go.disabled=no.disabled=true;const p=plan(),links=new Map(),start=Date.now()/1000-120;let bad='';
    for(const c of list.querySelectorAll('input'))c.disabled=true;
    for(const t of p.tasks){
      note.textContent=`Making ${links.size+1} of ${p.tasks.length}…`;
      const args={project_id:st.project.id,kind:'item',title:t.title,detail:[t.detail,`From the canvas ${st.path}.`].filter(Boolean).join('\n\n'),depends:[...new Set([...t.after.map(i=>made.get(i)),...t.waits].filter(Boolean))]};
      try{made.set(t.id,(await api('board_task_add',args)).id)}
      catch(e){
        let there=null;if(e.unreachable){try{const b=await api('board_list',{project_id:st.project.id,done:0}),taken=new Set(made.values());there=hcOpenTasks(b).find(x=>x.title===t.title&&(x.created||0)>=start&&!taken.has(x.id))}catch(x){}}   // the answer was lost: is it there?
        if(there)made.set(t.id,there.id);else{bad=e.unreachable?`The answer for "${t.title}" was lost. Look at the board before you make it again.`:`"${t.title}" was not made: ${e.message}`;break}
      }
      links.set(t.id,cvHubUrl('task',made.get(t.id)));
    }
    busy=false;shut(d);
    if(links.size&&cvE===st){   // a step back never brings a card back whose task is there already
      const now=cvLinked(st.bd.doc,links);st.past=st.past.map(x=>cvLinked(x,links));st.future=st.future.map(x=>cvLinked(x,links));st.bd.set(now);cvTouched(st);cvStrip(st);cvDraftKeep(st);st.live();
      if(!bad)notice(countNoun(links.size,'task')+' on the board.');
      try{await cvSave(st)}catch(e){notice('The tasks are on the board, but the canvas is not saved yet: '+e.message,true)}
    }
    if(bad)notice((links.size?countNoun(links.size,'task')+' made. ':'')+bad,true);
  });
  acts.append(no,go);d.append(h,say,list,note,acts);document.body.append(d);draw();openDialog(d);go.focus();
}
/* ---- an agent works on it: the board's own Add box, filled in ---- */
async function cvAsk(st){
  if(cvDirty(st)){if(!await askYesNo({title:'Save the canvas first?',text:'The agent reads the saved file.',yes:'Save and go on'}))return;if(!await cvSave(st)||cvE!==st)return}
  const bd=st.bd,look=bd.look(),on=[...bd.chosen].map(i=>look.by.get(i)).filter(Boolean).slice(0,20),name=st.path.split('/').pop().replace(/\.canvas$/i,'');
  if(!projects.length)await refresh();
  const settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
  boardAdd({given:{title:'Work on the canvas '+name,project:st.project.id,settings,note:'Write at the top what the agent should do. Nothing is made until you press Add.',
    detail:'\n\n---\nThe canvas is the file '+st.path+' in this project. Save your changes to that file; whoever has it open sees them come in.'+(on.length?'\nIt is about these cards:\n'+on.map(b=>`- ${b.id}: ${cvTitle(b.raw)}`).join('\n'):'')+'\n\n'+CV_RULES,
    send:sent=>api('board_task_add',sent),done:t=>{notice(t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks. What it saves shows up here by itself.')}}});
  const a=$('board-add-dialog')?.querySelector('textarea');if(a){a.focus();a.setSelectionRange?.(0,0);a.scrollTop=0}
}
addEventListener('beforeunload',e=>{const st=cvE;if(!st)return;cvWriteEnd(st);if(cvDirty(st)){cvDraftKeep(st);e.preventDefault();e.returnValue=''}});
