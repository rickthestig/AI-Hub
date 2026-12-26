/* Logs, and text too long to open whole (hub 1.302.0, docs/easier-to-read.md). The preview asks here for a log (rdKind in file-tree-view.js) and, before it
   says "too large", for any file over PREVIEW_TEXT_MAX that may be text (rdLong): that one is read by its lines (read_file start_line, line_count), never whole.
   - A window of lines with their numbers; Earlier and Later add to it, Start and End go there, a number goes to its line.
   - "Only lines with" and, in a log, "Errors and warnings" keep the lines that fit. In a long file the hub's answer comes in parts, so it says how
     far it has looked and can be stopped. A line that was found goes to its place in the file.
   - In a log a line that reads as an error or a warning carries that word at its side. It is told by the level the line names, else by its words.
   - The colour codes of a terminal are taken out. A very long line is cut; a press shows more of it.
   Text nodes only. Every top-level name starts with rd or RD. */
const RD_LONG_MAX=50*1024*1024,RD_PART=500,RD_LOOK=20000,RD_FOUND=2000,RD_LINE_CUT=2000,RD_LINE_MOST=200000;
const RD_NOT_TEXT=/^(zip|gz|tgz|bz2|xz|zst|7z|rar|tar|jar|war|whl|apk|dmg|iso|msi|exe|dll|so|dylib|bin|o|a|class|pyc|pdf|docx?|xlsx?|pptx?|odt|ods|odp|mp3|mp4|m4a|mov|avi|mkv|webm|wav|flac|ogg|woff2?|ttf|otf|eot|psd|ai|sqlite3?|db|parquet|npy|npz|pt|pth|onnx|safetensors|gguf|pkl|ipynb|canvas|csv|tsv|tab|glb|blend|stl|heic|tiff?)$/;
/** 'error', 'warning' or '' for one line of a log. */
function rdLevel(line){
  const head=line.slice(0,400),named=/(?:^|[\s[(|"'<:=])(TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ERR|FATAL|CRITICAL|SEVERE|PANIC|EMERG|ALERT)(?=$|[\s\])|"'>:,])/.exec(head)||/\blevel"?\s*[=:]\s*"?(trace|debug|info|notice|warn|warning|error|err|fatal|critical|panic)\b/i.exec(head)||/^\S*\s?\[(trace|debug|info|notice|warn|warning|error|err|fatal|critical)\]/i.exec(head);
  if(named){const n=named[1].toUpperCase();return /^WARN/.test(n)?'warning':/^(TRACE|DEBUG|INFO|NOTICE)$/.test(n)?'':'error'}
  if(/\b(?:0|no|without|zero)\s+(?:\w+\s+)?(?:errors?|failures?|failed|warnings?)\b|\b(?:errors?|failures?|failed|warnings?)\s*[=:]\s*0\b/i.test(head))return '';
  if(/\b(?:error|errors|fatal|critical|traceback|panic|panicked|unhandled|segfault|exception|failed|failure|npm ERR!)\b/i.test(head)||/\b\w*(?:Error|Exception)\b/.test(head))return 'error';
  return /\bwarn(?:ing|ings)?\b|\bdeprecated\b/i.test(head)?'warning':'';
}
function rdSplitLines(text){const l=text.split(/\r\n|\n|\r/);if(l[l.length-1]==='')l.pop();return l}
/* The hub ends a line at a few more signs (a form feed, the line sign of Unicode ...). The parts of a long file are asked for by its count, so they are cut as it cuts them. */
const RD_HUB_ENDS=new RegExp('\\r\\n|[\\n\\r\\v\\f'+[0x1C,0x1D,0x1E,0x85,0x2028,0x2029].map(c=>String.fromCharCode(c)).join('')+']');
function rdHubLines(text){const l=text.split(RD_HUB_ENDS);if(l[l.length-1]==='')l.pop();return l}
function rdLog(box,file,text,words){
  if(!text)return false;
  const lines=rdSplitLines(text),body=el('div',undefined,'fv-body'),src={total:lines.length,async part(from,n){return lines.slice(from,from+n)}};
  const draw=v=>{if(v==='raw')body.replaceChildren(fvRaw(file,text,words));else rdLines(body,src,{log:true,words,alive:()=>body.isConnected!==false,label:file.path})};
  box.replaceChildren(fvBar([['shown','Lines'],['raw','Raw text']],fvViewGet(),k=>{fvViewSet(k);draw(k)},'How this file shows'),body);draw(fvViewGet());
  return true;
}
/** A file too large for the ordinary preview: true when it is shown here. */
async function rdLong(box,file,words){
  if(file.parts||file.size==null||file.size<=PREVIEW_TEXT_MAX||file.size>RD_LONG_MAX||IMAGE_TYPES[fileExt(file.path)]||RD_NOT_TEXT.test(fileExt(file.path)))return false;
  const seq=box._seq,mine=()=>box._seq===seq,ask=(from,n)=>api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,include_base64:false,start_line:from+1,line_count:n});
  let first;
  try{first=await ask(0,RD_PART)}catch(e){if(mine()&&/binary|stored in parts/i.test(e.message))return false;if(!mine())return true;throw e}
  if(!mine())return true;
  if(typeof first.text!=='string'||first.text.includes('\0'))return false;
  const src={total:first.total_lines,async part(from,n){const r=from===0&&n===RD_PART?first:await ask(from,n);return rdHubLines(r.text)}},body=el('div',undefined,'fv-body');
  box.replaceChildren(el('p',`A large file, ${fmtBytes(file.size)}: it opens in parts. Download has all of it.`,'muted small-note rd-why'),body);
  await rdLines(body,src,{log:rdKind(file.path)==='log'||/\.txt$/i.test(file.path)&&rdSplitLines(first.text).filter(l=>/\b(INFO|DEBUG|WARN|WARNING|ERROR)\b/.test(l)).length>20,words:[],look:(words||[])[0]||'',at:file.line||0,alive:mine,label:file.path});
  return true;
}
/** src: {total, part(from, n): the lines, from counted from 0}. o: log, words to mark, look: a word to start with, alive(): is this still what the box shows. */
async function rdLines(body,src,o){
  const st={from:0,to:0,seq:0,only:'',bad:false,busy:false},list=el('div',undefined,'rd-log'),said=el('span','','muted small-note rd-said'),top=el('div',undefined,'rd-top'),stop=el('button','Stop','sm');
  list.tabIndex=0;list.setAttribute('role','region');list.setAttribute('aria-label',(o.log?'Log: ':'Text: ')+o.label);said.setAttribute('role','status');stop.type='button';stop.hidden=true;
  const button=(t,cls,fn)=>{const b=el('button',t,cls);b.type='button';b.onclick=run(fn);return b},ok=seq=>st.seq===seq&&o.alive();
  const line=(text,n,go)=>{
    const t=fvPlain(text),level=o.log?rdLevel(t):'',row=el('div',undefined,'rd-l'+(level?' rd-l-'+level:'')),num=el(go?'button':'span',String(n+1),'rd-num'),words=el('span',undefined,'rd-text');
    if(go){num.type='button';num.title='Show this line in its place';num.setAttribute('aria-label',`Line ${n+1}: show it in its place`);num.onclick=run(()=>place(n))}
    row.append(num);if(level)row.append(el('span',level==='error'?'Error':'Warn','rd-level'));
    words.append(t.length>RD_LINE_CUT?t.slice(0,RD_LINE_CUT):t);row.append(words);
    if(t.length>RD_LINE_CUT){const m=el('button',`Show more of this line (${t.length.toLocaleString()} characters)`,'link-button');m.type='button';m.onclick=()=>{words.textContent=t.slice(0,RD_LINE_MOST);if(t.length>RD_LINE_MOST)m.replaceWith(el('span',` The first ${RD_LINE_MOST.toLocaleString()} characters.`,'muted'));else m.remove()};row.append(' ',m)}
    row._line=n;return row;
  };
  const edge=(t,fn)=>{const d=el('div',undefined,'actions start rd-edge');d.append(button(t,'sm',fn));return d};
  const facts=()=>{said.textContent=src.total?`Lines ${(st.from+1).toLocaleString()} to ${st.to.toLocaleString()} of ${src.total.toLocaleString()}`:'Nothing in it'};
  const frame=()=>{
    for(const e of list.querySelectorAll('.rd-edge'))e.remove();
    if(st.from>0)list.prepend(edge(`Earlier ${Math.min(RD_PART,st.from)} lines`,()=>add(-1)));
    if(st.to<src.total)list.append(edge(`Later ${Math.min(RD_PART,src.total-st.to)} lines`,()=>add(1)));
    facts();
  };
  const mark=root=>o.words&&o.words.length?markWords(root,o.words):null;
  const add=async way=>{
    if(st.busy)return;st.busy=true;const seq=st.seq;
    try{
      const from=way<0?Math.max(0,st.from-RD_PART):st.to,n=way<0?st.from-from:RD_PART,got=await src.part(from,n);if(!ok(seq))return;
      const rows=got.map((t,i)=>line(t,from+i)),keep=way<0?list.querySelector('.rd-l'):null,was=keep&&keep.getBoundingClientRect().top;
      for(const e of list.querySelectorAll('.rd-edge'))e.remove();
      if(way<0){list.prepend(...rows);st.from=from}else{list.append(...rows);st.to=from+got.length;if(!got.length)src.total=st.to}
      frame();if(keep){const moved=keep.getBoundingClientRect().top-was;if(moved)list.scrollTop+=moved}   // what you read stays where it was
      (way<0?keep:rows[0])?.scrollIntoView?.({block:'nearest'});list.focus({preventScroll:true});
    }finally{st.busy=false}
  };
  /** Show the window that holds line n (from 0), or the end. */
  const place=async(n,end)=>{
    const seq=++st.seq;st.busy=false;stop.hidden=true;if(st.only||st.bad){find.value='';st.only='';st.bad=false;if(bad)bad.setAttribute('aria-pressed','false')}
    const from=Math.max(0,Math.min(end?src.total-RD_PART:n-Math.floor(RD_PART/2),src.total-RD_PART)),got=await src.part(from,RD_PART);if(!ok(seq))return;
    st.from=from;st.to=from+got.length;list.replaceChildren(...got.map((t,i)=>line(t,from+i)));frame();const hit=mark(list);
    if(end){list.scrollTop=list.scrollHeight;return}
    const row=n>0?[...list.querySelectorAll('.rd-l')].find(r=>r._line===n):null;list.scrollTop=0;if(row){row.classList.add('rd-here');row.scrollIntoView({block:'center'})}
    return hit;
  };
  /** Only the lines that fit, from the whole file. */
  const only=async()=>{
    const seq=++st.seq,q=st.only.toLowerCase();st.busy=false;if(!q&&!st.bad)return place(0);
    list.replaceChildren();stop.hidden=true;let found=0,at=0;const what=()=>`${found.toLocaleString()} ${found===1?'line':'lines'}`;
    const slow=src.total>RD_LOOK;stop.hidden=!slow;stop.onclick=()=>{st.seq++;stop.hidden=true;said.textContent=`Stopped after ${at.toLocaleString()} of ${src.total.toLocaleString()} lines: ${what()} found`};
    try{
      while(at<src.total){
        const got=await src.part(at,RD_LOOK);if(!ok(seq))return;
        const rows=[];for(let i=0;i<got.length&&found<RD_FOUND;i++){const t=fvPlain(got[i]);if((!q||t.toLowerCase().includes(q))&&(!st.bad||rdLevel(t))){rows.push(line(got[i],at+i,true));found++}}
        list.append(...rows);if(q)for(const r of rows)markLine(r,q);
        at+=got.length||src.total;if(found>=RD_FOUND)break;if(at<src.total)await new Promise(y=>setTimeout(y,0));if(!ok(seq))return;   // the page breathes, and Stop can be pressed
        if(at<src.total)said.textContent=`${what()} so far, ${at.toLocaleString()} of ${src.total.toLocaleString()} looked at`;
      }
    }finally{if(st.seq===seq)stop.hidden=true}
    said.textContent=found>=RD_FOUND?`The first ${RD_FOUND.toLocaleString()} lines that fit`:found?what()+' found':'No line fits';
  };
  const markLine=(row,q)=>{   // the words looked for, as typed, not each word alone
    const words=row.querySelector('.rd-text'),t=words.textContent,low=t.toLowerCase();if(low.length!==t.length)return;const out=[];let at=0,i;
    while((i=low.indexOf(q,at))>=0&&out.length<200){out.push(t.slice(at,i),el('mark',t.slice(i,i+q.length),'hl'));at=i+q.length}
    if(out.length)words.replaceChildren(...out,t.slice(at));
  };
  const find=el('input');find.type='search';find.placeholder='Only lines with';find.setAttribute('aria-label','Show only lines with');find.autocomplete='off';let timer=0;
  const typed=run(async()=>{clearTimeout(timer);const v=find.value.trim();if(v===st.only)return;st.only=v;await only()});
  find.oninput=()=>{clearTimeout(timer);timer=setTimeout(typed,src.total>RD_LOOK?600:250)};find.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();typed()}else if(e.key==='Escape'&&find.value){e.preventDefault();e.stopPropagation();find.value='';typed()}};
  let bad=null;if(o.log){bad=button('Errors and warnings','chip sm',async()=>{st.bad=!st.bad;bad.setAttribute('aria-pressed',String(st.bad));await only()});bad.setAttribute('aria-pressed','false')}
  top.append(find,...(bad?[bad]:[]),button('Start','sm',()=>place(0)),button('End','sm',()=>place(0,true)),stop,said);
  body.replaceChildren(top,list);
  if(o.look){find.value=st.only=o.look;return only()}
  if(o.words&&o.words.length){   // opened from a search, all of it here: at the first line that holds a word
    const all=await src.part(0,src.total),at=all.findIndex(l=>o.words.some(w=>l.toLowerCase().includes(w)));return void await place(Math.max(0,at));
  }
  await place(o.at>0?Math.min(o.at,src.total)-1:0);   // at: a line that was asked for by its number (1.300.0, find-names.js)
}
if(typeof module!=='undefined'&&module.exports)module.exports={rdLevel,rdSplitLines,rdHubLines};
