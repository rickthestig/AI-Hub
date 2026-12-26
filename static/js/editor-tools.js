/* A better editor (hub 1.304.0, docs/file-editor.md): what the portal's code editor (static/js/file-editor.js) has besides its text box. That file calls in
   here at a few places; without this script it works as it did.
   - Edit opens where you were reading: the search hit, the line in Who wrote this, or the first line on screen (ed2At).
   - One row over the text: Write and Preview for Markdown, Find, Wrap, and Format for what the keys do (Ctrl+B, Ctrl+I, Ctrl+K). Lists go on with Enter and move
     with Tab. The bar has Find, Replace and Go to line; what it finds is drawn in a layer under the text, which shows no selection of its own while you type in the bar.
   - A picture pasted or dropped into Markdown stays in memory with the text. It is sent when Save is pressed, in the same save, and only if its link is still there.
   - Drafts: what you typed stays in this browser, by account, hub and file, for 30 days, and goes after a save or when you discard it. Pictures are not kept with it.
   - Where somebody else changed the same lines, both texts stand side by side with Mine, Theirs and Both (file_edit_regions, hubweb/edit_ops.py); then comes the
     ordinary review, on the revision that holds theirs.
   File text is untrusted: it goes into text nodes, the text box and markdown.js. Every top-level name here starts with ed2. */
const ED2_DRAFT='aihub.editor.draft|',ED2_DAYS=30,ED2_KEEP_MS=700,ED2_KEEP_MOST=5000,ED2_DRAFT_MAX=1500000,ED2_BIG=200000,ED2_MARKS=1000,ED2_WRAP='aihub.editor.wrap',ED2_PIC_MAX=10*1024*1024,ED2_HALF=[String.fromCharCode(0xD800),String.fromCharCode(0xDFFF)];   // half of a character outside the first 65,536
/* ---- Text helpers (pure; portal_tests/editor_tools_test.js) ---- */
/** Where q stands in the text: [[start, length], ...]. */
function ed2Find(text,q,{match=false,word=false}={}){
  if(!q)return [];
  const out=[],esc=q.replace(/[\\^$.*+?()[\]{}|/]/g,'\\$&'),re=new RegExp(word?`(?<![\\p{L}\\p{N}_])${esc}(?![\\p{L}\\p{N}_])`:esc,match?'gu':'giu');
  for(const m of text.matchAll(re))out.push([m.index,m[0].length]);
  return out;
}
/** Every hit replaced, as one replacement from the first to the last. */
function ed2All(text,hits,by){
  if(!hits.length)return null;
  const from=hits[0][0],end=hits[hits.length-1],to=end[0]+end[1],parts=[];let at=from;
  for(const [s,n] of hits){parts.push(text.slice(at,s),by);at=s+n}
  return {from,to,text:parts.join('')};
}
function ed2LineStart(text,line){let at=0;for(let i=1;i<line;i++){const n=text.indexOf('\n',at);if(n<0)return at;at=n+1}return at}
const ED2_ITEM=/^((?:[ \t]*>)*[ \t]*)([-*+]|\d{1,9}[.)])([ \t]+)(\[[ xX]\][ \t]+)?/,ED2_QUOTE=/^((?:[ \t]*>)+[ \t]?)/;
function ed2Fenced(value,at){let open='';for(const l of value.slice(0,at).split('\n').slice(0,-1)){const m=/^ {0,3}(`{3,}|~{3,})/.exec(l);if(m)open=!open?m[1]:m[1][0]===open[0]&&m[1].length>=open.length?'':open}return !!open}
function ed2Lines(value,at){const ls=value.lastIndexOf('\n',at-1)+1,n=value.indexOf('\n',at);return {ls,le:n<0?value.length:n}}
/** Enter in a Markdown list or quote: the next item, or the end of the list when the item is empty. null: an ordinary Enter. */
function ed2Enter(value,start,end){
  const {ls,le}=ed2Lines(value,start),line=value.slice(ls,le),m=ED2_ITEM.exec(line),q=m?null:ED2_QUOTE.exec(line),head=m?m[0]:q?q[0]:'';
  if(!head||start-ls<head.length||ed2Fenced(value,ls))return null;
  if(start===end&&!line.slice(head.length).trim()){const keep=m&&m[1].includes('>')?m[1].replace(/[ \t]*$/,' '):'';return {from:ls,to:le,text:keep,start:ls+keep.length,end:ls+keep.length}}
  const next='\n'+(m?m[1]+(/\d/.test(m[2])?(parseInt(m[2],10)+1)+m[2].slice(-1):m[2])+m[3]+(m[4]?'[ ] ':''):head);
  return {from:start,to:end,text:next,start:start+next.length,end:start+next.length};
}
/** Tab and Shift+Tab with the caret in a list item: the item moves in or out by the width of its mark. null: an ordinary Tab. */
function ed2Tab(value,start,end,shift){
  if(start!==end)return null;
  const {ls,le}=ed2Lines(value,start),line=value.slice(ls,le),m=/^([ \t]*)([-*+]|\d{1,9}[.)])([ \t]+)/.exec(line);if(!m||ed2Fenced(value,ls))return null;
  const wide=m[2].length+1;if(!shift)return {from:ls,to:ls,text:' '.repeat(wide),start:start+wide,end:start+wide};
  const cut=line[0]==='\t'?1:Math.min(/^ */.exec(line)[0].length,wide),at=Math.max(ls,start-cut);return {from:ls,to:ls+cut,text:'',start:at,end:at};
}
/** Bold (mark **) and italic (mark *) on or off for the selection, or for the word at the caret. */
function ed2Mark(value,start,end,mark){
  const n=mark.length,has=k=>n===2?k>=2:k===1||k>=3,runs=(s,back)=>{let k=0;while(s[back?s.length-1-k:k]==='*')k++;return k};
  if(value.slice(start,end).includes('\n')){   // several lines: each one's words, without its mark
    const part=value.slice(start,end).split('\n').map(l=>/^(\s*(?:(?:[-*+]|\d+[.)]|#{1,6}|>)\s+)*)(.*?)(\s*)$/.exec(l)),full=part.filter(p=>p[2]),on=full.length&&full.every(p=>p[2].length>2*n&&has(Math.min(runs(p[2]),runs(p[2],true))));
    const text=part.map(p=>p[1]+(!p[2]?'':on?p[2].slice(n,-n):mark+p[2]+mark)+p[3]).join('\n');return {from:start,to:end,text,start,end:start+text.length};
  }
  const word=c=>!!c&&(/[\p{L}\p{N}_]/u.test(c)||c>=ED2_HALF[0]&&c<=ED2_HALF[1]),caret=start===end;let s=start,e=end;
  if(caret){while(word(value[s-1]))s--;while(word(value[e]))e++;if(s===start||e===end)s=e=start}
  while(s<e&&/\s/.test(value[s]))s++;while(e>s&&/\s/.test(value[e-1]))e--;
  const inner=value.slice(s,e),out=Math.min(runs(value.slice(Math.max(0,s-3),s),true),runs(value.slice(e,e+3))),ins=Math.min(runs(inner),runs(inner,true));
  const back=(from,to,text,by)=>{const at=by<0?from:s+n;return caret?{from,to,text,start:start+by,end:start+by}:{from,to,text,start:at,end:at+(by<0?text.length:inner.length)}};
  if((inner||out>=n)&&has(out))return back(s-n,e+n,inner,-n);
  if(inner.length>2*ins&&has(ins))return back(s,e,inner.slice(n,-n),-n);
  return back(s,e,mark+inner+mark,n);
}
function ed2Link(value,start,end){
  const t=value.slice(start,end);if(/^(https?:\/\/|mailto:)\S+$/i.test(t))return {from:start,to:end,text:`[](${t})`,start:start+1,end:start+1};
  const text=`[${t}]()`,at=t?start+t.length+3:start+1;return {from:start,to:end,text,start:at,end:at};
}
const ed2Plain=s=>String(s).replace(/\]\([^)]{0,2000}\)/g,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
/** The line of a Markdown source that holds words read in the drawn page; frac: how far down the page they stood, for words that come twice. 0: not found. */
function ed2LineOf(text,words,frac=0){
  const want=ed2Plain(words).slice(0,80);if(!want)return 0;
  const lines=text.split('\n'),guess=frac*lines.length;let best=0,far=Infinity;
  lines.forEach((l,i)=>{const p=ed2Plain(l.replace(ED2_ITEM,''));if(!p||!(p.startsWith(want)||p.length>=8&&want.startsWith(p)||p===want))return;const d=Math.abs(i-guess);if(d<far){far=d;best=i+1}});
  return best;
}
/** The link of a picture that lies beside the file. */
function ed2Href(name){return encodeURIComponent(name).replace(/[!'()*]/g,c=>'%'+c.charCodeAt(0).toString(16).toUpperCase())}
/** pieces of file_edit_regions put together: picks[i] is mine, theirs or both for the i-th place. */
function ed2Join(pieces,picks){
  let k=0;const out=pieces.map(p=>{if(p.same!==undefined)return p.same;const w=picks[k++],nl=s=>s&&!/[\r\n]$/.test(s)?s+'\n':s;return w==='mine'?p.mine:w==='theirs'?p.theirs:nl(p.theirs)+p.mine}).filter(Boolean);
  return out.map((p,i)=>i===out.length-1||/[\r\n]$/.test(p)?p:p+'\n').join('');
}
/* ---- end of text helpers ---- */

/* ---- Where you were reading ---- */
function ed2Scroller(node){
  for(let n=node;n&&n!==document.body&&n.nodeType===1;n=n.parentElement){const s=getComputedStyle(n);if(/auto|scroll/.test(s.overflowY)&&n.scrollHeight>n.clientHeight+2)return n}
  return null;
}
/** How many characters of root's text stand above the height y (from the top of the window). */
function ed2CharsAbove(root,y){
  const nodes=[],w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let n,all=0;while((n=w.nextNode())){nodes.push([all,n]);all+=n.nodeValue.length}
  if(!all)return 0;
  const range=document.createRange(),low=i=>{   // the lower edge of the character at i; a line end may have no box of its own: the next one tells
    for(let k=i;k<Math.min(all,i+400);k++){let a=0,b=nodes.length-1;while(a<b){const m=(a+b+1)>>1;if(nodes[m][0]<=k)a=m;else b=m-1}
      const [from,node]=nodes[a];range.setStart(node,k-from);range.setEnd(node,k-from+1);const r=range.getBoundingClientRect();if(r.height)return r.bottom}
    return Infinity;
  };
  let a=0,b=all;while(a<b){const m=(a+b)>>1;if(low(m)>y)b=m;else a=m+1}
  return a;
}
/** The line of the file that a preview box shows at its top, or the search hit on screen: {line, how: 'hit' or 'top'}. null: nothing scrolled, so the start. */
function ed2At(box){
  try{
    const s=box&&box._ww;if(!s||typeof s.text!=='string')return null;
    const text=edToEditor(s.text),lineAt=n=>edLineCount(s.text.slice(0,n));
    if(s.card&&s.card._line)return {line:+s.card._line.dataset.line,how:'hit'};
    const scroller=ed2Scroller(box.querySelector('.rd-log,pre,.md-body,.ww-code')||box),view=scroller?scroller.getBoundingClientRect():{top:0,bottom:innerHeight},top=Math.max(0,view.top),bottom=Math.min(innerHeight,view.bottom);
    const seen=n=>{const r=n.getBoundingClientRect();return r.height>0&&r.bottom>top+2&&r.top<bottom-2},hit=[...box.querySelectorAll('.ww-on,mark.hl')].find(seen),start=box.getBoundingClientRect().top>=top-4&&!(scroller&&scroller.scrollTop>4);
    const rows=[...box.querySelectorAll('.rd-row,.rd-l')],lines=rows.length?[]:[...box.querySelectorAll('.ww-line')],on=[...rows,...lines].find(n=>['rd-on','rd-here','ww-on'].some(c=>n.classList.contains(c))&&!(n._n&&!n._n.up)&&seen(n));   // set out JSON, a log, the line that Find in files opened
    if(!hit&&!on&&start)return null;
    const how=hit?'hit':'top';
    if(rows.length){const n=on||rows.find(seen);return n?{line:n._n?lineAt(n._n.k<0?n._n.a:n._n.k):n._line+1,how:on?'hit':how}:null}
    if(lines.length){
      const l=hit?hit.closest('.ww-line'):on;if(l)return {line:+l.dataset.line,how:'hit'};
      let a=0,b=lines.length-1;while(a<b){const m=(a+b)>>1;if(lines[m].getBoundingClientRect().bottom>top+4)b=m;else a=m+1}return {line:+lines[a].dataset.line,how};
    }
    const body=box.querySelector('.md-body');
    if(body){   // a drawing's words for a screen reader stand nowhere in the source, a formula's look different there: the next part tells
      const kids=[...body.querySelectorAll('.md-h,p,li,tr,pre')].filter(n=>!n.closest('.dg')),from0=hit?-1:kids.findIndex(n=>{const r=n.getBoundingClientRect();return r.height&&r.top>=top-4&&r.top<bottom}),tries=hit?[hit.closest('.md-h,p,li,tr,pre')]:from0>=0?kids.slice(from0,from0+12):[kids.filter(seen).pop()],all=body.getBoundingClientRect();
      for(const at of tries)if(at){
        const frac=Math.max(0,(at.getBoundingClientRect().top-all.top)/(all.height||1)),from=at.tagName==='PRE'&&!hit&&at===tries[0]?ed2CharsAbove(at,top+4):0;
        const words=at.tagName==='TR'?at.firstElementChild?.textContent||'':(at.tagName==='LI'?at.querySelector('span,p')||at:at).textContent.slice(from).trim().split('\n')[0],line=ed2LineOf(text,words,frac);if(line)return {line,how};
      }
      return null;
    }
    const pre=box.querySelector('pre.preview-text');if(!pre||pre.textContent.length!==s.text.length)return null;
    if(hit){const r=document.createRange();r.setStart(pre,0);r.setEndBefore(hit);return {line:lineAt(r.toString().length),how}}
    return {line:lineAt(ed2CharsAbove(pre,top+6)),how};
  }catch(e){return null}
}
function ed2Place(anchor){return typeof wwPlaces==='undefined'?null:wwPlaces.find(p=>p.anchor===anchor)||null}
/** For the card in Who wrote this: opens the editor at a line, or null where this person has no Edit. */
function ed2Here(box,line){
  const p=typeof wwPlaces==='undefined'?null:wwPlaces.find(x=>x.box===box),b=p&&p.anchor._ed;if(!b||b.hidden)return null;
  return ()=>{const f=b._file();if(!f)return;const d=box.closest('dialog');if(d&&d.open)shut(d);return edOpen(f,false,false,{line,how:'hit'})};
}

/* ---- Drafts in this browser ---- */
function ed2Hub(){return ED2_DRAFT+location.pathname.replace(/[^/]*$/,'')+'|'}
async function ed2Who(){const w=typeof portalWho==='function'?await portalWho():null;return w?(w.hub_account?'hub-account':String(w.user||w.name||'')):''}
function ed2Slot(who,project,path){return ed2Hub()+encodeURIComponent(who)+'|'+project+'|'+path}
function ed2DraftGet(who,project,path){
  if(!who)return null;
  try{const d=JSON.parse(localStorage.getItem(ed2Slot(who,project,path))||'null');return d&&typeof d.text==='string'&&Number.isInteger(d.rev)&&Date.now()-d.at<ED2_DAYS*86400000?d:null}catch(e){return null}
}
function ed2DraftDrop(who,project,path){try{localStorage.removeItem(ed2Slot(who,project,path))}catch(e){}}
/** What was typed and not saved, the newest first: [{project, path, d}]. Those past their time go, whoever's they are. */
function ed2Drafts(who){
  const out=[],mine=who?ed2Slot(who,'','').slice(0,-1):'',old=[];
  try{
    for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(!k||!k.startsWith(ED2_DRAFT))continue;let d=null;try{d=JSON.parse(localStorage.getItem(k))}catch(e){}
      if(!d||!(Date.now()-d.at<ED2_DAYS*86400000)){old.push(k);continue}
      if(mine&&k.startsWith(mine)){const rest=k.slice(mine.length),n=rest.indexOf('|');if(n>0)out.push({project:rest.slice(0,n),path:rest.slice(n+1),d})}}
    for(const k of old)localStorage.removeItem(k);
  }catch(e){}
  return out.sort((a,b)=>b.d.at-a.d.at);
}
function ed2Keep(st){   // now: after a pause in typing, and when the page may go away
  const t=st&&st.two;if(!t||!t.who)return;clearTimeout(t.keep);t.keep=0;
  if(!st.access.may_edit||st.ta.readOnly)return;
  const {project_id:p,path}=st.file,text=edFromEditor(st.ta.value,st.eol);
  if(st.newFile?text==='':st.ta.value===edToEditor(st.original)){if(t.kept)ed2DraftDrop(t.who,p,path);t.kept=false;return}
  try{
    if(text.length>ED2_DRAFT_MAX)throw Error('large');
    localStorage.setItem(ed2Slot(t.who,p,path),JSON.stringify({rev:st.base,text,fresh:!!st.newFile,at:Date.now(),by:st.session,pics:[...ed2Used(st).map(x=>x.path),...t.lost]}));t.kept=true;
  }catch(e){if(!t.told){t.told=true;notice('This browser cannot keep a copy of what you type here. Save it now and then.',true)}}
}
/** Called while a file opens: what was typed before, and what it was typed on. null: nothing, or it is in the file already. */
async function ed2Back(file,newFile,text){
  const who=await ed2Who();ed2Drafts(who);const d=ed2DraftGet(who,file.project_id,file.path);if(!d)return null;
  if(newFile?!d.text:edToEditor(d.text)===edToEditor(text)){ed2DraftDrop(who,file.project_id,file.path);return null}
  const got={text:d.text,base:file.revision,original:text,newFile,older:false,gone:false,by:/^portal-edit-[0-9a-f]{12}$/.test(d.by)?d.by:'',lost:Array.isArray(d.pics)?d.pics.filter(x=>typeof x==='string'):[]};
  if(newFile||d.rev===file.revision)return got;
  if(d.fresh)return {...got,base:d.rev,original:'',newFile:true,older:true};   // a new file, and somebody made one with its name meanwhile
  try{
    const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:d.rev,include_base64:false});
    if(typeof r.text!=='string')got.gone=true;else if(r.text!==text)Object.assign(got,{base:d.rev,original:r.text,older:true});
  }catch(e){if(e.unreachable)throw e;got.gone=true}
  return got;
}

/* ---- The editor's own row, bar and preview ---- */
function ed2Button(label,fn,title,cls='sm ghost'){const b=el('button',label,cls);b.type='button';if(title){b.title=title;b.setAttribute('aria-label',title)}b.onclick=fn;return b}
function ed2Chip(label,title,on,fn){const b=ed2Button(label,fn,title,'chip sm');b.setAttribute('aria-pressed',String(on));return b}
function ed2Build(st,back){
  const d=st.dialog,md=typeof mdIs==='function'&&mdIs(st.file.path),t=st.two={md,hits:[],at:-1,q:'',fresh:true,from:0,match:false,word:false,pics:new Map(),lost:back?back.lost:[],urls:new Map(),view:false,who:'',kept:false,keep:0,undo:null};
  ed2Who().then(w=>{t.who=w;if(ed===st)ed2Keep(st)});
  const tools=t.tools=el('div',undefined,'ed2-tools'),work=t.work=el('div',undefined,'ed2-work'),pair=t.pair=el('div',undefined,'ed2-pair');
  st.code.before(tools,ed2Bar(st),work);work.append(pair);pair.append(st.code);
  if(md){
    const g=el('div',undefined,'ed2-group');g.setAttribute('role','group');g.setAttribute('aria-label','Write or preview');
    t.write=ed2Chip('Write','',true,()=>ed2View(st,false));t.preview=ed2Chip('Preview','',false,()=>ed2View(st,true));g.append(t.write,t.preview);tools.append(g);
    t.shown=el('div',undefined,'ed2-view');t.shown.hidden=true;t.shown.tabIndex=0;t.shown.setAttribute('role','region');t.shown.setAttribute('aria-label','Preview of '+st.file.path);pair.append(t.shown);
  }
  t.find=ed2Button('Find',()=>ed2Open(st,'find'),'Find and replace');t.find.setAttribute('aria-expanded','false');t.find.setAttribute('aria-controls','ed2-bar');
  const pick=prefGet(ED2_WRAP,null)||{},prose=md||!st.lang&&/(^|\/)(readme|licen[cs]e|copying|notice|authors|changelog|todo|notes)$|\.(txt|text|rst|adoc|log)$/i.test(st.file.path);t.kind=prose?'prose':'code';
  const wrap=typeof pick[t.kind]==='boolean'?pick[t.kind]:prose||innerWidth<=760;
  t.wrap=ed2Chip('Wrap','Wrap long lines',wrap,()=>ed2Wrap(st,!st.wrap,true));
  const end=el('div',undefined,'ed2-group ed2-end');end.append(t.find,t.wrap);tools.append(end);
  t.marks=el('pre',undefined,'ed-hl ed2-marks');t.marks.setAttribute('aria-hidden','true');t.marks.hidden=true;st.ta.before(t.marks);
  const may=st.access.may_edit&&!st.access.archived;
  if(md&&may&&typeof moreMenu==='function')end.append(ed2Format(st));
  ed2Wrap(st,wrap);
  st.ta.addEventListener('scroll',()=>{ed2Scroll(st);ed2Follow(st)},{passive:true});
  st.ta.addEventListener('input',()=>ed2Typed(st));
  st.ta.addEventListener('blur',()=>{t.fresh=true;t.from=st.ta.selectionStart});
  st.ta.addEventListener('beforeinput',e=>{   // a phone's keyboard may name no key: Enter comes as a line break
    if(e.inputType!=='insertLineBreak'||!md||st.ta.readOnly||e.isComposing)return;const r=ed2Enter(st.ta.value,st.ta.selectionStart,st.ta.selectionEnd);if(r){e.preventDefault();edReplace(r)}
  });
  d.addEventListener('keydown',e=>{
    if(!(e.ctrlKey||e.metaKey)||e.altKey||e.shiftKey||st.mode!=='edit')return;
    const k=e.key.toLowerCase();if(k==='f'||k==='g'){e.preventDefault();e.stopPropagation();ed2Open(st,k==='f'?'find':'line')}
  });
  st.ta.addEventListener('paste',e=>{const files=ed2Files(e.clipboardData);if(!files.length||[...(e.clipboardData.types||[])].includes('text/plain'))return;e.preventDefault();ed2Pictures(st,files).catch(x=>notice(x.message,true))});   // a spreadsheet's cells come as text and as a picture: the text goes in
  const files=e=>[...(e.dataTransfer&&e.dataTransfer.types||[])].includes('Files');
  d.addEventListener('dragover',e=>{if(files(e)){e.preventDefault();e.stopPropagation()}});
  d.addEventListener('drop',e=>{   // never let the browser leave the portal, and what was typed, for a dropped file
    if(!files(e))return;e.preventDefault();e.stopPropagation();if(st.mode!=='edit')return;
    const pics=ed2Files(e.dataTransfer);if(!pics.length||!md){notice(md?'Only pictures can go into the text.':'A file cannot be dropped into this text. Close the editor to upload it.');return}
    ed2Pictures(st,pics).catch(x=>notice(x.message,true));
  });
  if(back)ed2Note(st,back);
}
function ed2Note(st,back){
  const p=edNote('What you typed before is back.'+(back.older?' The file has changed since: your changes are put together with the others when you review.':'')+' ','info'),b=el('button','Start fresh','sm');
  b.type='button';b.onclick=busyHandler(b,()=>ed2Fresh(st));p.append(b);
  if(back.gone)edNote('The hub no longer keeps the version you typed on. Read the whole review before you save: it shows your text against the file as it is now.','warn');
  if(back.lost.length)edNote(`Pictures are not kept with it: add ${back.lost.map(x=>x.split('/').pop()).join(', ')} again, or take the link out.`,'warn');
}
/** Drop the draft and open the file as it is, with Undo for ten seconds. */
async function ed2Fresh(st){
  const {who}=st.two,{project_id:p,path}=st.file;ed2Keep(st);const was=ed2DraftGet(who,p,path)||{rev:st.base,text:edFromEditor(st.ta.value,st.eol),fresh:st.newFile,at:Date.now(),pics:[]};
  const proj=await api('get_project',{project_id:p,history:false}),there=Object.prototype.hasOwnProperty.call(proj.manifest||{},path),file={...st.file,revision:proj.revision,hash:(proj.manifest||{})[path]||'',size:undefined};
  if(ed!==st)return;
  const keep=()=>{try{localStorage.setItem(ed2Slot(who,p,path),JSON.stringify({...was,at:Date.now()}))}catch(e){}};
  edClose(true);ed2DraftDrop(who,p,path);try{await edOpen(file,!there)}catch(e){keep();throw e}   // the hub did not answer: nothing is given up yet
  notice('You start from the file as it is.',false,{ms:typeof UNDO_MS==='number'?UNDO_MS:10000,action:{label:'Undo',run:async()=>{
    if(ed&&ed.file.path===path&&ed.file.project_id===p&&edDirty()){notice('You have typed something new since, so that stays.',true);return}
    if(ed&&!(ed.file.path===path&&ed.file.project_id===p)&&edDirty()){notice('Save or close the file that is open first.',true);return}
    if(ed)edClose(true);
    keep();await edOpen(file,!there);
  }}});
}
/** Go to where the person was reading. Answers whether it did. */
function ed2Start(at){
  const st=ed;if(!st||!st.two||!at||!(at.line>1))return false;
  const pos=ed2LineStart(st.ta.value,at.line);st.ta.setSelectionRange(pos,pos);ed2Reveal(st,pos,at.how==='top'?'top':'middle');return true;
}
/* Where a position of the text stands inside the text box: {top, left, high}. */
function ed2Spot(st,pos){
  const {ta}=st,v=ta.value,box=el('pre',undefined,'ed-hl ed2-mirror'),mark=el('span',(/^\S{1,80}/.exec(v.slice(pos,pos+80))||['x'])[0]),ls=st.wrap?0:v.lastIndexOf('\n',pos-1)+1;
  box.setAttribute('aria-hidden','true');if(st.wrap){box.classList.add('ed2-wrapped');box.style.width=ta.clientWidth+'px'}
  box.append(v.slice(ls,pos),mark);ta.parentNode.append(box);
  let top=mark.offsetTop||0;const left=mark.offsetLeft||0,high=mark.offsetHeight||20;box.remove();
  if(!st.wrap){const n=edLineCount(v),pad=20,own=parseFloat(getComputedStyle(ta).lineHeight)||21,each=ta.scrollHeight>ta.clientHeight+2?(ta.scrollHeight-pad)/n:own;top+=(edLineCount(v.slice(0,ls))-1)*each}   // the drawn height of a line, so that a long file does not drift
  return {top,left,high};
}
function ed2Reveal(st,pos,how='middle'){
  const {ta}=st,w=ed2Spot(st,pos),h=ta.clientHeight||0,wide=ta.clientWidth||0;
  if(how==='top')ta.scrollTop=Math.max(0,w.top-10);
  else if(w.top<ta.scrollTop+w.high||w.top>ta.scrollTop+h-2*w.high)ta.scrollTop=Math.max(0,w.top-h/3);
  if(w.left<ta.scrollLeft+20||w.left>ta.scrollLeft+wide-60)ta.scrollLeft=w.left<wide-60?0:Math.max(0,w.left-wide/3);
  edScroll();ed2Scroll(st);
}
function ed2Scroll(st){st.two.marks.style.transform=`translate(${-st.ta.scrollLeft}px,${-st.ta.scrollTop}px)`}
/* ---- Wrap ---- */
function ed2Wrap(st,on,chosen){
  const {ta,two:t}=st,top=chosen?ed2TopPos(st):0;st.wrap=on;ta.wrap=on?'soft':'off';st.code.classList.toggle('is-wrap',on);t.wrap.setAttribute('aria-pressed',String(on));edPaint(true);ed2Paint(st);
  if(chosen){prefSet(ED2_WRAP,{...(prefGet(ED2_WRAP,null)||{}),[t.kind]:on});ed2Reveal(st,top,'top')}
}
function ed2TopPos(st){   // the start of the first line on screen
  const {ta}=st,v=ta.value;if(!(ta.scrollTop>4))return 0;
  if(!st.wrap)return ed2LineStart(v,Math.floor(ta.scrollTop/((ta.scrollHeight-20)/edLineCount(v)))+1);
  const box=el('pre',undefined,'ed-hl ed2-mirror ed2-wrapped');box.style.width=ta.clientWidth+'px';box.textContent=v+'\n';ta.parentNode.append(box);
  const n=ed2CharsAbove(box,box.getBoundingClientRect().top+ta.scrollTop+14);box.remove();return v.lastIndexOf('\n',n-1)+1;
}
/* ---- Find, Replace, Go to line ---- */
function ed2Bar(st){
  const t=st.two,bar=t.bar=el('div',undefined,'ed2-bar'),may=st.access.may_edit&&!st.access.archived;bar.id='ed2-bar';bar.hidden=true;bar.setAttribute('role','search');bar.setAttribute('aria-label','Find in this file');
  const box=(name,cls)=>{const i=el('input',undefined,cls);i.type='text';i.setAttribute('aria-label',name);i.placeholder=name;i.autocomplete='off';i.spellcheck=false;i.setAttribute('autocapitalize','off');return i};
  const q=t.box=box('Find','ed2-q'),by=t.by=box('Replace with','ed2-q'),line=t.line=box('Line','ed2-line');line.inputMode='numeric';
  t.said=el('span','','muted small-note ed2-said');t.said.setAttribute('role','status');
  const flip=(b,key)=>{b.onclick=()=>{t[key]=!t[key];b.setAttribute('aria-pressed',String(t[key]));ed2Search(st)}};
  const aa=ed2Chip('Aa','Match capital letters',false),word=ed2Chip('Word','Whole words only',false);flip(aa,'match');flip(word,'word');
  const prev=ed2Button('↑',()=>ed2Go(st,-1),'Previous match'),next=ed2Button('↓',()=>ed2Go(st,1),'Next match'),shut_=ed2Button('',()=>ed2Shut(st,true),'Close find');
  shut_.append(icon('x'));
  const row1=t.row1=el('div',undefined,'ed2-row'),row2=t.row2=el('div',undefined,'ed2-row'),row3=t.row3=el('div',undefined,'ed2-row');row2.hidden=row3.hidden=true;
  const more=ed2Button('Replace',()=>{row2.hidden=!row2.hidden;more.setAttribute('aria-expanded',String(!row2.hidden));if(!row2.hidden)by.focus()},'','sm ghost');more.setAttribute('aria-expanded','false');
  row1.append(q,t.said,prev,next,aa,word,...(may?[more]:[]),ed2Button('Go to line',()=>ed2Open(st,'line'),'','sm ghost'),shut_);
  row2.append(by,ed2Button('Replace',()=>ed2One(st),'Replace this match','sm'),ed2Button('Replace all',()=>ed2Every(st),'','sm'));
  const go=()=>ed2Jump(st);row3.append(line,ed2Button('Go',go,'Go to this line','sm'),ed2Button('Find',()=>ed2Open(st,'find'),'Find and replace'),ed2Button('Cancel',()=>ed2Shut(st,true),'','sm ghost'));
  let wait=0;q.oninput=()=>{clearTimeout(wait);if(st.ta.value.length>ED2_BIG)wait=setTimeout(()=>ed2Search(st),200);else ed2Search(st)};
  bar.addEventListener('keydown',e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();ed2Shut(st,true)}   // the bar, not the editor
    else if(e.key==='Enter'&&e.target===q){e.preventDefault();ed2Go(st,e.shiftKey?-1:1)}
    else if(e.key==='Enter'&&e.target===by){e.preventDefault();ed2One(st)}
    else if(e.key==='Enter'&&e.target===line){e.preventDefault();go()}
  });
  bar.append(row1,row2,row3);return bar;
}
function ed2Open(st,mode){
  const t=st.two,{ta}=st;if(st.mode!=='edit')return;
  if(t.view&&!(st.code.offsetWidth>0))ed2View(st,false);
  const was=t.bar.hidden;t.bar.hidden=false;t.find.setAttribute('aria-expanded','true');const line=mode==='line';t.row1.hidden=line;t.row3.hidden=!line;if(line)t.row2.hidden=true;
  t.bar.setAttribute('aria-label',line?'Go to a line':'Find in this file');
  if(line){t.line.value=String(edLineCount(ta.value.slice(0,ta.selectionStart)));t.line.placeholder='1 to '+edLineCount(ta.value);t.line.focus();t.line.select();return}
  const sel=ta.value.slice(ta.selectionStart,ta.selectionEnd);if(was||document.activeElement===ta){t.from=ta.selectionStart;t.fresh=true;if(sel&&sel.length<=200&&!sel.includes('\n'))t.box.value=sel}
  t.box.focus();t.box.select();ed2Search(st);
}
function ed2Shut(st,back){
  const t=st.two;if(t.bar.hidden)return false;
  const at=t.hits[t.at],line=t.row1.hidden;t.bar.hidden=true;t.find.setAttribute('aria-expanded','false');t.marks.hidden=true;t.marks.replaceChildren();
  if(back){st.ta.focus({preventScroll:true});if(at&&!line&&!t.fresh)st.ta.setSelectionRange(at[0],at[0]+at[1]);edCaret()}
  t.hits=[];t.at=-1;return true;
}
function ed2Next(hits,from){let a=0,b=hits.length;while(a<b){const m=(a+b)>>1;if(hits[m][0]<from)a=m+1;else b=m}return a}   // the first hit at or after a place
/** Look again; the first match from where the caret stood is shown. quiet: the text changed, so nothing moves. */
function ed2Search(st,quiet){
  const t=st.two;t.q=t.box.value;t.hits=ed2Find(st.ta.value,t.q,t);
  t.at=t.hits.length?ed2Next(t.hits,t.from)%t.hits.length:-1;
  if(quiet){if(t.at>=0&&t.hits[t.at][0]!==t.from)t.at=-1}else if(t.at>=0){t.fresh=false;ed2Reveal(st,t.hits[t.at][0])}
  ed2Say(st);ed2Paint(st);
}
function ed2Say(st,text){const t=st.two,n=t.hits.length;t.said.textContent=text||(!t.q?'':!n?'No match':t.at<0?countNoun(n,'match','matches'):`${(t.at+1).toLocaleString()} of ${n.toLocaleString()}`)}
function ed2Go(st,by){
  const t=st.two;if(t.box.value!==t.q||t.stale)ed2Look(st);const n=t.hits.length;if(!n){ed2Say(st);return}
  if(t.fresh||t.at<0){const i=ed2Next(t.hits,t.from+(by>0&&t.at>=0&&t.hits[t.at][0]===t.from?1:0));t.at=(by>0?i:i-1+n)%n;t.fresh=false}   // from the caret, once the text had the focus
  else t.at=(t.at+by+n)%n;
  t.from=t.hits[t.at][0];ed2Reveal(st,t.from);ed2Say(st);ed2Paint(st,true);
}
function ed2Look(st){const t=st.two;t.stale=false;t.q=t.box.value;t.hits=ed2Find(st.ta.value,t.q,t);if(t.at>=t.hits.length||t.at>=0&&t.hits[t.at][0]!==t.from)t.at=-1}
/** One change of the text that Undo takes back. A very large one the browser would insert too slowly: then Ctrl+Z is answered here. */
function ed2Put(st,r){
  const {ta}=st;if(r.to-r.from+r.text.length<=ED2_BIG)return edReplace(r);
  const before=ta.value,at=ta.selectionStart;ta.setRangeText(r.text,r.from,r.to,'end');st.two.undo={before,after:ta.value,at};ta.dispatchEvent(new Event('input'));ta.setSelectionRange(r.start,r.end);edCaret();
}
function ed2One(st){
  const t=st.two;if(t.box.value!==t.q||t.stale)ed2Look(st);if(t.at<0||t.fresh)return ed2Go(st,1);
  const [s,n]=t.hits[t.at],by=t.by.value,had=document.activeElement;ed2Put(st,{from:s,to:s+n,text:by,start:s+by.length,end:s+by.length});
  if(had&&had!==st.ta&&t.bar.contains(had))had.focus();t.from=s+by.length;t.fresh=false;ed2Look(st);t.at=t.hits.length?ed2Next(t.hits,t.from)%t.hits.length:-1;if(t.at>=0){t.from=t.hits[t.at][0];ed2Reveal(st,t.from)}
  ed2Say(st);ed2Paint(st);
}
function ed2Every(st){
  const t=st.two,had=document.activeElement;ed2Look(st);const n=t.hits.length,r=ed2All(st.ta.value,t.hits,t.by.value);if(!r){ed2Say(st);return}
  ed2Put(st,{...r,start:r.from,end:r.from});if(had&&had!==st.ta&&t.bar.contains(had))had.focus();
  t.from=r.from;ed2Look(st);t.at=-1;ed2Paint(st);ed2Say(st,'Replaced '+n.toLocaleString());
}
function ed2Jump(st){
  const n=parseInt(st.two.line.value,10),{ta}=st;if(!(n>0)){st.two.line.focus();return}
  const pos=ed2LineStart(ta.value,Math.min(n,edLineCount(ta.value)));ed2Shut(st,false);ta.focus({preventScroll:true});ta.setSelectionRange(pos,pos);ed2Reveal(st,pos);edCaret();
}
/** Draw what was found under the text: the thousand around the one you are at. moved: only that one changed. */
function ed2Paint(st,moved){
  const t=st.two,m=t.marks,v=st.ta.value,on=!t.bar.hidden&&!t.row1.hidden&&t.hits.length>0;m.hidden=!on;if(!on){m.replaceChildren();t.drawn=null;return}
  if(moved&&t.drawn&&t.at>=t.drawn[0]&&t.at<t.drawn[1]){for(const x of m.querySelectorAll('.on'))x.classList.remove('on');m.querySelectorAll('mark')[t.at-t.drawn[0]]?.classList.add('on');return}
  const a=Math.max(0,Math.min(t.at<0?0:t.at-ED2_MARKS/2,t.hits.length-ED2_MARKS)),b=Math.min(t.hits.length,a+ED2_MARKS),f=document.createDocumentFragment();let at=0;t.drawn=[a,b];
  for(let i=a;i<b;i++){const [s,n]=t.hits[i];f.append(v.slice(at,s),el('mark',v.slice(s,s+n),i===t.at?'on':''));at=s+n}
  f.append(v.slice(at,at+2000));m.classList.toggle('ed2-wrapped',!!st.wrap);m.style.width=st.wrap?st.ta.clientWidth+'px':'';m.replaceChildren(f);ed2Scroll(st);
}
/* ---- Typing ---- */
function ed2Typed(st){
  const t=st.two,now=Date.now();if(!t.keep)t.since=now;clearTimeout(t.keep);t.keep=setTimeout(()=>{if(ed===st)ed2Keep(st)},now-t.since>ED2_KEEP_MOST?0:ED2_KEEP_MS);   // also while somebody types on and on
  if(!t.bar.hidden&&t.hits.length+t.q.length){t.stale=true;t.marks.hidden=true;clearTimeout(t.look);t.look=setTimeout(()=>{if(ed!==st||t.bar.hidden||!t.stale)return;ed2Look(st);ed2Say(st);ed2Paint(st)},300)}
  if(t.view){clearTimeout(t.draw);t.draw=setTimeout(()=>{if(ed===st&&t.view)ed2Draw(st)},Math.max(200,4*(t.took||0)))}
}
/** The editor's keys, before its own (edKey). Answers whether the key is taken. */
function ed2Key(e){
  const st=ed,t=st&&st.two;if(!t||e.isComposing)return false;
  const {ta}=st,mod=(e.ctrlKey||e.metaKey)&&!e.altKey,k=e.key.toLowerCase(),take=r=>{e.preventDefault();e.stopPropagation();if(r)ed2Put(st,r);return true};
  if(e.key==='Escape'&&!t.bar.hidden){ed2Shut(st,true);return take()}
  if(ta.readOnly)return false;
  if(mod&&!e.shiftKey&&k==='z'&&t.undo&&ta.value===t.undo.after){const u=t.undo;t.undo=null;ta.value=u.before;ta.dispatchEvent(new Event('input'));ta.setSelectionRange(u.at,u.at);return take()}
  if(!t.md)return false;
  if(mod&&!e.shiftKey&&(k==='b'||k==='i'||k==='k'))return take(ed2Do(st,k));
  if(e.ctrlKey||e.metaKey||e.altKey)return false;
  if(e.key==='Enter'&&!e.shiftKey){const r=ed2Enter(ta.value,ta.selectionStart,ta.selectionEnd);return r?take(r):false}
  if(e.key==='Tab'&&!st.escaped){const r=ed2Tab(ta.value,ta.selectionStart,ta.selectionEnd,e.shiftKey);return r?take(r):false}
  return false;
}
function ed2Do(st,k){const {ta}=st,a=[ta.value,ta.selectionStart,ta.selectionEnd];return k==='b'?ed2Mark(...a,'**'):k==='i'?ed2Mark(...a,'*'):ed2Link(...a)}
function ed2Format(st){
  const m=moreMenu('ed2-format','Format','Format the text'),{ta}=st,mac=/Mac|iP(hone|ad)/.test(navigator.platform||'')?'⌘':'Ctrl+',put=(label,key,fn)=>{const b=el('button',label);b.type='button';if(key)b.append(el('small',' '+mac+key,'muted'));b.onclick=()=>{if(st.two.view&&!(st.code.offsetWidth>0))ed2View(st,false);fn()};m.menu.append(b)};
  put('Bold','B',()=>ed2Put(st,ed2Do(st,'b')));put('Italic','I',()=>ed2Put(st,ed2Do(st,'i')));put('Link','K',()=>ed2Put(st,ed2Do(st,'k')));
  const file=el('input');file.type='file';file.accept='image/*';file.multiple=true;file.hidden=true;file.onchange=()=>{const f=[...file.files];file.value='';ed2Pictures(st,f).catch(e=>notice(e.message,true))};m.wrap.append(file);
  put('Picture','',()=>file.click());
  const tab=shift=>{const a=[ta.value,ta.selectionStart,ta.selectionEnd];ed2Put(st,ed2Tab(...a,shift)||edTab(...(a[1]===a[2]?[a[0],ed2Lines(a[0],a[1]).ls,Math.max(ed2Lines(a[0],a[1]).ls+1,a[2])]:a.slice(0,3)),st.indent,shift))};
  put('Indent','',()=>tab(false));put('Outdent','',()=>tab(true));m.button.className='sm ghost';return m.wrap;
}
/* ---- Preview ---- */
function ed2Info(st){   // the files beside it, for links and pictures: asked for once
  const t=st.two;if(!t.info)t.info=api('get_project',{project_id:st.file.project_id,revision:st.base,history:false}).then(p=>t.files=p.manifest||{},e=>{t.info=null;throw e});return t.info;
}
function ed2View(st,on){
  const t=st.two;if(!t.md)return;t.view=on;t.shown.hidden=!on;t.pair.classList.toggle('is-preview',on);t.write.setAttribute('aria-pressed',String(!on));t.preview.setAttribute('aria-pressed',String(on));
  if(!on){st.ta.focus({preventScroll:true});ed2Paint(st);return}
  ed2Draw(st);if(!t.files)ed2Info(st).then(()=>{if(ed===st&&t.view)ed2Draw(st)},()=>{});
  if(!(st.code.offsetWidth>0)){ed2Shut(st,false);t.shown.focus({preventScroll:true})}else if(st.wrap){ed2Paint(st)}
  ed2Follow(st);
}
function ed2Draw(st){
  const t=st.two,v=st.ta.value,at=t.shown.scrollTop,start=performance.now();
  if(v.length>MD_MAX){t.shown.replaceChildren(el('p','This file is too long to preview here.','muted'));return}
  const files=t.files||{},id=st.file.project_id,ctx={path:st.file.path,has:p=>t.pics.has(p)||Object.prototype.hasOwnProperty.call(files,p),
    open:(p,anchor)=>openFileDialog({project_id:id,revision:st.base,path:p,hash:files[p],size:undefined,parts:false,...(anchor?{anchor}:{})}),
    image:p=>{if(!t.urls.has(p))t.urls.set(p,t.pics.has(p)?t.pics.get(p).url():api('read_file',{project_id:id,path:p,revision:st.base,include_text:false}).then(r=>r.content_base64?`data:${IMAGE_TYPES[fileExt(p)]};base64,${r.content_base64}`:null,e=>{t.urls.delete(p);throw e}));return Promise.resolve(t.urls.get(p))}};
  let node;try{node=mdBuild(mdParse(v),ctx)}catch(e){node=el('p','This text could not be drawn: '+e.message,'muted')}
  t.shown.replaceChildren(node);t.shown.scrollTop=at;t.took=performance.now()-start;
}
function ed2Follow(st){const t=st.two,{ta}=st;if(!t.view||!(st.code.offsetWidth>0))return;const all=ta.scrollHeight-ta.clientHeight;t.shown.scrollTop=all>0?(t.shown.scrollHeight-t.shown.clientHeight)*ta.scrollTop/all:0}
/* ---- Pictures ---- */
function ed2Files(data){return data?[...(data.files||[])].filter(f=>/^image\//.test(f.type||'')):[]}
async function ed2Pictures(st,list){
  if(!list.length||st.ta.readOnly)return;
  if(st.access.review==='propose'){notice('Your changes here wait for review, and a picture cannot go with them. Upload it on the project\'s Files first.',true);return}
  const t=st.two,dir=st.file.path.split('/').slice(0,-1).map(x=>x+'/').join(''),files=await ed2Info(st),links=[],now=new Date();
  for(const f of list){
    if(!IMAGE_TYPES[fileExt(f.name)]&&!/^image\/(png|jpeg|gif|webp|bmp|svg\+xml)$/.test(f.type)){notice(`${f.name||'This picture'} is of a kind the preview cannot show. Upload it as a file.`,true);continue}
    if(f.size>ED2_PIC_MAX){notice(`${f.name||'The picture'} is larger than ${fmtBytes(ED2_PIC_MAX)}. Upload it as a file.`,true);continue}
    const bytes=await f.arrayBuffer(),hash=await sha256(bytes);if(ed!==st)return;
    const same=Object.keys(files).find(p=>files[p]===hash&&p.startsWith(dir)&&!p.slice(dir.length).includes('/'))||[...t.pics].find(([p,x])=>x.hash===hash)?.[0];
    let path=same;
    if(!path){
      const kind={'image/png':'png','image/jpeg':'jpg','image/gif':'gif','image/webp':'webp','image/bmp':'bmp','image/svg+xml':'svg'}[f.type],lower=new Set([...Object.keys(files),...t.pics.keys()].map(p=>p.toLowerCase())),had=new Set(),named={name:String(f.name||'').replace(/[\\/:*?"<>|\0]/g,'-'),type:f.type};if(named.name&&!IMAGE_TYPES[fileExt(named.name)])named.name+='.'+kind;let name=duPasteName(named,now,had);
      while(lower.has((dir+name).toLowerCase())){had.add(name);name=duPasteName(named,now,had)}
      path=dir+name;const why=duPathProblem(path);if(why){notice(name+': '+why,true);continue}
      const type=IMAGE_TYPES[fileExt(name)]||f.type;t.pics.set(path,{hash,bytes,size:f.size,sent:false,url:()=>new Promise((y,n)=>{const r=new FileReader();r.onload=()=>y(`data:${type};base64,`+String(r.result).split(',')[1]);r.onerror=()=>n(Error('unreadable'));r.readAsDataURL(new Blob([bytes]))})});
      t.lost=t.lost.filter(x=>x!==path);
    }
    const base=path.split('/').pop();links.push(`![${(/^(screenshot|pasted)-\d/.test(base)?'Screenshot':base.replace(/\.[^.]*$/,'')).replace(/[[\]]/g,'')}](${ed2Href(base)})`);
  }
  if(!links.length||ed!==st)return;
  const {ta}=st,s=ta.selectionStart,text=links.join('\n');ed2Put(st,{from:s,to:ta.selectionEnd,text,start:s+text.length,end:s+text.length});
}
/** The new pictures whose link is still in the text: the others are left out. */
function ed2Used(st){const v=st.ta.value;return [...st.two.pics].filter(([p])=>ed2Linked(v,p)).map(([path,x])=>({path,...x,x}))}
function ed2Linked(v,p){const base=p.split('/').pop();return v.includes(ed2Href(base))||v.includes(base)}
/** Save was pressed: the pictures go up, and come back as edits for the same save. */
async function ed2Send(st){
  if(!st.two)return [];const list=ed2Used(st);if(!list.length)return [];
  if(st.access.review==='propose')throw Error('Your changes here wait for review, and a picture cannot go with them. Take its link out, or upload it first.');
  for(const p of list)if(!p.x.sent){await duPut(st.file.project_id,p.hash,p.bytes);p.x.sent=true}
  if(st.access.require_lock!=='off'&&st.access.locks!=='off'){const r=await api('lock_files',{project_id:st.file.project_id,locks:list.map(p=>({path:p.path,note:'Added in the portal'})),minutes:ED_LOCK_MINUTES,session:st.session,agent:'portal editor'});if(r.ok)st.lock=st.lock||r}
  return list.map(p=>({path:p.path,hash:p.hash}));
}
/** The save was refused: somebody may have put another file under a new picture's name since. Then the picture and its link get a free one; answers what to say. */
async function ed2Free(st){
  if(!st.two)return '';const used=ed2Used(st);if(!used.length)return '';
  const now=(await api('get_project',{project_id:st.file.project_id,history:false})).manifest||{},{ta,two:t}=st,said=[];if(ed!==st)return '';
  const lower=new Set([...Object.keys(now),...t.pics.keys()].map(p=>p.toLowerCase()));
  for(const {path,hash,x} of used)if(Object.prototype.hasOwnProperty.call(now,path)&&now[path]!==hash){
    const cut=path.lastIndexOf('/')+1,base=path.slice(cut),dot=base.lastIndexOf('.');let n=2,to;do{to=path.slice(0,cut)+base.slice(0,dot)+'-'+n+++base.slice(dot)}while(lower.has(to.toLowerCase()));
    lower.add(to.toLowerCase());t.pics.delete(path);t.pics.set(to,x);
    let v=ta.value;for(const was of new Set([ed2Href(base),base]))v=v.split(']('+was+')').join(']('+ed2Href(to.slice(cut))+')');
    if(v!==ta.value){ta.value=v;t.undo=null}said.push(`Somebody else added ${path} meanwhile, so your picture is called ${to.slice(cut)} now.`);
  }
  if(said.length){t.info=null;t.files=null;t.urls.clear();edPaint(true);ed2Keep(st)}
  return said.join(' ');
}
function ed2Unsent(st){if(st.two)for(const x of st.two.pics.values())x.sent=false}
/** For the review: what goes along with the text. */
function ed2With(st){
  if(!st.two)return [];const used=ed2Used(st),lost=st.two.lost.filter(p=>ed2Linked(st.ta.value,p)),out=[];
  if(used.length)out.push(el('p',`Saved with it: ${used.map(p=>`${p.path} (${fmtBytes(p.size)})`).join(', ')}.`,'ed-note info'));
  if(lost.length)out.push(el('p',`The text links to ${lost.join(', ')}, which was not kept with it and is not in the project.`,'ed-note warn'));
  return out;
}
/* ---- What file-editor.js calls when it changes what it shows ---- */
function ed2Show(on){const t=ed&&ed.two;if(!t)return;t.tools.hidden=t.work.hidden=!on;if(!on)ed2Shut(ed,false)}
function ed2Closed(st){   // saved, discarded, or nothing was changed
  const t=st.two;if(!t)return;for(const x of [t.keep,t.look,t.draw])clearTimeout(x);
  if(!t.who)return;const {project_id:p,path}=st.file,d=ed2DraftGet(t.who,p,path);if(d&&d.by===st.session)ed2DraftDrop(t.who,p,path);
}
/* ---- Both changed the same lines ---- */
async function ed2Settle(){
  const st=ed,box=st.review,text=edFromEditor(st.ta.value,st.eol);st.mode='settle';st.go.hidden=true;box.replaceChildren(...skelRows(3));
  const plain=why=>{st.noSettle=true;st.mode='review';edReviewPaint();if(why)box.prepend(el('p',why,'ed-note bad'));st.noSettle=false};
  let r;try{r=await api('file_edit_regions',{project_id:st.file.project_id,path:st.file.path,base_revision:st.base,text})}catch(e){if(ed===st&&st.mode==='settle')plain(e.message);return}
  if(ed!==st||st.mode!=='settle')return;
  const note=(t,tone)=>el('p',t,'ed-note '+(tone||''));
  if(r.deleted){
    const p=note(`${st.file.path} was deleted, or moved, while you were editing it. Nothing is saved yet.`,'warn'),b=el('button','Make it again with my text','sm'),row=el('div',undefined,'actions start');p.setAttribute('role','alert');
    b.type='button';b.onclick=busyHandler(b,()=>ed2Onto(st,r.revision,'',st.ta.value,true));row.append(b);box.replaceChildren(p,row);return;
  }
  const places=r.pieces?r.pieces.filter(p=>p.clash):[];if(!places.length)return r.pieces?ed2Onto(st,r.revision,r.latest,edToEditor(ed2Join(r.pieces,[]))):plain();
  const picks=places.map(()=>''),rows=[],left=el('p','','muted small-note');left.setAttribute('role','status');
  const paint=()=>{rows.forEach((bs,i)=>{for(const [k,b] of Object.entries(bs))b.setAttribute('aria-pressed',String(picks[i]===k))});const n=picks.filter(x=>!x).length;left.textContent=n?`${countNoun(n,'place')} left to choose.`:'All chosen. Next comes the review; nothing is saved yet.';st.go.hidden=n>0};
  const choice=(set,label,at)=>{const g=el('div',undefined,'ed2-group'),bs={};g.setAttribute('role','group');g.setAttribute('aria-label',label);for(const [k,name] of [['mine','Mine'],['theirs','Theirs'],['both','Both']]){const b=ed2Chip(name,'',false,()=>{set(k);paint()});if(k==='both')b.title='Theirs first, then mine';bs[k]=b;g.append(b)}if(at)rows.push(bs);return [g,bs]};
  const head=note(`Somebody else changed the same ${places.length===1?'place':'places'} since you opened ${st.file.path}. Choose what stays. Nothing is saved yet.`,'warn');head.setAttribute('role','alert');
  const parts=[head];
  if(places.length>2){const [g,bs]=choice(k=>{picks.fill(k)},'For all places');for(const b of Object.values(bs))b.removeAttribute('aria-pressed');const p=el('div',undefined,'ed2-every');p.append(el('span','For all places:','muted small-note'),g);parts.push(p)}
  let k=0,before='';
  for(const piece of r.pieces){
    if(piece.same!==undefined){before=piece.same;continue}
    const i=k++,sec=el('section',undefined,'ed2-place'),h=el('h3',places.length>1?`Place ${i+1} of ${places.length}`:'The place'),two=el('div',undefined,'ed2-two'),[g]=choice(x=>{picks[i]=x},`Place ${i+1}: what stays`,true);
    const near=before.replace(/\r/g,'').split('\n').filter(x=>x.trim()).slice(-1)[0];if(near)h.append(el('span',' after: '+[...near.trim()].slice(0,80).join(''),'muted small-note'));
    const side=(name,v)=>{const x=el('div'),pre=el('pre',v===''?'(taken out)':v.replace(/\r/g,''),'preview-text'+(v===''?' muted':''));pre.tabIndex=0;pre.setAttribute('aria-label',name);x.append(el('span',name,'ed-label'),pre);return x};
    two.append(side('Mine',piece.mine),side('Theirs',piece.theirs));sec.append(h,two,g);parts.push(sec);before='';
  }
  st.settled=()=>ed2Onto(st,r.revision,r.latest,edToEditor(ed2Join(r.pieces,picks)));
  st.go.textContent='Go on to the review';box.replaceChildren(...parts,left);paint();
  const first=rows[0]&&rows[0].mine;if(first)first.focus({preventScroll:true});
}
/** Go on from a newer revision with this text, and to its review. */
async function ed2Onto(st,revision,latest,text,again){
  st.base=revision;st.file={...st.file,revision};st.original=latest;st.newFile=!!again;st.two.info=null;st.two.files=null;st.two.urls.clear();
  if(latest)st.eol=edEol(latest).eol;
  if(text!==st.ta.value){st.ta.value=text;st.two.undo=null}
  edPaint(true);edMeta();ed2Keep(st);
  if(!edDirty()){edBackToEdit();notice('Nothing of yours is left to save: this is the file as it is now.');return}
  return edReview();
}
/* ---- Finding it, and leaving the page ---- */
addEventListener('pagehide',()=>{if(ed)ed2Keep(ed)});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&ed)ed2Keep(ed)});
async function ed2OpenDraft(x){
  const p=await api('get_project',{project_id:x.project,history:false}),hash=Object.prototype.hasOwnProperty.call(p.manifest||{},x.path)?p.manifest[x.path]:'';
  await edOpen({project_id:x.project,revision:p.revision,path:x.path,hash,size:undefined,parts:false},!hash);
}
let ed2Me='';if(typeof portalWho==='function')ed2Who().then(w=>{ed2Me=w;ed2Drafts(w)});
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>[{label:'Edit a file here',hint:'Files',words:'editor find and replace go to line wrap markdown preview write change text picture paste',run:run(()=>{
  const p=typeof wwHere==='function'?wwHere():null,b=p&&p.anchor._ed;if(b&&!b.hidden)return b.onclick();
  if(current&&currentView==='detail')showPane('files');else view('projects');
  notice('Open a text file, then press Edit above it.');
})},...ed2Drafts(ed2Me).slice(0,5).map(x=>({label:'Go on with '+x.path,hint:'Not saved',words:'draft typed not saved unsaved editor lost text back',run:run(()=>ed2OpenDraft(x))}))]);
