/* Bring your work over, the reading half (hub 1.331.0; docs/bring-your-work.md): a Notion or Trello export, a table or a pasted list turned into things a person picks
   from. Pure: a file or text in, plain objects out, no page and no hub. static/js/bring-work.js draws them; portal_tests/bring_work_test.js tests this in node.
   It uses the zip reader and the cleaning of static/js/bring-in-read.js and the table reader of static/js/file-views.js.
   Everything read here was written by somebody, perhaps not by the person: it is data. What looks like a password or a key is taken out here, before the hub gets it.
   bwRead gives {source, name, groups: [{name, kind: 'task' or 'note', things: [{key, title, text, done, why}]}], said: [what stays out, in words], table}.
   Every top-level name starts with bw or BW. */
const BW_FILE_MAX=50e6,BW_UNPACK_MAX=200e6,BW_THINGS_MAX=5000,BW_TITLE_MAX=200,BW_TEXT_MAX=7500,BW_PARTS_MAX=10;
const BW_HEX=/[ _-]([0-9a-f]{32})$/i,BW_YES=/^(?:yes|y|true|x|✓|✔|☑|1|done|complete|completed|finished|closed|resolved|erledigt|fertig|hecho|terminé|fait)$/i,BW_DONE_LIST=/^\W*(?:done|completed?|finished|archived?|closed|erledigt|fertig)\W*$/i;
const BW_TITLE_COLUMNS=[/^(?:task name|card name|summary|title|subject|titel)$/i,/^(?:task|to-?do|aufgabe|tarea|tâche)$/i,/^name$/i,/^(?:item|what|issue)$/i],BW_ENDED_COLUMN=/^(?:completed|closed|finished|resolved)(?: (?:at|on|date))?$/i,BW_STATE_COLUMN=/^(?:status|state|done|completed?|finished|checked|checkbox|progress|closed|erledigt)$/i;

/* ---- small things ---- */
/** Text as it may be kept: whole characters, \n for line ends, nothing that looks like a password. */
function bwClean(text){return bringInBlank(bringInWhole(String(text===undefined||text===null?'':text)).replace(BRING_IN_BOM,'').replace(/\r\n?/g,'\n')).split('\n').map(l=>l.trimEnd()).join('\n').replace(/\n{4,}/g,'\n\n\n').trim()}
function bwLine(text){return bwClean(text).replace(/\s+/g,' ')}
/** One thing. A title that is too long goes on in the text. */
function bwThing(title,text,more){
  let t=bwLine(title).replace(/^#+\s+/,''),b=bwClean(text);if(!t){const m=/^\s*(.+)(?:\n|$)/.exec(b);if(!m)return null;t=bwLine(m[1]).replace(/^(?:[#>*-]+\s*)+/,'');b=b.slice(m[0].length).trim();if(!t)return null}
  if(t.length>BW_TITLE_MAX){b=t+(b?'\n\n'+b:'');t=bringInCut(t,BW_TITLE_MAX-1).trimEnd()+'…'}
  return {key:'',title:t,text:b,done:false,why:'',...more};
}
const bwMany=(n,one,more)=>n+' '+(n===1?one:more||one+'s');
/** What one thing becomes: as a task it is one, as a note a long text is several. [] when it is too long for either. */
function bwMakes(thing,kind){
  if(thing.text.length<=BW_TEXT_MAX)return [{key:thing.key,title:thing.title,text:thing.text,kind}];
  if(kind==='task')return [];
  const parts=bringInParts(thing.text,BW_TEXT_MAX);if(parts.length>BW_PARTS_MAX)return [];
  const base=bringInCut(thing.title,BW_TITLE_MAX-12);return parts.map((text,i)=>({key:thing.key?thing.key+'#'+(i+1):'',title:`${base} (${i+1} of ${parts.length})`,text,kind}));
}
/** Bytes to text: UTF-8, UTF-16 with its mark (Excel), else the old Windows letters. */
function bwDecode(bytes){
  const b=bytes instanceof Uint8Array?bytes:new Uint8Array(bytes);
  if(b[0]===0xFF&&b[1]===0xFE)return new TextDecoder('utf-16le').decode(b);
  if(b[0]===0xFE&&b[1]===0xFF)return new TextDecoder('utf-16be').decode(b);
  try{return new TextDecoder('utf-8',{fatal:true}).decode(b)}catch(e){return new TextDecoder('windows-1252').decode(b)}
}

/** A moment as the day and hour of this computer. */
function bwDay(at){const d=new Date(at),p=n=>String(n).padStart(2,'0');return !at?'':isNaN(d)?at.slice(0,40):`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`}

/* ---- Trello: the board as JSON ---- */
function bwIsTrello(d){return bringInIs(d)&&Array.isArray(d.cards)&&Array.isArray(d.lists)}
function bwTrello(d){
  const text=v=>typeof v==='string'?v:'',pos=x=>typeof x.pos==='number'?x.pos:0,rows=v=>(Array.isArray(v)?v:[]).filter(bringInIs),lists=rows(d.lists).slice().sort((a,b)=>pos(a)-pos(b)),checks=new Map(),said=new Map();
  for(const c of rows(d.checklists)){const k=text(c.idCard);checks.set(k,(checks.get(k)||[]).concat(c))}
  for(const a of rows(d.actions)){if(a.type!=='commentCard'||!bringInIs(a.data)||!bringInIs(a.data.card))continue;const k=text(a.data.card.id);said.set(k,(said.get(k)||[]).concat({by:bringInIs(a.memberCreator)?text(a.memberCreator.fullName)||text(a.memberCreator.username):'',at:text(a.date).slice(0,10),text:text(a.data.text)}))}
  let files=0;const groups=lists.map(l=>({name:bwLine(text(l.name))||'A list',kind:'task',things:[],id:text(l.id),closed:!!l.closed})),by=new Map(groups.map(g=>[g.id,g])),other={name:'Without a list',kind:'task',things:[],closed:false};
  for(const c of rows(d.cards).slice().sort((a,b)=>pos(a)-pos(b))){
    const g=by.get(text(c.idList))||other,parts=[text(c.desc)],facts=[],due=bwDay(text(c.due)),labels=rows(c.labels).map(x=>text(x.name)||text(x.color)).filter(Boolean);
    if(due)facts.push('Due: '+due);if(labels.length)facts.push('Labels: '+labels.join(', '));if(facts.length)parts.push(facts.join('\n'));
    for(const k of (checks.get(text(c.id))||[]).slice().sort((a,b)=>pos(a)-pos(b))){const items=rows(k.checkItems).slice().sort((a,b)=>pos(a)-pos(b)).map(i=>`- [${i.state==='complete'?'x':' '}] ${bwLine(text(i.name))}`);if(items.length)parts.push((bwLine(text(k.name))||'Checklist')+':\n'+items.join('\n'))}
    const com=(said.get(text(c.id))||[]).slice().reverse();if(com.length)parts.push('Comments:\n'+com.map(x=>`- ${[x.by,x.at].filter(Boolean).join(', ')}: ${bwLine(x.text)}`).join('\n'));
    const links=rows(c.attachments).filter(a=>{if(a.isUpload){files++;return false}return /^https?:\/\//.test(text(a.url))}).map(a=>'- '+a.url);if(links.length)parts.push('Links:\n'+links.join('\n'));
    const why=c.closed||g.closed?'Archived there':c.dueComplete===true||BW_DONE_LIST.test(g.name)?'Done there':'',t=bwThing(text(c.name),parts.filter(p=>p.trim()).join('\n\n'),{key:text(c.id)?'card:'+text(c.id).slice(0,60):'',done:!!why,why});
    if(t)g.things.push(t);
  }
  return {source:'trello',name:bwLine(text(d.name))||'Trello board',groups:groups.concat(other),said:files?[`${bwMany(files,'file')} attached to cards ${files===1?'stays':'stay'} in Trello`]:[]};
}

/* ---- tables ---- */
/** Rows of cells as things. title: the column whose words are the title. headed: whether the first row holds the names of the columns. Both are found out when left open.
    each (Notion): every row stays, also one without a title or the same as another. */
function bwTable(rows,title,headed,each){
  const width=rows.reduce((n,r)=>Math.max(n,r.length),0),first=rows[0]||[],column=()=>{for(const w of BW_TITLE_COLUMNS){const i=first.findIndex(c=>w.test(c.trim()));if(i>=0)return i}return -1},known=column(),full=first.filter(c=>c.trim()).length;
  const named=typeof headed==='boolean'?headed:known>=0||width>1&&rows.length>1&&full>=2&&full>=width-1&&first.every(c=>fvNumber(c)===null&&!/^https?:|@/.test(c)),head=named?first.map((c,i)=>bwLine(c)||`Column ${i+1}`):null,body=named?rows.slice(1):rows;
  let at=Number.isInteger(title)&&title>=0&&title<width?title:named?known:-1;
  if(at<0){let best=-1;for(let i=0;i<width;i++){const cells=body.slice(0,200).map(r=>(r[i]||'').trim()),words=cells.filter(c=>/\p{L}{2}/u.test(c)&&!/^https?:/.test(c)),n=(new Set(words)).size/Math.max(1,cells.length)-i*.01;if(n>best){best=n;at=i}}}
  const state=head?head.findIndex((c,i)=>i!==at&&BW_STATE_COLUMN.test(c)):-1,ended=head?head.findIndex((c,i)=>i!==at&&i!==state&&BW_ENDED_COLUMN.test(c)):-1,things=[],seen=new Set();let empty=0,twice=0;
  for(const r of body){
    const lines=[];r.forEach((c,i)=>{if(i===at||!c.trim())return;const v=c.trim();lines.push(head?`${head[i]||'Column '+(i+1)}: ${v}`:v)});
    const done=state>=0&&BW_YES.test((r[state]||'').trim())||ended>=0&&!!(r[ended]||'').trim(),name=(r[at]||'').trim()||(each&&lines.length?'Untitled':''),t=bwThing(name,lines.join('\n'),{done,why:done?'Done there':''});
    if(!t){empty++;continue}
    const k=t.title+'\n'+t.text;if(!each&&seen.has(k)){twice++;continue}seen.add(k);t.lines=lines;things.push(t);
  }
  const said=[];if(empty)said.push(`${bwMany(empty,'row')} without words ${empty===1?'stays':'stay'} out`);if(twice)said.push(`${bwMany(twice,'row')} ${twice===1?'is':'are'} the same as another and ${twice===1?'stays':'stay'} out`);
  return {things,said,head:head||Array.from({length:width},(_,i)=>`Column ${i+1}`),title:at,headed:named};
}
/** The cells of a table's text. Excel may say in the first line what separates them. */
function bwRows(path,text){const m=new RegExp('^'+String.fromCharCode(0xFEFF)+'?sep=(.)\\r?\\n','i').exec(text);return m?fvCsv(text.slice(m[0].length),m[1]).rows:fvCsv(text,fvSplitter(path,text)).rows}
function bwList(name,text,title,path=name,headed){
  const got=bwTable(bwRows(path,text),title,headed);
  return {source:'list',name,groups:[{name:'Rows',kind:'task',things:got.things}],said:got.said,table:{head:got.head,title:got.title,headed:got.headed,text,path}};
}
/** Lines of a pasted or plain text list: one thing each; lines set in under one belong to it. A text that is no list is one note. */
function bwLines(text){
  let lines=text.replace(/\t/g,'    ').split(/\r?\n/).filter(l=>l.trim());const deep=lines.reduce((n,l)=>Math.min(n,l.length-l.trimStart().length),1e9);lines=bwClean(lines.map(l=>l.slice(deep)).join('\n')).split('\n').filter(l=>l.trim());   // a list that is set in as a whole
  const mark=/^(\s*)(?:(?:[-*+–]|\d{1,4}[.)])(?:\s+|$)|•\s*)?(?:\[( |x|X)?\]\s*)?(.*)$/,things=[];let last=null;
  for(const l of lines){
    const m=mark.exec(l);if(!m[3].trim())continue;const done=/x/i.test(m[2]||'');
    if(m[1].length>=2&&last&&m[3].trim()){last.text+=(last.text?'\n':'')+l.trim();continue}
    last=bwThing(m[3],'',{done,why:done?'Done there':''});if(last)things.push(last);
  }
  const seen=new Set(),out=things.filter(t=>{const k=t.title+'\n'+t.text;if(seen.has(k))return false;seen.add(k);return true});
  return {things:out,twice:things.length-out.length};
}
function bwIsList(text){const ls=text.split(/\r?\n/).filter(l=>l.trim());return ls.length>1&&ls.every(l=>l.length<=300)&&(ls.filter(l=>/^\s*(?:(?:[-*+–]|\d{1,4}[.)])\s|•|\[)/.test(l)).length>=ls.length*.6||ls.every(l=>l.length<=120&&!/[.!?:]["')]*$/.test(l.trim())))}
function bwText(name,text){
  const md=/\.(?:md|markdown)$/i.test(name);
  if(!md&&bwIsList(text)){const g=bwLines(text);return {source:'text',name,groups:[{name:'Lines',kind:'task',things:g.things}],said:g.twice?[`${bwMany(g.twice,'line')} ${g.twice===1?'stands':'stand'} there twice and ${g.twice===1?'is':'are'} taken once`]:[]}}
  const t=bwPage(name,text);return {source:'text',name,groups:[{name:'Text',kind:'note',things:t?[t]:[]}],said:[]};
}

/* ---- Notion: Markdown & CSV ---- */
const bwBare=path=>path.split('/').map(p=>p.replace(/\.(?:md|csv)$/i,'').replace(/_all$/,'').replace(BW_HEX,'')).join('/');
/** Links to other files of the export lead nowhere here, so only their words stay. Code is left alone. */
function bwLinks(text){
  const file=a=>!/^(?:https?:|mailto:)/i.test(a)&&/[./]/.test(a),addr='((?:[^()\\s]|%20| (?=[^()\\s])|\\([^()\\n]{0,200}\\)){1,600})',one=t=>t.replace(new RegExp('!\\[([^\\]\\n]{0,300})\\]\\('+addr+'\\)','g'),(x,a,u)=>file(u)?`(picture${a?': '+a:''})`:x).replace(new RegExp('\\[([^\\]\\n]{0,300})\\]\\('+addr+'\\)','g'),(x,a,u)=>file(u)?a:x);
  let fence='';return text.split('\n').map(l=>{const m=/^ {0,3}(`{3,}|~{3,})/.exec(l);if(m){if(!fence)fence=m[1][0];else if(m[1][0]===fence)fence='';return l}return fence||!l.includes('](')?l:l.split(/(`[^`]*`)/).map((x,i)=>i%2?x:one(x)).join('')}).join('\n');
}
/** One page: its first heading is the title. */
function bwPage(path,text){
  const file=path.split('/').pop().replace(/\.(?:md|markdown|txt)$/i,''),id=BW_HEX.exec(file),all=text.replace(BRING_IN_BOM,'').replace(/\r\n?/g,'\n'),m=/^\s*#(?:[ \t]+(.*))?(?:\n|$)/.exec(all);
  return bwThing(m?(m[1]||'').trim()||'Untitled':file.replace(BW_HEX,''),bwLinks(m?all.slice(m[0].length):all),{key:id?'page:'+id[1].toLowerCase():''});
}
function bwNotion(name,files,rest){
  const pages=files.filter(f=>/\.(?:md|txt)$/i.test(f.name)).map(f=>({...f,dir:f.name.split('/').slice(0,-1).join('/'),x:bwPage(f.name,f.text),used:false})).filter(p=>p.x),whole=f=>f.name.replace(/_all\.csv$/i,'.csv').toLowerCase(),all=new Set(files.filter(f=>/_all\.csv$/i.test(f.name)).map(whole)),tables=files.filter(f=>/\.csv$/i.test(f.name)&&(/_all\.csv$/i.test(f.name)||!all.has(whole(f)))),groups=[],said=[];let empty=0;
  for(const t of tables){
    const at=bwBare(t.name),label=at.split('/').pop()||'Table',own=t.name.replace(/(?:_all)?\.csv$/i,''),exact=pages.filter(p=>p.dir===own),inside=(exact.length?exact:pages.filter(p=>bwBare(p.dir)===at&&!BW_HEX.test(p.dir.split('/').pop()))).filter(p=>!p.used);
    const got=bwTable(bwRows(t.name,t.text),0,true,true),fits=(r,p)=>{const have=new Set(p.x.text.slice(0,20000).split('\n').map(l=>l.trim()));return r.lines.filter(l=>have.has(l)).length},pick=(r,some)=>{let best=null,n=-1;for(const p of some){const k=fits(r,p);if(k>n){best=p;n=k}}return best&&{p:best,n}},of=new Map();
    const by=new Map();for(const p of inside)by.set(p.x.title,(by.get(p.x.title)||[]).concat(p));
    for(const r of got.things.slice().sort((a,b)=>b.lines.length-a.lines.length)){const f=pick(r,(by.get(r.title)||[]).filter(p=>!p.used));if(f){f.p.used=true;of.set(r,f.p.x)}}   // the page whose facts are the row's
    if(inside.length<=2000)for(const r of got.things){if(of.has(r)||!r.lines.length)continue;const f=pick(r,inside.filter(p=>!p.used));if(f&&f.n===r.lines.length){f.p.used=true;of.set(r,f.p.x)}}   // its heading is written another way
    groups.push({name:label,kind:'task',things:got.things.map(r=>of.has(r)?{...of.get(r),done:r.done,why:r.why}:r)});said.push(...got.said.map(x=>`${label}: ${x}`));
  }
  const places=new Map();
  for(const p of pages){if(p.used)continue;if(!p.x.text){empty++;continue}const parts=bwBare(p.name).split('/'),k=parts.length>1?parts[0]:'';if(!places.has(k))places.set(k,[]);places.get(k).push(p.x)}
  for(const [k,things] of places)groups.push({name:k?'Pages under '+k:'Pages',kind:'note',things});
  if(empty)said.push(`${bwMany(empty,'page')} with only a title ${empty===1?'stays':'stay'} out`);
  if(rest)said.push(`${bwMany(rest,'picture or other file','pictures and other files')} ${rest===1?'stays':'stay'} out`);
  return {source:files.some(f=>f.name.split('/').some(x=>BW_HEX.test(x.replace(/(?:_all)?\.[a-z]+$/i,''))))?'notion':'text',name,groups,said};
}
/** Every .md, .csv and .json of a zip, also of the zips Notion puts inside it. */
async function bwUnzip(blob,left,deep=0){
  const out=[];let rest=0,html=0;
  for(const e of await bringInZipList(blob)){
    if(/\/$/.test(e.name)||/(?:^|\/)(?:__MACOSX\/|\._|\.DS_Store)/.test(e.name))continue;
    const zip=/\.zip$/i.test(e.name)&&deep<2;
    if(!zip&&!/\.(?:md|txt|csv|json)$/i.test(e.name)){if(/\.html?$/i.test(e.name))html++;rest++;continue}
    if(out.length>=BW_THINGS_MAX)throw Error(`This export has over ${BW_THINGS_MAX} pages. Export a part of it.`);
    const got=await bringInZipRead(blob,e,left.n,true);left.n-=got.bytes;
    if(zip){const in_=await bwUnzip(got.blob,left,deep+1);out.push(...in_.files);rest+=in_.rest;html+=in_.html}
    else out.push({name:e.name,text:bwDecode(await got.blob.arrayBuffer())});
  }
  return {files:out,rest,html};
}
/** A file (a File or a Blob with its name). Throws in plain words when there is nothing in it to bring. */
async function bwRead(blob,name){
  const label=bwLine(String(name||blob.name||'File').split(/[\\/]/).pop()),plain=label.replace(/\.[a-z]{2,5}$/i,'').replace(BW_HEX,'');let got;
  if(blob.size>BW_FILE_MAX)throw Error(`This file is over ${bringInSize(BW_FILE_MAX)}, more than can be read here. Export a part of it.`);
  const sign=new Uint8Array(await blob.slice(0,4).arrayBuffer());
  if(sign[0]===0x50&&sign[1]===0x4B){
    if(/\.(?:xlsx|xlsm|ods|numbers|docx|pptx)$/i.test(label))throw Error(/\.(?:docx|pptx)$/i.test(label)?'Save it as text first.':'Save the sheet as CSV first (File, Save as or Download), then choose that file.');
    let z;try{z=await bwUnzip(blob,{n:BW_UNPACK_MAX})}catch(e){throw Error(e.message.replace(/ ?Unpack it and choose [^.]*(?:\.json|files)\./,' Unpack it and choose one of the files in it.').replace(/, or unpack it and choose [^.]*\.json\./,'.'))}
    const board=z.files.map(f=>{if(!/\.json$/i.test(f.name))return null;try{const d=JSON.parse(f.text);return bwIsTrello(d)?d:null}catch(e){return null}}).find(Boolean),use=z.files.filter(f=>!/\.json$/i.test(f.name));
    if(board)got=bwTrello(board);
    else if(!use.length)throw Error(z.html?'This export holds web pages. In Notion, choose Markdown & CSV when you export.':'Nothing in this zip can be brought in: it has no pages, tables or Trello board.');
    else got=bwNotion(plain,use,z.rest);
  }else{
    if(sign[0]===0x25&&sign[1]===0x50||sign[0]===0xD0&&sign[1]===0xCF)throw Error('This kind of file can\'t be read here. Save it as CSV or text first.');
    const text=bwDecode(await blob.arrayBuffer());
    if(/\.json$/i.test(label)||/^\s*[[{]/.test(text)&&!/\.(?:md|csv|tsv|txt)$/i.test(label)){let d;try{d=JSON.parse(text)}catch(e){throw Error('This JSON file is damaged. Download it again.')}if(!bwIsTrello(d))throw Error('This JSON file is no Trello board. In Trello: Share or the board menu, Print, export and share, Export as JSON.');got=bwTrello(d)}
    else if(/\.html?$/i.test(label)||/^\s*<(?:!doctype|html)/i.test(text))throw Error('This is a web page. Copy its text and paste it, or export it as CSV or Markdown.');
    else got=/\.(?:csv|tsv|tab)$/i.test(label)?bwList(plain,text,undefined,label):bwText(label,text);
  }
  return bwDone(got);
}
/** Pasted words: cells copied from a sheet have tabs, else it is a list or a text. */
function bwPasted(text){
  const rows=text.includes('\t')?fvCsv(text,'\t').rows:[],tabs=rows.length>0&&rows[0].length>1&&!!rows[0][0].trim()&&rows.filter(r=>r.length>1).length>=rows.length*.8;
  return bwDone(tabs?bwList('Pasted table',text,undefined,'pasted.tsv'):{...bwText('Pasted text',text)});
}
function bwDone(got){
  got.groups=got.groups.filter(g=>g.things.length);const n=got.groups.reduce((a,g)=>a+g.things.length,0);
  if(!n)throw Error('There is nothing in it to bring in.');
  if(n>BW_THINGS_MAX)throw Error(`There are ${n.toLocaleString('en-US')} things in it, more than ${BW_THINGS_MAX.toLocaleString('en-US')}. Take a part of it.`);
  let i=0;for(const g of got.groups)for(const t of g.things){t.id=i++;delete t.lines}return got;
}
if(typeof module!=='undefined'&&module.exports)module.exports={bwRead,bwPasted,bwTrello,bwNotion,bwTable,bwList,bwLines,bwMakes,bwDecode,bwDone};
