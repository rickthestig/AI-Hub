/* Easier to read (hub 1.302.0, docs/easier-to-read.md): what Markdown gets besides its words, drawn from what the parser in markdown.js found.
   - Footnotes: a small number that goes to the note at the end, and back to the place it was read from.
   - Call-outs (> [!NOTE], TIP, IMPORTANT, WARNING, CAUTION): a named box; its kind is a word, not only a colour.
   - Formulas (static/js/math-lite.js); what that does not know stays as it was written.
   - Copy on a block of code: the file's own text, whatever is in it.
   - In a file's preview only: Contents from four headings on (beside the text where the preview has the room, a fold above it elsewhere) and a link to
     each heading: #file/<project>/<path>/~<heading> (static/js/file-link.js).
   Files are untrusted: text nodes only. Every top-level name starts with rd or RD. */
const RD_TOC='aihub.md.contents',RD_TOC_MIN=4,RD_TOC_MOST=400,RD_TOC_ROOM=760;
const RD_CALLS={note:['Note','info'],tip:['Tip','success'],important:['Important','accent'],warning:['Warning','warn'],caution:['Caution','danger']};
function rdGet(k){try{return localStorage.getItem(k)}catch(e){return null}}
function rdSet(k,v){try{localStorage.setItem(k,v)}catch(e){}}
function rdScroll(n,block){   // 1.312.6: inside the part that scrolls, so that what was pressed stays under the hand
  const smooth=typeof motionOK==='function'&&motionOK();
  if(typeof paneShow==='function')paneShow(n,block||'start',smooth);else n.scrollIntoView({block:block||'start',behavior:smooth?'smooth':'auto'});
}
function rdCall(b,ctx){
  const [name,kind]=RD_CALLS[b.call],n=el('div',undefined,'rd-call rd-call-'+kind),head=el('p',undefined,'rd-call-name');
  n.setAttribute('role','note');n.setAttribute('aria-label',name);head.append(name);
  if(b.title&&b.title.trim()){head.append(': ');mdSpans(head,mdInline(b.title),ctx)}
  n.append(head);for(const k of b.kids)n.append(mdBlock(k,ctx));return n;
}
function rdCode(pre,b,ctx){
  if(b.lang==='math'){const m=typeof rdMath==='function'&&rdMath(b.text,true);if(m){const w=el('div',undefined,'rd-math');w.append(m);return w}}
  if(typeof copyButton!=='function'||!b.text.trim()||ctx.still)return pre;
  const w=el('div',undefined,'rd-code');w.append(pre,copyButton(()=>b.text,'this code'));return w;
}
/* ---- Footnotes ---- */
/** The notes of the text being drawn: {id: {n, note, from: the numbers that name it, li}}; a number is given when a note is first named. */
function rdNotes(ctx){
  if(ctx.rdFor!==ctx.blocks){
    ctx.rdFor=ctx.blocks;ctx.rdNote=new Map();ctx.rdNoteCount=0;const b=(ctx.blocks||[]).find(x=>x.t==='notes');
    for(const x of b?b.notes:[])if(!ctx.rdNote.has(x.id.toLowerCase()))ctx.rdNote.set(x.id.toLowerCase(),{n:0,from:[],li:null});
  }
  return ctx.rdNote;
}
function rdSpan(s,ctx){
  if(s.t==='math'){
    const m=typeof rdMath==='function'&&rdMath(s.text,s.display);if(!m)return document.createTextNode(s.raw);
    if(!s.display)return m;const w=el('span',undefined,'rd-math');w.append(m);return w;
  }
  const note=rdNotes(ctx).get(s.id.toLowerCase());if(!note)return document.createTextNode(s.raw);
  if(!note.n)note.n=++ctx.rdNoteCount;
  const sup=el('sup',undefined,'rd-ref'),b=el('button',String(note.n),'md-link');b.type='button';b.setAttribute('aria-label','Footnote '+note.n);
  b.onclick=()=>{note.last=b;if(note.li){rdScroll(note.li,'center');note.li.focus({preventScroll:true})}};
  note.from.push(b);sup.append(b);return sup;
}
function rdBlock(b,ctx){
  if(b.t==='math'){
    const m=typeof rdMath==='function'&&rdMath(b.text,true);if(!m)return el('p',b.raw,'rd-asis');
    const w=el('div',undefined,'rd-math');w.append(m);return w;
  }
  const sec=el('section',undefined,'rd-notes'),ol=el('ol'),notes=rdNotes(ctx),quiet={...ctx,tick:null},rows=[];sec.setAttribute('aria-label','Footnotes');
  const seen=new Set(),list=b.notes.filter(x=>!seen.has(x.id.toLowerCase())&&seen.add(x.id.toLowerCase()));
  // The bodies first: a note may name another one, which gets its number by that. The boxes in a note are only looked at (quiet).
  for(const x of [...list].sort((p,q)=>(notes.get(p.id.toLowerCase()).n||1e9)-(notes.get(q.id.toLowerCase()).n||1e9))){
    const li=el('li'),note=notes.get(x.id.toLowerCase());li.tabIndex=-1;note.li=li;
    for(const k of x.kids)li.append(mdBlock(k,quiet));ctx.rdNoteCount=Math.max(ctx.rdNoteCount,quiet.rdNoteCount);rows.push([note,li]);
  }
  for(const [note,li] of rows){
    if(!note.n)note.n=++ctx.rdNoteCount;li.value=note.n;
    if(note.from.length){const back=el('button','Back','md-link rd-back');back.type='button';back.setAttribute('aria-label','Back to where footnote '+note.n+' is named');back.onclick=()=>{const at=note.last||note.from[0];rdScroll(at,'center');at.focus({preventScroll:true})};const last=li.lastElementChild;(last&&last.tagName==='P'?last:li).append(' ',back)}
  }
  ol.append(...rows.sort((p,q)=>p[0].n-q[0].n).map(r=>r[1]));sec.append(ol);return sec;
}
/* ---- In a file's preview ---- */
/** The headings to list: [{h, level, text}], the levels counted from the highest one used and three deep at most. */
function rdHeads(root){
  const all=[...root.querySelectorAll('.md-h')].map(h=>({h,level:+(/md-h(\d)/.exec(h.className)||[0,6])[1],text:h.textContent.trim()})).filter(x=>x.text);
  let list=all;if(all.length>1&&all[0].level===1&&all.filter(x=>x.level===1).length===1)list=all.slice(1);   // the document's own name
  const top=Math.min(...list.map(x=>x.level));
  return list.map(x=>({...x,level:x.level-top+1})).filter(x=>x.level<=3).slice(0,RD_TOC_MOST);
}
function rdToHead(h){rdScroll(h);h.tabIndex=-1;h.focus({preventScroll:true})}
function rdPage(box,body,file,hit){
  const root=body.firstElementChild;if(!root||!root.classList.contains('md-body'))return;
  const heads=rdHeads(root),anchor=box._rdAnchor||'';box._rdAnchor='';
  rdHeadLinks(root,file);
  if(heads.length>=RD_TOC_MIN)rdContents(body,root,heads);
  if(anchor&&!hit)requestAnimationFrame(()=>{if(root.isConnected!==false)mdScrollTo(root,anchor)});
}
function rdContents(body,root,heads){
  const wide=body.clientWidth>=RD_TOC_ROOM,d=el('details',undefined,'rd-toc'),ul=el('ul'),cols=el('div',undefined,'rd-cols'),nav=el('nav');
  nav.setAttribute('aria-label','Contents');d.append(el('summary','Contents'),nav);nav.append(ul);d.open=wide&&rdGet(RD_TOC)!=='closed';
  if(!body.clientWidth&&typeof ResizeObserver==='function'){   // 1.312.6: drawn while another tab shows, it has no width yet: open or folded is decided when it gets one
    const ro=new ResizeObserver(()=>{if(!body.contains(d)){ro.disconnect();return}if(!body.clientWidth)return;ro.disconnect();d.open=body.clientWidth>=RD_TOC_ROOM&&rdGet(RD_TOC)!=='closed';where()});ro.observe(body);
  }
  const rows=heads.map(x=>{
    const li=el('li',undefined,'rd-toc-'+x.level),b=el('button',x.text,'link-button');b.type='button';
    b.onclick=()=>{const beside=body.clientWidth>=RD_TOC_ROOM;if(!beside)d.open=false;rdToHead(x.h);if(beside){mark(b);went=spot()}};li.append(b);ul.append(li);return b});
  d.firstElementChild.onclick=()=>{if(body.clientWidth>=RD_TOC_ROOM)rdSet(RD_TOC,d.open?'closed':'open')};   // before it turns
  body.classList.add('rd-long');body.replaceChildren(cols);cols.append(d,root);
  let now=null;
  const mark=b=>{if(b===now)return;if(now)now.removeAttribute('aria-current');now=b;if(!b)return;b.setAttribute('aria-current','true');
    const r=b.getBoundingClientRect(),q=d.getBoundingClientRect();if(r.top<q.top||r.bottom>q.bottom)d.scrollTop+=r.top-q.top-q.height/2};
  // Where you are (1.312.6): the last heading that has reached the top of the part that scrolls, whichever that is now: the pane, a pop-up or the page. A heading that was
  // pressed stays marked until something scrolls again, also when the text ends too soon to bring it to the top.
  let went='',due=false;
  const pane=()=>typeof paneOf==='function'?paneOf(root):null,spot=()=>{const p=pane();return (p?p.scrollTop:'')+'|'+(typeof scrollY==='number'?scrollY:'')};
  const where=()=>{
    if(!body.clientWidth||spot()===went)return;
    went='';const p=pane(),top=(p?p.getBoundingClientRect().top+p.clientTop:0)+(parseFloat(getComputedStyle(heads[0].h).scrollMarginTop)||0)+4;let at=-1;
    heads.forEach((x,i)=>{if(x.h.getBoundingClientRect().top<=top)at=i});mark(rows[Math.max(at,0)]);
  };
  const seen=e=>{
    if(!root.isConnected){document.removeEventListener('scroll',seen,true);return}
    if(due||e.target!==document&&!e.target.contains?.(root))return;
    due=true;requestAnimationFrame(()=>{due=false;if(root.isConnected)where()});
  };
  document.addEventListener('scroll',seen,{capture:true,passive:true});requestAnimationFrame(()=>{if(root.isConnected)where()});
}
function rdHeadLinks(root,file){
  if(typeof fileLinkHash!=='function'||typeof copyText!=='function'||!file||!file.project_id||!fileLinkNewest(file))return;
  for(const h of root.querySelectorAll('.md-h')){
    const name=h.textContent.trim(),b=el('button','#','help-anchor rd-anchor');b.type='button';b.title='Copy a link to this heading';b.setAttribute('aria-label','Copy a link to '+(name||'this heading'));
    b.onclick=run(async()=>{const hash=fileLinkHash(file.project_id,file.path,h.dataset.anchor),url=location.origin+location.pathname+(location.search||'')+hash;
      if(await copyText(url))notice('Link to this heading copied.');else notice('Copy this link: '+url)});
    h.append(b);
  }
}
