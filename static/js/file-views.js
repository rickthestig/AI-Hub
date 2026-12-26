/* More than text in the file preview (hub 1.243.0, docs/reviewing-changes.md "Look at more than text"): CSV and TSV as a table, Jupyter
   notebooks to read, and a plain word on PDFs. renderPreview() in files.js asks here first.
   Files come from projects, so nobody vouches for them. Everything here is built from text nodes; a notebook's code is shown and never run, its
   HTML, script and widget results are named and left out, and its pictures show only through <img> with a data: address of a known picture
   type (a script in an SVG does not run there). Nothing is put in a frame. A PDF is offered as a download: it can hold scripts, links and forms
   of its own, the hub's pages allow no plugin, and browsers do not show a PDF inside the locked (sandboxed) frame that would keep it apart.
   The parsers (fvCsv, fvCells) have no page in them, so portal_tests/file_views_test.js runs them. Every top-level name starts with fv or FV. */
const FV_TABLE_MAX=25*1024*1024,FV_BOOK_MAX=10*1024*1024,FV_ROWS=200,FV_PART=1000,FV_COLS=100,FV_CELL=500,FV_CELLS=100,FV_OUT=20000,FV_VIEW='aihub.data.view';
function fvKind(path){const e=fileExt(path);return e==='csv'||e==='tsv'||e==='tab'?'table':e==='ipynb'?'book':e==='pdf'?'pdf':e==='canvas'?'canvas':typeof rdKind==='function'?rdKind(path):''}   // 1.294.0: canvas (static/js/canvas-view.js); 1.302.0: JSON, YAML, logs (static/js/file-tree-view.js)
/** The largest file of this kind the preview opens (files.js checks it before anything is fetched). */
function fvMax(path){const k=fvKind(path);return k==='table'?FV_TABLE_MAX:k==='book'?FV_BOOK_MAX:0}
/** Draw it, or answer false when it is none of these. text: the whole file, or null for a table too large to fetch whole. */
async function fvShow(box,file,text,words){
  const k=fvKind(file.path);
  if(k==='table')fvTable(box,file,text,words||[]);else if(k==='book')fvBook(box,file,text,words||[]);else if(k==='canvas')cvShow(box,file,text);else return !!k&&k!=='pdf'&&rdShow(box,file,text,words||[],k);
  return true;
}
function fvBar(names,on,pick,label){
  const bar=el('div',undefined,'md-bar');bar.setAttribute('role','group');bar.setAttribute('aria-label',label);
  const all=names.map(([k,t])=>{const b=el('button',t,'chip sm');b.type='button';b.setAttribute('aria-pressed',String(k===on));b.onclick=()=>{for(const x of all)x.setAttribute('aria-pressed',String(x===b));pick(k)};return b});
  bar.append(...all);return bar;
}
function fvRaw(file,text,words){const pre=el('pre',undefined,'preview-text');codeInto(pre,file.path,text);const hit=markWords(pre,words);if(hit)requestAnimationFrame(()=>paneShow(hit));return pre}
function fvViewGet(){try{return localStorage.getItem(FV_VIEW)==='raw'?'raw':'shown'}catch(e){return 'shown'}}
function fvViewSet(v){try{localStorage.setItem(FV_VIEW,v)}catch(e){}}
/* ---- CSV and TSV ---- */
/** What separates the cells: a tab for .tsv, else the one of , ; tab and | that splits the first lines most evenly. */
function fvSplitter(path,text){
  if(/\.(tsv|tab)$/i.test(path))return '\t';
  const head=text.slice(0,20000);let best=',',score=0;
  for(const c of [',',';','\t','|']){
    const rows=fvCsv(head,c,12).rows.slice(0,10),n=rows.length?rows[0].length:0;if(n<2)continue;
    const even=rows.filter(r=>r.length===n).length/rows.length,s=even*10+Math.min(n,20)/10;if(s>score){score=s;best=c}
  }
  return best;
}
/** Text to rows of cells: quoted cells may hold separators, line ends and doubled quotes. open: the text ended inside a quoted cell. */
function fvCsv(text,sep,most=Infinity){
  const rows=[];let i=text.charCodeAt(0)===0xFEFF?1:0,row=[],open=false;const n=text.length;
  while(i<n&&rows.length<most){
    let cell='';
    if(text[i]==='"'){
      i++;open=true;
      for(;;){const q=text.indexOf('"',i);if(q<0){cell+=text.slice(i);i=n;break}cell+=text.slice(i,q);if(text[q+1]==='"'){cell+='"';i=q+2}else{i=q+1;open=false;break}}
      if(!open){let j=i;while(j<n&&text[j]!==sep&&text[j]!=='\n'&&text[j]!=='\r')j++;cell+=text.slice(i,j);i=j}
    }else{let j=i;while(j<n&&text[j]!==sep&&text[j]!=='\n'&&text[j]!=='\r')j++;cell=text.slice(i,j);i=j}
    row.push(cell);
    if(i>=n)break;
    if(text[i]===sep){i++;if(i>=n)row.push('');continue}
    if(text[i]==='\r'&&text[i+1]==='\n')i++;
    i++;rows.push(row);row=[];
  }
  if(row.length&&rows.length<most)rows.push(row);
  return {rows:rows.filter(r=>r.length>1||r[0]!==''),open};
}
function fvNumber(s){
  const t=String(s).trim().replace(/^[$€£]\s?|\s?%$/g,'');
  if(/^[-+]?\d+(\.\d+)?([eE][-+]?\d+)?$/.test(t)||/^[-+]?\.\d+$/.test(t))return +t;
  if(/^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(t))return +t.replace(/,/g,'');
  if(/^[-+]?\d+,\d+$/.test(t))return +t.replace(',','.');
  return null;
}
/** Rows in the order of one column: numbers by size, then words as a person sorts them, empty cells last either way. */
function fvSorted(rows,col,down){
  const same=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'}),k=rows.map((r,i)=>{const s=r[col]===undefined?'':r[col];return {r,i,s,n:s.trim()===''?null:fvNumber(s),e:s.trim()===''}});
  k.sort((a,b)=>{
    if(a.e||b.e)return a.e&&b.e?a.i-b.i:a.e?1:-1;
    const d=a.n!==null&&b.n!==null?a.n-b.n:a.n!==null?-1:b.n!==null?1:same.compare(a.s,b.s);
    return (down?-d:d)||a.i-b.i;
  });
  return k.map(x=>x.r);
}
/** The first row holds the names of the columns unless one of its cells is empty or a number. */
function fvHeaded(rows){return rows.length>1&&rows[0].every(c=>c.trim()!==''&&fvNumber(c)===null)}
function fvTable(box,file,text,words){
  const st={text:text||'',whole:text!==null,line:0,total:0,rows:[],head:null,sort:null,down:false,shown:FV_ROWS,sep:''};
  const body=el('div',undefined,'fv-body'),seq=box._seq;
  const bar=fvBar([['shown','Table'],['raw','Raw text']],fvViewGet(),k=>{fvViewSet(k);draw()},'How this file shows');
  const read=()=>{
    if(!st.sep)st.sep=fvSplitter(file.path,st.text);
    const got=fvCsv(st.text,st.sep);if(got.open&&!st.whole)got.rows.pop();   // the part ended inside a cell
    st.head=fvHeaded(got.rows)?got.rows[0]:null;st.rows=st.head?got.rows.slice(1):got.rows;
  };
  const more=async()=>{   // the next lines of a file too large to fetch whole
    const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,include_base64:false,start_line:st.line+1,line_count:FV_PART});
    if(box._seq!==seq)return false;
    st.text+=r.text;st.line+=r.line_count;st.total=r.total_lines;if(st.line>=st.total||!r.line_count)st.whole=true;read();return true;
  };
  const cell=(tag,v)=>{const s=v===undefined?'':v,c=el(tag,s.length>FV_CELL?s.slice(0,FV_CELL)+'…':s);if(s.length>FV_CELL)c.title='A long cell, cut here. Raw text has all of it.';return c};
  const draw=()=>{
    if(fvViewGet()==='raw'){body.replaceChildren(...(st.whole?[]:[el('p',`The first ${st.line} lines of ${st.total}. Download the file for all of it.`,'muted small-note')]),fvRaw(file,st.text,words));return}
    if(!st.rows.length&&!st.head){body.replaceChildren(el('p','No rows in this file.','muted'));return}
    const wide=Math.max(st.head?st.head.length:0,...st.rows.slice(0,2000).map(r=>r.length)),cols=Math.min(wide,FV_COLS),rows=st.sort===null?st.rows:fvSorted(st.rows,st.sort,st.down);
    if(words.length&&!st.looked){st.looked=true;const at=rows.findIndex(r=>r.some(c=>words.some(w=>c.toLowerCase().includes(w))));if(at>=st.shown)st.shown=Math.ceil((at+1)/FV_ROWS)*FV_ROWS}
    const t=el('table',undefined,'fv-table'),hr=el('tr'),head=el('thead'),tb=el('tbody');
    for(let i=0;i<cols;i++){
      const name=(st.head&&st.head[i]||'').trim()||'Column '+(i+1),th=el('th'),b=el('button',name.length>80?name.slice(0,80)+'…':name,'fv-sort'),on=st.sort===i;
      th.scope='col';b.type='button';b.title=on&&st.down?'Back to the order of the file':on?'Sort the other way':'Sort by '+name;
      th.setAttribute('aria-sort',on?st.down?'descending':'ascending':'none');if(on)b.append(el('span',st.down?' ↓':' ↑'));
      b.onclick=()=>{if(st.sort!==i){st.sort=i;st.down=false}else if(!st.down)st.down=true;else st.sort=null;draw();const again=[...body.querySelectorAll('.fv-sort')][i];if(again)again.focus()};
      let some=0,num=0;for(const r of rows.slice(0,st.shown))if((r[i]||'').trim()){some++;if(fvNumber(r[i])!==null)num++}
      if(num*2>some)th.className='fv-num';   // 1.307.0: the heading stands over its numbers
      th.append(b);hr.append(th);
    }
    head.append(hr);
    for(const r of rows.slice(0,st.shown)){const tr=el('tr');for(let i=0;i<cols;i++){const c=cell('td',r[i]);if(r[i]!==undefined&&fvNumber(r[i])!==null)c.className='fv-num';tr.append(c)}tb.append(tr)}
    t.append(head,tb);
    const scroll=el('div',undefined,'fv-scroll');scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Table: '+file.path);scroll.append(t);
    const facts=[`${st.rows.length} row${st.rows.length===1?'':'s'}${st.whole?'':' read so far'}, ${wide} column${wide===1?'':'s'}`];
    if(wide>cols)facts.push(`the first ${cols} columns are shown`);
    if(!st.whole)facts.push(`a large file: ${st.line} of ${st.total} lines read`+(st.sort!==null?', and only these are sorted':''));
    const foot=el('div',undefined,'actions start fv-foot');
    const left=rows.length-Math.min(rows.length,st.shown);
    if(left>0){const b=el('button',`Show ${Math.min(left,FV_ROWS)} more of ${left}`,'sm');b.type='button';b.onclick=()=>{st.shown+=FV_ROWS;draw()};foot.append(b)}
    if(!st.whole){const b=el('button',`Read the next ${FV_PART} lines`,'sm');b.type='button';b.onclick=run(async()=>{if(b.disabled)return;b.disabled=true;try{if(await more()){st.shown=Math.max(st.shown,st.rows.length>st.shown?st.shown+FV_ROWS:st.shown);draw()}}finally{b.disabled=false}});foot.append(b)}
    body.replaceChildren(el('p',facts.join(' · '),'muted small-note'),scroll,...(foot.children.length?[foot]:[]));
    const hit=markWords(tb,words);if(hit)requestAnimationFrame(()=>paneShow(hit));
  };
  box.replaceChildren(bar,body);
  if(st.whole){read();draw();return}
  body.replaceChildren(el('p','Reading the first rows…','muted small-note'));
  more().then(ok=>{if(ok)draw()},x=>{if(box._seq===seq)previewInfo(box,file,x.message)});
}
/* ---- Jupyter notebooks ---- */
const FV_PICTURES=['image/png','image/jpeg','image/gif','image/webp','image/svg+xml'];
function fvJoin(v){return Array.isArray(v)?v.filter(x=>typeof x==='string').join(''):typeof v==='string'?v:v===undefined||v===null?'':JSON.stringify(v,null,1)}
const fvEsc=String.fromCharCode(27);
/** Text without the colour codes of a terminal. */
function fvPlain(t){return String(t).replace(new RegExp(fvEsc+'\\[[0-9;?]*[ -/]*[@-~]','g'),'').split(fvEsc).join('')}
function fvUtf8(s){return btoa(Array.from(new TextEncoder().encode(s),b=>String.fromCharCode(b)).join(''))}
/** The data: address of a picture result, or '' when it is not one. */
function fvPicture(type,data){
  const s=fvJoin(data);if(!s||!FV_PICTURES.includes(type))return '';
  if(type==='image/svg+xml'&&s.includes('<'))return 'data:image/svg+xml;base64,'+fvUtf8(s);
  const b=s.replace(/\s+/g,'');return /^[A-Za-z0-9+/]+={0,2}$/.test(b)?`data:${type};base64,${b}`:'';
}
/** One result as parts: {t: text, error, md, img or left, ...}. left names what is not shown and why. */
function fvOutput(o){
  if(!o||typeof o!=='object')return [];
  const kind=o.output_type;
  if(kind==='stream')return [{t:'text',text:fvPlain(fvJoin(o.text)),err:o.name==='stderr'||o.stream==='stderr'}];
  if(kind==='error'||kind==='pyerr')return [{t:'error',name:`${fvJoin(o.ename)}: ${fvPlain(fvJoin(o.evalue))}`,text:fvPlain((Array.isArray(o.traceback)?o.traceback:[]).filter(x=>typeof x==='string').join('\n'))}];
  let d=o.data;
  if(!d||typeof d!=='object'){d={};for(const [k,m] of [['png','image/png'],['jpeg','image/jpeg'],['svg','image/svg+xml'],['html','text/html'],['latex','text/latex'],['javascript','application/javascript'],['text','text/plain']])if(o[k]!==undefined)d[m]=o[k]}   // before notebook format 4
  const out=[],pic=FV_PICTURES.map(t=>d[t]!==undefined&&fvPicture(t,d[t])).find(Boolean),plain=fvPlain(fvJoin(d['text/plain']));
  if(pic)out.push({t:'img',src:pic,alt:plain.slice(0,200)});
  else if(d['text/markdown']!==undefined)out.push({t:'md',text:fvJoin(d['text/markdown'])});
  else if(plain)out.push({t:'text',text:plain});
  else if(d['text/latex']!==undefined)out.push({t:'text',text:fvJoin(d['text/latex'])});
  else if(d['application/json']!==undefined)out.push({t:'text',text:fvJoin(d['application/json'])});
  const live=Object.keys(d).filter(k=>k==='text/html'||/javascript|widget|\+json$/.test(k));
  if(live.length&&!pic)out.push({t:'left',what:live.includes('text/html')?'a web page':live.some(k=>k.includes('javascript'))?'a script':'an interactive part'});
  return out;
}
/** A notebook's cells: {lang, cells: [{kind, source, count, outputs, pictures}]}. Throws in plain words when it is not one. */
function fvCells(text){
  let nb;try{nb=JSON.parse(text)}catch(e){throw Error('This notebook could not be read: it is not valid JSON.')}
  const raw=nb&&(Array.isArray(nb.cells)?nb.cells:Array.isArray(nb.worksheets)?nb.worksheets.flatMap(w=>w&&Array.isArray(w.cells)?w.cells:[]):null);
  if(!raw)throw Error('This file does not hold a notebook\'s cells.');
  const info=nb.metadata&&nb.metadata.language_info||{},spec=nb.metadata&&nb.metadata.kernelspec||{},ext=/^\.[a-z0-9]{1,8}$/i.test(info.file_extension||'')?info.file_extension:'.py';
  return {ext,lang:String(info.name||spec.language||'').slice(0,40),cells:raw.filter(c=>c&&typeof c==='object').map(c=>{
    const kind=c.cell_type==='code'?'code':c.cell_type==='markdown'||c.cell_type==='heading'?'markdown':'raw',n=c.execution_count??c.prompt_number;
    const pictures=c.attachments&&typeof c.attachments==='object'?Object.entries(c.attachments).flatMap(([name,d])=>d&&typeof d==='object'?Object.entries(d).map(([t,x])=>({name,src:fvPicture(t,x)})).filter(x=>x.src):[]):[];
    return {kind,source:(c.cell_type==='heading'?'#'.repeat(Math.max(1,Math.min(6,+c.level||1)))+' ':'')+fvJoin(c.source!==undefined?c.source:c.input),count:Number.isInteger(n)?n:null,outputs:kind==='code'&&Array.isArray(c.outputs)?c.outputs.flatMap(fvOutput):[],pictures};
  })};
}
function fvBook(box,file,text,words){
  const body=el('div',undefined,'fv-body');let shown=FV_CELLS,nb=null;
  const bar=fvBar([['shown','Notebook'],['raw','Raw text']],fvViewGet(),k=>{fvViewSet(k);draw()},'How this file shows');
  const info=mdManifest(file),has=p=>!!(info&&info.manifest[p]),at=p=>({project_id:file.project_id,revision:file.revision,path:p,hash:info.manifest[p],size:info.sizes?info.sizes[p]:undefined,parts:!!(info.parts&&info.parts.has(p))});
  const ctx={path:file.path,has,open:p=>typeof box._open==='function'?box._open(p):openFileDialog(at(p)),image:async p=>{const f=at(p);if(f.parts||f.size!=null&&f.size>PREVIEW_IMAGE_MAX)return null;
    const r=await api('read_file',{project_id:file.project_id,path:p,revision:file.revision,include_text:false});return r.content_base64?`data:${IMAGE_TYPES[fileExt(p)]};base64,${r.content_base64}`:null}};
  const md=t=>{try{return mdBuild(mdParse(t.slice(0,MD_MAX)),ctx)}catch(e){return el('pre',t,'preview-text')}};
  const long=(t,cls)=>{const pre=el('pre',t.length>FV_OUT?t.slice(0,FV_OUT):t,cls);if(t.length<=FV_OUT)return [pre];
    const b=el('button',`Show all of it (${t.length.toLocaleString()} characters)`,'sm ghost');b.type='button';b.onclick=()=>{pre.textContent=t;b.remove()};return [pre,b]};
  const picture=(src,alt)=>{const i=el('img',undefined,'fv-img');i.alt=alt||'Picture made by this cell';i.decoding='async';i.src=src;return i};
  const cell=(c,i)=>{
    const n=el('section',undefined,'fv-cell fv-'+c.kind);n.setAttribute('aria-label',(c.kind==='code'?'Code':c.kind==='markdown'?'Text':'Raw')+' cell '+(i+1));
    if(c.kind==='markdown'){n.append(md(c.source),...c.pictures.map(p=>picture(p.src,p.name)));return n}
    if(c.kind==='code')n.append(el('span',`In [${c.count===null?' ':c.count}]`,'fv-count'));
    const pre=el('pre',undefined,'fv-code');if(c.kind==='code')codeInto(pre,'cell'+nb.ext,c.source);else pre.textContent=c.source;n.append(pre);
    for(const o of c.outputs){
      const out=el('div',undefined,'fv-out'+(o.err||o.t==='error'?' fv-err':''));
      if(o.t==='img')out.append(picture(o.src,o.alt));else if(o.t==='md')out.append(md(o.text));else if(o.t==='left')out.append(el('p',`This cell also made ${o.what}. It is not shown here, because it could run code from the project.`,'muted small-note'));
      else{if(o.t==='error')out.append(el('strong',o.name));if(o.text)out.append(...long(o.text,'fv-text'))}
      n.append(out);
    }
    return n;
  };
  const draw=()=>{
    if(fvViewGet()==='raw'){body.replaceChildren(fvRaw(file,text,words));return}
    try{nb=nb||fvCells(text)}catch(e){body.replaceChildren(el('p',e.message+' Raw text shows what it holds.','note small-note'));return}
    if(!nb.cells.length){body.replaceChildren(el('p','This notebook has no cells.','muted'));return}
    if(words.length){const at=nb.cells.findIndex(c=>words.some(w=>c.source.toLowerCase().includes(w)));if(at>=shown)shown=at+1}
    const code=nb.cells.filter(c=>c.kind==='code').length,left=nb.cells.length-Math.min(shown,nb.cells.length);
    const list=nb.cells.slice(0,shown).map(cell);
    if(left>0){const b=el('button',`Show ${Math.min(left,FV_CELLS)} more of ${left} cells`,'sm');b.type='button';b.onclick=()=>{shown+=FV_CELLS;draw()};const e=el('div',undefined,'actions start');e.append(b);list.push(e)}
    body.replaceChildren(el('p',`${nb.cells.length} cell${nb.cells.length===1?'':'s'}, ${code} with code${nb.lang?' ('+nb.lang+')':''}. To read only: nothing in it runs here.`,'muted small-note'),...list);
    const hit=markWords(body,words);if(hit)requestAnimationFrame(()=>paneShow(hit));
  };
  box.replaceChildren(bar,body);draw();
}
/* ---- PDF ---- */
function fvPdf(box,file){
  previewInfo(box,file,'A PDF: download it to read it.');
  const at=box.querySelector('.preview-info p');
  if(at)at.after(el('p','The hub does not open PDFs in its own pages. A PDF from a project can hold scripts, forms and links of its own, and browsers do not show one inside the locked frame that would keep it apart from the hub.','muted small-note'));
}
if(typeof module!=='undefined'&&module.exports)module.exports={fvCsv,fvSplitter,fvSorted,fvNumber,fvHeaded,fvCells,fvOutput,fvPicture,fvPlain};
