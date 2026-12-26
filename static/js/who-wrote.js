/* Who wrote this (hub 1.293.0; hubstore/file_lines.py, docs/who-wrote-this.md). A text file's preview gets one quiet button beside History: it draws the
   file line by line with a narrow margin that says, for each run of lines, who last wrote it and how long ago. Press a line, or a mark in the
   margin, and a card says what was asked, what the save said it did, who and when, with that revision's change of this file.
   - files.js tells wwText() which text a box shows; the button is there only then. Markdown and tables show their source here. The button again
     brings the ordinary preview back.
   - The lines are the highlighted text cut at its line ends (wwSplit), so the colours and the search marks stay. Runs differ by their words and by
     the kind of line beside them, not by colour alone; in a narrow box the margin is a bar and the card says the rest.
   - Up and Down move through the lines, Enter opens the card, Escape closes it. static/js/file-notes.js uses the same lines to ask for a change.
   File text, prompts and summaries are untrusted: text nodes only. Every top-level name starts with ww. */
const WW_LINES_MAX=20000,WW_FILE_MAX=1024*1024;
const wwPlaces=[];   // {id, box, anchor, button}: the file pane, the file dialog and the Projects page's explorer
/** Called by renderPreview: this box shows this text now (file null: it is about to show something else). */
function wwText(box,file,text,words){
  box._ww=file&&typeof text==='string'&&text!==''&&text.length<=WW_FILE_MAX&&!text.includes('\0')?{file,text,words:words||[],mode:'',view:null}:null;
  wwSync(box);
}
function wwOpen(box){const s=box&&box._ww;return s&&s.view&&box.contains(s.view)?s.mode:''}
function wwSync(box){
  for(const p of wwPlaces)if(p.box===box){
    const s=box._ww;p.button.hidden=!s||p.anchor.hidden;
    p.button.setAttribute('aria-pressed',String(!!wwOpen(box)));
  }
  if(typeof fnBarOff==='function'&&wwOpen(box))fnBarOff();
}
function wwAge(t){
  const s=Math.max(0,Date.now()/1000-t);
  return s<3600?Math.max(1,Math.floor(s/60))+' min':s<86400?Math.floor(s/3600)+' h':s<86400*60?Math.floor(s/86400)+' d':s<86400*730?Math.floor(s/86400/30.4)+' mo':Math.floor(s/86400/365)+' y';
}
/** The short name in the margin: the agent when the record names one, else the key or person that saved. */
function wwName(r){
  const a=r.agent||'';if(a)return a[0].toUpperCase()+a.slice(1);
  return r.by==='web'?'Portal':r.by||r.model||'Not recorded';
}
/** A node's text cut into lines, each made by make() and holding copies of the elements around it (colours, search marks). A line keeps its line end. */
function wwSplit(root,make){
  const out=[],chain=[];let line=null,leaf=null;
  const begin=()=>{line=make();leaf=line;for(const n of chain){const c=n.cloneNode(false);leaf.append(c);leaf=c}};
  const walk=node=>{
    for(const kid of [...node.childNodes]){
      if(kid.nodeType===3){
        const parts=kid.nodeValue.split('\n');
        parts.forEach((t,i)=>{const more=i<parts.length-1;if(!more&&t==='')return;if(!line)begin();leaf.append(more?t+'\n':t);if(more){out.push(line);line=null}});
      }else if(kid.nodeType===1){
        chain.push(kid);if(line){const c=kid.cloneNode(false);leaf.append(c);leaf=c}
        walk(kid);chain.pop();if(line)leaf=leaf.parentNode;
      }
    }
  };
  walk(root);if(line)out.push(line);
  return out;
}
function wwLines(file,text,words){
  const pre=el('pre');codeInto(pre,file.path,text);const hit=markWords(pre,words);
  const all=wwSplit(pre,()=>el('span',undefined,'ww-line'));
  all.forEach((n,i)=>{n.dataset.line=String(i+1);n.dataset.side='new';n.tabIndex=i?-1:0;n.setAttribute('role','button');n.setAttribute('aria-label',`Line ${i+1}: ${n.textContent.trim()||'empty'}`)});
  return {all,hit:!!hit};
}
function wwBar(box,said,buttons){
  const bar=el('div',undefined,'ww-bar'),p=el('p',said,'muted small-note');p.setAttribute('role','status');bar.append(p,...buttons);bar._said=p;return bar;
}
function wwClose(box){const s=box._ww;if(!s)return;s.mode='';s.view=null;return renderPreview(box,s.file,s.words)}
/** Start drawing another view of the box's file; gives back a check that nothing else was asked for since. */
function wwTake(box,mode){
  const s=box._ww,seq=(box._seq=(box._seq||0)+1);s.mode=mode;s.view=el('div',undefined,'ww');
  box.replaceChildren(s.view);wwSync(box);return ()=>box._seq===seq&&box._ww===s;
}
async function wwShow(box,at){
  const s=box._ww;if(!s)return;
  const mine=wwTake(box,'who'),v=s.view;v.append(el('p','Looking through the file\'s versions…','muted small-note'));
  let got;
  try{got=await api('file_lines',{project_id:s.file.project_id,path:s.file.path,revision:s.file.revision})}
  catch(e){
    if(!mine())return;
    const again=el('button','Try again','sm'),back=el('button','Back to the file','sm');again.type=back.type='button';again.onclick=run(()=>wwShow(box,at));back.onclick=run(()=>wwClose(box));
    const row=el('div',undefined,'actions start');row.append(...(e.unreachable?[again]:[]),back);v.replaceChildren(el('p',/Unknown operation/.test(e.message)?'This hub does not keep that yet.':e.message,'note small-note'),row);return;
  }
  if(!mine())return;
  const lines=wwLines(s.file,s.text,s.words);
  if(lines.all.length>WW_LINES_MAX||lines.all.length!==got.lines){   // the second: the preview holds another version than the hub just read
    v.replaceChildren(el('p',lines.all.length>WW_LINES_MAX?`This file has more than ${WW_LINES_MAX.toLocaleString()} lines: too many to show who wrote each.`:'The file changed meanwhile. Open it again.','note small-note'));return;
  }
  const code=el('div',undefined,'ww-code'),order=new Map();
  code.setAttribute('role','group');code.setAttribute('aria-label',`${s.file.path}, line by line. Arrow keys move, Enter says who wrote the line.`);
  for(const [from,n,rev] of got.runs){
    const r=rev==null?null:got.revisions[rev],run_=el('div',undefined,'ww-run'),mark=el('button',undefined,'ww-mark'),part=el('div',undefined,'ww-lines');
    if(!order.has(rev))order.set(rev,order.size);
    run_.dataset.kind=r?String(order.get(rev)%4):'old';mark.type='button';mark.tabIndex=-1;   // the lines are the way in from the keyboard; one stop for the whole file
    const name=r?wwName(r):'Older',age=r?wwAge(r.at):'';
    mark.append(el('span',name,'ww-name'),el('span',age,'ww-age'));
    mark.setAttribute('aria-label',`${wwWhere(from,n)}: ${name}${age?', '+age+' ago':''}`);mark.title=r?(r.summary||name):`In revision ${got.before} or older`;
    part.append(...lines.all.slice(from-1,from-1+n));run_.append(mark,part);code.append(run_);
    mark.onclick=()=>wwCard(box,got,from,from,n,rev);
    for(const line of part.children)line._ww=[from,n,rev];
  }
  s.lines=lines.all;s.got=got;
  const said=got.lines?`Press a line to see why it is there.${got.before!=null?` Lines marked Older were there in revision ${got.before} already; the hub looks no further back.`:''}${got.complete?'':' Older history is still being filled in.'}`:'This file is empty.';
  v.replaceChildren(wwBar(box,said,typeof fnButton==='function'?[fnButton(box)].filter(Boolean):[]),code);
  code.addEventListener('click',e=>{
    if(e.target.closest('.ww-card,.ww-mark'))return;
    if(typeof getSelection==='function'&&!getSelection().isCollapsed)return;   // text is being copied
    const line=e.target.closest('.ww-line');if(line)wwCard(box,got,+line.dataset.line,...line._ww);
  });
  code.addEventListener('keydown',e=>{
    if(e.target.classList.contains('ww-line')&&(e.key==='Enter'||e.key===' ')&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();wwCard(box,got,+e.target.dataset.line,...e.target._ww);return}
    if(e.key==='Escape'&&s.card){e.preventDefault();e.stopPropagation();wwCardOff(box,true);return}
    wwMove(s.lines,e);
  });
  if(at){const line=s.lines[at-1];if(line){line.scrollIntoView({block:'center'});wwCard(box,got,at,...line._ww)}}
  else if(lines.hit)requestAnimationFrame(()=>v.querySelector('mark')?.scrollIntoView({block:'center'}));
}
/** Up, Down, Home and End through the lines (one tab stop for all of them). Answers whether it moved. */
function wwMove(all,e){
  const n=e.target;if(!n.classList||!n.classList.contains('ww-line')||e.ctrlKey||e.metaKey||e.altKey)return false;
  const i=+n.dataset.line-1,to=e.key==='ArrowDown'?all[i+1]:e.key==='ArrowUp'?all[i-1]:e.key==='Home'?all[0]:e.key==='End'?all[all.length-1]:null;
  if(!to)return false;
  e.preventDefault();n.tabIndex=-1;to.tabIndex=0;to.focus();return true;
}
function wwWhere(from,n){return n>1?`Lines ${from} to ${from+n-1}`:`Line ${from}`}
function wwCardOff(box,focus){
  const s=box._ww;if(!s||!s.card)return;
  const line=s.card._line;s.card.remove();s.card=null;for(const n of s.view.querySelectorAll('.ww-on'))n.classList.remove('ww-on');
  if(focus&&line){for(const n of s.lines)if(n.tabIndex===0)n.tabIndex=-1;line.tabIndex=0;line.focus()}
}
/** The card, right under the line that was pressed. */
function wwCard(box,got,line,from,n,rev){
  const s=box._ww,at=s.lines[line-1],had=s.card&&s.card._line===at;wwCardOff(box,false);if(had){at.focus();return}   // the same line again closes it
  const r=rev==null?null:got.revisions[rev],card=el('div',undefined,'ww-card'),head=el('p',undefined,'ww-card-head'),file=s.file;
  card.setAttribute('role','group');card.setAttribute('aria-label',`Why ${wwWhere(from,n).toLowerCase()} ${n>1?'are':'is'} there`);card.tabIndex=-1;card._line=at;
  head.append(el('strong',wwWhere(from,n)));card.append(head);
  const acts=el('div',undefined,'actions start'),act=(label,fn)=>{const b=el('button',label,'sm');b.type='button';b.onclick=busyHandler(b,fn);acts.append(b);return b};
  if(!r)card.append(el('p',`Older than the hub looked: ${n>1?'they were':'it was'} there in revision ${got.before} already.`));
  else{
    head.append(` · revision ${rev}, `,timeEl(r.at));if(r.name)head.append(' ',pill(r.name,'info'));
    const part=(label,text,cls)=>{const d=el('div');d.append(el('span',label,'ww-label'),el('p',text,cls||''));card.append(d)};
    if(r.prompt)part('What was asked',r.prompt+(r.prompt_cut?'…':''),'ww-words');
    if(r.summary)part('What the save says it did',r.summary,'ww-words');
    if(!r.prompt&&!r.summary)card.append(el('p','The save says neither what was asked nor what it did.','muted'));
    const who=[r.by==='web'?'Saved in the portal':r.by&&'Saved by '+r.by,r.agent&&'agent '+wwName(r),r.model].filter(Boolean).join(' · ');
    if(who)card.append(el('p',who,'muted small-note'));
    if(r.between)card.append(el('p',`It may also have come with revision ${r.between.join(' or ')}: that version of the file was thinned out of the history.`,'muted small-note'));
    if(r.moved_from&&typeof fmMovedLine==='function')card.append(fmMovedLine(r.moved_from,box,file,'The file was moved here in this revision. Who wrote it before is under'));   // 1.299.0
    else if(r.added)card.append(el('p','The file was made in this revision.','muted small-note'));
    if(r.before!=null){
      const shown=el('pre',undefined,'diff ww-diff');shown.hidden=true;shown.tabIndex=0;shown.setAttribute('aria-label',`The change revision ${rev} made to ${file.path}`);
      const see=act('See the change',async()=>{
        if(!shown.hidden){shown.hidden=true;see.textContent='See the change';see.setAttribute('aria-expanded','false');return}
        if(!shown.firstChild){
          const d=await api('diff_revisions',{project_id:file.project_id,a:r.before,b:rev,path:file.path});
          const rows=d.file&&d.file.diff?diffLines(d.file.diff).filter(x=>x.cls!=='dl-head'):[];
          shown.append(...(rows.length?rows.map(x=>diffRow(x.cls,x.o,x.n,x.text)):[el('span','This change cannot be shown as text.','dl dl-meta')]));
          if(d.file&&d.file.truncated)shown.append(el('span','Only the start is shown.','dl dl-meta'));
        }
        shown.hidden=false;see.textContent='Hide the change';see.setAttribute('aria-expanded','true');
      });see.setAttribute('aria-expanded','false');card._after=shown;
    }
    const out=fn=>async()=>{const d=box.closest('dialog');if(d&&d.open)shut(d);await fn()};
    if(!r.pruned)act('Open revision',out(()=>openProject(file.project_id,rev)));
    if(r.task&&typeof boardOpen==='function')act('Open the task',out(()=>boardOpen(r.task.id))).title=r.task.title;
  }
  const edit=typeof ed2Here==='function'?ed2Here(box,line):null;if(edit)act('Edit from here',edit);   // 1.304.0 (static/js/editor-tools.js)
  if(typeof fnMay==='function'&&fnMay())act('Ask for a change here',()=>fnStart(box,from,n));
  act('Close',()=>wwCardOff(box,true));
  card.append(acts,...(card._after?[card._after]:[]));
  for(const x of s.lines.slice(from-1,from-1+n))x.classList.add('ww-on');
  at.after(card);s.card=card;card.focus({preventScroll:true});card.scrollIntoView({block:'nearest'});
}
/* ---- The buttons ---- */
function wwPlace(id,box,anchor){
  if(!box||!anchor||$(id))return;
  const b=el('button','Who wrote this','sm ww-button');b.id=id;b.type='button';b.hidden=true;b.title='See who last wrote each line, and why';b.setAttribute('aria-pressed','false');
  b.onclick=busyHandler(b,()=>wwOpen(box)==='who'?wwClose(box):wwShow(box));
  const history=$(id.replace(/who$/,'history'));if(history)history.after(b);else anchor.before(b);
  wwPlaces.push({id,box,anchor,button:b});
  const sync=()=>wwSync(box);
  new MutationObserver(sync).observe(anchor,{attributes:true,attributeFilter:['hidden']});new MutationObserver(sync).observe(box,{childList:true});
}
wwPlace('file-pane-who',$('file-pane-body'),$('file-pane-download'));
wwPlace('file-dialog-who',$('file-dialog-body'),$('download-file'));
if(typeof fxh!=='undefined'&&fxh)wwPlace('fx-pane-who',fxh.pbody,fxh.dl);
/** The box a person is looking at, if it shows a text file: the dialog first. */
function wwHere(){
  const seen=p=>p.box._ww&&p.box.offsetParent!==null;
  const d=wwPlaces.find(p=>p.box.closest('dialog')&&seen(p));return d||wwPlaces.find(p=>!p.box.closest('dialog')&&seen(p))||null;
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>[{label:'Who wrote this line of a file',hint:'Files',words:'blame annotate why is this line here who changed author history of a line',run:run(async()=>{
  const p=wwHere();if(p)return wwShow(p.box);
  if(current&&currentView==='detail')showPane('files');else view('projects');
  notice('Open a text file, then press Who wrote this above it.');
})}]);
