/* Word, Excel and PowerPoint files in the file preview (hub 1.334.0, docs/office-files.md). renderPreview() in files.js asks here first (offKind, offShow);
   office-read.js reads the file in this browser. To read only: nothing in the file runs, nothing outside it is loaded, and it is not changed.
   - Word: headings (with Contents beside a long one), text, lists, tables, pictures, notes, comments and tracked changes.
   - Excel: one sheet at a time, with its letters and numbers, the results of its sums as they were saved, and more rows on a press.
   - PowerPoint: slide by slide, the title, text, tables, pictures and what the speaker notes say.
   Text nodes only; a picture stands in <img> with a data: address of a known type; a link is one a person presses. Every top-level name starts with off. */
const OFF_MAX=20*1024*1024,OFF_KINDS={docx:'word',docm:'word',dotx:'word',dotm:'word',xlsx:'excel',xlsm:'excel',xltx:'excel',xltm:'excel',pptx:'slides',pptm:'slides',ppsx:'slides',ppsm:'slides',potx:'slides',potm:'slides',doc:'old',dot:'old',xls:'old',xlt:'old',xlsb:'old',ppt:'old',pps:'old',pot:'old'},
  OFF_BLOCKS=1500,OFF_ROWS=200,OFF_SLIDES=20,OFF_PICS=80,OFF_PICS_ALL=80*1024*1024,OFF_CELL=500,OFF_RUNS=4000,OFF_TABLE=300;
const OFF_IN={word:'Word',excel:'Excel',slides:'PowerPoint'};
function offKind(path){return Object.hasOwn(OFF_KINDS,fileExt(path))?OFF_KINDS[fileExt(path)]:''}
function offBytes(b64){const s=atob(b64),b=new Uint8Array(s.length);for(let i=0;i<s.length;i++)b[i]=s.charCodeAt(i);return b}
function offData(type,b){let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));return `data:${type};base64,${btoa(s)}`}
async function offShow(box,file,words=[]){
  const seq=box._seq,mine=()=>box._seq===seq;
  if(offKind(file.path)==='old')return previewInfo(box,file,'An older Office format. Save it as .docx, .xlsx or .pptx to read it here.');
  if(file.size!=null&&file.size>OFF_MAX)return previewInfo(box,file,`Too large to preview here: this kind of file shows up to ${fmtBytes(OFF_MAX)}.`);
  const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,include_text:false});if(!mine())return;
  if(!r.content_base64)return previewInfo(box,{...file,size:r.size??file.size},'An empty file.');
  try{
    const of=await offOpen(offBytes(r.content_base64)),ctx={of,mine,words,file,box,pics:0,sum:0};if(!mine())return;
    const [facts,node,after]=await ({word:offDrawWord,excel:offDrawExcel,slides:offDrawSlides})[of.kind](ctx);if(!mine())return;
    const say=[facts,`To read only. It looks different in ${OFF_IN[of.kind]}.`];
    if(of.macros)say.push('It holds macros; none runs here.');if(of.outside)say.push(of.outside===1?'One part of it comes from another place and is not loaded.':`${of.outside} parts of it come from another place and are not loaded.`);
    const body=el('div',undefined,'fv-body off-view');body.append(el('p',say.filter(Boolean).join(' '),'muted small-note'),node);box.replaceChildren(body);
    if(after)after();offMark(ctx,node);
  }catch(e){
    if(!mine())return;if(!e.office&&typeof console!=='undefined')console.error('[AI Hub]',e);
    previewInfo(box,file,e.office?e.message:'It could not be read here. The file may be damaged.');
  }
}
function offMark(ctx,node){const hit=markWords(node,ctx.words);if(hit)requestAnimationFrame(()=>paneShow(hit))}
function offMore(label,fn){const row=el('div',undefined,'actions start fv-foot'),b=el('button',label,'sm');b.type='button';b.onclick=busyHandler(b,()=>fn(row));row.append(b);return row}
/* ---- text, tables and pictures, for all three ---- */
function offRun(r,ctx){
  if(r.t==='br')return el('br');if(r.t==='page')return el('hr',undefined,'off-page');if(r.t==='img')return offImage(r,ctx);if(r.t==='left')return el('span','['+r.text+']','off-left');
  if(r.t==='note')return el('sup','['+r.n+']');if(r.t==='comment')return el('sup','[Comment '+r.n+']','off-comment');
  let n=document.createTextNode(r.text);const put=(tag,cls)=>{const x=el(tag,undefined,cls);x.append(n);return n=x};
  if(r.v)put(r.v);if(r.b)put('strong');if(r.i)put('em');if(r.u&&!r.href)put('u');if(r.s)put('s');
  if(r.href){const a=put('a');a.href=r.href;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';a.title=r.href}
  if(r.ins)put('ins').title='Added by '+r.ins;if(r.del)put('del').title='Taken out by '+r.del;
  return n;
}
function offImage(r,ctx){
  if(++ctx.pics>OFF_PICS)return el('span','[A picture. Only the first '+OFF_PICS+' show here]','off-left');
  const i=el('img',undefined,'fv-img');i.alt=r.alt||'Picture in this file';i.decoding='async';
  const gone=()=>i.replaceWith(el('span','[A picture that could not be shown]','off-left'));i.onerror=gone;
  ctx.of.zip.bytes(r.part,OFF_PIC).then(got=>{if(!ctx.mine())return;if(!got||got.cut||!got.bytes.length||(ctx.sum+=got.bytes.length)>OFF_PICS_ALL)return gone();i.src=offData(r.type,got.bytes)},gone);
  return i;
}
function offBlock(b,ctx){
  if(b.t==='img')return offImage(b,ctx);if(b.t==='left')return el('p','['+b.text+']','off-left');
  if(b.t==='table'){
    const wrap=el('div',undefined,'fv-scroll'),t=el('table',undefined,'off-table'),tb=el('tbody');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Table');
    let at=0;const add=()=>{for(const r of b.rows.slice(at,at+OFF_TABLE)){const tr=el('tr');for(const c of r){const td=el('td');if(c.span>1)td.colSpan=c.span;if(c.rows>1)td.rowSpan=c.rows;td.append(...c.blocks.map(x=>offBlock(x,ctx)));tr.append(td)}tb.append(tr)}at+=OFF_TABLE};add();
    const rest=()=>{if(at<b.rows.length)wrap.append(offMore(`Show more of ${b.rows.length} rows`,row=>{row.remove();add();rest()}))};
    t.append(tb);wrap.append(t);rest();return wrap;
  }
  const text=b.runs.slice(0,OFF_RUNS).map(r=>offRun(r,ctx));if(b.runs.length>OFF_RUNS)text.push(el('span','[This paragraph is cut here]','off-left'));
  if(b.level&&ctx.of.kind==='word'){const h=el('h'+Math.min(6,b.level),undefined,'md-h md-h'+Math.min(6,b.level));if(b.list&&b.list.text&&b.list.text!=='•')h.append(b.list.text+' ');h.append(...text);return h}
  const p=el('p',undefined,b.quote?'off-quote':undefined),deep=b.list?b.list.level+1:ctx.of.kind==='slides'?b.level:0;
  if(b.list){p.classList.add('off-item');p.append(el('span',b.list.text,'off-mark'));const s=el('span');s.append(...text);p.append(s)}else p.append(...text);
  if(deep)p.classList.add('off-in-'+Math.min(8,deep));return p;
}
/* ---- Word ---- */
async function offDrawWord(ctx){
  const doc=await offWord(ctx.of),page=el('div',undefined,'md-body off-doc'),view=el('div',undefined,'md-view'),holds=b=>b.t==='table'?b.rows.some(r=>r.some(c=>c.blocks.some(holds))):(b.runs||[]).some(r=>r.t==='text'&&ctx.words.some(w=>r.text.toLowerCase().includes(w)));
  let at=0;const add=n=>{const part=doc.blocks.slice(at,at+n).map(b=>offBlock(b,ctx));at+=n;return part},end=()=>{
    const out=[];
    if(doc.notes.length){const ol=el('ol',undefined,'off-notes');for(const n of doc.notes.slice(0,2000)){const li=el('li');li.append(...(Array.isArray(n)?n.map(b=>offBlock(b,ctx)):[]));ol.append(li)}out.push(el('hr'),el('h2','Notes','md-h md-h3'),ol)}
    if(doc.comments.length){const ol=el('ol',undefined,'off-notes');for(const c of doc.comments.slice(0,2000)){const li=el('li');li.append(el('strong',(c.by||'Somebody')+': '),c.text);ol.append(li)}out.push(el('hr'),el('h2','Comments','md-h md-h3'),ol)}
    if(doc.cut)out.push(el('p','The file goes on after this. It is too long, or damaged from here on. Download it for all of it.','note small-note'));
    return out;
  };
  const first=ctx.words.length?doc.blocks.findIndex(holds):-1;page.append(...add(Math.max(OFF_BLOCKS,first+50)));
  const rest=()=>{if(at>=doc.blocks.length){page.append(...end());return}page.append(offMore(`Show more. ${doc.blocks.length-at} parts are left`,row=>{const part=add(OFF_BLOCKS);row.remove();page.append(...part);rest()}))};
  if(doc.blocks.length)rest();else page.append(el('p','There is no text in this document.','muted'),...end());view.append(page);
  const facts=[doc.changes&&countNoun(doc.changes,'tracked change'),doc.comments.length&&countNoun(doc.comments.length,'comment')].filter(Boolean).join(' and ');
  return [facts?'With '+facts+'.':'',view,()=>{if(at<doc.blocks.length||typeof rdHeads!=='function')return;const heads=rdHeads(page);if(heads.length>=RD_TOC_MIN)rdContents(view,page,heads)}];
}
/* ---- Excel ---- */
async function offDrawExcel(ctx){
  const book=await offExcel(ctx.of),sheets=book.sheets,view=el('div',undefined,'fv-body'),place=el('div',undefined,'fv-body'),many=sheets.length>8;let on=0,turn=0;
  const label=s=>s.name+(s.hidden?' (hidden)':''),open=async(i,most)=>{
    on=i;const now=++turn;if(!most)place.replaceChildren(el('p','Reading…','muted small-note'));
    let got;try{got=await book.read(sheets[i],most)}catch(e){if(!e.office)throw e;if(now===turn)place.replaceChildren(el('p','This sheet: '+e.message,'note small-note'));return}
    if(now===turn&&ctx.mine())offSheet(ctx,place,sheets[i],got,most||OFF_ROWS_XML,m=>open(i,m));
  };
  let first=Math.max(0,sheets.findIndex(s=>!s.hidden&&!s.chart));
  if(ctx.words.length)for(let i=0;i<Math.min(20,sheets.length);i++){const got=await book.read(sheets[i]).catch(()=>null);if(got&&got.rows.some(r=>r.cells.some(c=>ctx.words.some(w=>c[1].toLowerCase().includes(w))))){first=i;break}}   // the sheet a search result means
  if(many){const pick=el('select'),l=el('label','Sheet ','off-sheets');pick.append(...sheets.map((s,i)=>new Option(label(s),String(i))));pick.value=String(first);pick.onchange=run(()=>open(+pick.value));l.append(pick);view.append(l)}
  else view.append(fvBar(sheets.map((s,i)=>[i,label(s)]),first,i=>{open(i).catch(e=>notice(e.message,true))},'Sheets'));
  view.append(place);await open(first);
  return [countNoun(sheets.length,'sheet')+'. Sums show the result that was saved with the file.',view];
}
function offSheet(ctx,place,sheet,got,most,again){
  if(got.chart){place.replaceChildren(el('p','This sheet is a chart, shown only in Excel.','muted'));return}
  if(!got.rows.length){place.replaceChildren(el('p',got.pics?'No cells with text in this sheet. Its charts and pictures show only in Excel.':'This sheet is empty.','muted'));return}
  const cols=Math.min(got.cols,OFF_COLS),t=el('table',undefined,'fv-table off-grid'),head=el('thead'),hr=el('tr'),tb=el('tbody'),scroll=el('div',undefined,'fv-scroll'),foot=el('div');let at=0;
  hr.append(el('th'));for(let i=0;i<cols;i++){const th=el('th',offLetters(i));th.scope='col';hr.append(th)}head.append(hr);t.append(head,tb);
  scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Sheet '+sheet.name);scroll.append(t);
  const add=n=>{for(const r of got.rows.slice(at,at+n)){
    const tr=el('tr'),no=el('th',String(r.r)),line=Array.from({length:cols},()=>el('td'));no.scope='row';
    for(const [c,text,num,sum] of r.cells)if(c<cols){const td=line[c];td.textContent=text.length>OFF_CELL?text.slice(0,OFF_CELL)+'…':text;if(num)td.className='fv-num';if(sum)td.title='='+sum}
    tr.append(no,...line);tb.append(tr)}at+=n};
  const rest=()=>{
    const left=got.rows.length-at;foot.replaceChildren();
    if(left>0)foot.append(offMore(`Show ${Math.min(left,OFF_ROWS)} more of ${left} rows`,()=>{add(OFF_ROWS);rest()}));
    else if(got.cut)foot.append(most<OFF_ROWS_XML*8?offMore('Read further down',()=>again(most*4)):el('p','The sheet goes on after this. Download the file for all of it.','muted small-note'));
  };
  const hit=ctx.words.length?got.rows.findIndex(r=>r.cells.some(c=>ctx.words.some(w=>c[1].toLowerCase().includes(w)))):-1;add(Math.max(OFF_ROWS,hit+20));rest();
  const facts=[`${got.rows.length.toLocaleString()} ${got.rows.length===1?'row':'rows'} with something in them${got.cut?', read so far':''}, ${countNoun(got.cols,'column')}`];if(got.cols>cols)facts.push(`the first ${cols} columns show`);if(got.pics)facts.push('charts and pictures show only in Excel');
  place.replaceChildren(el('p',facts.join(' · '),'muted small-note'),scroll,foot);offMark(ctx,tb);
}
/* ---- PowerPoint ---- */
async function offDrawSlides(ctx){
  const deck=await offSlides(ctx.of),view=el('div',undefined,'fv-body');let at=0;
  const card=(s,i)=>{
    const n=el('section',undefined,'off-slide'),h=el('h3',s.title||'Slide '+(i+1)),no=el('small',`${i+1} of ${deck.count}${s.hidden?', hidden':''}`,'muted');n.setAttribute('aria-label','Slide '+(i+1)+(s.title?': '+s.title:''));n.append(no,h);
    if(s.bad)n.append(el('p',s.bad,'note small-note'));else if(!s.items.length&&!s.title)n.append(el('p','No text on this slide.','muted'));
    n.append(...s.items.slice(0,OFF_BLOCKS).map(b=>offBlock(b,ctx)));if(s.cut||s.items.length>OFF_BLOCKS)n.append(el('p','This slide goes on. Download the file for all of it.','muted small-note'));
    if(s.notes.length){const d=el('details'),say=el('summary','Speaker notes');d.append(say,...s.notes.map(b=>offBlock(b,ctx)));n.append(d)}
    return n;
  };
  const add=async n=>{const part=await Promise.all(Array.from({length:Math.min(n,deck.count-at)},(_,k)=>deck.read(at+k))),from=at;at+=part.length;return part.map((s,k)=>card(s,from+k))};
  const rest=()=>{if(at<deck.count)view.append(offMore(`Show ${Math.min(OFF_SLIDES,deck.count-at)} more of ${deck.count-at} slides`,async row=>{const part=await add(OFF_SLIDES);row.remove();view.append(...part);rest()}))};
  if(deck.count){view.append(...await add(ctx.words.length?Math.min(deck.count,200):OFF_SLIDES));rest()}else view.append(el('p','There are no slides in this file.','muted'));
  return [countNoun(deck.count,'slide')+'.',view];
}
