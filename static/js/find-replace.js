/* Look inside a project's files, and replace what you find (hub 1.300.0; hubstore/find_files.py, docs/find-and-replace.md).
   - The filter of a project's Files (static/js/file-explorer.js) looks at names; "In the files" beside it looks for the same text inside them, in the folder you are in:
     exact text, by line, with Match case and Whole words. A press opens the file at that line (fdLine, static/js/find-names.js).
   - Replace: every place with the line as it is and as it will be, a tick for each, for a file and for all. One button says how many it changes. It asks the hub for the edits
     (text_replace_plan, refused when the project moved on), checks them (a dry run of patch_files, and check_interference), then saves once, or sends one change for review
     where the project makes yours wait. Undo is a save too, merged onto what others saved meanwhile.
   - What is left out is said: files that are no text, private or too large, those somebody locked, and the hub's own part of the start page.
   File text is untrusted: text nodes only. */
const FD_FIRST=40;   // lines of one file shown before "Show the other"
let fdIn=null;       // the panel in the open project's Files
function fdButton(text,cls,go){const b=el('button',text,cls);b.type='button';if(go)b.onclick=go;return b}
/** Called whenever the explorer of a project's Files is drawn (file-explorer.js). */
function fdFiles(){
  if(typeof portalMay==='function'&&!portalMay('text_find')||typeof fxp!=='object'||!fxp)return;
  if(!fdIn)fdFilesMake();
  const id=current&&current.id;
  if(fdIn.project!==id){fdIn.project=id;fdIn.may=null;fdShut();return}
  if(fdIn.open&&fdIn.res&&fdIn.res.revision!==current.selected_revision&&!fdIn.busy)fdLook();   // saved since: the places as they are now
}
function fdFilesMake(){
  const node=fxp.node,filter=node.querySelector('.fx-tools input'),offer=el('div',undefined,'fd-offer'),panel=el('div',undefined,'fd-panel');
  const st=fdIn={project:'',open:false,busy:false,case:false,whole:false,replace:false,off:new Map(),res:null,may:null,seq:0,filter,offer,panel,open_:new Set()};
  offer.hidden=panel.hidden=true;
  const look=fdButton('In the files','sm',()=>{fdOpenIn();panel.focus({preventScroll:true})});look.id='fd-in-files';st.look=look;st.offerSaid=el('span','','muted small-note');offer.append(look,st.offerSaid);
  const top=el('div',undefined,'fd-top'),flip=(key,label,title)=>{const b=fdButton(label,'chip',()=>{st[key]=!st[key];b.setAttribute('aria-pressed',String(st[key]));fdLook()});b.setAttribute('aria-pressed','false');b.title=title;return b};
  st.turn=fdButton('Replace','sm',()=>{st.replace=!st.replace;fdShow();fdNew();if(st.replace)st.with.focus()});st.turn.id='fd-replace';st.turn.setAttribute('aria-controls','fd-with-row');
  const back=fdButton('Back to names','sm ghost',()=>{fdShut();filter.focus()});back.id='fd-back';
  top.append(flip('case','Match case','Upper and lower case count'),flip('whole','Whole words','Not inside a longer word'),st.turn,back);
  const row=el('form',undefined,'fd-with');row.id='fd-with-row';st.row=row;st.with=el('input');st.with.type='text';st.with.id='fd-with';st.with.maxLength=2000;st.with.autocomplete='off';st.with.spellcheck=false;
  st.with.placeholder='Replace with (empty takes it out)';st.with.setAttribute('aria-label','Replace with');st.go=fdButton('Replace','primary');st.go.type='submit';st.go.id='fd-go';row.append(st.with,st.go);
  let timer=0;st.with.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(fdNew,80)});
  row.onsubmit=busyHandler(st.go,fdSave);
  st.said=el('p','','small-note fd-said');st.said.setAttribute('role','status');st.done=el('div',undefined,'fd-done');st.done.hidden=true;st.list=el('div',undefined,'fd-list');
  panel.append(top,row,st.done,st.said,st.list);panel.tabIndex=st.done.tabIndex=-1;panel.setAttribute('role','region');panel.setAttribute('aria-label','In the files');
  panel.addEventListener('keydown',e=>{if(e.key==='Escape'&&!st.busy){e.preventDefault();e.stopPropagation();fdShut();filter.focus()}});
  node.querySelector('.fx-bar').after(offer,panel);
  let wait=0;
  filter.addEventListener('input',()=>{fdOffer();if(!st.open)return;clearTimeout(wait);if(!filter.value.trim())return fdShut();wait=setTimeout(fdLook,350)});
  filter.addEventListener('keydown',e=>{if(e.key==='Enter'&&filter.value.trim().length>1){e.preventDefault();fdOpenIn()}else if(e.key==='Escape')setTimeout(fdSync,0)});
  new MutationObserver(fdSync).observe(node.querySelector('.fx-crumbs'),{childList:true});   // another folder empties the filter
}
function fdSync(){if(!fdIn)return;if(!fdIn.filter.value)fdShut();fdOffer()}
function fdDir(){return fxp&&fxp.state.tree?fxp.state.dir:''}
function fdOffer(){
  const st=fdIn,q=st.filter.value;st.offer.hidden=st.open||q.trim().length<2;
  st.offerSaid.textContent=`Look for the text “${fdShort(q.trim(),40)}” inside the files${fdDir()?' of this folder':''}.`;
}
function fdShort(s,n){const a=[...String(s)];return a.length>n?a.slice(0,n-1).join('')+'…':a.join('')}
function fdShut(){
  const st=fdIn;if(!st)return;
  st.seq++;st.open=false;st.res=null;st.replace=false;st.off.clear();st.open_.clear();st.panel.hidden=true;st.done.hidden=true;st.with.value='';fxp.node.classList.remove('fd-open');st.list.replaceChildren();fdOffer();
}
function fdOpenIn(){
  const st=fdIn;st.open=true;st.panel.hidden=false;st.offer.hidden=true;st.done.hidden=true;fxp.node.classList.add('fd-open');fdShow();return fdLook();
}
async function fdLook(){
  const st=fdIn,q=st.filter.value,mine=++st.seq,id=current&&current.id;if(!id||!st.open)return;
  if(!q.trim())return fdShut();
  if(!st.res)st.list.replaceChildren(...skelRows(3,'skel-row slim'));st.said.textContent='Looking through the files…';st.said.classList.remove('warn-text');st.go.disabled=true;
  let r,may=st.may;
  try{
    [r,may]=await Promise.all([api('text_find',{project_id:id,text:q,case:st.case,whole:st.whole,folder:fdDir(),revision:current.selected_revision===current.revision?0:current.selected_revision}),
      may||(typeof edAccess==='function'?edAccess(id).catch(()=>null):null)]);
  }catch(e){
    if(mine!==st.seq)return;
    st.res=null;st.list.replaceChildren();st.said.textContent=e.message;st.said.classList.add('warn-text');fdShow();return;
  }
  if(mine!==st.seq||!current||current.id!==id)return;   // typed on, or another project
  st.res=r;st.q=q;st.may=may;st.off.clear();fdDrawFiles();fdShow();
  if(r.revision===r.latest&&r.latest>current.revision)await projectReload(id);   // saved since this page read the project: the lines go with the files as they are now
}
function fdCanReplace(){const st=fdIn,r=st.res;return !!r&&!r.full&&r.revision===r.latest&&!!st.may&&st.may.may_edit&&!st.may.archived&&r.places>0}
function fdSkipped(r){
  const n=r.skipped,out=[];
  if(n.binary)out.push(countNoun(n.binary,'file that is no text','files that are no text'));if(n.private)out.push(countNoun(n.private,'private file'));if(n.large)out.push(countNoun(n.large,'file that is too large','files that are too large'));
  return out.length?` Not looked at: ${out.join(', ')}.`:'';
}
function fdShow(){   // what the panel says and offers, without drawing the places again
  const st=fdIn,r=st.res,can=fdCanReplace(),on=st.replace&&can;
  st.turn.hidden=!can&&!(st.replace&&!r);st.turn.setAttribute('aria-expanded',String(on));st.row.hidden=!on;st.panel.classList.toggle('fd-replacing',on);
  if(!r)return;
  const n=r.files.length,where=fdDir()?' in this folder':'';let said=n?`${countNoun(r.places,'place')} in ${countNoun(n,'file')}${where}.`:`Nothing${where} has exactly this text.`;
  if(r.full==='many')said=`Too many places to list: these are the first ${r.places.toLocaleString()}. Type more of the text, or open a folder first.`;
  if(r.full==='time')said+=` Time was up after ${r.looked.toLocaleString()} of ${r.of.toLocaleString()} files. Open a folder first to see the rest.`;
  said+=fdSkipped(r);
  if(r.revision!==r.latest)said+=' This is an older revision, so nothing can be replaced here.';
  st.said.textContent=said;st.said.title=Object.values(r.skipped_names).flat().join('\n');
  fdCount();
}
function fdPlaces(f){   // the numbers of the places of a file that can be replaced
  const out=[];if(!f.locked)for(const l of f.lines)if(!l.hub)for(let i=0;i<(l.parts.length-1)/2;i++)out.push(l.n+i);
  return out;
}
function fdTicked(f,n){return !(fdIn.off.get(f.path)||new Set()).has(n)}
function fdTick(f,ns,on){let s=fdIn.off.get(f.path);if(!s)fdIn.off.set(f.path,s=new Set());for(const n of ns)on?s.delete(n):s.add(n)}
function fdCount(){
  const st=fdIn,r=st.res;if(!r)return;
  let places=0,files=0;for(const f of r.files){const n=fdPlaces(f).filter(x=>fdTicked(f,x)).length;places+=n;files+=n?1:0}
  const send=st.may&&st.may.review==='propose',take=!st.with.value;
  st.go.textContent=!places?'Nothing is ticked':send?`Send ${countNoun(places,'place')} for review`:`${take?'Take out':'Replace'} ${countNoun(places,'place')} in ${countNoun(files,'file')}`;
  st.go.disabled=!places||st.with.value===st.q;
  const box=(b,all,on)=>{if(!b)return;b.checked=on>0&&on===all;b.indeterminate=on>0&&on<all;b.disabled=!all};
  let all=0;for(const f of r.files){const ns=fdPlaces(f);all+=ns.length;box(f._tick,ns.length,ns.filter(x=>fdTicked(f,x)).length)}
  box(st.all,all,places);
}
function fdCheckbox(label,go){const b=el('input');b.type='checkbox';b.checked=true;b.className='fd-tick';b.setAttribute('aria-label',label);b.onchange=()=>{go(b.checked);fdNew()};return b}
function fdDrawFiles(){
  const st=fdIn,r=st.res,out=[];st.all=null;
  if(r.files.length>1){const l=el('label',undefined,'fd-all');st.all=fdCheckbox('All places',on=>{for(const f of r.files)fdTick(f,fdPlaces(f),on);fdTicks()});l.append(st.all,el('span','All places'));out.push(l)}
  for(const f of r.files){
    const box=el('section',undefined,'fd-file'),head=el('div',undefined,'fd-head'),name=fdButton(f.path,'link-button fd-name',run(()=>fdHere(f.path,f.lines[0].line))),rows=el('div',undefined,'fd-lines');
    f._tick=fdCheckbox('All places in '+f.path,on=>{fdTick(f,fdPlaces(f),on);fdTicks()});f._ticks=[];f._news=[];
    head.append(f._tick,name,el('span',countNoun(f.places,'place')+(f.locked?` · locked by ${f.locked}, left out of a replacement`:''),'muted small-note'));
    const draw=ls=>rows.append(...ls.map(l=>fdRow(f,l)));
    draw(f.lines.slice(0,st.open_.has(f.path)?undefined:FD_FIRST));box.append(head,rows);
    if(f.lines.length>FD_FIRST&&!st.open_.has(f.path)){const more=fdButton(`Show the other ${countNoun(f.lines.length-FD_FIRST,'line')}`,'sm ghost',()=>{st.open_.add(f.path);more.remove();draw(f.lines.slice(FD_FIRST));fdTicks();fdNew()});box.append(more)}
    out.push(box);
  }
  st.list.replaceChildren(...out);fdNew();
}
function fdRow(f,l){
  const row=el('div',undefined,'fd-row'),n=(l.parts.length-1)/2,ticks=el('span',undefined,'fd-ticks'),b=fdButton(undefined,'fd-line',run(()=>fdHere(f.path,l.line))),was=el('span',undefined,'fd-was');
  if(!f.locked&&!l.hub)for(let i=0;i<n;i++){const t=fdCheckbox(n>1?`Place ${i+1} of ${n} in line ${l.line} of ${f.path}`:`Line ${l.line} of ${f.path}`,on=>fdTick(f,[l.n+i],on));f._ticks.push([l.n+i,t]);t.checked=fdTicked(f,l.n+i);ticks.append(t)}
  l.parts.forEach((p,i)=>was.append(i%2?el('mark',p,'hl'+(f.locked||l.hub?' fd-stays':'')):p));
  b.append(el('span',String(l.line),'fd-n'),was);b.title='Open the file at this line';row.append(ticks,b);
  if(l.hub)row.append(el('span','The hub writes this part itself, so it is left out of a replacement.','muted small-note fd-hub'));
  else if(!f.locked){const now=el('span',undefined,'fd-now');b.append(now);f._news.push([l,now,[...was.children]])}
  return row;
}
function fdTicks(){for(const f of fdIn.res.files)for(const [n,t] of f._ticks)t.checked=fdTicked(f,n)}
function fdNew(){   // the lines as they will be, for what is typed and ticked now
  const st=fdIn;if(!st.res)return;
  const text=st.with.value;
  if(st.replace)for(const f of st.res.files)for(const [l,now,marks] of f._news){
    marks.forEach((m,i)=>m.classList.toggle('fd-stays',!fdTicked(f,l.n+i)));   // 1.307.0: only what goes is struck through
    let any=false;const out=l.parts.map((p,i)=>{if(i%2===0)return p;if(!fdTicked(f,l.n+(i-1)/2))return p;any=true;return text?el('ins',text):''});
    now.hidden=!any;now.replaceChildren(...(any?[el('span','Then: ','sr-only'),...out]:[]));
  }
  fdCount();
}
/** Open a file of the open project at a line: in the pane beside the list where there is one, else large. */
async function fdHere(path,line){
  const st=fdIn,find=st.q,id=current.id,row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===path),narrow=narrowFiles(),mine=st.here=(st.here||0)+1;
  await selectFile(path,row);if(st.here!==mine)return;   // another line was pressed meanwhile
  fdLine($(narrow?'file-dialog-body':'file-pane-body'),{id,path},line,find,narrow);
}
function fdId(name){const a=new Uint8Array(8);crypto.getRandomValues(a);return name+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
async function fdPut(op,args){   // an answer that was lost is asked for once more: the event id makes sure that nothing is saved twice
  try{return await api(op,args)}catch(e){if(!e||!e.unreachable||op!=='patch_files')throw e;await new Promise(y=>setTimeout(y,1500));return api(op,args)}
}
async function fdSave(){
  const st=fdIn,r=st.res,to=st.with.value,id=current.id,q=st.q,mine=st.seq;if(!fdCanReplace()||to===q)return;
  const say=(t,bad)=>{st.said.textContent=t;st.said.classList.toggle('warn-text',!!bad)},still=()=>st.seq===mine&&st.open&&current&&current.id===id;
  if(!to&&!await askYesNo({title:'Take this text out?',text:`The box for the new text is empty, so “${fdShort(q,60)}” goes from every place with a tick, and nothing takes its place.`,yes:'Take it out',danger:true}))return;
  const picks={};for(const f of r.files){const all=fdPlaces(f),on=all.filter(n=>fdTicked(f,n));if(on.length)picks[f.path]=on.length===f.places?null:on}
  st.busy=true;st.filter.disabled=st.with.disabled=true;say('Checking…');
  try{
    const plan=await api('text_replace_plan',{project_id:id,revision:r.revision,text:q,new_text:to,case:st.case,whole:st.whole,picks});
    if(!still())return;
    if(plan.left.length){await fdLook();if(st.res)say(`Nothing is saved: ${plan.left[0].path} was locked by ${plan.left[0].by||'somebody'} meanwhile. These are the places now.`,true);return}
    if(!plan.edits.length){say('Nothing would change.');return}
    const session=fdId('portal-replace-'),base={project_id:id,base_revision:plan.base_revision,edits:plan.edits,session},title=fdTitle(q,to,plan.files);
    const access=typeof edAccess==='function'?await edAccess(id,true):{review:'save'};
    const [,ci]=await Promise.all([api('patch_files',{...base,summary:title,dry_run:true}),api('check_interference',{...base,agent:'portal'}).catch(()=>null)]);
    if(!still())return;
    if(ci&&ci.verdict==='conflict'&&!await askYesNo({title:'Somebody is at work on these files',text:(ci.reasons||[]).slice(0,4).join('\n'),yes:'Replace anyway'})){say('Nothing is saved.');return}
    if(!still())return;
    say('Saving…');
    if(access.review==='propose'){
      await fdPut('propose_change',{project_id:id,base_revision:base.base_revision,title,edits:plan.edits,body:'Found and replaced in the portal.',session});
      fdFinished(`Sent for review: ${countNoun(plan.places,'place')} in ${countNoun(plan.files,'file')}. It lands when an owner or a maintainer approves it in Approvals.`,null);return;
    }
    const got=await fdPut('patch_files',{...base,summary:title,merge:false,device:'Portal',event_id:fdId('portal-replace-')}),words=`${to?'Replaced':'Took out'} ${countNoun(plan.places,'place')} in ${countNoun(plan.files,'file')}, revision ${got.revision}.`;
    const undo=fdUndo(id,got.revision,plan,title);
    fdFinished(words,undo);notice(words+(edWarned(got)?' '+edWarned(got):''),false,{ms:typeof UNDO_MS==='number'?UNDO_MS:10000,action:{label:'Undo',run:undo}});
    await fdSaved(id);if(typeof edDeployNote==='function')edDeployNote(id,got.revision);
  }catch(e){
    if(!still()){notice(e.message,true);return}
    if(e.unreachable){fdStale();say('The hub did not answer, so this may be saved or not. Look again before you press Replace once more.',true)}
    else if(/moved on|read the files again/i.test(e.message)){fdStale();say('Nothing is saved: somebody saved this project meanwhile.',true)}else say('Not saved. '+e.message,true);
  }finally{st.busy=false;st.filter.disabled=st.with.disabled=false}
}
function fdStale(){const st=fdIn,b=fdButton('Look again','sm');b.onclick=busyHandler(b,async()=>{st.done.hidden=true;await projectReload(st.project);await fdLook()});st.row.hidden=st.turn.hidden=true;st.done.hidden=false;st.done.replaceChildren(b)}
function fdTitle(q,to,files){return to?`Replace "${fdShort(q,60)}" with "${fdShort(to,60)}" in ${countNoun(files,'file')}`:`Take out "${fdShort(q,60)}" in ${countNoun(files,'file')}`}
function fdFinished(words,undo){
  const st=fdIn;st.replace=false;st.with.value='';st.done.hidden=false;st.done.replaceChildren(el('span',words));
  if(undo){const b=fdButton('Undo','sm');b.onclick=busyHandler(b,async()=>{await undo();b.remove()});st.done.append(b)}
  fdShow();st.done.focus({preventScroll:true});
}
function fdUndo(id,rev,plan,title){   // once, whichever Undo is pressed
  let going=null;
  return ()=>going||(going=(async()=>{
    try{
      const r=await fdPut('patch_files',{project_id:id,base_revision:rev,summary:'Undo: '+title,edits:plan.back,merge:true,device:'Portal',event_id:fdId('portal-replace-')});
      notice(`Undone, revision ${r.revision}.`);if(fdIn){fdIn.done.hidden=true}
      await fdSaved(id);
    }catch(e){going=null;throw Error('Not undone. '+e.message)}
  })());
}
async function fdSaved(id){   // the project at its new revision; the places are looked for again when the explorer is drawn (fdFiles)
  if(typeof edAccessCache!=='undefined')edAccessCache.delete(id);
  const st=fdIn;st.busy=false;if(!current||current.id!==id)return;
  if(currentView==='detail')await projectReload(id);
  if(st.open&&current&&current.id===id&&(!st.res||st.res.revision!==current.revision))await fdLook();
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>typeof portalMay==='function'&&!portalMay('text_find')?[]:[{label:'Find and replace in a project\'s files',hint:'Files',words:'find and replace in files search text inside files grep rename everywhere substitute',run:run(async()=>{
  if(!current||currentView!=='detail'){view('projects');notice('Open a project first. Then Files, type in its filter, and press In the files.');return}
  showPane('files');if(fxp&&fxp._modes)fxp._modes._set('explorer',false);if(fdIn)fdIn.filter.focus();
})}]);
