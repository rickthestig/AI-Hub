/* Code editor (hub 1.133.0, docs/file-editor.md): change a project's text files in the portal, with a diff before anything is saved.
   - Edit sits next to Download wherever a file is previewed: a project's Files tab, the file dialog and the Projects page's file explorer.
     New file in the explorers opens an empty one. The buttons show only where file_edit_access (hubstore/file_edit.py) says the person may
     save; a person who may not save (a viewer, a read-only key) never gets them, and the editor opens read-only if access changed meanwhile.
   - Editing: a plain <textarea> over the same text highlighted by static/js/highlight.js (synInto), with line numbers; no library. Tab and
     Shift+Tab indent with the file's own indentation (Esc, then Tab, moves focus on), Enter keeps the line's indentation, Ctrl or Cmd+S reviews.
     Line endings are kept: a file saved with CRLF stays CRLF. Only UTF-8 text files up to edit_max (1 MiB), not stored in parts.
   - Review: a dry run of patch_files (merge=true on the revision the file was opened at) gives the exact diff against the latest revision,
     and check_interference names other people's locks, open intents and saves since then. Someone else's lock warns (locks: warn) or blocks
     the save here (locks: enforce, for everyone but the owner). Edits that no longer merge are not saved: copy your text and open the latest.
   - Save: patch_files with merge=true, a session of its own and an event id, so the hub's own rules apply as for any save (guard, roles,
     secret checks, checks before going live, audit, deploys). Where the project's change review makes the person's changes wait, the button
     says Send for review and it goes through propose_change instead. While you have changes the file is locked for you (when the hub uses
     locks), renewed while you work and released when you save or close.
   Since 1.304.0 static/js/editor-tools.js adds find and replace, wrap, the Markdown preview and pictures, drafts, and choosing between two changes of the same lines.
   File text is untrusted: it only ever goes into text nodes and the textarea's value. */
/* ---- Editor text helpers (pure; tested by portal_tests/file_editor_test.js) ---- */
const ED_HIGHLIGHT_MAX=100000,ED_LOCK_MINUTES=30,ED_RENEW_MS=10*60*1000,ED_ACCESS_MS=60000,ED_SUMMARY_MAX=300;
function edEol(text){
  let crlf=0,lf=0,cr=0;
  for(let i=0;i<text.length;i++){
    const ch=text.charCodeAt(i);
    if(ch===13){if(text.charCodeAt(i+1)===10){crlf++;i++}else cr++}
    else if(ch===10)lf++;
  }
  return{eol:crlf>lf?'\r\n':'\n',crlf,lf,cr,mixed:(crlf>0&&lf>0)||cr>0};
}
function edToEditor(text){return text.replace(/\r\n?/g,'\n')}
function edFromEditor(text,eol){const t=edToEditor(text);return eol==='\n'?t:t.replace(/\n/g,eol)}
function edDefaultIndent(name){
  const base=String(name).split('/').pop().toLowerCase();
  if(base==='makefile'||/\.(go|mk)$/.test(base))return'\t';
  return /\.(py|pyw|pyi|rs|java|kt|cs|php|swift|c|h|cpp|hpp|cc|ps1|psm1|rb)$/.test(base)?'    ':'  ';
}
/** The file's indentation unit: a tab, or the most common step between indented lines (2, 3, 4 or 8 spaces). */
function edIndent(text,name=''){
  let tabs=0,spaces=0,prev=0;const steps=new Map();
  const lines=text.split('\n',20000);
  for(const line of lines){
    const m=/^([ \t]*)(\S?)/.exec(line);
    if(!m[2])continue;   // blank lines say nothing about indentation
    const lead=m[1];
    if(lead.startsWith('\t')){tabs++;prev=0;continue}
    if(lead.includes('\t'))continue;
    if(lead.length)spaces++;
    const d=lead.length-prev;prev=lead.length;
    if(d>0)steps.set(d,(steps.get(d)||0)+1);
  }
  if(tabs>spaces)return'\t';
  let best=0,count=0;
  for(const [d,n] of steps)if(n>count||(n===count&&d<best)){best=d;count=n}
  return [2,3,4,8].includes(best)?' '.repeat(best):edDefaultIndent(name);
}
/** Tab (shift false) or Shift+Tab (shift true) on value with the selection start..end, as a replacement:
    {from, to, text, start, end}: put text in place of value[from..to], then select start..end. */
function edTab(value,start,end,unit,shift){
  if(start===end&&!shift)return{from:start,to:end,text:unit,start:start+unit.length,end:start+unit.length};
  const ls=value.lastIndexOf('\n',start-1)+1;
  const last=end>start&&value[end-1]==='\n'?end-1:end,nl=value.indexOf('\n',last),le=nl<0?value.length:nl;
  const lines=value.slice(ls,le).split('\n'),width=unit==='\t'?4:unit.length;
  let first=0,total=0;
  const out=lines.map((line,i)=>{
    if(!shift){
      if(!line.length&&lines.length>1)return line;
      if(i===0)first=unit.length;total+=unit.length;return unit+line;
    }
    const cut=line.startsWith('\t')?1:Math.min(/^ */.exec(line)[0].length,width);
    if(i===0)first=-cut;total-=cut;return line.slice(cut);
  });
  const s=start===ls&&start!==end?ls:Math.max(ls,start+first);
  const e=start===end?s:Math.max(s,end+total);
  return{from:ls,to:le,text:out.join('\n'),start:s,end:e};
}
/** Enter: a new line with the current line's indentation. */
function edEnter(value,start,end){
  const ls=value.lastIndexOf('\n',start-1)+1,ind=/^[ \t]*/.exec(value.slice(ls,start))[0],text='\n'+ind;
  return{from:start,to:end,text,start:start+text.length,end:start+text.length};
}
function edApply(value,r){return value.slice(0,r.from)+r.text+value.slice(r.to)}
function edLineCount(text){let n=1,i=-1;while((i=text.indexOf('\n',i+1))>=0)n++;return n}
function edGutter(n){let s='';for(let i=1;i<=n;i++)s+=i+'\n';return s}
/** Line and column (1-based) of a position, for the status line. */
function edPos(text,at){const before=text.slice(0,at),line=edLineCount(before);return{line,col:at-before.lastIndexOf('\n')}}
/** 1.307.0: is a save over somebody else's lock refused for this person? The hub says (hubstore/file_edit.py): the owner's own saves are only warned. */
function edLockRefuses(a){return a.locks==='enforce'&&a.locks_refuse!==false}
const ED_LOCK_WAIT='Wait for it to end, or have it broken in the project\'s Settings, under Locks.';
/** Whose lock it is, on what and until when, in this browser's time and without the session id. */
function edLockWords(l,path){
  const who=l.holder&&(l.holder.label||l.holder.agent)||'Someone',lines=l.start_line?` lines ${l.start_line} to ${l.end_line} of`:'';
  return `${who} holds a lock on${lines} ${l.path===path?'this file':l.path} until ${fmtTime(l.expires)}${l.note?': '+l.note:''}.`;
}
/** What a save's answer warns of, in the page's own words (1.312.6): the hub writes them for agents, with session ids and UTC. The save itself went through, so this is
    never shown as an error. '' when there is nothing to say. */
function edWarned(r){
  return (r&&r.warnings||[]).map(w=>{
    const m=/^Touches a lock held by someone else: ([^]+?) is locked by ([^]+?)(?:, session [^]+?)? until (\d\d):(\d\d) UTC(?:: ([^]*))?$/.exec(w);if(!m)return w;
    const now=Date.now()/1000,at=Math.floor(now/86400)*86400+m[3]*3600+m[4]*60;   // the hub gives the time of day only: the next one from now
    return `${m[2]} holds a lock on ${m[1]} until ${fmtTime(at<now-60?at+86400:at)}${m[5]?': '+m[5]:''}.`;
  }).join(' ');
}
/** What check_interference found, its lines about locks in the page's own words: the hub's give UTC and session ids, for agents. */
function edReasons(ci,path){
  const locks=ci.locks||[];
  return [...locks.map(l=>edLockWords(l,path)),...(ci.reasons||[]).filter(r=>!locks.length||!/ is locked by [^]*\(a save that touches it (is refused|gets a warning)\)$/.test(r))];
}
/** Why a file can't be edited here, or '' when it can. */
function edRefusal(file,editMax){
  if(file.parts)return'It is stored in parts: too large to edit here.';
  if(file.size!=null&&file.size>editMax)return`It is larger than ${fmtBytes(editMax)}: change it from a computer.`;
  if(typeof IMAGE_TYPES!=='undefined'&&IMAGE_TYPES[fileExt(file.path)])return'Images are not edited here.';
  return'';
}
function edEditable(text){return typeof text==='string'&&!text.includes('\0')}
/* ---- end of editor text helpers ---- */

const ED_HELP='Tab indents, Shift+Tab outdents, Esc then Tab moves on, Ctrl+S reviews.';
const edAccessCache=new Map();
async function edAccess(projectId,fresh){
  const hit=edAccessCache.get(projectId);
  if(!fresh&&hit&&Date.now()-hit.at<ED_ACCESS_MS)return hit.data;
  let data;
  try{data=await api('file_edit_access',{project_id:projectId})}
  catch(err){
    if(!/Unknown operation/.test(err.message))throw err;
    const may=typeof portalMay!=='function'||portalMay('patch_files');   // an older hub without the call: the portal's own rights
    data={may_edit:may,why:may?'':'Your role does not save project files.',review:'save',locks:'warn',require_lock:'off',edit_max:1024*1024,revision:null,legacy:true};
  }
  edAccessCache.set(projectId,{at:Date.now(),data});
  return data;
}
/* 1.306.1: what comes back after a reload goes on under the session it was typed in, so the lock it took is still yours. It was "someone else's", and a hub that
   refuses saves over a lock refused yours for a quarter of an hour. */
function edSession(){const a=new Uint8Array(6);crypto.getRandomValues(a);return'portal-edit-'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
const edLangNames={python:'Python',js:'JavaScript',json:'JSON',css:'CSS',markup:'HTML/XML',shell:'Shell',powershell:'PowerShell',yaml:'YAML',markdown:'Markdown',sql:'SQL',toml:'TOML',ini:'INI',docker:'Dockerfile',go:'Go',rust:'Rust',c:'C',java:'Java'};
let ed=null;   // the open editor: {file, base, access, text, eol, indent, session, lock, ...}

/** Open the editor on a file ({project_id, revision, path, hash, size, parts}); newFile: an empty file at that path. */
async function edOpen(file,newFile=false,asText=false,at=null){   // 1.304.0, at: the line you were at (static/js/editor-tools.js)
  if(!asText&&typeof cvOpen==='function'&&cvIs(file.path))return cvOpen(file,newFile?{fresh:cvEmpty()}:{});   // 1.294.0: a canvas has an editor of its own (static/js/canvas-edit.js)
  if(ed&&ed.dialog.open){if(!await edConfirmLeave())return;edClose(true)}
  const access=await edAccess(file.project_id,true);
  if(!newFile){
    const why=edRefusal(file,access.edit_max);
    if(why){notice(`${file.path}: ${why}`,true);return}
  }
  let latest=access.revision,manifest=null;
  if(latest==null||latest!==file.revision||newFile){
    const p=await api('get_project',{project_id:file.project_id,history:false});latest=p.revision;manifest=p.manifest||{};
  }
  if(newFile){
    if(manifest[file.path]){notice(`${file.path} already exists: open it and press Edit.`,true);return}
    const why=typeof fmNameWhy==='function'?fmNameWhy(file.path,manifest):'';if(why){notice(why,true);return}   // 1.307.0: said now, not after the file is written
    file={...file,revision:latest,hash:'',size:0};
  }else if(file.revision!==latest){
    const now=manifest[file.path];
    if(!now){notice(`${file.path} is not in the latest revision (${latest}), so it can't be edited.`,true);return}
    if(now!==file.hash&&!await askYesNo({title:'Edit the latest version?',text:`This shows revision ${file.revision}, and ${file.path} has changed since. Edit the latest version (revision ${latest}) instead?`,yes:'Edit the latest'}))return;
    file={...file,revision:latest,hash:now,size:undefined};
  }
  let text='';
  if(!newFile){
    const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,include_base64:false});
    if(!edEditable(r.text)){notice(`${file.path} is not a UTF-8 text file, so it can't be edited here.`,true);return}
    if(r.size!=null&&r.size>access.edit_max){notice(`${file.path}: ${edRefusal({...file,size:r.size},access.edit_max)}`,true);return}
    text=r.text;
  }
  const back=typeof ed2Back==='function'&&access.may_edit&&!access.archived?await ed2Back(file,newFile,text):null;   // 1.304.0: what was typed here before and not saved
  if(back)text=back.text;
  const eol=edEol(text),plain=edToEditor(text);
  ed={file,newFile:back?back.newFile:newFile,base:back?back.base:file.revision,access,original:back?back.original:text,eol:eol.eol,mixed:eol.mixed,indent:edIndent(plain,file.path),session:back&&back.by||edSession(),
    lock:null,renew:0,escaped:false,mode:'edit',dry:null,ci:null,lang:plain.length<=ED_HIGHLIGHT_MAX?syntaxFor(file.path,plain):null};
  edBuild(plain,at,back);
}
function edDirty(){return!!ed&&(edFromEditor(ed.ta.value,ed.eol)!==ed.original||ed.newFile&&ed.ta.value!=='')}
/* Hub 1.226.0: the portal's own question (static/js/ask.js), so this gives a promise of true (leave) or false (stay) and every caller waits
   for it. Escape held down, or the X pressed twice, asks once: a question still open is the one answered. */
let edLeaveAsk=null,edLeaveAt=0;   // the question that is open now, and when the last one was answered
function edConfirmLeave(){
  if(!edDirty())return Promise.resolve(true);
  if(!edLeaveAsk)edLeaveAsk=(async()=>{try{return await askYesNo({title:'Discard your changes?',text:`Your changes to ${ed.file.path} are not saved yet.`,yes:'Discard changes',no:'Keep editing',danger:true})}finally{edLeaveAsk=null;edLeaveAt=Date.now()}})();
  return edLeaveAsk;
}
/* Close the editor once the person agrees to lose what they typed; only the editor that asked is closed. */
async function edLeave(){const mine=ed;try{if(await edConfirmLeave()&&ed===mine)edClose()}catch(e){notice(e.message,true)}}
/* Escape, or the browser's own request to close the pop-up: from the review back to the text, else leave (asking first). */
function edEscape(){if(ed&&(ed.mode==='review'||ed.mode==='settle')){edBackToEdit();return}edLeave()}
/* Hub 1.226.0: the "Discard your changes?" question is the portal's own pop-up now, and a browser lets a page refuse to close a pop-up
   only once until something else is pressed (Chrome's close watcher): a second Escape would close the question and this editor with it.
   So Escape is taken as a key, before it becomes a close request (a key held down does nothing more). A close request that cannot be
   refused (cancelable is false: the browser closes the editor whatever the page says) is answered once the editor has closed: with
   unsaved text it opens again as it was, and asks unless the question was closed in the same breath (that Escape meant "keep editing");
   with nothing to lose it is closed properly, so its lock is released. */
function edCloseGuard(d,ta){
  let escAt=0;
  d.addEventListener('keydown',e=>{if(e.key!=='Escape'||e.defaultPrevented||e.isComposing)return;e.preventDefault();if(e.repeat)return;escAt=Date.now();edEscape()});
  d.addEventListener('cancel',e=>{e.preventDefault();if(e.cancelable!==false&&Date.now()-escAt>300)edEscape()});   // not twice for one press of Escape
  d.addEventListener('close',()=>{
    if(ed&&ed.dialog===d){   // closed by the browser, not by edClose
      if(edDirty()){openDialog(d);try{ta.focus({preventScroll:true})}catch(x){}if(!edLeaveAsk&&Date.now()-edLeaveAt>1000)edEscape();return}
      edClose();
    }
    setTimeout(()=>d.remove(),400);
  });
}
function edBuild(plain,at,typed){
  $('file-editor')?.remove();
  const d=el('dialog',undefined,'wide ed-dialog');d.id='file-editor';d.setAttribute('aria-labelledby','ed-title');
  const head=el('div',undefined,'dialog-head ed-head'),title=el('h2',ed.file.path);title.id='ed-title';
  const meta=el('p','','muted ed-meta');
  head.append(title,meta);
  const body=el('div',undefined,'dialog-body ed-body'),notes=el('div',undefined,'ed-notes');
  const code=el('div',undefined,'ed-code'),gutter=el('div',undefined,'ed-gutter'),gin=el('div',undefined,'ed-gutter-in');gutter.append(gin);gutter.setAttribute('aria-hidden','true');
  const area=el('div',undefined,'ed-area'),hl=el('pre',undefined,'ed-hl'),ta=el('textarea',undefined,'ed-ta');
  hl.setAttribute('aria-hidden','true');
  ta.value=plain;ta.spellcheck=false;ta.wrap='off';ta.setAttribute('autocapitalize','off');ta.setAttribute('autocomplete','off');ta.setAttribute('autocorrect','off');
  ta.setAttribute('aria-label','Text of '+ed.file.path);ta.setAttribute('aria-describedby','ed-help');
  area.append(hl,ta);code.append(gutter,area);
  const review=el('div',undefined,'ed-review');review.hidden=true;
  const help=el('p',ED_HELP,'muted small-note ed-help');help.id='ed-help';
  body.append(notes,code,help,review);
  const actions=el('div',undefined,'actions ed-actions'),pos=el('span','','muted small-note ed-pos');
  const close=el('button','Close','ghost'),back=el('button','Back to editing','ghost'),go=el('button','Review changes','primary');
  close.type=back.type=go.type='button';back.hidden=true;
  actions.append(pos,close,back,go);
  d.append(head,body,actions);document.body.append(d);
  Object.assign(ed,{dialog:d,meta,notes,code,gutter:gin,hl,ta,review,help,pos,close,back,go,lines:0,timer:0});
  edMeta();edNotes();edPaint(true);if(typeof ed2Build==='function')ed2Build(ed,typed);
  const readOnly=!ed.access.may_edit||ed.access.archived;
  ta.readOnly=readOnly;go.hidden=readOnly;
  ta.addEventListener('input',()=>{edPaint(false);edTouched()});
  ta.addEventListener('scroll',edScroll,{passive:true});
  ta.addEventListener('keydown',edKey);
  ta.addEventListener('focus',()=>{if(ed&&ed.escaped){ed.escaped=false;ed.help.textContent=ED_HELP}});
  for(const t of ['keyup','click','select'])ta.addEventListener(t,edCaret);
  d.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='s'){e.preventDefault();if(!go.hidden&&!go.disabled)go.click()}});
  edCloseGuard(d,ta);
  close.onclick=()=>{edLeave()};
  back.onclick=()=>edBackToEdit();
  go.onclick=busyHandler(go,()=>ed.mode==='edit'?edReview():ed.mode==='settle'?ed.settled():edSave());
  openDialog(d);
  requestAnimationFrame(()=>{ta.focus({preventScroll:true});if(!(typeof ed2Start==='function'&&ed2Start(at)))ta.setSelectionRange(0,0);edCaret();if(typed)edTouched()});
}
function edMeta(){
  const a=ed.access,bits=[ed.newFile?'New file':'Revision '+ed.base,ed.lang?(edLangNames[ed.lang]||ed.lang):'Plain text',ed.eol==='\r\n'?'CRLF':'LF',ed.indent==='\t'?'Tabs':ed.indent.length+' spaces'];
  if(a.review==='propose'&&a.may_edit)bits.push('Changes wait for review');
  ed.meta.textContent=bits.join(' · ');
}
function edNote(text,tone){const p=el('p',text,'ed-note'+(tone?' '+tone:''));ed.notes.append(p);return p}
function edNotes(){
  ed.notes.replaceChildren();
  const a=ed.access;
  if(!a.may_edit)edNote('Read-only: '+(a.why||'you may not save files in this project.'),'info');
  else if(a.archived)edNote('Read-only: this project is archived. Bring it back on its Overview to change it.','info');
  if(a.may_edit&&a.review==='propose')edNote('Your changes here wait for review: '+(a.review_why||'the project\'s change review')+'. The owner or a maintainer approves them in Approvals.');
  if(ed.mixed)edNote(`This file mixes line endings. Saving it ends every line with ${ed.eol==='\r\n'?'CRLF':'LF'}, so the diff shows those lines too.`,'warn');
  if(!ed.lang&&ed.ta&&ed.ta.value.length>ED_HIGHLIGHT_MAX)edNote('Long file: shown without colours.','info');
  edOthersLocks();
}
async function edOthersLocks(){
  if(!ed||ed.access.locks==='off')return;
  const mine=ed;let r;
  try{r=await api('locks_list',{project_id:ed.file.project_id,session:ed.session})}catch{return}
  if(ed!==mine)return;
  const path=ed.file.path;
  for(const l of r.locks||[]){
    if(l.mine||!(l.path===path||(l.path.endsWith('/')&&path.startsWith(l.path))))continue;
    edNote(edLockWords(l,path)+' '+(edLockRefuses(ed.access)?'You cannot save it meanwhile. '+ED_LOCK_WAIT:'You can still save.'),'warn');
  }
}
function edPaint(force){
  const v=ed.ta.value,n=edLineCount(v);
  if(force||n!==ed.lines){ed.lines=n;ed.gutter.textContent=edGutter(n)}
  const colour=ed.lang&&!ed.wrap&&v.length<=ED_HIGHLIGHT_MAX;
  ed.ta.classList.toggle('plain',!colour);ed.hl.hidden=!colour;
  if(!colour)return;
  clearTimeout(ed.timer);
  const draw=()=>{if(!ed)return;const f=document.createDocumentFragment();synInto(f,ed.ta.value+'\n',SYN[ed.lang]);ed.hl.replaceChildren(f);ed.ta.parentNode.classList.remove('typing');edScroll()};
  if(force||v.length<20000)draw();else{ed.ta.parentNode.classList.add('typing');ed.timer=setTimeout(draw,250)}   // a long file shows plain text while you type, then its colours
}
function edScroll(){
  if(!ed)return;
  const x=ed.ta.scrollLeft,y=ed.ta.scrollTop;
  ed.hl.style.transform=`translate(${-x}px,${-y}px)`;ed.gutter.style.transform=`translateY(${-y}px)`;
}
function edCaret(){
  if(!ed)return;
  const p=edPos(ed.ta.value,ed.ta.selectionStart),sel=Math.abs(ed.ta.selectionEnd-ed.ta.selectionStart);
  ed.pos.textContent=`Line ${p.line}, column ${p.col}${sel?` · ${sel} selected`:''}`;
}
/** Put r ({from, to, text, start, end}) into the textarea through the browser's own editing, so Undo still works. */
function edReplace(r){
  const ta=ed.ta;ta.focus();ta.setSelectionRange(r.from,r.to);
  let done=false;
  try{done=document.execCommand('insertText',false,r.text)}catch{}
  if(!done){ta.setRangeText(r.text,r.from,r.to,'end');ta.dispatchEvent(new Event('input'))}   // a browser without insertText: no undo step, same text
  ta.setSelectionRange(r.start,r.end);edCaret();
}
function edKey(e){
  if(typeof ed2Key==='function'&&ed2Key(e))return;
  const ta=ed.ta;
  if(e.key==='Escape'&&!ed.escaped){ed.escaped=true;e.preventDefault();e.stopPropagation();ed.help.textContent='Tab now moves focus on. Press Esc again to close.';return}
  if(e.key==='Tab'&&!ed.escaped&&!ta.readOnly&&!e.ctrlKey&&!e.altKey&&!e.metaKey){e.preventDefault();edReplace(edTab(ta.value,ta.selectionStart,ta.selectionEnd,ed.indent,e.shiftKey));return}
  if(e.key==='Enter'&&!ta.readOnly&&!e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.shiftKey&&!e.isComposing){e.preventDefault();edReplace(edEnter(ta.value,ta.selectionStart,ta.selectionEnd));return}
  if(e.key!=='Shift'&&e.key!=='Escape'&&ed.escaped&&e.key!=='Tab'){ed.escaped=false;ed.help.textContent=ED_HELP}
}
/* ---- Locking while you have changes ---- */
async function edTouched(){
  if(!ed||ed.lock||ed.locking||ed.access.locks==='off'||!ed.access.may_edit||!edDirty())return;
  ed.locking=true;const mine=ed;
  try{
    const r=await api('lock_files',{project_id:ed.file.project_id,locks:[{path:ed.file.path,note:'Editing in the portal'}],minutes:ED_LOCK_MINUTES,session:ed.session,agent:'portal editor'});
    if(ed!==mine)return edUnlock(mine);
    if(r.ok){ed.lock=r;ed.renew=setInterval(()=>edRenew(mine),ED_RENEW_MS)}
  }catch{}   // a lock is a courtesy: editing goes on without one, and the review shows what is in the way
  finally{mine.locking=false}
}
async function edRenew(state){
  if(ed!==state||!state.dialog.open){clearInterval(state.renew);return}
  try{await api('lock_files',{project_id:state.file.project_id,locks:[{path:state.file.path,note:'Editing in the portal'}],minutes:ED_LOCK_MINUTES,session:state.session,agent:'portal editor'})}catch{}
}
async function edUnlock(state){
  clearInterval(state.renew);
  if(!state.lock&&!state.locking)return;
  state.lock=null;
  try{await api('unlock_files',{project_id:state.file.project_id,session:state.session})}catch{}
}
function edClose(quiet){
  if(!ed)return;
  const state=ed;ed=null;clearTimeout(state.timer);edUnlock(state);if(typeof ed2Closed==='function')ed2Closed(state);
  if(state.dialog.open)shut(state.dialog);
  if(!quiet)return state;
}
/* ---- Review and save ---- */
function edEdits(){return[{path:ed.file.path,content:edFromEditor(ed.ta.value,ed.eol)}]}
function edDefaultSummary(){return(ed.newFile?'Add ':'Edit ')+ed.file.path+' in the portal'}
async function edReview(){
  if(!edDirty()){notice('No changes to save.');return}
  const mine=ed,edits=edEdits(),args={project_id:ed.file.project_id,base_revision:ed.base,edits};
  const ev=new Uint8Array(8);crypto.getRandomValues(ev);ed.event='portal-edit-'+[...ev].map(b=>b.toString(16).padStart(2,'0')).join('');   // one id per reviewed text: pressing Save again after a lost answer can't save twice
  ed.mode='review';ed.code.hidden=ed.help.hidden=ed.notes.hidden=true;ed.review.hidden=false;ed.back.hidden=false;if(typeof ed2Show==='function')ed2Show(false);
  ed.review.replaceChildren(...skelRows(4));
  ed.go.textContent=ed.access.review==='propose'?'Send for review':'Save';   // the button stays busy (disabled) until the check comes back
  const [dry,ci]=await Promise.all([
    api('patch_files',{...args,summary:edDefaultSummary(),dry_run:true,merge:true,session:ed.session}).catch(err=>({error:err.message})),
    api('check_interference',{...args,session:ed.session,agent:'portal editor'}).catch(()=>null)
  ]);
  if(ed!==mine||ed.mode!=='review')return;
  ed.dry=dry;ed.ci=ci;return edReviewPaint();
}
function edReviewPaint(saveError){
  if(!ed.dry.error&&ed.dry.would_merge===false&&!ed.noSettle&&typeof ed2Settle==='function')return ed2Settle();   // 1.304.0: both texts of those lines, to choose from
  const {dry,ci}=ed,box=ed.review,parts=[];
  let block='',warn=false;
  if(dry.error)block=dry.error;
  else if(dry.would_merge===false)block=`Since revision ${ed.base}, someone changed the same lines of ${ed.file.path}, so your text can't be merged onto the latest revision. Copy your text, close, open the latest version and make your change again.`;
  const locks=ci&&ci.locks||[];
  if(!block&&locks.length&&edLockRefuses(ed.access)&&ed.access.review!=='propose')block='Someone else holds a lock on this file, and this hub refuses your saves over it. '+ED_LOCK_WAIT;
  if(saveError)parts.push(el('p',saveError,'ed-note bad'));
  if(block)parts.push(el('p',block,'ed-note bad'));
  if(ci&&ci.reasons&&ci.reasons.length&&!dry.error){
    const list=el('ul',undefined,'ed-reasons');for(const r of edReasons(ci,ed.file.path).slice(0,12))list.append(el('li',r));
    parts.push(el('p',ci.verdict==='conflict'?'Before you save:':'Since you opened it:','ed-label'),list);
    warn=ci.verdict==='conflict';
  }
  if(dry.merged_over&&dry.merged_over.length&&dry.would_merge!==false)parts.push(el('p',`Revision ${dry.merged_over[dry.merged_over.length-1]} is the latest: others saved since you opened the file. Your edit merges onto it, and the diff shows the result against it.`,'ed-note info'));
  if(dry.diff!=null&&dry.would_merge!==false){
    const rows=diffLines(dry.diff).filter(r=>r.cls!=='dl-head'),adds=rows.filter(r=>r.cls==='dl-add').length,dels=rows.filter(r=>r.cls==='dl-del').length;
    const pre=el('pre',undefined,'diff ed-diff'),dh=el('span',undefined,'diff-head');
    dh.append(icon('file','file-ico'),el('span',ed.file.path,'diff-path'),el('span','+'+adds,'diff-adds'),el('span','−'+dels,'diff-dels'));
    pre.append(dh);
    const side=typeof diffSideBySide!=='undefined'&&diffSideBySide&&!(typeof diffNarrow!=='undefined'&&diffNarrow.matches);
    if(!rows.length)pre.append(el('span','No changes to the text.','dl dl-meta'));
    else if(side)pre.append(diffSideRows(rows));
    else pre.append(...rows.map(r=>diffRow(r.cls,r.o,r.n,r.text)));
    parts.push(pre);
  }
  if(block){
    const copy=el('button','Copy my text','sm');copy.type='button';
    copy.onclick=run(async()=>{await navigator.clipboard.writeText(edFromEditor(ed.ta.value,ed.eol));notice('Your text is copied.')});
    const row=el('div',undefined,'actions start');row.append(copy);parts.push(row);
  }else{
    const label=el('label',ed.access.review==='propose'?'What you changed (the title reviewers see)':'Summary for the history');
    const input=el('input');input.maxLength=ED_SUMMARY_MAX;input.value=ed.summary||edDefaultSummary();input.oninput=()=>{ed.summary=input.value};
    input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();ed.go.click()}};
    label.append(input);parts.push(label);
  }
  if(!block&&typeof ed2With==='function')parts.splice(-1,0,...ed2With(ed));   // the pictures that go along
  box.replaceChildren(...parts);
  ed.go.hidden=!!block;   // hidden, not disabled: the busy wrapper gives a button back its old disabled state when the check ends
  ed.go.textContent=ed.access.review==='propose'?'Send for review':warn?'Save anyway':'Save';
}
function edBackToEdit(){
  if(!ed)return;
  ed.mode='edit';ed.code.hidden=ed.help.hidden=ed.notes.hidden=false;ed.review.hidden=true;ed.back.hidden=true;if(typeof ed2Show==='function')ed2Show(true);
  ed.go.textContent='Review changes';ed.go.hidden=false;ed.ta.focus({preventScroll:true});
}
async function edSave(){
  const mine=ed,summary=((ed.summary??edDefaultSummary()).trim()||edDefaultSummary()).slice(0,ED_SUMMARY_MAX);
  const edits=edEdits(),file=ed.file,a=ed.access;
  let r;
  try{
    if(typeof ed2Send==='function')edits.push(...await ed2Send(mine));
    if(a.review==='propose'){
      r=await api('propose_change',{project_id:file.project_id,base_revision:ed.base,title:summary.split('\n')[0],edits,body:'Edited in the portal editor.',session:ed.session});
    }else{
      r=await api('patch_files',{project_id:file.project_id,base_revision:ed.base,summary,edits,merge:true,session:ed.session,device:'Portal editor',event_id:ed.event});
    }
  }catch(err){
    if(ed!==mine)throw err;
    if(/not uploaded yet/i.test(err.message)&&typeof ed2Unsent==='function')ed2Unsent(mine);
    if(/^Conflict: nothing saved/.test(err.message)&&typeof ed2Settle==='function'){   // somebody saved while the review was open: look again
      const why=typeof ed2Free==='function'?await ed2Free(mine).catch(()=>''):'';if(ed!==mine)return;
      await edReview();if(ed===mine&&ed.mode==='review'&&!ed.dry.error)ed.review.prepend(el('p',why||'Somebody saved meanwhile, so nothing is saved yet. Look at it again, then press Save.','ed-note info'));return;
    }
    if(/^Review:/.test(err.message)){a.review='propose';edMeta();edReviewPaint('This project now makes your changes wait for review. Press Send for review to propose them.');return}
    edReviewPaint(err.message);return;
  }
  if(ed!==mine)return;
  ed.original=edits[0].content;ed.newFile=false;
  edClose();
  if(a.review==='propose'){notice(`Sent your change to ${file.path} for review. It lands when the owner or a maintainer approves it in Approvals.`);return}
  const warned=edWarned(r);
  notice(r.duplicate?`${file.path} was already saved as revision ${r.revision}.`:`Saved ${file.path} as revision ${r.revision}.${warned?' '+warned:''}`);
  edAccessCache.delete(file.project_id);
  await edAfterSave(file);
  edDeployNote(file.project_id,r.revision);
}
async function edAfterSave(file){
  try{
    if(typeof current!=='undefined'&&current&&current.id===file.project_id&&typeof currentView!=='undefined'&&currentView==='detail'){
      await openProject(current.id);
      const row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===file.path);
      if(row&&!narrowFiles()){await selectFile(file.path,row);if(typeof fxProjectMark==='function')fxProjectMark(file.path)}   // 1.307.0: its row in the Explorer too
    }
    if(typeof fxh!=='undefined'&&fxh&&fxh.project&&fxh.project.id===file.project_id){
      await fxHubEnter(file.project_id,fxh.view.state.dir);
      if(!narrowFiles())await fxHubPick(file.path);
    }
  }catch{}   // the save stands; a stale view refreshes on the next visit
}
async function edDeployNote(projectId,revision){
  if(!revision)return;
  let d;try{d=await api('deploy_status',{project_id:projectId,revision})}catch{return}
  if(!d||d.state==='no_home')return;
  if(d.state==='approval')notice(`Revision ${revision} waits for approval before it deploys (Settings, Approvals).`);
  else if(d.state!=='live')notice(`Revision ${revision} is on its way to ${(d.homes||[]).length===1?'its computer':'its computers'}: the project's Overview shows when it is live.`);
}
/* ---- Buttons: Edit next to Download, New file in the explorers ---- */
function edButton(anchor,id,get){
  if(!anchor||$(id))return null;
  const b=el('button','Edit','sm');b.id=id;b.type='button';b.hidden=true;b.title='Change this file here, with a diff before it is saved';
  anchor.before(b);anchor._ed=b;b._file=get;   // 1.304.0: Edit from here, in Who wrote this
  let seq=0;
  const update=()=>{
    const f=get(),n=++seq;
    if(!f||anchor.hidden){b.hidden=true;return}
    edAccess(f.project_id).then(a=>{if(n!==seq)return;b.hidden=!a.may_edit||a.archived||!!edRefusal(f,a.edit_max)}).catch(()=>{if(n===seq)b.hidden=true});
  };
  new MutationObserver(update).observe(anchor,{attributes:true,attributeFilter:['hidden','href']});
  b.onclick=run(()=>{const f=get();if(!f)return;const p=typeof ed2Place==='function'?ed2Place(anchor):null,at=p?ed2At(p.box):null,host=anchor.closest('dialog');if(host&&host.open)shut(host);return edOpen(f,false,false,at)});   // from the file dialog: the editor takes its place, so no stale preview stays under it
  update();
  return b;
}
function edNewFileButton(get){
  const b=el('button','New file','ghost sm ed-new');b.type='button';b.hidden=true;b.title='Make a new text file in this folder';
  b.onclick=run(async()=>{
    const g=get();if(!g)return;
    const kept=typeof ed2Drafts==='function'?ed2Drafts(await ed2Who()).find(x=>x.project===g.id&&x.d.fresh):null;   // 1.304.0: a new file that was never saved
    const name=await askText({title:`New file in ${g.name}${g.dir?' / '+g.dir:''}`,label:'Its name (folders with /)',value:kept?kept.path:g.dir||'',yes:'Make the file',hint:kept?`You began ${kept.path} here and did not save it: with this name it comes back.`:'A name that ends in .canvas makes a canvas: cards and arrows to think on.',
      check:v=>{const p=v.trim().replace(/^\/+/,'');return !p||p.endsWith('/')||p.split('/').some(x=>!x||x==='.'||x==='..')?'Give the new file a name, like notes/todo.md.':g.manifest&&typeof fmNameWhy==='function'?fmNameWhy(p,g.manifest):''}});
    if(name==null)return;
    const path=name.trim().replace(/^\/+/,'');
    if(!path||path.endsWith('/')||path.split('/').some(p=>!p||p==='.'||p==='..')){notice('Give the new file a name, like notes/todo.md.',true);return}
    await edOpen({project_id:g.id,revision:g.revision,path,hash:'',size:0,parts:false},true);
  });
  b._refresh=async()=>{
    const g=get();if(!g||g.old){b.hidden=true;return}   // old: an older revision is on screen, where nothing is saved (1.307.0)
    try{const a=await edAccess(g.id);b.hidden=!a.may_edit||a.archived}catch{b.hidden=true}
  };
  return b;
}
function edInit(){
  if(typeof $!=='function')return;
  if($('file-pane-download'))edButton($('file-pane-download'),'file-pane-edit',()=>paneFile);
  if($('download-file'))edButton($('download-file'),'file-dialog-edit',()=>dialogFile);
  if(typeof fxh!=='undefined'&&fxh&&fxh.dl){
    edButton(fxh.dl,'hub-explorer-edit',()=>fxh.file);
    const nb=edNewFileButton(()=>fxh.project&&{id:fxh.project.id,name:fxh.project.name,revision:fxh.project.revision,manifest:fxh.project.manifest,dir:fxh.view.state.dir});
    nb.id='hub-explorer-new';fxh.extra.prepend(nb);
    new MutationObserver(()=>nb._refresh()).observe(fxh.view.node.querySelector('.fx-crumbs'),{childList:true});   // the crumbs are drawn again whenever the folder or project changes
  }
  if(typeof fxProjectInit==='function'&&$('pane-files')){
    fxProjectInit();
    const trim=$('files-trim');
    if(trim&&!$('files-new')){
      const nb=edNewFileButton(()=>current&&fxp&&{id:current.id,name:current.name,revision:current.selected_revision,manifest:current.manifest,old:current.selected_revision!==current.revision,dir:fxp.state.tree?fxp.state.dir:''});
      nb.id='files-new';trim.before(nb);
      new MutationObserver(()=>nb._refresh()).observe(fxp.node.querySelector('.fx-crumbs'),{childList:true});
    }
  }
  addEventListener('beforeunload',e=>{if(ed&&ed.dialog.open&&edDirty()){e.preventDefault();e.returnValue=''}});
}
edInit();
