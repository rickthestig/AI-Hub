/* Files by name in Jump to, and what you opened last (hub 1.300.0; hubstore/find_files.py, docs/find-and-replace.md).
   - Two letters or more ask the hub for files by name in every project you may read (file_names): part of a name, words in any order, letters in order; the open
     project's first. static/ui/command-palette.js asks fdJump for its lines while it draws, and draws again (jumpAgain) when the answer is there. "name:12" opens at line 12.
   - An empty Jump to starts with Recently opened: the last eight files, tasks, projects, conversations, canvases and pages this account opened in this browser. route.js
     tells fdSeenHash each address it writes; a file shown beside the list has none, so selectFile and the explorer's fxHubPick say it here. recent_check says which are still there
     and may be read, and what they are called now; the others drop out. Kept in this browser only (prefs.js, under the account), with Clear at the end.
   Names are untrusted: text nodes only. Every top-level name of the three find scripts starts with fd. */
const FD_OPENED='aihub.opened',FD_OPENED_KEEP=30,FD_OPENED_SHOW=8,FD_NAMES=8,FD_AROUND=2000;
const fdAnswers=new Map(),fdFileLines=new Map();
let fdNameTimer=0,fdNameSeq=0,fdAccountWait=[],fdChecked=0,fdCheckSeq=0;
function fdAgain(q){const U=window.AIHubUI;if(U&&typeof U.jumpAgain==='function')U.jumpAgain(q)}
/* ---- files by name ---- */
function fdSplit(typed){const m=/^(.*?):(\d{1,7})$/.exec(String(typed||'').trim());return m?{q:m[1].trim(),line:+m[2]}:{q:String(typed||'').trim(),line:0}}
function fdCut(s,n){const a=[...String(s||'')];return a.length>n?'…'+a.slice(a.length-n+1).join(''):a.join('')}
/** The files for what is typed, as lines of Jump to; [] while the answer is on its way. */
function fdJump(typed){
  const {q,line}=fdSplit(typed),bare=q.replace(/\s+/g,'');clearTimeout(fdNameTimer);
  if([...bare].length<2||q.length>200||typeof portalMay==='function'&&!portalMay('file_names'))return [];
  const open=typeof currentView==='string'&&currentView==='detail'&&typeof current==='object'&&current?current.id:'',key=open+'\n'+q.toLowerCase(),got=fdAnswers.get(key);
  if(!got||Date.now()-got.at>15000){
    const mine=++fdNameSeq;
    fdNameTimer=setTimeout(async()=>{
      let r;try{r=await api('file_names',{query:q,project_id:open,limit:FD_NAMES})}catch(e){return}   // an older hub, or none to be reached: the other lines stand
      if(fdAnswers.size>40)fdAnswers.delete(fdAnswers.keys().next().value);
      fdAnswers.set(key,{at:Date.now(),files:r.files||[]});if(mine===fdNameSeq)fdAgain(String(typed).trim());
    },90);
  }
  return (got?got.files:[]).map(f=>{
    const id=f.project+'\n'+f.path+'\n'+line;let a=fdFileLines.get(id);
    if(!a){
      const cut=f.path.lastIndexOf('/')+1;if(fdFileLines.size>400)fdFileLines.clear();
      a={group:'Files',label:f.path.slice(cut)+(line?':'+line:''),hint:fdCut([f.path.slice(0,Math.max(0,cut-1)),f.name].filter(Boolean).join(' · '),60),project:f.project,file:true,
        run:()=>run(()=>fdOpen({project:f.project,path:f.path,line}))()};
      fdFileLines.set(id,a);
    }
    a.loose=!!f.loose;return a;
  });
}
/** Where the files go among the lines Jump to found by name (best first): under what matches well, over what has only the letters in order. */
function fdMix(typed,named,grades){
  let files=fdJump(typed);if(!files.length)return named;
  const {q,line}=fdSplit(typed),same=files.filter(f=>f.label.toLowerCase()===(q.slice(q.lastIndexOf('/')+1)+(line?':'+line:'')).toLowerCase());   // 1.307.0: a file called exactly this is first, unless a page or a project is too
  if(same.length&&!(named.length&&grades.get(named[0].group)>3)){files=files.filter(f=>!same.includes(f));return [...same,...fdUnder(files,named,grades)]}
  return fdUnder(files,named,grades);
}
function fdUnder(files,named,grades){
  const strong=files.some(f=>!f.loose);let at=named.length;
  if(strong)for(let i=0;i<named.length;i++)if(!((grades.get(named[i].group)||0)>1||!grades.has(named[i].group))){at=i;break}
  return [...named.slice(0,at),...files,...named.slice(at)];
}
/** Open the newest version of a file over the page you are on, at a line when one is named. */
async function fdOpen(f){
  if(typeof cvIs==='function'&&cvIs(f.path)&&typeof cvOpen==='function')return cvOpen({project_id:f.project,path:f.path},{look:true});
  const p=await fxLoadProject(f.project);
  if(!Object.prototype.hasOwnProperty.call(p.manifest,f.path))throw Error(`${f.path} is not in ${p.name} any more. It was moved, renamed or deleted.`);
  await openFileDialog({project_id:f.project,revision:p.revision,path:f.path,hash:p.manifest[f.path],size:p.sizes[f.path],parts:p.parts.has(f.path),...(f.line?{line:f.line}:{})},[],true);   // line: for a file that opens in parts (static/js/long-text.js)
  if(f.line)fdLine($('file-dialog-body'),{id:f.project,path:f.path},f.line,f.find,true);
}
/** Show the text of the box's file line by line, with one line in view and lit (find: the words to mark in it). False when the box shows another file by now, no text, or not
    that many lines. A file with very many lines shows those around it. */
function fdLine(box,file,line,find,focus){
  const s=box&&box._ww;if(!s||typeof wwLines!=='function'||s.file.project_id!==file.id||s.file.path!==file.path)return false;
  const all=wwLines(s.file,s.text,[]).all,at=all[line-1];if(!at)return false;
  const from=all.length>WW_LINES_MAX?Math.max(0,line-1-FD_AROUND):0,shown=all.length>WW_LINES_MAX?all.slice(from,line+FD_AROUND):all;
  wwTake(box,'line');s.mode='';s.lines=shown;wwSync(box);   // lines: Edit goes on from here (static/js/editor-tools.js)
  const back=el('button','Back to the file','sm'),code=el('div',undefined,'ww-code fd-code');back.type='button';back.onclick=run(()=>wwClose(box));
  for(const n of shown){n.removeAttribute('role');n.removeAttribute('aria-label');n.tabIndex=-1;code.append(n)}
  at.classList.add('ww-on');at.tabIndex=0;if(find)markWords(at,[find]);
  s.view.replaceChildren(wwBar(box,`Line ${line.toLocaleString()} of ${all.length.toLocaleString()}.${shown.length<all.length?` Shown: ${(from+1).toLocaleString()} to ${(from+shown.length).toLocaleString()}.`:''}`,[back]),code);
  code.addEventListener('keydown',e=>{const n=e.target.dataset&&+e.target.dataset.line;if(n&&!(e.key==='ArrowUp'&&n===from+1||e.key==='ArrowDown'&&n===from+shown.length||shown.length<all.length&&/^(Home|End)$/.test(e.key)))wwMove(all,e)});
  requestAnimationFrame(()=>{paneShow(at);if(focus)at.focus({preventScroll:true})});
  return true;
}
/* ---- what you opened last ---- */
function fdOpened(){
  const v=prefGet(FD_OPENED,[]);
  return (Array.isArray(v)?v:[]).filter(x=>x&&typeof x.k==='string'&&typeof x.id==='string'&&x.id).slice(0,FD_OPENED_KEEP);
}
function fdSame(a,b){return a.k===b.k&&a.id===b.id&&(a.p||'')===(b.p||'')}
function fdKnown(x){   // what this page calls it already; the hub says it better a moment later
  const p=(typeof projects==='object'&&projects||[]).find(y=>y.id===x.id);
  if(x.k==='project')return p?p.name:'';
  if(x.k==='file')return x.p;
  if(x.k==='task')return (typeof boardTasks==='object'&&boardTasks&&boardTasks.get(x.id)||{}).title||'';
  return '';
}
function fdSeen(x){
  if(typeof portalWhoData!=='undefined'&&!portalWhoData){   // whose browser this is is not known yet: kept until it is, never under nobody's name
    if(fdAccountWait.push(x)===1){let n=0;const look=()=>{if(portalWhoData||n++>40){const all=fdAccountWait;fdAccountWait=[];if(portalWhoData)all.forEach(fdSeen)}else setTimeout(look,500)};setTimeout(look,500)}
    return;
  }
  const list=fdOpened(),had=list.find(y=>fdSame(x,y));
  prefSet(FD_OPENED,[{...had,...x,t:fdKnown(x)||(had&&had.t)||''},...list.filter(y=>!fdSame(x,y))].slice(0,FD_OPENED_KEEP));
}
function fdFromHash(hash){
  const [kind,one,...more]=String(hash||'').replace(/^#/,'').split('/').map(s=>{try{return decodeURIComponent(s)}catch(e){return ''}});
  if(!one)return null;
  if(kind==='project'||kind==='page')return {k:kind,id:one};
  if(kind==='file'&&more[0])return {k:'file',id:one,p:more.join('/')};
  if(kind==='board'&&one==='task'&&more[0])return {k:'task',id:more[0]};
  if(kind==='talk'&&/^(tk|cs)_/.test(one))return {k:'talk',id:one};
  return null;
}
function fdSeenHash(hash){const x=fdFromHash(hash),f=x&&x.k==='file'&&typeof fileLinkOpen==='function'?fileLinkOpen():null;if(f&&f.id===x.id)x.p=f.path;if(x)fdSeen(x)}   // f: without the heading an address may name (1.302.0); called by static/js/route.js for each address it writes
function fdGoTo(x){
  if(x.k==='project')return run(()=>openProject(x.id))();
  if(x.k==='file')return run(()=>fdOpen({project:x.id,path:x.p}))();
  location.hash=x.k==='task'?'#board/task/'+encodeURIComponent(x.id):x.k==='talk'?'#talk/'+encodeURIComponent(x.id):'#page/'+encodeURIComponent(x.id);
}
const FD_WHAT={project:'Project',file:'File',task:'Task',talk:'Conversation',page:'Page'};
/** The first lines of an empty Jump to. The place you are at is left out; one the page has no name for waits for the hub's word. */
function fdRecentLines(){
  if(typeof prefGet!=='function')return [];
  const here=fdFromHash(location.hash),all=fdOpened(),list=all.filter(x=>(x.t||fdKnown(x))&&!(here&&fdSame(x,here))).slice(0,FD_OPENED_SHOW);
  fdCheck();if(!list.length)return [];
  const out=list.map(x=>{
    const name=x.t||fdKnown(x),cut=x.k==='file'?name.lastIndexOf('/')+1:0,at=x.k==='project'?'':x.n||'';
    return {group:'Recently opened',label:name.slice(cut),hint:fdCut([/\.canvas$/i.test(x.p||'')?'Canvas':FD_WHAT[x.k],at].filter(Boolean).join(' · '),60),...(x.k==='project'||x.k==='file'?{project:x.id}:{}),file:true,run:()=>fdGoTo(x)};
  });
  out.push({group:'Recently opened',label:'Clear this list',hint:'',run:()=>{prefSet(FD_OPENED,[]);notice('Recently opened is empty.',false,{ms:10000,action:{label:'Undo',run:()=>{prefSet(FD_OPENED,all)}}})}});
  return out;
}
async function fdCheck(){
  const list=fdOpened();if(!list.length||Date.now()-fdChecked<3000||typeof portalMay==='function'&&!portalMay('recent_check'))return;
  fdChecked=Date.now();const mine=++fdCheckSeq;let r;
  try{r=await api('recent_check',{items:list.map(x=>({kind:x.k,id:x.id,...(x.p?{path:x.p}:{})}))})}catch(e){return}   // not to be asked: the list stays
  if(mine!==fdCheckSeq||!Array.isArray(r.items))return;
  const ok=new Map(r.items.map(x=>[x.i,x])),now=fdOpened(),next=[];
  for(const x of now){const i=list.findIndex(y=>fdSame(x,y)),g=ok.get(i);if(i<0)next.push(x);else if(g)next.push({...x,t:g.label,n:x.k==='project'?'':g.project_name})}
  if(JSON.stringify(next)!==JSON.stringify(now)){prefSet(FD_OPENED,next);fdAgain('')}
}
for(const [name,file] of [['selectFile',a=>current&&{k:'file',id:current.id,p:a[0]}],['fxHubPick',a=>typeof fxh==='object'&&fxh&&fxh.project&&{k:'file',id:fxh.project.id,p:a[0]}]]){
  const was=window[name];
  if(typeof was==='function')window[name]=function(...a){const x=file(a);if(x&&typeof x.p==='string')fdSeen(x);return was.apply(this,a)};
}
