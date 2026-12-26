/* Quick notes (hub 1.292.0; hubstore/quick_notes.py, hubweb/note_ops.py, docs/quick-notes.md): a thought, a link or a picture kept in two seconds, before you
   know where it belongs, and sorted later. One pop-up, "Quick notes" (#notes): the form on top, your notes under it, the sorted ones in a fold. Also the
   widget of that name for Home, the lines in Jump to and in search, and on a person's own page (static/me.html, where every call is me_…).
   What must hold here:
   - What you type is kept in this browser, under your account, until it is on the hub: a closed pop-up, a reload, a lost answer lose nothing (qnDraftPut), and
     a second press after a lost answer keeps one note (once).
   - What was shared to the installed app (static/sw.js) waits on this device and leaves it only once you kept it or dropped it. Several wait in a row.
   - Sorting only fills in the box that is there for it: the board's Add, Task for a person, Add a memory, a question for the file. Nothing is made until you
     press its own button, and the note says what became of it after that. Where its files cannot go along the note stays.
   - A list asked for before a change is never drawn over it (qnState.gen, seq).
   Notes are only yours: the hub gives them to no agent and no other person. Every text is set as text. Every top-level name starts with qn or QN. */
const QN_ME=!!(document.body&&document.body.classList.contains('me-page')),QN_TEXT=8000,QN_FILE='notes/quick-notes.md',QN_SHARE_BOX='aihub-shared-notes',QN_FEW=10,QN_PAGE=50;
const qnState={dlg:null,ui:null,data:null,failed:'',seq:0,gen:0,limit:QN_PAGE,q:'',done:false,at:'own',box:null,once:'',was:null,who:'',shares:[],busy:false,doing:new Set(),mem:null,all:new Set(),wide:null,held:{},had:new Set(),coming:null,without:false};
function qnMay(op='quick_notes_list',who){return QN_ME||typeof portalMay!=='function'||(who?portalMay(op,who):portalMay(op))}
function qnCall(op,args={},signal){return signal?api((QN_ME?'me_':'')+op,args,signal):api((QN_ME?'me_':'')+op,args)}
function qnSleep(ms){return new Promise(r=>setTimeout(r,ms))}
function qnMark(){const a=new Uint8Array(12);crypto.getRandomValues(a);return [...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
function qnCut(text,most){const c=Array.from(text);return c.length>most?c.slice(0,most-1).join('').trimEnd()+'…':text}
/* The first line that has words, as a title. */
function qnFirst(n,most=80){const line=String(n.text||'').split('\n').map(x=>x.trim()).find(Boolean);return qnCut(line||(n.files&&n.files[0]?n.files[0].name:'A note'),most)}
function qnShown(){const d=qnState.dlg;return !!(d&&d.open&&!d._closing)}
function qnPress(text,cls,fn){const b=el('button',text,cls);b.type='button';b.onclick=()=>qnDo(b,fn);return b}
async function qnDo(b,fn){   // both pages: busy while it runs, one press at a time, and what goes wrong is said in the pop-up
  if(b&&b.disabled)return;
  if(b){b.disabled=true;b.setAttribute('aria-busy','true')}
  try{return await fn()}catch(e){qnTell(e.message,{bad:true})}
  finally{if(b){b.disabled=false;b.removeAttribute('aria-busy');if(b.isConnected!==false&&(!document.activeElement||document.activeElement===document.body))b.focus({preventScroll:true})}}
}
/* Say something: the portal's message, which moves into an open pop-up by itself; on a person's own page a line in the pop-up. */
function qnTell(text,{bad=false,undo=null,label='Undo'}={}){
  if(!QN_ME)return undo?notice(text,bad,{ms:10000,action:{label,run:undo}}):notice(text,bad);
  const line=qnState.ui&&qnShown()?qnState.ui.said:null;if(!line)return notice(text,bad);
  line.replaceChildren(el('span',text,bad?'qn-bad':''));line.hidden=false;
  if(undo)line.append(' ',qnPress(label,'sm',async()=>{await undo()}));
}

/* ---- what you typed, kept in this browser under your account ---- */
async function qnWho(){
  if(qnState.who)return qnState.who;
  const w=QN_ME?(typeof me!=='undefined'&&me?me:await api('me_info').catch(()=>null)):typeof portalWho==='function'?await portalWho():null;
  return qnState.who=w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'';
}
function qnDraftAt(){return 'aihub.notes.drafts|'+location.pathname.replace(/[^/]*$/,'')+'|'+encodeURIComponent(qnState.who)}
/* held: what the browser would not store (it is full, or storage is off): kept for as long as the page is open. */
function qnDrafts(){let v=null;if(qnState.who)try{v=JSON.parse(localStorage.getItem(qnDraftAt())||'{}')}catch(e){}return {...(v&&typeof v==='object'&&!Array.isArray(v)?v:{}),...qnState.held}}
function qnDraftPut(key,rec){
  const all=qnDrafts(),held=qnState.held;delete held[key];if(rec)all[key]={...rec,at:Date.now()};else delete all[key];
  const keep=Object.keys(all).sort((a,b)=>all[b].at-all[a].at).filter((k,i)=>i<20&&Date.now()-all[k].at<60*86400000);
  try{if(!qnState.who)throw Error('nobody yet');if(keep.length)localStorage.setItem(qnDraftAt(),JSON.stringify(Object.fromEntries(keep.map(k=>[k,all[k]]))));else localStorage.removeItem(qnDraftAt());qnState.held={}}catch(e){if(rec)held[key]=all[key]}
}
/* Files sent and not in a note yet wait a day at the hub: a draft older than that has lost them. */
function qnDraftFiles(d){return d&&Array.isArray(d.files)&&Date.now()-d.at<20*3600000?d.files.filter(f=>f&&typeof f.id==='string'):[]}
function qnTyped(){
  const s=qnState,ui=s.ui;if(!ui||!s.box||s.busy)return;
  const text=ui.text.value,files=s.box.kept(),was=s.was||{text:'',project:'',ids:''},same=text===was.text&&ui.project.value===was.project&&files.map(f=>f.id).join()===was.ids;
  const gone=s.note?s.note.files.map(f=>f.id).filter(id=>!files.some(f=>f.id===id)):[];   // of a note being changed: which of its files were taken out
  qnDraftPut(s.at,same&&!s.share||!text.trim()&&!files.length&&!s.share?null:{text,project:ui.project.value,files,once:s.once,...(gone.length?{gone}:{}),...(s.share?{had:[...s.had]}:{})});
}

/* ---- what was shared to the installed app (static/sw.js) ---- */
function qnShareBase(){return new URL('share-note/',location.href.split(/[?#]/)[0].replace(/[^/]*$/,'')).href}
async function qnShares(){
  try{
    if(typeof caches==='undefined'||!await caches.has(QN_SHARE_BOX))return [];
    const box=await caches.open(QN_SHARE_BOX),base=qnShareBase(),out=[];
    for(const k of await box.keys()){
      const rest=k.url.startsWith(base)?k.url.slice(base.length):'';if(!rest||rest.includes('/'))continue;
      const r=await box.match(k.url),s=r?await r.json().catch(()=>null):null;
      if(s&&s.id===rest)out.push(s);
    }
    return out.sort((a,b)=>a.at-b.at);
  }catch(e){return []}
}
async function qnShareForget(id){
  qnState.shares=qnState.shares.filter(s=>s.id!==id);
  try{const box=await caches.open(QN_SHARE_BOX),at=qnShareBase()+id;for(const k of await box.keys())if(k.url===at||k.url.startsWith(at+'/'))await box.delete(k.url)}catch(e){}
}
async function qnShareFiles(s,files){
  const out=[];
  try{const box=await caches.open(QN_SHARE_BOX);for(const f of files){const r=await box.match(qnShareBase()+s.id+'/'+f.n);if(r)out.push(new File([await r.blob()],f.name,{type:f.type||''}))}}catch(e){}
  return out;
}
/* Phones send a page as a title, a text that may hold the address, or an address alone: each thing once. */
function qnShareText(s){return qnCut(qnShareWords(s),QN_TEXT)}
function qnShareWords(s){
  const out=[];
  for(const x of [s.title,s.text,s.url].map(v=>String(v||'').trim()).filter(Boolean)){if(out.some(o=>o.includes(x)))continue;for(let i=out.length-1;i>=0;i--)if(x.includes(out[i]))out.splice(i,1);out.push(x)}
  return out.join('\n');
}
function qnShareLeft(s){
  const why={large:'larger than the 10 MB one file may have',many:'more than the 10 files a note takes',together:'more than the 25 MB the files of a note may have together',room:'more than this device had room for'};
  return [Array.from(qnShareWords(s)).length>QN_TEXT?`The text was longer than the ${QN_TEXT} characters a note takes: the rest is not here.`:'',...(s.left||[]).map(f=>`${f.name} (${rfSize(f.size)}) is not here: ${why[f.why]||why.large}.`)].filter(Boolean).join(' ');
}

/* ---- the pop-up ---- */
function qnBuild(){
  if(qnState.dlg)return qnState.ui;
  const d=el('dialog',undefined,'qn-dialog'),head=el('div',undefined,'dialog-head'),h=el('h2','Quick notes'),body=el('div',undefined,'dialog-body'),ui=qnState.ui={};
  d.id='qn-dialog';h.id='qn-title';d.setAttribute('aria-labelledby',h.id);
  head.append(h,el('p','Keep it now, sort it later. Only you see these.','muted small-note'));
  const form=ui.form=el('form',undefined,'qn-form'),text=ui.text=el('textarea'),row=el('div',undefined,'qn-form-row'),project=ui.project=el('select'),go=ui.go=el('button','Keep','primary');
  ui.from=el('div',undefined,'qn-from');ui.from.id='qn-from';ui.from.hidden=true;
  text.id='qn-text';text.rows=3;text.maxLength=QN_TEXT;text.placeholder='A thought, a link, a picture';text.setAttribute('aria-label','Note');text.setAttribute('aria-keyshortcuts','Control+Enter Meta+Enter');
  project.id='qn-project';project.setAttribute('aria-label','Project (optional)');go.id='qn-keep';go.type='submit';
  ui.files=el('div',undefined,'qn-files');ui.add=el('span',undefined,'qn-add');row.append(ui.add,project,go);form.append(ui.from,text,ui.files,row);
  form.onsubmit=e=>{e.preventDefault();qnKeep()};
  text.addEventListener('input',qnTyped);project.addEventListener('change',qnTyped);
  text.addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey&&!e.isComposing){e.preventDefault();qnKeep()}});
  rfZone(d,text,()=>qnState.box);
  ui.said=el('p','','qn-said small-note');ui.said.id='qn-said';ui.said.setAttribute('role','status');ui.said.hidden=true;
  const find=ui.find=el('input');find.type='search';find.id='qn-find';find.placeholder='Find in your notes';find.setAttribute('aria-label','Find in your notes');find.maxLength=200;find.hidden=true;let t=0;
  find.oninput=()=>{clearTimeout(t);t=setTimeout(()=>{qnState.q=find.value.trim();qnState.limit=QN_PAGE;qnLoad()},220)};
  ui.note=el('p','','muted small-note qn-note-line');ui.note.id='qn-count';ui.note.setAttribute('role','status');
  ui.list=el('ul',undefined,'qn-list');ui.list.id='qn-list';ui.list.setAttribute('aria-label','Your notes');
  ui.more=qnPress('Show more','sm ghost',()=>{qnState.limit=Math.min(200,qnState.limit+QN_PAGE);return qnLoad()});ui.more.hidden=true;
  const fold=ui.fold=el('details',undefined,'qn-sorted');ui.sum=el('summary','Sorted');ui.old=el('ul',undefined,'qn-list');ui.old.setAttribute('aria-label','Sorted notes');fold.id='qn-sorted';fold.hidden=true;
  fold.append(ui.sum,el('p','Kept for 30 days after they were sorted.','muted small-note'),ui.old);
  fold.addEventListener('toggle',()=>{if(fold.open===qnState.done)return;qnState.done=fold.open;if(fold.open)qnLoad()});
  body.append(form,ui.said,find,ui.note,ui.list,ui.more,fold);
  const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.id='qn-close';close.onclick=()=>qnClose();acts.append(close);
  d.append(head,body,acts);d.classList.add('wide');
  d.addEventListener('cancel',e=>{e.preventDefault();qnClose()});
  d.addEventListener('close',()=>{qnTyped();if(typeof routeWrite==='function')routeWrite()});
  qnState.dlg=d;document.body.append(d);return ui;
}
function qnClose(){const d=qnState.dlg;if(!d||!d.open)return;if(typeof shut==='function')shut(d);else d.close()}
/* o: {id: a note to go to, text: words to begin with, from: 'shared', 'missed' or 'lost' (static/sw.js, server.py)}. */
async function qnOpen(o={}){
  if(!qnMay())return qnTell('Quick notes are not here for you.',{bad:true});
  const s=qnState,ui=qnBuild(),fresh=!s.dlg.open;
  if(s.dlg._closing)s.dlg._closing=false;
  if(fresh){ui.find.value='';s.q='';s.limit=QN_PAGE;ui.said.hidden=true;if(typeof openDialog==='function')openDialog(s.dlg);else s.dlg.showModal();if(typeof routeWrite==='function')routeWrite();if(!o.id)ui.text.focus()}
  const list=qnLoad();
  await Promise.all([qnWho(),qnProjects()]);
  if(!s.busy){s.shares=await qnShares();const early=s.box?'':ui.text.value.trimEnd();if(fresh||o.from||!s.box||o.text)await qnNext([early,o.text].filter(Boolean).join('\n\n'))}   // early: typed while the page still asked who you are
  if(o.from==='missed')qnTell('What you shared did not arrive: the app was not ready for it. It is now, so share it once more.',{bad:true});
  if(o.from==='lost')qnTell('What you shared could not be kept on this device. Share it once more, or add it here.',{bad:true});
  await list;
  if(o.id){const n=[...ui.list.children].find(x=>x.dataset.id===o.id);if(n){n.scrollIntoView&&n.scrollIntoView({block:'nearest'});n.tabIndex=-1;n.focus({preventScroll:true})}}
}
async function qnProjects(){
  let rows=[];
  try{rows=QN_ME?(await api('list_projects')).filter(p=>!p.archived).map(p=>[p.id,p.name]):typeof bProjects==='function'?bProjects():[]}catch(e){}
  const p=qnState.ui.project,was=p.value,none=el('option','No project');none.value='';
  p.replaceChildren(none,...rows.map(([id,name])=>{const x=el('option',name);x.value=id;return x}));p.value=[...p.children].some(x=>x.value===was)?was:'';
}
/* ---- the form ---- */
/* What the form holds next: a note being changed stays; else what was shared, the oldest first; else your own words of before. */
async function qnNext(text){
  const s=qnState,share=s.shares[0];
  if(share&&text){const d=qnDrafts().own||{};qnDraftPut('own',{text:d.text&&d.text.trim()?d.text.trimEnd()+'\n\n'+text:text,project:d.project||'',files:d.files||[],once:d.once||qnMark()})}   // it comes after what was shared
  if(share)return qnForm(share.id,{share});
  await qnForm('own');
  if(text){const ui=s.ui;ui.text.value=ui.text.value.trim()?ui.text.value.trimEnd()+'\n\n'+text:text;qnTyped();ui.text.focus()}
}
async function qnForm(at,{share=null,note=null}={}){
  const s=qnState,ui=s.ui,d=qnDrafts()[at],box=rfBox({put:async(name,data)=>{const r=await qnCall('quick_note_file_put',{name_text:name,base64_data:data}),f=share&&s.box===box&&qnMissing().find(x=>x.name===name);if(f)s.had.add(f.n);return r},drop:id=>qnCall('quick_note_file_drop',{id}),changed:()=>{if(s.box===box)qnTyped()}});
  s.at=at;s.share=share;s.note=note;s.once=d&&d.once||qnMark();s.box=null;s.coming=null;s.without=false;s.had=new Set(d&&Date.now()-d.at<20*3600000?d.had||[]:[]);   // had: which files of a share are at the hub
  const base=note?{text:note.text,project:note.project,files:note.files}:share?{text:qnShareText(share),project:'',files:[]}:{text:'',project:'',files:[]},mine=d?qnDraftFiles(d):[],
    have=note?[...note.files.filter(f=>!(d&&d.gone||[]).includes(f.id)),...mine.filter(f=>!note.files.some(x=>x.id===f.id))].slice(0,RF_COUNT):mine;   // an old draft never takes a file out of its note
  ui.text.value=d?d.text:base.text;ui.project.value=[...ui.project.children].some(x=>x.value===(d||base).project)?(d||base).project:'';
  ui.add.replaceChildren(box.button);ui.files.replaceChildren(box.node);if(have.length)box.have(have);
  s.was={text:base.text,project:[...ui.project.children].some(x=>x.value===base.project)?base.project:'',ids:base.files.map(f=>f.id).join()};s.box=box;ui.go.textContent=note?'Save':'Keep';
  const from=[];
  if(share){
    const n=s.shares.length-1,left=qnShareLeft(share);
    from.push(el('span','Shared to you. Press Keep to keep it.'+(n>0?` ${n} more ${n===1?'waits':'wait'} after it.`:'')),qnPress('Drop it','sm ghost',()=>qnDrop(share)));
    if(left)from.push(el('span',left,'qn-bad qn-left'));
  }else if(note)from.push(el('span','You are changing a note.'),qnPress('Leave it as it was','sm ghost',async()=>{qnDraftPut(at,null);await qnNext();ui.text.focus()}));
  ui.from.replaceChildren(...from);ui.from.hidden=!from.length;
  if(share&&qnMissing().length)await (s.coming=qnShareFiles(share,qnMissing()).then(files=>{if(s.box===box)box.add(files)}));
}
function qnMissing(){const s=qnState;return s.share?(s.share.files||[]).filter(f=>!s.had.has(f.n)):[]}   // files of this share that are on this device only
async function qnDrop(share){await qnShareForget(share.id);qnDraftPut(share.id,null);await qnNext();qnState.ui.text.focus();qnTell('Dropped. It was not kept.')}
async function qnKeep(){
  const s=qnState,ui=s.ui,box=s.box;if(s.busy||!box)return;
  if(!ui.text.value.trim()&&!box.count()){ui.text.focus();return qnTell('Write something, or add a picture or a file.',{bad:true})}
  qnTyped();s.busy=true;ui.go.disabled=true;ui.go.setAttribute('aria-busy','true');ui.text.readOnly=true;ui.said.hidden=true;
  let kept=null,edit=s.note;const at=s.at;
  try{
    if(s.coming)await s.coming;
    for(let i=0;box.busy()&&i<1200;i++)await qnSleep(100);   // a picture still on its way goes along
    if(box.busy())throw Error('A file is still on its way. Wait a moment, or remove it.');
    const left=qnMissing();if(left.length&&!s.without){s.without=true;throw Error(`${left.map(f=>f.name).join(', ')} could not be added. Close this and open it again to try once more, or press Keep again to keep the note without ${left.length===1?'it':'them'}.`)}
    const args={text:ui.text.value,project_id:ui.project.value,files:box.ids()},was=s.was;
    if(edit){if(args.text===was.text)delete args.text;if(args.project_id===was.project)delete args.project_id;if(args.files.join()===was.ids)delete args.files}   // only what you changed: another tab may have changed the rest
    kept=await qnChange(()=>edit?qnCall('quick_note_set',{id:edit.id,...args}):qnCall('quick_note_add',{...args,once:s.once}));
    qnDraftPut(at,null);if(s.share)await qnShareForget(s.share.id);
  }catch(e){qnTell(/connection/i.test(e.message)?e.message+' Your note is still here.':e.message,{bad:true})}
  finally{s.busy=false;ui.go.disabled=false;ui.go.removeAttribute('aria-busy');ui.text.readOnly=false}
  if(!kept)return qnTyped();
  qnPut(kept);await qnNext();ui.text.focus();qnTell(edit?'Saved.':'Kept.');await qnLoad();
}
/* One line kept at once, from Jump to. When it does not reach the hub it waits in the form. */
async function qnQuick(text){
  try{const n=await qnCall('quick_note_add',{text,once:qnMark()});qnSeen();qnTell('Kept as a quick note.',{undo:()=>qnOpen({id:n.id}),label:'Open'})}
  catch(e){await qnOpen({text});qnTell(e.message,{bad:true})}
}
/* ---- reading and drawing ---- */
async function qnChange(fn){qnState.gen++;try{return await fn()}finally{qnState.gen++}}
function qnPut(n){   // what the hub answered to a change, until the next list is read
  const d=qnState.data;if(!d)return qnSeen();
  const i=d.notes.findIndex(x=>x.id===n.id),was=i>=0;d.sorted=d.sorted.filter(x=>x.id!==n.id);
  if(n.state==='open'){if(was)d.notes[i]=n;else if(!n.gone){d.notes.unshift(n);d.total++}d.notes.sort((a,b)=>(b.pinned?1:0)-(a.pinned?1:0)||b.made-a.made)}
  else{if(was){d.notes.splice(i,1);d.total--}if(n.state==='sorted'){d.sorted.unshift(n);d.sorted_total++}}
  qnDraw();qnSeen();
}
function qnSeen(){if(!QN_ME&&typeof homeRead==='function'&&typeof homeUse==='function'&&typeof currentView!=='undefined'&&currentView==='home'){const mine=homeUse().find(x=>x[0]==='notes');if(mine)homeRead(mine)}}   // the widget on Home
async function qnLoad(){
  const s=qnState,seq=++s.seq,gen=s.gen;
  if(!s.data)s.ui.note.textContent='Reading your notes…';
  try{
    const r=await qnCall('quick_notes_list',{q:s.q,limit:s.limit,done:s.done?50:0},typeof portalDeadline==='function'?portalDeadline(20000):undefined);
    if(seq!==s.seq)return;
    if(gen!==s.gen)return qnLoad();   // something changed while it was on its way
    s.data=r;s.failed='';
  }catch(e){if(seq!==s.seq)return;s.failed=e.message}
  qnDraw();
}
function qnDraw(){
  const s=qnState,ui=s.ui,d=s.data;if(!ui)return;
  const at=document.activeElement,li=at&&at.closest?at.closest('.qn-note'):null,hold=li&&ui.list.contains(li)?{id:li.dataset.id,do:at.dataset.do||'',i:[...ui.list.children].indexOf(li)}:null;
  const rows=d?d.notes:[];
  ui.find.hidden=!(d&&(d.total>QN_FEW||s.q));
  const n=d?d.found:0;
  const said=s.failed?(d?'This may be old: ':'')+s.failed+' ':!d?'':s.q?(n?`${n} ${n===1?'note':'notes'} found`:'No note has all of these words.'):n?'':d.sorted_total?'All sorted. Nothing waits here.':'Nothing kept yet. Write above, or drop a picture here.';
  ui.note.replaceChildren(said);ui.note.hidden=!said;if(s.failed)ui.note.append(qnPress('Try again','sm',()=>qnLoad()));
  ui.list.replaceChildren(...rows.map(qnRow));ui.list.hidden=!rows.length;
  ui.more.hidden=!d||rows.length>=d.found||s.limit>=200;
  ui.fold.hidden=!d||!d.sorted_total||!!s.q;ui.sum.textContent=d?`Sorted (${d.sorted_total})`:'Sorted';ui.old.replaceChildren(...(d?d.sorted:[]).map(qnOldRow));
  if(hold){   // the same button of the same note, else the note that took its place, else the box to write in
    const all=[...ui.list.children],same=all.find(x=>x.dataset.id===hold.id),to=same||all[Math.min(hold.i,all.length-1)],b=to&&([...to.querySelectorAll('button')].find(x=>x.dataset.do===(same&&hold.do||'sort'))||to.querySelector('button'));
    (b||ui.text).focus({preventScroll:true});
  }
}
/* Addresses of web pages become links, and nothing else does. */
function qnLinks(text){
  return String(text).split(/(https?:\/\/[^\s<>"]+)/).flatMap((p,i)=>{
    if(!p)return [];if(!(i%2))return [p];
    const url=p.replace(/[.,:;!?'")\]}]+$/,'');let u=null;try{u=new URL(url)}catch(e){}
    if(!u||!/^https?:$/.test(u.protocol)||!u.hostname)return [p];
    const a=el('a',url);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return p.length>url.length?[a,p.slice(url.length)]:[a];
  });
}
function qnWords(n){
  const p=el('p',undefined,'qn-words'),long=Array.from(n.text).length>500||n.text.split('\n').length>8,all=!long||qnState.all.has(n.id);
  p.append(...qnLinks(all?n.text:qnCut(n.text.split('\n').slice(0,8).join('\n'),500).replace(/…?$/,'…')));
  if(!long)return [p];
  const b=el('button',all?'Show less':'Show all','link-button');b.type='button';b.dataset.do='all';b.onclick=()=>{if(all)qnState.all.delete(n.id);else qnState.all.add(n.id);qnDraw()};return [p,b];
}
function qnTime(t){return typeof timeTag==='function'?timeTag(t,{}):typeof timeEl==='function'?timeEl(t):el('span',new Date(t*1000).toLocaleString())}
function qnRow(n){
  const li=el('li',undefined,'qn-note'+(n.pinned?' qn-pinned':'')),meta=el('p',undefined,'muted small-note qn-meta'),acts=el('div',undefined,'qn-acts'),name=qnFirst(n,60);li.dataset.id=n.id;
  if(n.text)li.append(...qnWords(n));
  if(n.files.length)li.append(qnPictures(n));
  const bits=[n.pinned?el('strong','Pinned'):null,qnTime(n.made),n.project_name?el('span',n.project_name):null,n.state==='sorted'?el('span','Sorted'):null].filter(Boolean);bits.forEach((b,i)=>{if(i)meta.append(' · ');meta.append(b)});
  if(n.became)li.append(qnBecameLine(n,n.state==='sorted'?'':'Its files could not go along, so the note is still here.'));
  const button=(text,what,fn,danger)=>{const b=qnPress(text,'sm',fn);b.dataset.do=what;if(danger)b.dataset.danger='1';return b};
  const change=button('Edit','edit',()=>qnEdit(n)),pin=button(n.pinned?'Unpin':'Pin','pin',async()=>qnPut(await qnChange(()=>qnCall('quick_note_set',{id:n.id,pinned:!n.pinned})))),gone=button('Delete','delete',()=>qnRemove(n),true);
  if(n.state==='sorted')acts.append(button('Put back','back',()=>qnBack(n)));
  else if(QN_ME){
    if(typeof window.talkNew==='function'&&$('me-talk-panel')&&!$('me-talk-panel').hidden)acts.append(button('Write to an agent','sort',()=>qnToTalk(n)));
    for(const b of [change,pin,gone]){b.classList.add('ghost');b.setAttribute('aria-label',b.textContent+': '+name);acts.append(b)}
  }else{
    const ways=qnWays(n);
    if(ways.length){const m=moreMenu('qn-sort-'+n.id,'Sort','Sort: '+name);m.button.className='sm';m.button.dataset.do='sort';for(const [text,fn] of ways){const b=el('button',text);b.type='button';b.onclick=()=>qnSort(n,li,fn);m.menu.append(b)}qnMenuSeen(m);acts.append(m.wrap)}
    const more=rowMore(acts,'qn-more-'+n.id,name,change,pin,gone);more.button.dataset.do='more';qnMenuSeen(more);
  }
  const foot=el('div',undefined,'qn-foot');foot.append(meta,acts);li.append(foot);return li;
}
function qnMenuSeen(m){const was=m.button.onclick;m.button.onclick=()=>{was();if(!m.menu.hidden&&m.menu.scrollIntoView)m.menu.scrollIntoView({block:'nearest'})}}   // the last note's menu, in a pop-up that scrolls
function qnOldRow(n){
  const li=el('li',undefined,'qn-note qn-old'),acts=el('div',undefined,'qn-acts');li.dataset.id=n.id;
  li.append(el('p',qnFirst(n,120),'qn-words'));if(n.became)li.append(qnBecameLine(n));
  if(!QN_ME){const b=qnPress('Put back','sm ghost',()=>qnBack(n));b.setAttribute('aria-label','Put back: '+qnFirst(n,60));acts.append(b);li.append(acts)}return li;
}
/* Its pictures small and its files by name, read only once the note is on the screen. */
function qnPictures(n){
  const box=el('div',undefined,'qn-pictures'),fill=()=>{if(!box.children.length)box.append(rfShown(n.files,id=>qnCall('quick_note_file',{id})))};
  if(typeof IntersectionObserver==='function'&&n.files.some(f=>f.mime)){const o=new IntersectionObserver(es=>{if(es.some(e=>e.isIntersecting)){o.disconnect();fill()}},{rootMargin:'200px'});o.observe(box)}else fill();
  return box;
}
/* ---- what a note becomes ---- */
function qnBecameLine(n,more){
  const b=n.became,p=el('p',undefined,'small-note qn-became'),words={task:'Became a task',person:'Became a task for a person',memory:'Became a memory',file:'Added to a file',proposal:'Sent for review'}[b.kind]||'Sorted';
  p.append(words+': ');
  const may=!QN_ME&&(b.ref||b.kind==='proposal');
  if(may){const go=el('button',b.name||'Open it','link-button');go.type='button';go.onclick=()=>qnDo(go,()=>qnGo(b));p.append(go)}else p.append(b.name);
  if(b.project_name)p.append(' in '+b.project_name);
  if(more)p.append('. '+more);
  return p;
}
async function qnGo(b){
  const hash={task:'#board/task/',person:'#board/person/'}[b.kind];
  if(hash){location.hash=hash+encodeURIComponent(b.ref);return}   // route.js closes this pop-up on its way
  if(b.kind==='proposal'){location.hash='#approvals';return}
  if(b.kind==='memory'){qnClose();return openSearchHit('memories',{name:b.ref,hub_wide:!b.project,project_id:b.project})}
  const p=await api('get_project',{project_id:b.project,history:false});if(!(p.manifest||{})[b.ref])throw Error('That file is no longer in the project.');
  qnClose();return openSearchHit('files',{project:b.project,revision:p.revision,path:b.ref});
}
async function qnBecame(n,kind,ref,name,project,filesWent=false){
  const keep=!filesWent&&n.files.length>0;
  try{qnPut(await qnChange(()=>qnCall('quick_note_sorted',{id:n.id,kind,ref_text:String(ref||''),name_text:String(name||''),project_id:project||'',keep})))}
  catch(e){qnTell('That worked, but the note could not be put under Sorted: '+e.message,{bad:true});return}
  if(qnShown())await qnLoad();
}
async function qnBack(n){qnPut(await qnChange(()=>qnCall('quick_note_back',{id:n.id})));qnTell('It is among your notes again.');await qnLoad()}
async function qnEdit(n){if(qnState.busy)return;await qnForm(n.id,{note:n});qnState.ui.text.focus();if(qnState.ui.form.scrollIntoView)qnState.ui.form.scrollIntoView({block:'nearest'})}
async function qnRemove(n){
  const r=await qnChange(()=>qnCall('quick_note_remove',{id:n.id}));
  qnDraftPut(n.id,null);qnPut({...n,state:'gone'});if(qnState.at===n.id)await qnNext();
  qnTell('Note deleted.',{undo:async()=>{await qnChange(()=>api(QN_ME?'me_undo_restore':'undo_restore',{id:r.undo}));qnTell('It is back.');qnSeen();if(qnState.ui)await qnLoad()}});await qnLoad();
}
function qnWays(){
  const has=(name,op)=>typeof window[name]==='function'&&portalMay(op),out=[];
  if(has('boardAdd','board_task_add'))out.push(['Give to an agent',qnToAgent]);
  if(has('pplGive','people_task_add'))out.push(['Task for a person',qnToPerson]);
  if(has('popupOpen','memory_save')&&$('memory-form'))out.push(['Keep as a memory',qnToMemory]);
  if(has('askForm','patch_files')&&typeof edAccess==='function')out.push(['Add to a project file',qnToFile]);
  return out;
}
async function qnSort(n,li,fn){   // one at a time for each note
  if(qnState.doing.has(n.id))return;
  qnState.doing.add(n.id);li.setAttribute('aria-busy','true');
  try{await fn(n)}catch(e){qnTell(e.message,{bad:true})}finally{qnState.doing.delete(n.id);li.removeAttribute('aria-busy')}
}
async function qnToAgent(n){
  const files=n.files.length?(await qnCall('quick_note_files_out',{id:n.id})).files:[],title=qnFirst(n,200);let project='';
  const settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
  boardAdd({given:{title,detail:n.text===title?'':n.text,project:n.project,files,settings,note:'From your quick note. Nothing is sent until you press Add.',
    send:sent=>{project=sent.project_id||'';return api('board_task_add',sent)},
    done:async t=>{notice(t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');await qnBecame(n,'task',t.id,t.title||title,project,true);if(typeof boardRefresh==='function'&&currentView==='board')await boardRefresh()}}});
}
async function qnToPerson(n){
  const words=qnFirst(n,200);
  await pplGive({words,more:n.text===words?'':qnCut(n.text,4000),project:n.project,made:r=>qnBecame(n,'person',r.id,r.words||words,r.project)});
}
async function qnToMemory(n){
  const name=$('memory-new-name'),body=$('memory-new-body'),scope=$('memory-new-scope');
  if((name.value.trim()||body.value.trim())&&!await askYesNo({title:'Replace what is in the memory form?',text:'It holds something you typed and did not save.',yes:'Replace it'}))return;
  if(typeof fillScopeSelects==='function')fillScopeSelects();
  name.value=qnFirst(n,60);body.value=n.text;scope.value=[...scope.options].some(o=>o.value===n.project)?n.project:'';
  popupOpen('memory-add');const d=$('popup-memory-add'),mine=qnState.mem={note:n};
  if(d)d.addEventListener('close',()=>{if(qnState.mem===mine){qnState.mem=null;if(body.value===n.text)$('memory-form').reset()}},{once:true});name.focus();
}
function qnMemorySaved(project,name){const m=qnState.mem;qnState.mem=null;if(m)qnBecame(m.note,'memory',name,name,project)}   // static/js/memories.js, once the hub has it
/* The words as they stand in a file: a line of a list in Markdown, plain lines elsewhere. */
function qnEntry(n,path){
  const day=new Date(n.made*1000),d=[day.getFullYear(),String(day.getMonth()+1).padStart(2,'0'),String(day.getDate()).padStart(2,'0')].join('-');
  return /\.(md|markdown)$/i.test(path)?`- ${d}: ${n.text.split('\n').join('\n  ')}\n`:n.text+'\n';
}
function qnAppend(text,entry,path){
  if(!text)return (/\.(md|markdown)$/i.test(path)?'# '+(path===QN_FILE?'Quick notes':path.split('/').pop().replace(/\.[^.]+$/,''))+'\n\n':'')+entry;
  const nl=/\r\n/.test(text)?'\r\n':'\n';return text+(/\n$/.test(text)?'':nl)+entry.split('\n').join(nl);
}
async function qnToFile(n){
  if(!n.text)throw Error('This note has no words to add. Its files stay with it.');
  const list=bProjects();if(!list.length)throw Error('Create a project first.');
  const v=await askForm({title:'Add to a project file',text:'The words go at the end of the file, as a new revision.'+(n.files.length?' The files stay with the note.':''),yes:'Add',fields:[
    {name:'project',label:'Project',type:'select',options:list.map(([value,label])=>({value,label})),value:list.some(p=>p[0]===n.project)?n.project:undefined,required:true},
    {name:'path',label:'File',value:QN_FILE,required:true,maxlength:300,hint:'It is made if it is not there yet.',check:x=>/^\/|(^|\/)\.\.(\/|$)|\/$|\\/.test(x.trim())?'Name a file inside the project, such as '+QN_FILE+'.':''}]});
  if(!v)return;
  const project=v.project,path=v.path.trim(),access=await edAccess(project,true);if(!access.may_edit)throw Error(access.why||'You may not save in that project.');
  const p=await api('get_project',{project_id:project,history:false}),there=Object.prototype.hasOwnProperty.call(p.manifest||{},path);let text='';
  if(there){
    const r=await api('read_file',{project_id:project,path,revision:p.revision,include_base64:false});
    if(typeof r.text!=='string'||r.text.includes(String.fromCharCode(0)))throw Error(path+' is not a text file: name another one.');
    if(r.truncated||r.size!=null&&r.size>access.edit_max)throw Error(path+' is too large to add to here: name another one.');
    text=r.text;
  }
  const entry=qnEntry(n,path);let kind='file',said='';
  if(text&&('\n'+text.replace(/\r\n/g,'\n')).includes('\n'+entry))said='It is in '+path+' already.';   // a save whose answer got lost
  else{
    const edits=[{path,content:qnAppend(text,entry,path)}],title='Add a quick note to '+path,session=edSession();
    const propose=()=>{kind='proposal';said='Sent for review. It lands when it is approved.';return api('propose_change',{project_id:project,base_revision:p.revision,title,edits,body:'From a quick note.',session})};
    if(access.review==='propose')await propose();
    else try{const r=await api('patch_files',{project_id:project,base_revision:p.revision,summary:title,edits,merge:true,session,device:'Quick notes',event_id:`quick-note-${n.id}-${p.revision}`});said=`Added to ${path}, revision ${r.revision}.`}
      catch(e){if(!/^Review:/.test(e.message))throw e;await propose()}
  }
  await qnBecame(n,kind,kind==='file'?path:'',path,project);qnTell(said);
  if(kind==='file'&&typeof edAfterSave==='function')edAfterSave({project_id:project,path});
}
function qnToTalk(n){qnClose();window.talkNew({text:n.text});if(n.files.length)notice('The words are in the box. Add the files there yourself.');const p=$('me-talk-panel');if(p&&p.scrollIntoView)p.scrollIntoView({block:'start'})}

/* ---- found by a search: asked for on its own, since the search across everything never looks at notes ---- */
async function qnFound(q){
  if(QN_ME||!qnMay()||String(q||'').trim().length<2)return [];
  try{return (await qnCall('quick_notes_list',{q:String(q).slice(0,200),limit:4})).notes}catch(e){return []}
}
async function qnJump(q){return (await qnFound(q)).map(n=>({group:'Found in quick notes',label:qnFirst(n,90),hint:'Quick note',run:()=>qnOpenAt(n)}))}
async function qnOpenAt(n){
  if(n.state==='open')return qnOpen({id:n.id});
  await qnOpen();qnState.ui.find.value=qnState.q=qnFirst(n,60).replace(/…$/,'');return qnLoad();   // a sorted one is found by its words
}
function qnSearchRows(q){   // under the results of the Projects search
  const box=el('div',undefined,'qn-search');box.hidden=true;
  qnFound(q).then(list=>{if(!list.length)return;box.append(el('h3','Your quick notes'),...list.map(n=>{const b=el('button',undefined,'file hit');b.type='button';b.append(el('strong',qnFirst(n,90)),el('span',n.project_name?' · '+n.project_name:''));b.onclick=()=>qnOpenAt(n);return b}));box.hidden=false});
  return [box];
}
/* ---- the widget on Home (hubstore/widgets.py WG_HOME; not there until somebody adds it) ---- */
if(typeof HOME_DRAW==='object')Object.assign(HOME_DRAW,{'home-notes'(c){
  const d=c.d.notes,rows=d?d.notes:[],panel=homePanel('Quick notes',()=>qnOpen(),'Open',d?d.total:0);
  panel.append(...rows.slice(0,5).map(n=>homeRow(qnFirst(n,100),[n.pinned?'Pinned':'',n.project_name,n.files.length?countNoun(n.files.length,'file'):''].filter(Boolean).join(' · '),timeEl(n.made),()=>qnOpen({id:n.id}))));
  homeSays(panel,c,['notes'],rows.length,'Nothing waits to be sorted. New, Quick note keeps a thought.');
  return panel;
}});
/* ---- addresses: #notes, and where static/sw.js sends the browser (#notes/shared, /lost) and the hub (#notes/missed) ---- */
function qnRoutes(){
  if(typeof routeHash==='function'&&!routeHash.notes){const f=routeHash;window.routeHash=function(){return qnShown()?'#notes':f.apply(this,arguments)};Object.assign(window.routeHash,f,{notes:true})}
  if(typeof routeGo==='function'&&!routeGo.notes){
    const f=routeGo;
    window.routeGo=async function(hash){
      const m=/^#notes(?:\/([a-z]+))?$/.exec(String(hash||''));if(!m)return f.apply(this,arguments);
      if(typeof routeReady!=='undefined'&&!routeReady&&typeof view==='function'&&currentView==='home')view('home');   // opened cold: Home draws behind it
      await qnOpen({from:m[1]||''});return true;
    };
    Object.assign(window.routeGo,f,{notes:true});
  }
}
/* The installed app needs the service worker before the phone's share sheet can hand it anything. A page in a browser tab does without. */
function qnWorker(){
  if(typeof navigator!=='object'||!navigator.serviceWorker||typeof navigator.serviceWorker.register!=='function')return;
  const add=()=>{Promise.resolve(navigator.serviceWorker.register('sw.js',{scope:'./'})).catch(()=>{})};
  if(typeof matchMedia==='function'&&matchMedia('(display-mode: standalone)').matches)add();
  addEventListener('appinstalled',add);
}
function qnStart(){
  qnWorker();
  if(QN_ME){
    const out=$('me-signout');if(out&&!$('me-notes-open')){const b=el('button','Quick notes','ghost');b.id='me-notes-open';b.type='button';b.setAttribute('aria-haspopup','dialog');b.onclick=()=>qnOpen();out.before(b)}
    const go=()=>{const m=/^#notes(?:\/([a-z]+))?$/.exec(location.hash);if(!m)return;try{history.replaceState(history.state,'',location.pathname+location.search)}catch(e){}qnOpen({from:m[1]||''})};
    addEventListener('hashchange',go);go();return;
  }
  qnRoutes();
  (window.jumpToExtras=window.jumpToExtras||[]).push(()=>qnMay()?[{label:'Quick notes',hint:'Notes',words:'quick note new note write down jot thought idea capture clip link picture remember inbox scratch sort later',run:()=>qnOpen()}]:[]);
  (window.jumpToLast=window.jumpToLast||[]).push((text,n)=>text.length>2&&n<4&&qnMay()?[{group:'Quick notes',label:'Keep as a note: '+qnCut(text,90),hint:'Note',run:()=>qnQuick(text)}]:[]);
}
if(typeof window!=='undefined'&&!window.qnNoStart)qnStart();
