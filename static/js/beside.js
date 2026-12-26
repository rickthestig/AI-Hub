/* Beside: two things side by side (docs/beside.md). One file, one task or one conversation is held at the right while the whole portal goes on at the left.
   What is held is the real thing, not a copy: a file in a preview box of its own (renderPreview, files.js), the one task pop-up docked there (task-panel.js
   asks bsTaskWant), or Talk's own open conversation moved there (talkHold, talk.js). So no id is on the page twice, and a reply or a message being written
   keeps the drafts it always had. What must hold here:
   - Offered from BS_FROM px on. Below that the pane steps aside and comes back with the room (bsFit).
   - A file, the editor, a canvas or a task that opens meanwhile fills the left half (class bs-left) and is not modal, so the pane beside it stays in use.
     The page under it is inert, as under any pop-up. When the pane goes, it becomes the pop-up it always was, with what was typed in it (bsTurn).
   - The left half is laid out as a window of its own width: the width rules between a tablet and a desktop count the pane out (bsRules). The pane never
     leaves the left less than BS_MAIN px, the narrowest window the desktop layout is made for.
   - The address, Back and Forward are those of the left half (route.js, routeDialogs).
   Loaded early, so that its look at a pop-up's close comes first; it wires itself up once every script is there. Every top-level name starts with bs or BS.
   Nothing here uses innerHTML. */
const BS_FROM=1180,BS_MIN=380,BS_MAIN=761,BS_SHARE=.42,BS_KEY='aihub-beside-width',BS_LAST='aihub.beside.last',BS_LOOK=30000;
const BS_LEFT=['file-dialog','file-editor','cv-dialog','board-task-dialog'];
const BS_WORDS={file:'File',task:'Task',talk:'Conversation'};
let bs=null;                       // what is held: {kind:'file',file,old} | {kind:'task',id} | {kind:'talk',id}
let bsPx=0,bsSeq=0,bsFrom=null;    // the pane's width while it shows; the newest thing asked for; what it was opened from
let bsOver=[],bsShifted=[],bsOwnSize=false,bsNode=null;   // the pop-ups in the left half, the last one on top
/* ---- pure parts (portal_tests/beside_test.js) ---- */
function bsRoom(w){return w>=BS_FROM}
function bsWidth(w,share){
  const most=Math.max(BS_MIN,Math.min(w-BS_MAIN,Math.round(w*.65))),want=Math.round(w*(share>0&&share<1?share:BS_SHARE));
  return Math.max(BS_MIN,Math.min(most,want));
}
/** A width rule as the left half needs it: its edges between a tablet and a desktop move by the pane's width. */
function bsShift(text,px){return text.replace(/\((max|min)-width:\s*([\d.]+)px\)/g,(all,side,n)=>+n>860&&+n<=1200?`(${side}-width: ${+n+px}px)`:all)}
/* ---- for other scripts ---- */
/** Something is held and shows; kind: only that kind. */
function bsHolds(kind){return !!bs&&bsPx>0&&(!kind||bs.kind===kind)}
function bsHeld(d){return !!d&&d.id==='board-task-dialog'&&bsHolds('task')}
/** task-panel.js: how a task opens while something is beside: held there, or in the left half. '' leaves it to the panel's own rule. */
function bsTaskWant(){return !bsHolds()?'':bs.kind==='task'?'docked':'modal'}
/** base.js, openDialog: true when the pop-up went into the left half. Over another pop-up it stays a pop-up. */
function bsLeftDock(d){
  if(!bsHolds()||!BS_LEFT.includes(d.id)||bsHeld(d)||bsModal().length)return false;
  d._closing=false;bsPut(d);
  if(typeof anim==='function')anim(d,[{opacity:0},{opacity:1}],{duration:180});
  return true;
}
/** The button that puts something beside. It shows only where there is room (style.css). */
function bsButton(go,name){
  const b=el('button',undefined,'sm bs-put');b.type='button';b.title='Keep it at the side while you go on here';b.setAttribute('aria-label',name||'Open beside');
  b.append(icon('beside'));b.onclick=run(go);return b;
}
/** task-panel.js: the entry in a task's buttons, or null. */
function bsTaskButton(id){
  if(!bsRoom(innerWidth)||bsHolds('task'))return null;
  const b=el('button','Open beside','sm');b.type='button';b.onclick=run(()=>bsHold({kind:'task',id}));return b;
}
/* ---- pop-ups in the left half ---- */
function bsModal(){return [...document.querySelectorAll('dialog[open]')].filter(d=>{try{return !d._closing&&d.matches(':modal')}catch(e){return false}})}
function bsPut(d){
  if(!d.open)d.show();
  bsOver=bsOver.filter(x=>x!==d);bsOver.push(d);d.classList.add('bs-left');
  bsSync();
}
function bsTake(d){
  if(!d.classList.contains('bs-left'))return;
  bsOver=bsOver.filter(x=>x!==d);d.classList.remove('bs-left');d.inert=false;d.style.zIndex='';bsSync();
}
function bsSync(){
  bsOver=bsOver.filter(d=>d.isConnected&&d.open);   // an editor is taken out of the page when the next one is made, and says nothing
  const main=$('main');if(main)main.inert=bsOver.length>0;
  bsOver.forEach((d,i)=>{d.inert=i<bsOver.length-1;d.style.zIndex=String(41+i)});
}
/** The same open pop-up the other way: into the left half, or a pop-up over everything. Not a real close: nobody else hears of it. */
function bsTurn(d,left){
  const at=d.contains(document.activeElement)?document.activeElement:null,rolled=[...d.querySelectorAll('*')].filter(n=>n.scrollTop||n.scrollLeft).map(n=>[n,n.scrollTop,n.scrollLeft]);
  d._bsTurn=(d._bsTurn||0)+1;d.close();
  if(left)bsPut(d);else{bsTake(d);d.showModal()}
  for(const [n,y,x] of rolled){n.scrollTop=y;n.scrollLeft=x}
  if(at)try{at.focus({preventScroll:true})}catch(e){}
}
let bsLater=false;   // a question or another pop-up is open over them: they turn once it is closed, so that they never cover it
function bsTurnAll(){
  if(bsLater=bsModal().some(d=>!BS_LEFT.includes(d.id)))return;
  const task=$('board-task-dialog'),docks=d=>d===task&&typeof tpWant==='function'&&tpWant(d)==='docked';
  if(bsPx){
    if(task&&task.open&&task.classList.contains('tp-docked')&&bs.kind!=='task'&&typeof tpShow==='function')tpShow(task);   // the panel beside the board: the pane stands there now
    const modal=bsModal().filter(d=>!bsHeld(d));if(modal.every(d=>BS_LEFT.includes(d.id)))for(const d of modal)bsTurn(d,true);
  }else for(const d of [...bsOver]){if(docks(d)){bsTake(d);tpShow(d)}else bsTurn(d,false)}
}
/** talk.js: the conversation in the pane is another one now. */
function bsTalkAt(id){if(bs&&bs.kind==='talk'&&bs.id!==id){bs={kind:'talk',id};bsKeep()}}
/** Going to another page of the left half closes what lies over it, but nothing with unsaved text. True when all is gone. */
function bsClear(){
  for(const d of [...bsOver].reverse()){
    if(d.id==='file-editor'){if(typeof edDirty==='function'&&edDirty())continue;if(typeof edClose==='function'){edClose(true);bsShut(d)}continue}
    if(typeof routeTyped==='function'&&routeTyped(d))continue;
    bsShut(d);
  }
  return !bsOver.length;
}
function bsShut(d){d._closing=false;if(d.open)d.close();bsTake(d)}
/* ---- the pane ---- */
function bsPane(){
  if(bsNode)return bsNode;
  const pane=el('section',undefined,'bs'),bar=el('div',undefined,'bs-bar'),head=el('div',undefined,'bs-head'),words=el('div',undefined,'bs-words'),name=el('h2'),meta=el('p','','muted small-note'),acts=el('div',undefined,'bs-acts'),body=el('div',undefined,'bs-body'),news=el('p','','bs-news small-note');
  pane.id='beside';pane.hidden=true;pane.setAttribute('role','complementary');name.id='beside-name';name.tabIndex=-1;pane.setAttribute('aria-labelledby','beside-name');body.id='beside-body';
  bar.id='beside-bar';bar.tabIndex=0;bar.setAttribute('role','separator');bar.setAttribute('aria-orientation','vertical');bar.setAttribute('aria-label','Move the line between the two halves');bar.setAttribute('aria-controls','beside');bar.title='Drag to change the width. Double-click for the usual one.';
  news.setAttribute('role','status');news.hidden=true;
  const press=(text,label,title,go)=>{const b=el('button',text,'sm ghost');b.type='button';if(label)b.setAttribute('aria-label',label);b.title=title;b.onclick=run(go);return b};
  const edit=press('Edit','','Change this file at the left',()=>bs&&bs.kind==='file'&&edOpen({...bs.file}));edit.hidden=true;
  const swap=press('Swap','Swap the two halves','This goes to the left, and what is open there comes here',()=>bsSwap());
  const shutIt=press(undefined,'Close what is beside','Close',()=>bsClose());shutIt.append(icon('x'));shutIt.classList.add('bs-x');
  words.append(name,meta);acts.append(edit,swap,shutIt);head.append(words,acts);pane.append(head,news,body);bar.hidden=true;document.body.append(bar,pane);
  bsNode={pane,bar,name,meta,edit,swap,shut:shutIt,body,news};bsBar(bar);
  return bsNode;
}
let bsShareNow=0;   // for a browser that keeps nothing
function bsShare(){let n=bsShareNow;try{n=parseFloat(localStorage.getItem(BS_KEY))||n}catch(e){}return n>0&&n<1?n:BS_SHARE}
function bsShareSet(n){bsShareNow=n;try{if(n)localStorage.setItem(BS_KEY,n.toFixed(4));else localStorage.removeItem(BS_KEY)}catch(e){}}
function bsBar(bar){
  const root=document.documentElement;let on=null,px=0;
  bar.addEventListener('pointerdown',e=>{if(e.button)return;e.preventDefault();on=e.pointerId;px=bsPx;bar.setPointerCapture(on);document.body.classList.add('bs-drag');bar.focus({preventScroll:true})});
  bar.addEventListener('pointermove',e=>{if(on===null||e.pointerId!==on)return;px=bsWidth(innerWidth,(innerWidth-e.clientX)/innerWidth);root.style.setProperty('--bs-w',px+'px')});
  const end=e=>{if(on===null||e.pointerId!==on)return;on=null;document.body.classList.remove('bs-drag');if(px!==bsPx)bsShareSet(px/innerWidth);bsLayout()};   // the page is laid out anew once, at the end
  bar.addEventListener('pointerup',end);bar.addEventListener('pointercancel',end);
  bar.addEventListener('dblclick',()=>{bsShareSet(0);bsLayout()});
  bar.addEventListener('keydown',e=>{
    const w=innerWidth,to={ArrowLeft:bsPx+w*.03,ArrowRight:bsPx-w*.03,Home:w,End:0}[e.key];if(to===undefined)return;
    e.preventDefault();bsShareSet(Math.min(.99,Math.max(.01,to/w)));bsShareSet(bsWidth(w,bsShare())/w);bsLayout();
  });
}
/* The width rules of the hub's own style sheets, moved by the pane's width while it shows, and put back after. Rules about pop-ups keep the window's. */
function bsRules(px){
  for(const [rule,text] of bsShifted)rule.media.mediaText=text;
  bsShifted=[];if(!px)return;
  for(const sheet of document.styleSheets){
    let rules;try{rules=sheet.cssRules}catch(e){continue}
    for(const r of rules){
      if(!r.media||!r.cssRules)continue;
      const text=r.media.mediaText,to=bsShift(text,px);
      if(to===text||[...r.cssRules].some(x=>/dialog|\.bs-/.test(x.selectorText||'')))continue;
      bsShifted.push([r,text]);r.media.mediaText=to;
    }
  }
}
/** Give the pane its room, or take it back. */
function bsLayout(){
  const px=bs&&bsRoom(innerWidth)?bsWidth(innerWidth,bsShare()):0,was=bsPx,root=document.documentElement,ui=bsNode;
  bsPx=px;
  if(px)root.style.setProperty('--bs-w',px+'px');else root.style.removeProperty('--bs-w');
  document.body.classList.toggle('bs-open',!!px);if(ui)ui.pane.hidden=ui.bar.hidden=!px;
  bsRules(px);bsEdge();
  if(ui&&px){
    const left=n=>Math.round((innerWidth-n)/innerWidth*100),now=left(px);
    for(const [k,v] of [['min',left(bsWidth(innerWidth,.99))],['max',left(BS_MIN)],['now',now]])ui.bar.setAttribute('aria-value'+k,String(v));
    ui.bar.setAttribute('aria-valuetext',now+'% for the left half');
  }
  if(!!px!==!!was)bsTurnAll();
  if(px!==was){
    if(typeof moveNavIndicator==='function')try{moveNavIndicator()}catch(e){}
    bsOwnSize=true;try{dispatchEvent(new Event('resize'))}finally{bsOwnSize=false}   // what measures itself by the window (widgets, a canvas) looks again
  }
}
function bsEdge(){const side=$('sidebar');if(side&&side.getBoundingClientRect)document.documentElement.style.setProperty('--bs-side',Math.round(side.getBoundingClientRect().width)+'px')}
/* ---- holding something ---- */
/** Put one thing beside: {kind:'file',file} | {kind:'task',id} | {kind:'talk',id}. False when there is no room, or it could not be opened. */
async function bsHold(what,{focus=true}={}){
  if(!bsRoom(innerWidth)){notice('The window is too narrow for two things side by side.');return false}
  const mine=++bsSeq,ui=bsPane(),at=document.activeElement;bsParked=null;
  if(!bs)bsFrom=at&&at!==document.body?at:null;
  bsRelease(what.kind);
  bs={...what};bsHead();bsLayout();bsKeep();
  try{
    if(what.kind==='file')await bsFile(mine,focus);
    else if(what.kind==='talk'){window.talkHold(ui.body,what.id);if(focus)ui.name.focus({preventScroll:true})}
    else await bsTask(mine,focus);
  }catch(e){if(mine===bsSeq)bsEnd();throw e}
  return mine===bsSeq&&!!bs;
}
function bsHead(){
  const ui=bsPane(),f=bs.kind==='file'?bs.file:null;
  ui.pane.dataset.kind=bs.kind;ui.name.textContent=f?f.path.split('/').pop():BS_WORDS[bs.kind];ui.name.title=f?f.path:'';ui.meta.textContent='';ui.edit.hidden=true;bsNews('');
}
function bsNews(text,go,label){
  const p=bsPane().news;p.replaceChildren(...(text?[text+' ']:[]));p.hidden=!text;
  if(text&&go){const b=el('button',label,'sm');b.type='button';b.onclick=run(go);p.append(b)}
}
let bsGone=null;   // a task that was let go: its pop-up opens again only once the browser has said that it closed
/** What was held lets go: its place is free for the next thing. next: the kind that comes. */
function bsRelease(next){
  const was=bs,ui=bsNode;if(!was)return;
  bs=null;
  if(was.kind==='talk'&&window.talkHold)window.talkHold(null);
  const d=$('board-task-dialog');if(d)d.classList.remove('bs-held');
  if(was.kind==='task'&&!was.shown&&typeof boardOpenSeq!=='undefined'){boardOpenSeq++;boardWanted=''}   // still being read: it does not open any more
  if(was.kind==='task'&&next!=='task'){if(d&&d.open&&d.classList.contains('tp-docked')){if(typeof tpQuiet!=='undefined')tpQuiet=true;bsGone=new Promise(y=>d.addEventListener('close',y,{once:true}));d._closing=false;d.close()}}   // what was typed is kept with the task
  if(ui){ui.body._seq=(ui.body._seq||0)+1;if(typeof pluginTabsFile==='function')pluginTabsFile(ui.body,null);ui.body.replaceChildren();ui.body.className='bs-body'}
}
function bsEnd(){bsSeq++;bsRelease();bsKeep();bsLayout()}
/** Close the pane. Nothing asks: a message or a reply being written stays with its conversation or task. */
function bsClose(){
  if(!bs)return;
  const inside=bsNode&&bsNode.pane.contains(document.activeElement)||bsHeld(document.activeElement&&document.activeElement.closest('dialog')),from=bsFrom;bsFrom=null;
  bsEnd();
  if(!inside)return;
  const top=bsOver.at(-1),to=from&&from.isConnected&&from.getClientRects().length&&!from.closest('[inert]')?from:top||$('main');
  if(to)try{to.focus({preventScroll:true})}catch(e){}
}
/* A file. Its project's list of files is read too, so that the links and pictures in a Markdown file work wherever the left half is. */
async function bsFile(mine,focus){
  const ui=bsPane(),held=bs,file=held.file,known=()=>mine===bsSeq&&bs===held;
  ui.body.className='bs-body preview-box bs-file';if(focus)ui.name.focus({preventScroll:true});
  const p=await fxLoadProject(file.project_id);if(!known())return;
  const now=p.manifest[file.path];
  if(!file.hash||!file.revision){   // from a reload: as it is now
    if(!now)throw Error(`${file.path} is not in ${p.name} any more.`);
    Object.assign(file,{revision:p.revision,hash:now,size:p.sizes[file.path],parts:p.parts.has(file.path)});
  }
  held.old=now!==file.hash;held.project=p.name;held.seen=Date.now();bsFileMeta();
  await renderPreview(ui.body,file);
}
function bsFileMeta(){
  const ui=bsPane(),held=bs,f=held.file;
  ui.meta.textContent=[held.project,f.path.includes('/')?f.path.slice(0,f.path.lastIndexOf('/')):'',fileMeta(f)].filter(Boolean).join(' · ');
  ui.edit.hidden=true;
  edAccess(f.project_id).then(a=>{if(bs===held)ui.edit.hidden=held.old||!a.may_edit||a.archived||!!edRefusal(f,a.edit_max)}).catch(()=>{});
  if(held.old)bsNews('This is an older version.',()=>bsNewest(),'Show the newest');else bsNews('');
}
/** Show the held file as it is now, at the same place in it. */
async function bsNewest(){
  if(!bs||bs.kind!=='file')return;
  const held=bs,ui=bsPane(),y=ui.body.scrollTop,p=await fxLoadProject(held.file.project_id);if(bs!==held)return;
  const hash=p.manifest[held.file.path];
  if(!hash){bsNews('It was moved, renamed or deleted since. This is how it was.');held.gone=true;return}
  const same=hash===held.file.hash;held.old=false;held.file={...held.file,revision:p.revision,hash,size:p.sizes[held.file.path],parts:p.parts.has(held.file.path)};held.seen=Date.now();
  bsFileMeta();if(same)return;
  await renderPreview(ui.body,held.file);if(bs===held)ui.body.scrollTop=y;
}
/** Is there a newer version? Said in a line with a button: what you read does not change under you. */
async function bsLook(){
  const held=bs;
  if(!bsHolds()||document.hidden||held.gone||Date.now()-(held.seen||0)<BS_LOOK)return;
  held.seen=Date.now();
  if(held.kind==='file'&&!held.old){
    const f=held.file,h=await api('file_history',{project_id:f.project_id,path:f.path,limit:1}),v=h&&h.versions&&h.versions[0];
    if(bs!==held||held.file!==f||!v||v.revision<=f.revision||v.hash===f.hash)return;
    bsNews(v.op==='delete'?`Revision ${v.revision} deleted or moved it. This is how it was.`:`Revision ${v.revision} changed it.`,v.op==='delete'?null:()=>bsNewest(),'Show it');if(v.op==='delete')held.gone=true;
  }else if(held.kind==='task'){
    const t=await api('board_task_get',{id:held.id}),sig=bsTaskSig(t);if(bs!==held||held.id!==t.id)return;
    const d=$('board-task-dialog'),first=held.sig===undefined;if(held.sig===sig)return;
    if(!first&&d&&(d.contains(document.activeElement)||typeof boardToolsOpen!=='undefined'&&boardToolsOpen))return;   // you are in it: at the next look
    held.sig=sig;if(!first)await boardOpen(held.id,{again:true});
  }
}
function bsTaskSig(t){return JSON.stringify([t.title,t.status,t.note,t.result,t.review,t.fix,t.error,t.paused,(t.events||[]).length])}
/* A task: the one task pop-up, docked in the pane. */
async function bsTask(mine,focus){
  const d=$('board-task-dialog'),id=bs.id,at=document.activeElement;
  if(d&&d.open&&!d._closing&&typeof tpTask!=='undefined'&&tpTask===id){
    bsTake(d);tpShow(d);
    if(typeof routeTask!=='undefined'){routeTask='';routeWrite()}   // the address is the left half's again
    if(bs)bs.shown=true;d.classList.add('bs-held');await boardOpen(id,{again:true});   // its buttons, without Open beside
    return;
  }
  await bsGone;const got=await boardOpen(id);
  if(mine!==bsSeq)return;
  const now=$('board-task-dialog');
  if(got===false||!now||!now.open){bsEnd();return}
  if(bs)bs.shown=true;now.classList.add('bs-held');
  if(!focus&&at&&at!==document.body&&at.isConnected&&now.contains(document.activeElement))at.focus({preventScroll:true});   // it came back by itself: you may be typing
}
/* ---- the two halves change places ---- */
function bsLeftThing(){
  const top=bsOver.at(-1);
  if(top){
    if(top.id==='file-dialog'&&dialogFile)return {what:{kind:'file',file:{...dialogFile}},d:top};
    if(top.id==='board-task-dialog'&&tpTask)return {what:{kind:'task',id:tpTask},d:top};
    return {busy:true};
  }
  if(currentView==='talk'&&!bsHolds('talk')&&typeof talkNow==='function'&&talkNow())return {what:{kind:'talk',id:talkNow()}};
  if(currentView==='detail'&&paneFile&&$('file-pane').getClientRects().length)return {what:{kind:'file',file:{...paneFile}}};
  return {};
}
async function bsSwap(){
  if(!bsHolds())return;
  const mine={...bs},left=bsLeftThing();
  if(left.busy){notice('Close the editor at the left first.');return}
  if(left.d&&left.what.kind==='file')bsShut(left.d);
  if(left.what)await bsHold(left.what);else bsEnd();
  if(mine.kind==='file')await openFileDialog(mine.file);
  else if(mine.kind==='task'){await bsGone;await boardOpen(mine.id)}
  else{bsClear();window.talkOpen(mine.id)}
}
/* ---- remembered in this tab, for a reload ---- */
function bsWho(){return typeof prefAccount==='function'?prefAccount():''}
function bsKeep(){
  try{
    if(!bs){sessionStorage.removeItem(BS_LAST);return}
    const f=bs.file,who=bsWho();if(!who)return;
    sessionStorage.setItem(BS_LAST,JSON.stringify({who,at:location.pathname,kind:bs.kind,...(f?{file:{project_id:f.project_id,path:f.path}}:{id:bs.id})}));
  }catch(e){}
}
async function bsBack(){
  let was=null;try{was=JSON.parse(sessionStorage.getItem(BS_LAST)||'null')}catch(e){}
  if(!was||bs||!bsRoom(innerWidth))return;
  if(typeof portalWho==='function')try{await portalWho()}catch(e){return}
  if(was.who!==bsWho()||was.at!==location.pathname||bs)return;
  const task=$('board-task-dialog'),named={task:/^#board\/task\//,talk:/^#talk\/./}[was.kind];
  if(named&&named.test(location.hash)||was.kind==='task'&&task&&task.open){bsKeep();return}   // the address asks for another one
  try{await bsHold(was.kind==='file'?{kind:'file',file:{...was.file}}:{kind:was.kind,id:was.id},{focus:false})}catch(e){bsEnd()}   // gone, or no longer yours: nothing stands there
}
/* The window changed. Without room the pane steps aside; what it held is kept, and comes back with the room. */
let bsParked=null;
function bsFit(){
  if(bsOwnSize)return;
  if(bs&&!bsRoom(innerWidth)&&bs.kind==='task'&&typeof boardToolsOpen!=='undefined'&&boardToolsOpen){   // its list of tools is being changed, and has no draft: it becomes a pop-up
    const d=$('board-task-dialog');bsSeq++;bs=null;d.classList.remove('bs-held');bsKeep();bsLayout();tpShow(d);return;
  }
  if(bs&&!bsRoom(innerWidth)){const was={...bs};bsEnd();bsParked=was;return}
  if(!bs&&bsParked&&bsRoom(innerWidth)){const was=bsParked;bsParked=null;bsHold(was,{focus:false}).catch(()=>{});return}
  if(bs)bsLayout();
}
/* ---- wiring ---- */
function bsFileButton(anchor,get){
  if(!anchor)return;
  const b=bsButton(async()=>{const f=get(),d=b.closest('dialog');if(!f)return;if(d&&d.open)bsShut(d);await bsHold({kind:'file',file:{...f}})},'Open this file beside');
  anchor.before(b);const sync=()=>{b.hidden=anchor.hidden};new MutationObserver(sync).observe(anchor,{attributes:true,attributeFilter:['hidden']});sync();
}
function bsStart(){
  const wrap=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  bsFileButton($('file-pane-download'),()=>paneFile);bsFileButton($('download-file'),()=>dialogFile);
  if(typeof fxh!=='undefined'&&fxh&&fxh.dl)bsFileButton(fxh.dl,()=>fxh.file);
  wrap('view',f=>function(name,...a){if(name!==currentView&&bsOver.length)bsClear();return f.call(this,name,...a)});
  wrap('boardOpen',f=>async function(id,...a){const r=await f.call(this,id,...a);if(r!==false&&bs&&bs.kind==='task'&&bs.id!==String(id)){bs={kind:'task',id:String(id),shown:true};bsKeep()}return r});
  wrap('edAfterSave',f=>async function(file,...a){if(bs&&bs.kind==='file'&&bs.file.project_id===file.project_id&&bs.file.path===file.path)bsNewest().catch(()=>{});return f.call(this,file,...a)});   // your own save shows at once
  const side=$('sidebar');
  if(side)side.addEventListener('click',e=>{   // the menu stays in use while something lies over the left half: it closes first, unless it holds unsaved text
    if(!bsOver.length||!e.target.closest||!e.target.closest('.nav,.brand,a'))return;
    const stop=typeof routeStop==='function'?routeStop():null;
    if(stop){e.preventDefault();e.stopImmediatePropagation();stop()}else bsClear();
  },true);
  if(side&&typeof ResizeObserver==='function')new ResizeObserver(()=>{if(bsPx)bsEdge()}).observe(side);
  addEventListener('resize',bsFit);
  // The browser closes only a modal pop-up on Escape. In the left half this asks the same way, so each pop-up's own answer holds.
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||e.defaultPrevented||e.isComposing||!bsHolds()||bsModal().length)return;
    const t=e.target,top=bsOver.at(-1),pane=bsNode.pane.contains(t);
    if(typeof accQueryBox==='function'&&accQueryBox(t))return;
    if(top&&!pane&&!bsHeld(t.closest&&t.closest('dialog'))){e.preventDefault();top.dispatchEvent(new Event('cancel',{cancelable:true}));return}
    if(pane&&!/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||'')){e.preventDefault();bsClose()}
  });
  setInterval(()=>{bsLook().catch(()=>{})},5000);
  (window.jumpToExtras=window.jumpToExtras||[]).push(()=>bsHolds()?[
    {label:'Go to what is beside: '+(bs.kind==='file'?bs.file.path:BS_WORDS[bs.kind]),hint:'Side by side',words:'split pane other half focus',run:()=>{if(bs)(bs.kind==='task'?$('board-task-title'):bsNode.name).focus()}},
    {label:'Swap the two halves',hint:'Side by side',words:'split beside change sides',run:run(()=>bsSwap())},
    {label:'Close what is beside',hint:'Side by side',words:'split pane',run:()=>bsClose()}]:[]);
  addEventListener('load',()=>setTimeout(()=>{bsBack().catch(()=>{})},900));
}
if(typeof document!=='undefined'&&document.addEventListener){
  // First of all listeners: a pop-up that only changes its shape was not closed.
  document.addEventListener('close',e=>{
    const d=e.target;if(!d||d.tagName!=='DIALOG')return;
    if(d._bsTurn>0){d._bsTurn--;e.stopImmediatePropagation();return}
    if(d.open)return;
    if(d.id==='board-task-dialog'&&bs&&bs.kind==='task'&&bs.shown&&bsPx&&!d.classList.contains('bs-left'))setTimeout(()=>{if(bs&&bs.kind==='task'&&!d.open)bsEnd()},0);   // its own Close or Escape
    bsTake(d);
    if(bsLater)setTimeout(()=>{if(bsLater)bsTurnAll()},0);
  },true);
  document.addEventListener('DOMContentLoaded',bsStart);
}
