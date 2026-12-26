/* Reading a change (hub 1.243.0; docs/reviewing-changes.md; hubstore/review_guide.py and review_notes.py). One view for every place a change is
   read: the decision page (review-surface.js), Show changes in Approvals, a comparison of two revisions (history.js), a board task's own work,
   and a maintainer's own page (me.js, with the me_review_ operations and without notes).
   - The files stand in the order to read them, each with a word on why it is there; lock files, generated files, moves and changes of white
     space alone are folded at the end, one line each. By name goes back to one plain list; the choice follows your account.
   - A file is marked as read by you alone, on all your devices, and says "changed since you read it" when a newer version of it arrives.
   - n and p go to the next and previous unread file, r marks the open one and goes on (static/js/shortcuts.js can turn single keys off).
   - Press a line, or select a few, to write a note there. Notes stay drafts until you send them together to the agent that made the change.
   A file's lines are drawn when it opens and a long one in parts, so a large change stays quick. What a project's file holds is only ever set as
   text. Loaded on the portal and on /me, so it leans only on el, api, notice and askYesNo. Every top-level name starts with gv or GV. */
const GV_ORDER='aihub-review-order',GV_LINES=800,GV_ROWS=60,GV_NOTE_MAX=2000,GV_RANGE_MAX=40;
const GV_PORTAL={guide:'review_guide',file:'review_file',mark:'review_mark'};
const gvKept=new Map();   // one change -> what was open and the note being written, for a page that draws itself again
let gvNow=null;           // the view the keys belong to: the one drawn or used last
const gvPlural=(n,w,many)=>`${n} ${n===1?w:many||w+'s'}`;
function gvPref(k){try{return localStorage.getItem(k)}catch(e){return null}}
function gvPrefSet(k,v){try{localStorage.setItem(k,v)}catch(e){}}
function gvButton(text,cls,fn){
  const b=el('button',text,cls||'sm');b.type='button';
  b.onclick=async e=>{if(e&&e.preventDefault)e.preventDefault();if(b.getAttribute('aria-busy')==='true')return;b.setAttribute('aria-busy','true');try{await fn()}catch(x){notice(x.message,true)}finally{b.removeAttribute('aria-busy')}};
  return b;
}
/* ---- A diff as rows: {k: add, del, ctx, hunk or meta, o, n, t}. The two heading lines of a unified diff are left out. ---- */
function gvRows(diff){
  const out=[],lines=String(diff||'').split('\n');let o=0,n=0,left=0,right=0;
  if(lines[lines.length-1]==='')lines.pop();
  lines.forEach((l,i)=>{
    if(i<2&&(l.startsWith('--- ')||l.startsWith('+++ ')))return;
    const h=left<=0&&right<=0&&/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(l);   // only between hunks: a line of a file may look like one
    if(h){o=+h[1];n=+h[3];left=h[2]===undefined?1:+h[2];right=h[4]===undefined?1:+h[4];out.push({k:'hunk',o:'',n:'',t:l});return}
    if(l.startsWith('+')){right--;out.push({k:'add',o:'',n:n++,t:l.slice(1)})}
    else if(l.startsWith('-')){left--;out.push({k:'del',o:o++,n:'',t:l.slice(1)})}
    else if(l.startsWith('\\'))out.push({k:'meta',o:'',n:'',t:l});
    else{left--;right--;out.push({k:'ctx',o:o++,n:n++,t:l.slice(1)})}
  });
  return out;
}
/* Old and new beside each other: [left row or null, right row or null], a hunk's heading alone on the left. */
function gvPairs(rows){
  const out=[];let dels=[],adds=[];
  const flush=()=>{for(let i=0;i<Math.max(dels.length,adds.length);i++)out.push([dels[i]||null,adds[i]||null]);dels=[];adds=[]};
  for(const r of rows){
    if(r.k==='del'){if(adds.length)flush();dels.push(r)}else if(r.k==='add')adds.push(r);
    else{flush();out.push(r.k==='ctx'?[r,r]:[r,null])}
  }
  flush();return out;
}
function gvSay(k,side,line,t){return `Line ${line}${side==='old'?' of the version before, removed':k==='add'?', added':''}: ${t.trim()||'empty'}`}
/* ---- The view ---- */
/* q names the change: {item}, {task} or {project_id, a, b}. o: ops (GV_PORTAL), notes (false on /me), side (start with old and new beside each
   other), args (q as another page's operations take it) and changed() after something was sent or declined. */
async function gvMount(box,q,o={}){
  const key=JSON.stringify(q),seq=(box._gvSeq=(box._gvSeq||0)+1);
  const g=o.got||await api((o.ops||GV_PORTAL).guide,o.args||q);if(o.got)o={...o,got:null};
  if(box._gvSeq!==seq)return null;   // asked again meanwhile, or shown for another change: the late answer draws nothing
  const v={box,q,o,key,g,files:new Map(),kept:gvKept.get(key)||{open:null,edit:null},order:gvPref(GV_ORDER)==='name'?'name':'story'};
  gvKept.set(key,v.kept);if(gvKept.size>30)gvKept.delete(gvKept.keys().next().value);
  const side=gvPref('aihub-diff-side');v.side=side===null?!!o.side:side==='1';
  for(const s of g.sections)for(const e of s.files)v.files.set(e.path,{e,section:s.id,read:e.read,want:null,busy:false,notes:[]});
  box.classList.add('gv');box._gv=v;gvNow=v;
  if(box.addEventListener&&!box._gvWatch){box._gvWatch=true;box.addEventListener('focusin',()=>{gvNow=box._gv});box.addEventListener('pointerdown',()=>{gvNow=box._gv})}
  gvDraw(v);
  return v;
}
function gvNarrow(){return typeof matchMedia==='function'&&!!matchMedia('(max-width:760px)').matches}
function gvArgs(v,more){return {...(v.o.args||v.q),...more}}
/** The files in the order shown now: sections as [id, title, about, [file]]. */
function gvShown(v){
  if(v.order==='name')return [['name','','',[...v.files.values()].sort((a,b)=>a.e.path<b.e.path?-1:1)]];
  return v.g.sections.map(s=>[s.id,s.title,s.about,s.files.map(e=>v.files.get(e.path))]);
}
const GV_FOLD=[['lock','lock file'],['made','generated file'],['moved','moved or renamed file'],['space','change of white space alone','changes of white space alone']];
function gvFoldWords(files){return GV_FOLD.map(([k,one,many])=>{const n=files.filter(f=>f.e.fold===k).length;return n?gvPlural(n,one,many):''}).filter(Boolean).join(', ')}
function gvDraw(v){
  const {g,box}=v;v.parts=new Map();
  for(const f of v.files.values()){f.notes=[];f.node=null}
  v.lost=[];
  for(const n of g.notes||[]){const f=v.files.get(n.path);if(f)f.notes.push(n);else v.lost.push(n)}
  const out=[];
  v.progress=el('p','','gv-progress');v.progress.setAttribute('role','status');out.push(v.progress);
  const bar=el('div',undefined,'actions start gv-bar');
  const pick=(label,on,fn)=>{const b=gvButton(label,'sm',fn);b.setAttribute('aria-pressed',String(on));return b};
  const redraw=focus=>{gvDraw(v);const b=[...v.box.querySelectorAll('.gv-bar button')].find(x=>x.textContent===focus);if(b)b.focus()};
  if(v.files.size>1){
    const two=el('span',undefined,'gv-choice');two.setAttribute('role','group');two.setAttribute('aria-label','Order of the files');
    for(const [k,t] of [['story','Reading order'],['name','By name']])two.append(pick(t,v.order===k,()=>{v.order=k;gvPrefSet(GV_ORDER,k);redraw(t)}));
    bar.append(two);
  }
  if(!gvNarrow()){
    const two=el('span',undefined,'gv-choice');two.setAttribute('role','group');two.setAttribute('aria-label','How changes show');
    for(const [k,t] of [[false,'Unified'],[true,'Side by side']])two.append(pick(t,v.side===k,()=>{v.side=k;gvPrefSet('aihub-diff-side',k?'1':'0');if(typeof diffSideBySide!=='undefined')diffSideBySide=k;redraw(t)}));
    bar.append(two);
  }
  if(v.files.size>1)bar.append(gvButton('Previous unread','sm ghost',()=>gvGo(v,-1)),gvButton('Next unread','sm ghost',()=>gvGo(v,1)));
  out.push(bar);
  for(const t of [g.partial,g.about])if(t)out.push(el('p',t,'muted small-note'));
  if(v.lost.length){
    const s=el('section',undefined,'gv-part');s.append(el('h4','Notes on files that are not in this version'),...v.lost.map(n=>gvNoteCard(v,n,true)));out.push(s);
  }
  for(const [id,title,about,files] of gvShown(v)){
    const part=el('section',undefined,'gv-part'),list=el('div',undefined,'gv-files');let head=null;
    if(title){head=el('h4',title);head.append(el('span',' '+(id==='folded'?gvFoldWords(files):gvPlural(files.length,'file')),'muted gv-count'));part.append(head)}
    if(about)part.append(el('p',about,'muted small-note'));
    const p={id,files,list,shown:0};v.parts.set(id,p);part.append(list);out.push(part);gvMore(v,p);
  }
  v.sendBox=el('div',undefined,'gv-send');out.push(v.sendBox);
  box.replaceChildren(...out);
  gvProgress(v);gvSendBar(v);
  // What was open before the page drew itself again, else the first file still to read.
  const open=v.kept.open||[];let first=[...v.files.values()].filter(f=>open.includes(f.e.path));
  if(!v.kept.open){const n=gvWaiting(v)[0]||null;first=n?[n]:v.files.size===1?[...v.files.values()]:[]}
  for(const f of first){gvReveal(v,f);gvOpen(v,f,true)}
}
/** A list shows its first files, and more when asked, so a change of thousands stays quick. */
function gvMore(v,p){
  const end=p.list.lastChild&&p.list.lastChild.classList&&p.list.lastChild.classList.contains('gv-end')?p.list.lastChild:null;if(end)end.remove();
  const next=p.files.slice(p.shown,p.shown+GV_ROWS);p.list.append(...next.map(f=>gvRow(v,f)));p.shown+=next.length;
  const left=p.files.length-p.shown;
  if(left>0){const e=el('div',undefined,'actions start gv-end');e.append(gvButton(`Show ${Math.min(left,GV_ROWS)} more of ${left}`,'sm',()=>{const f=p.files[p.shown];gvMore(v,p);if(f&&f.sum)f.sum.focus()}));p.list.append(e)}
}
function gvReveal(v,f){for(const p of v.parts.values()){const at=p.files.indexOf(f);while(at>=0&&at>=p.shown)gvMore(v,p)}}
const GV_STATUS={added:'new file',removed:'removed',changed:'changed',moved:'moved'};
function gvRow(v,f){
  const e=f.e,row=el('div',undefined,'gv-row'),d=el('details',undefined,'gv-file'),sum=el('summary');
  row.dataset.path=e.path;
  f.node=row;f.det=d;f.sum=sum;f.body=el('div',undefined,'gv-body');f.drawn=false;
  const name=el('span',undefined,'gv-name');name.append(el('span',e.path,'gv-path'));
  f.state=el('span','','gv-state');f.count=el('span','','gv-notes');
  const facts=el('span',undefined,'gv-facts');
  facts.append(el('span',GV_STATUS[e.status]||e.status,'gv-status'));
  if(e.add!=null&&(e.add||e.del)){const c=el('span',undefined,'gv-lines');if(e.about)c.append('about ');c.append(el('span','+'+e.add,'diff-adds'),' ',el('span','−'+e.del,'diff-dels'));facts.append(c)}
  facts.append(el('span',e.why,'gv-why'),f.count);
  sum.append(name,f.state,facts);d.append(sum,f.body);
  if(d.addEventListener)d.addEventListener('toggle',()=>{if(f.det!==d)return;if(d.open)gvOpen(v,f,true);else gvOpened(v)});
  const read=el('label',undefined,'gv-read'),c=el('input');c.type='checkbox';c.checked=f.read==='read';c.setAttribute('aria-label','Read: '+e.path);
  c.onchange=()=>{gvMark(v,f,c.checked);if(c.checked&&d.open){gvOpen(v,f,false);sum.focus()}};
  f.box=c;read.append(c,'Read');row.append(d,read);gvState(v,f);gvCount(f);
  return row;
}
function gvState(v,f){
  if(f.box)f.box.checked=f.read==='read';
  if(f.state){f.state.textContent=f.read==='changed'?'Changed since you read it':'';f.state.hidden=f.read!=='changed'}
  if(f.node)f.node.classList.toggle('gv-done',f.read==='read');
}
function gvCount(f){const n=f.notes.length;if(f.count){f.count.textContent=n?gvPlural(n,'note'):'';f.count.hidden=!n}}
function gvWaiting(v){const out=[];for(const [,,,files] of gvShown(v))for(const f of files)if(f.read!=='read'&&f.section!=='folded')out.push(f);return out}
function gvProgress(v){
  const main=[...v.files.values()].filter(f=>f.section!=='folded'),read=main.filter(f=>f.read==='read').length,changed=main.filter(f=>f.read==='changed').length,folded=v.files.size-main.length;
  v.progress.textContent=(!v.files.size?'No file changes.':main.length?`${read} of ${gvPlural(main.length,'file')} read`:'')+(changed?` · ${changed} changed since you read ${changed===1?'it':'them'}`:'')
    +(folded?`${main.length?' · ':''}${gvPlural(folded,'folded file')}${main.length?', not counted':''}`:'');
}
function gvOpened(v){v.kept.open=[...v.files.values()].filter(f=>f.det&&f.det.open).map(f=>f.e.path)}
function gvOpen(v,f,on){
  if(!f.det)return;
  if(f.det.open!==on)f.det.open=on;
  gvOpened(v);
  if(on&&!f.drawn)gvBody(v,f);
}
/** The next (1) or previous (-1) unread file, from the one with the focus, else from the last one opened. */
function gvGo(v,step){
  const wait=gvWaiting(v);if(!wait.length){notice('You have read every file of this change.');return}
  const all=gvShown(v).flatMap(s=>s[3]),here=gvHere(v),at=here?all.indexOf(here):step>0?-1:all.length;
  const after=wait.filter(f=>step>0?all.indexOf(f)>at:all.indexOf(f)<at),f=(step>0?after[0]:after[after.length-1])||(step>0?wait[0]:wait[wait.length-1]);
  if(here&&here!==f)gvOpen(v,here,false);
  gvReveal(v,f);gvOpen(v,f,true);f.sum.focus({preventScroll:true});if(f.node.scrollIntoView)f.node.scrollIntoView({block:'start'});v.last=f;
}
function gvHere(v){
  const at=document.activeElement,row=at&&at.closest&&at.closest('.gv-row'),f=row&&v.files.get(row.dataset.path);
  if(f&&f.node===row)return f;
  if(v.last&&v.last.det&&v.last.det.open)return v.last;
  return [...v.files.values()].find(x=>x.det&&x.det.open)||null;
}
/** Mark a file. A second press while the first is on its way is kept and sent after it, so the last one counts. */
async function gvMark(v,f,read){
  f.want=read;const was=f.read;f.read=read?'read':'';gvState(v,f);gvProgress(v);
  if(f.busy)return;
  f.busy=true;let kept=was;
  try{
    while(f.want!==null){const to=f.want;f.want=null;await api((v.o.ops||GV_PORTAL).mark,gvArgs(v,{files:[{path:f.e.path,sig:f.e.sig}],read:to}));kept=to?'read':''}
  }catch(x){f.want=null;f.read=kept;gvState(v,f);gvProgress(v);notice(x.message,true)}
  finally{f.busy=false}
}
/* ---- One file's lines ---- */
async function gvBody(v,f){
  const e=f.e,body=f.body,sig=(f.asked=(f.asked||0)+1);
  if(e.later&&!f.full){
    body.replaceChildren(el('p','Reading the file…','muted small-note'));
    try{const got=await api((v.o.ops||GV_PORTAL).file,gvArgs(v,{path:e.path}));f.full=got}
    catch(x){if(f.asked===sig)body.replaceChildren(el('p',x.message,'note small-note'),gvButton('Try again','sm',()=>gvBody(v,f)));return}
    if(f.asked!==sig||f.body!==body)return;
  }
  f.drawn=true;
  const got=f.full||e,out=[];
  const rows=got.binary?[]:gvRows(got.diff);f.rows=rows;
  const on=new Set();for(const r of rows){if(r.n!=='')on.add('new:'+r.n);if(r.o!==''&&r.k==='del')on.add('old:'+r.o)}
  f.byLine=new Map();
  const away=f.notes.filter(n=>n.place.state==='gone'||!on.has(n.side+':'+(n.place.line+Math.max(0,n.place.lines-1)))&&!on.has(n.side+':'+n.place.line));
  for(const n of f.notes)if(!away.includes(n)){const last=n.side+':'+(n.place.line+Math.max(0,n.place.lines-1)),k=on.has(last)?last:n.side+':'+n.place.line;f.byLine.set(k,[...(f.byLine.get(k)||[]),n])}
  out.push(...away.map(n=>gvNoteCard(v,n,true)));
  const pair=!v.o.ops&&e.pic&&typeof rdPair==='function'&&rdPicture(e.path);if(pair)out.push(rdPair(e.path,...e.pic));   // 1.302.0: a picture as it was and as it is (static/js/picture-pair.js)
  if(got.binary&&pair);else if(got.binary)out.push(el('p',e.status==='removed'?'The file is removed. It is not text, or too large to show here.':'Not text, or too large to show here.','muted small-note'));
  else if(!rows.length)out.push(el('p',e.status==='moved'?`Moved from ${e.was}. Nothing else changed.`:e.status==='added'?'A new file with nothing in it.':'No line changed: only how the file ends or is stored.','muted small-note'));
  else{
    if(v.o.notes!==false){f.hint=el('p',f.notes.length?'':'Press a line, or select a few, to write a note there.','muted small-note gv-hint');out.push(f.hint)}
    f.pre=el('div',undefined,'diff gv-diff');f.pre.setAttribute('role','group');f.pre.setAttribute('aria-label',`Changes in ${e.path}`+(v.o.notes!==false?'. Arrow keys move through the lines, Enter writes a note.':''));
    if(v.side&&!gvNarrow())f.pre.classList.add('gv-side');
    f.at=0;f.pairs=v.side&&!gvNarrow()?gvPairs(rows):null;f.lineNodes=[];out.push(f.pre);gvLines(v,f);
    if(v.o.notes!==false)gvWire(v,f);
  }
  if(got.cut)out.push(el('p','Only the start of this file\'s changes is shown here. Compare or download the whole file in the project.','note small-note'));
  body.replaceChildren(...out);
  const ed=v.kept.edit;if(ed&&ed.path===e.path&&f.pre)gvEdit(v,f,ed);
}
/** Draw the next part of a file's lines, each with the notes that stand on it. */
function gvLines(v,f){
  if(f.moreBtn){f.moreBtn.remove();f.moreBtn=null}
  const all=f.pairs||f.rows,upto=Math.min(all.length,f.at+GV_LINES),out=[];
  const line=(k,side,num,t,cls,mark='')=>{const n=el('span',mark+t===''?' ':mark+t,cls);if(num!==''&&k!=='hunk'){n.dataset.side=side;n.dataset.line=String(num);n.dataset.kind=k;if(v.o.notes!==false){n.tabIndex=f.lineNodes.length?-1:0;n.setAttribute('role','button');n.setAttribute('aria-label',gvSay(k,side,num,t))}f.lineNodes.push(n)}return n};
  const notes=(side,num)=>{for(const n of f.byLine.get(side+':'+num)||[])out.push(gvNoteCard(v,n))};
  for(let i=f.at;i<upto;i++){
    if(!f.pairs){
      const r=all[i],n=line(r.k,r.k==='del'?'old':'new',r.k==='del'?r.o:r.n,r.t,'dl dl-'+r.k,r.k==='add'?'+':r.k==='del'?'-':r.k==='ctx'?' ':'');
      n.dataset.o=r.k==='hunk'?'…':String(r.o);n.dataset.n=r.k==='hunk'?'…':String(r.n);out.push(n);
      if(r.n!=='')notes('new',r.n);if(r.k==='del')notes('old',r.o);
      continue;
    }
    const [a,b]=all[i];
    if(a&&(a.k==='hunk'||a.k==='meta')){out.push(el('span',a.t,'sh'));continue}
    const same=a&&b&&a.k==='ctx';
    const cells=[el('span',a?String(a.o):'','sn'),a?line(a.k,same?'new':'old',same?a.n:a.o,a.t,same?'sc':'sd'):el('span','','sx'),el('span',b?String(b.n):'','sn'),b?(same?gvTwin(b):line(b.k,'new',b.n,b.t,'sa')):el('span','','sx')];
    cells[1]._end=cells[3]._end=cells[3];out.push(...cells);
    if(a&&!same)notes('old',a.o);if(b)notes('new',b.n);
  }
  f.at=upto;
  if(upto<all.length){f.moreBtn=el('div',undefined,'gv-moreline');f.moreBtn.append(gvButton(`Show the next ${Math.min(GV_LINES,all.length-upto)} of ${all.length-upto} lines`,'sm',()=>gvLines(v,f)));out.push(f.moreBtn)}
  f.pre.append(...out);
}
/** The right half of an unchanged line shown side by side: pressing it is pressing the line itself. */
function gvTwin(r){const n=el('span',r.t===''?' ':r.t,'sc');n.dataset.side='new';n.dataset.line=String(r.n);return n}
/* ---- Notes on a line ---- */
function gvWire(v,f){
  const pre=f.pre,nodeOf=t=>{const n=t&&(t.nodeType===3?t.parentNode:t),x=n&&n.closest?n.closest('[data-line]'):null;return !x||f.lineNodes.includes(x)?x:f.lineNodes.find(y=>y.dataset.side===x.dataset.side&&y.dataset.line===x.dataset.line)||null};
  pre.addEventListener('click',e=>{
    if(e.target&&e.target.closest&&e.target.closest('.gv-note,.gv-edit'))return;
    const n=nodeOf(e.target),s=typeof getSelection==='function'?getSelection():null,reach=e.shiftKey||v.o.reach;   // reach: 1.293.0, the first press and then the last (static/js/file-notes.js)
    if(s&&!s.isCollapsed){   // some text is selected: a few lines make a note on them, a part of one line is being copied
      const a=nodeOf(s.anchorNode),b=nodeOf(s.focusNode);
      if(a&&b&&a!==b&&pre.contains(a)&&pre.contains(b)){gvAsk(v,f,a,b);if(s.removeAllRanges)s.removeAllRanges()}
      return;
    }
    if(!n)return;
    const ed=v.kept.edit,from=reach&&ed&&ed.path===f.e.path&&!ed.id?f.lineNodes.find(x=>x.dataset.side===ed.side&&+x.dataset.line===ed.line):null;
    gvAsk(v,f,from||n,n);
  });
  pre.addEventListener('keydown',e=>{
    const n=nodeOf(e.target),all=f.lineNodes,i=n&&e.target===n?all.indexOf(n):-1;if(i<0||e.ctrlKey||e.metaKey||e.altKey)return;
    let to=null;
    if(e.key==='ArrowDown')to=all[i+1];else if(e.key==='ArrowUp')to=all[i-1];else if(e.key==='Home')to=all[0];else if(e.key==='End')to=all[all.length-1];
    else if(e.key==='Enter'||e.key===' '){e.preventDefault();gvAsk(v,f,f.from||n,n);return}else return;
    e.preventDefault();if(to){n.tabIndex=-1;to.tabIndex=0;to.focus()}
  });
}
/** A note on the lines from a to b (either order). Lines of both sides picked together stand for the new side's. */
function gvAsk(v,f,a,b){
  const all=f.lineNodes;let i=all.indexOf(a),j=all.indexOf(b);if(i>j)[i,j]=[j,i];
  const picked=all.slice(i,j+1),side=picked.some(n=>n.dataset.side==='new')?'new':'old',nums=picked.filter(n=>n.dataset.side===side).map(n=>+n.dataset.line);
  const line=Math.min(...nums),last=Math.max(...nums),had=v.kept.edit;
  const text=had&&had.text&&!had.id?had.text:'';   // moving to another line takes the words along
  if(had&&had.id&&had.text!==had.was&&!text){notice('Keep or cancel the note you are changing first.');return}
  v.kept.edit={path:f.e.path,side,line,lines:Math.min(GV_RANGE_MAX,last-line+1),text};
  gvEdit(v,f,v.kept.edit,!v.o.quiet);   // quiet: 1.293.0, by touch the keyboard stays down until the last line is pressed
}
function gvEditClose(v){if(v.edit){v.edit.remove();v.edit=null}for(const f of v.files.values())for(const n of f.lineNodes||[])if(n.classList.contains('gv-picked'))n.classList.remove('gv-picked')}
/** The box a note is written in, under its last line. */
function gvEdit(v,f,ed,focus){
  gvEditClose(v);
  const at=n=>f.lineNodes.find(x=>x.dataset.side===ed.side&&+x.dataset.line===n);
  let end=at(ed.line+ed.lines-1);while(!end&&f.moreBtn){gvLines(v,f);end=at(ed.line+ed.lines-1)}
  const box=el('form',undefined,'gv-edit'),t=el('textarea'),label=el('label'),say=el('span','');
  t.rows=3;t.maxLength=GV_NOTE_MAX;t.value=ed.text||'';t.placeholder='What should change here, or what do you want to know?';
  t.oninput=()=>{ed.text=t.value};
  const show=()=>{for(const n of f.lineNodes)n.classList.toggle('gv-picked',n.dataset.side===ed.side&&+n.dataset.line>=ed.line&&+n.dataset.line<ed.line+ed.lines);
    say.textContent=(ed.lines===1?`Note on line ${ed.line}`:`Note on lines ${ed.line} to ${ed.line+ed.lines-1}`)+(ed.side==='old'?' of the version before':'')};
  label.append(say,t);
  const save=el('button',ed.id?'Save note':'Keep note','primary sm');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);
  if(!ed.id){
    const up=gvButton('One line more above','sm ghost',()=>{if(ed.line>1&&ed.lines<GV_RANGE_MAX&&at(ed.line-1)){ed.line--;ed.lines++;show()}}),
      down=gvButton('One line more below','sm ghost',()=>{const n=at(ed.line+ed.lines);if(n&&ed.lines<GV_RANGE_MAX){ed.lines++;show();place()}});
    acts.append(up,down);
  }
  acts.append(gvButton('Cancel','sm ghost',()=>{const n=at(ed.line);v.kept.edit=null;gvEditClose(v);if(n)n.focus()}));
  box.append(label,acts);
  box.onsubmit=async e=>{
    if(e&&e.preventDefault)e.preventDefault();
    if(!t.value.trim()){notice('Write the note first.');t.focus();return}
    if(save.disabled)return;save.disabled=true;
    try{await (v.o.keep||gvKeep)(v,f,ed,t.value)}catch(x){notice(x.message,true)}finally{save.disabled=false}
  };
  t.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation&&e.stopPropagation();if(!t.value.trim()){v.kept.edit=null;gvEditClose(v);const n=at(ed.line);if(n)n.focus()}}};
  const place=()=>{let ref=at(ed.line+ed.lines-1)||f.lineNodes[f.lineNodes.length-1];ref=ref&&ref._end||ref;   // beside each other: under the whole row
    const next=ref?ref.nextSibling:null;if(next)next.parentNode.insertBefore(box,next);else (ref?ref.parentNode:f.pre).append(box)};
  v.edit=box;place();show();
  if(focus)t.focus();
}
async function gvKeep(v,f,ed,text){
  const got=await api('review_note_save',ed.id?{id:ed.id,note:text}:gvArgs(v,{note:text,path:ed.path,side:ed.side,line:ed.line,lines:ed.lines}));
  if(ed.id){const n=v.g.notes.find(x=>x.id===ed.id);if(n)n.note=text.trim()}else{v.g.notes.push(got);f.notes.push(got)}
  if(v.kept.edit===ed)v.kept.edit=null;
  gvEditClose(v);gvNotesAgain(v,f);
  const card=f.body&&[...f.body.querySelectorAll('.gv-note')].find(x=>x.dataset.id===(ed.id||got.id));if(card)card.focus();
}
function gvNotesAgain(v,f){gvCount(f);gvSendBar(v);const y=f.pre?f.pre.scrollTop:0;gvBody(v,f);if(f.pre)f.pre.scrollTop=y}
function gvWhere(n,at){const l=at?n.place.line:n.line,c=at?n.place.lines:n.lines;return (c>1?`lines ${l} to ${l+c-1}`:`line ${l}`)+(n.side==='old'?' of the version before':'')}
/** One note: a draft with Change and Delete, or a sent one with what became of its place. */
function gvNoteCard(v,n,away){
  const c=el('div',undefined,'gv-note gv-note-'+n.state);c.dataset.id=n.id;c.tabIndex=-1;
  const head=el('p',undefined,'gv-note-head'),gone=n.place.state==='gone';
  head.append(el('strong',n.state==='draft'?'Your note, not sent yet':n.state==='sending'?'Being sent':'Sent to '+n.sent_to));
  const here=v.files.has(n.path);   // else the change does not touch that file any more: no line to press, so no Change button either
  if(away||gone)head.append(el('span',' · '+(gone?`${n.path}, ${gvWhere(n)}`:(here?'':n.path+', ')+gvWhere(n,true)),'muted'));
  c.append(head,el('p',n.note,'gv-note-text'));
  const say=n.state==='sent'?(n.outcome===''?'No newer version yet.':n.outcome==='same'?'In the newer version this place is the same as before.':n.outcome==='changed'?'Changed in the newer version. It now reads:':'That line is gone in the newer version.')
    :gone?(n.file_gone?'That file is gone from this version.':'That line is gone from this version.'):!here&&n.state==='draft'?'This version does not change that file.':n.place.state==='changed'?'The line changed since you wrote this.':'';
  if(n.left)c.append(el('p',`You wrote it on “${n.left.title}”, a change before this one that was ${n.left.state==='approved'?'approved':n.left.state==='declined'?'declined':'taken back'} before you sent it.`,'small-note'));
  if(say)c.append(el('p',say,'small-note gv-outcome gv-outcome-'+(n.state==='sent'?n.outcome||'wait':n.place.state)));
  if(n.state==='sent'&&n.outcome==='changed'&&n.place.now.length)c.append(el('pre',n.place.now.join('\n'),'gv-now'));
  if((gone||n.outcome==='changed'||n.place.state==='changed')&&n.quote.length){const q=el('details',undefined,'gv-was');q.append(el('summary','The lines it was written on'),el('pre',n.quote.join('\n'),'gv-now'));c.append(q)}
  const acts=el('div',undefined,'actions start');
  if(n.state==='draft'&&!gone&&here)acts.append(gvButton('Change','sm ghost',()=>{const f=v.files.get(n.path);if(!f)return;if(v.kept.edit&&v.kept.edit.text&&v.kept.edit.id!==n.id){notice('Keep or cancel the note you are writing first.');return}
    v.kept.edit={id:n.id,path:n.path,side:n.side,line:n.place.line,lines:n.place.lines,text:n.note,was:n.note};gvEdit(v,f,v.kept.edit,true)}));
  if(n.state==='sent'&&n.board_task&&typeof boardOpen==='function'&&typeof view==='function')acts.append(gvButton('Open the task','sm ghost',async()=>{for(const d of document.querySelectorAll('dialog'))if(d.open&&d.contains(c)&&typeof shut==='function')shut(d);await boardOpen(n.board_task)}));
  if(n.state!=='sending')acts.append(gvButton(n.state==='draft'?'Delete':'Clear','sm ghost',async()=>{
    await api('review_note_delete',{id:n.id});v.g.notes=v.g.notes.filter(x=>x!==n);const f=v.files.get(n.path);
    if(f){f.notes=f.notes.filter(x=>x!==n);gvNotesAgain(v,f)}else{c.remove();gvSendBar(v)}}));
  c.append(acts);
  return c;
}
/** The drafts, by who gets them, each with its button. */
function gvSendBar(v){
  const box=v.sendBox,drafts=(v.g.notes||[]).filter(n=>n.state==='draft'),groups=new Map();
  for(const n of drafts){const a=n.answer||v.g.answer||{how:'none',why:''},k=a.how==='none'?'none':a.how+':'+(a.task||a.item||a.to);if(!groups.has(k))groups.set(k,[a,[]]);groups.get(k)[1].push(n)}
  box.hidden=!drafts.length;
  box.replaceChildren(...[...groups.values()].map(([a,ns])=>{
    const row=el('div',undefined,'gv-send-row'),n=ns.length,words=el('p',undefined,'small-note');
    words.append(el('strong',gvPlural(n,'note')+' not sent yet. '),a.how==='none'?a.why+' You can start a board task from '+(n===1?'it':'them')+' instead.':`${n===1?'It goes':'They go'} to ${a.to}, in one message.`+(a.held?' The agent reads it once this version is declined.':''));
    row.append(words,gvButton(a.how==='none'?`Start a task from ${n===1?'this note':`these ${n} notes`}`:`Send ${gvPlural(n,'note')}`,'primary sm'+(a.how==='none'||groups.size>1?'':' gv-send-one'),()=>gvSend(v,a,ns)));
    return row;
  }));
}
async function gvSend(v,a,ns){
  if(v.kept.edit&&v.kept.edit.text&&!await askYesNo({title:'Send without the note you are writing?',text:'It is not kept yet, so it is not among the notes that go now.',yes:'Send the others'}))return;
  if(a.how==='none'&&!await askYesNo({title:'Start a task from these notes?',text:`One item goes on the board with ${gvPlural(ns.length,'note')}, each with its file and lines. The leader breaks it into tasks and agents work on it, by the board's own rules.`,yes:'Start the task'}))return;
  const ids=ns.map(n=>n.id),send=some=>api('review_notes_send',gvArgs(v,{ids:some,...(a.how==='none'?{start_task:true}:{})}));
  let got;
  try{got=await send(ids)}
  catch(x){
    const fit=/The first (\d+) fit/.exec(x.message);if(!fit)throw x;
    const some=[...ns].sort((p,q)=>p.path<q.path?-1:p.path>q.path?1:p.line-q.line).slice(0,+fit[1]).map(n=>n.id);
    if(!await askYesNo({title:`Send the first ${some.length} now?`,text:x.message,yes:`Send ${some.length}`}))return;
    got=await send(some);
  }
  notice(a.how==='none'?'On the board as one item.':`Sent ${gvPlural(got.sent,'note')} to ${got.to.join(' and ')}.`+(a.how==='change'?' The change keeps waiting for a decision.':'')+(got.offered&&typeof rvOffered==='function'?' '+rvOffered(got.offered):''));
  if(got.held&&await askYesNo({title:'Decline this version, so the agent goes on?',text:'This version still waits for a yes or no, and its agent starts on your notes only after that. Declining drops this version; nothing of it is saved. You can also decide later.',yes:'Decline and send back',no:'Later'})){
    await api('approval_decline',{id:got.held});notice('Declined. The agent goes on with your notes.');
    if(v.o.changed)return v.o.changed('declined');
  }
  if(v.box.isConnected!==false)await gvMount(v.box,v.q,v.o);
}
/** Before a yes or a no on these Approvals items: notes of yours that nobody has got are named first. True: go on. */
async function gvBeforeDecide(ids,approve){
  const items=ids.filter(id=>/^(change|skill|memory):/.test(String(id)));if(!items.length||typeof portalMay==='function'&&!portalMay('review_drafts'))return true;
  const got=await api('review_drafts',{items}).catch(()=>null),n=got&&got.drafts||0;if(!n)return true;   // it only reminds: a read that fails holds nothing up
  return askYesNo({title:`${approve?'Approve':'Decline'} with ${gvPlural(n,'note')} not sent?`,text:`You wrote ${n===1?'a note':n+' notes'} and nobody has got ${n===1?'it':'them'} yet. To send ${n===1?'it':'them'}, go back, open the changes and press Send. If you go on, ${n===1?'it stays':'they stay'} yours alone and ${n===1?'shows':'show'} on the next change from the same author.`,yes:approve?'Approve anyway':'Decline anyway',no:'Go back'});
}
/* ---- Keys ---- */
function gvKey(e){
  const v=gvNow;if(!v||v.box.isConnected===false||e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||!['n','p','r'].includes(e.key))return '';
  const t=e.target;if(t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||'')&&t.type!=='checkbox'))return '';
  if(gvPref('aihub-single-keys')==='off')return '';
  const host=v.box.closest('dialog'),top=[...document.querySelectorAll('dialog')].filter(d=>d.open&&!d.classList.contains('tp-docked')).pop();
  if(host?!host.open||top&&top!==host&&!top.contains(host):!!top)return '';   // another pop-up is over it, or its own is closed
  for(let x=v.box;x;x=x.parentNode)if(x.hidden)return '';
  e.preventDefault();
  if(e.key!=='r'){gvGo(v,e.key==='n'?1:-1);return e.key}
  const f=gvHere(v);if(!f){gvGo(v,1);return 'r'}
  gvMark(v,f,true);v.last=f;
  if(gvWaiting(v).length)gvGo(v,1);else{gvOpen(v,f,false);f.sum.focus();notice('You have read every file of this change.')}
  return 'r';
}
if(typeof document!=='undefined'&&document.addEventListener)document.addEventListener('keydown',gvKey);
/* ---- In the changes dialog (static/index.html #diff-dialog): a comparison, an Approvals item, a board task ---- */
function gvDialogBox(){
  let b=$('diff-guided');if(!b){b=el('div');b.id='diff-guided';$('diff-paths').before(b)}
  return b;
}
function gvDialogOff(){const b=$('diff-guided');if(b){b._gvSeq=(b._gvSeq||0)+1;b.replaceChildren();b.hidden=true}$('diff-paths').hidden=false}
/** Show q in the dialog in place of its plain list. A hub or a role that cannot answer leaves the plain list as it is. */
async function gvDialog(q,o={}){
  const b=gvDialogBox();b.hidden=false;b.replaceChildren(el('p','Putting the files in order…','muted small-note'));$('diff-paths').hidden=true;$('diff-file').hidden=true;
  try{await gvMount(b,q,o)}catch(x){if(b.hidden)return false;if(o.must)throw x;gvDialogOff();notice(x.message,true);return false}
  const at=document.activeElement;   // 1.258.1: the list that had the focus is hidden now, which left it on the page behind the pop-up
  if((!at||at===document.body)&&!b.hidden)b.querySelector('button,summary')?.focus();
  return true;
}
async function gvTaskOpen(t){
  const d=$('diff-dialog');$('diff-title').textContent='What this task changed · '+t.title;$('diff-summary').replaceChildren();$('diff-paths').replaceChildren();$('diff-file').replaceChildren();$('diff-restore').hidden=true;
  const g=await api('review_guide',{task:t.id});   // asked first: a task that saved nothing says so without an empty pop-up
  if(!d.open)openDialog(d);
  await gvDialog({task:t.id},{got:g,changed:()=>{shut(d);if(typeof boardRefresh==='function')return boardRefresh()}});
}
/** The line in a board task's pop-up that opens its change (static/js/board.js). */
function gvTaskLink(t){
  if(t.kind!=='task'||!t.project||!(t.result||t.review||t.handoff)||typeof portalMay==='function'&&!portalMay('review_guide'))return null;
  const p=el('p',undefined,'small-note'),b=gvButton('Read what it changed, and write notes on lines','link-button',()=>gvTaskOpen(t));p.append(b);return p;
}
