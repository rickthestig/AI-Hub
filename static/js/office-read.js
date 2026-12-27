/* Reads Word, Excel and PowerPoint files in the browser (hub 1.334.0, docs/office-files.md): office-files.js draws what comes out of here. No page in it,
   so portal_tests/office_files_test.js runs it with real files.
   The files come from other people. So nothing in one runs and nothing outside it is fetched: a macro is only noticed, an address of a picture or another
   file is only counted, and only the parts of the file that are named here are looked at. The hub's server never opens the file; the reader is a tab of the
   person who asked. Everything has a limit: how much a part may unpack to (a small file can hold gigabytes), how many parts, tags and levels. What passes a
   limit is cut, and `cut` says so; what makes no sense is one plain sentence (offBad).
   - offZip: the parts of the file (a ZIP), unpacked one at a time with the browser's own DecompressionStream, and stopped at the limit.
   - offXml: tags to {n, s, k}: the name without its prefix, its attributes as text (offAt reads one), its children. No DOCTYPE, so no entities of its own.
   - offWord, offExcel, offSlides: the file as plain objects. Every top-level name starts with off or OFF. */
const OFF_PARTS=20000,OFF_TAGS=1500000,OFF_DEPTH=300,OFF_XML=24*1024*1024,OFF_ROWS_XML=8*1024*1024,OFF_PIC=10*1024*1024,OFF_COLS=100;
const OFF_PASSWORD='It is protected with a password, so only Office can open it.',OFF_OLD='It is in an older Office format. Save it as .docx, .xlsx or .pptx to read it here.',OFF_BROKEN='It could not be read. The file may be damaged or cut off.';
function offBad(text=OFF_BROKEN){return Object.assign(Error(text),{office:true})}
/* ---- the ZIP ---- */
async function offInflate(bytes,most){
  if(typeof DecompressionStream!=='function')throw offBad('This browser is too old to open it here. Download it instead.');
  const parts=[];let size=0,cut=false;const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
  try{for(;;){const {done,value}=await reader.read();if(done)break;const room=most-size;if(value.length>room){parts.push(value.subarray(0,room));size=most;cut=true;reader.cancel().catch(()=>{});break}parts.push(value);size+=value.length}}
  catch(e){if(!size)throw offBad();cut=true}
  const out=new Uint8Array(size);let at=0;for(const p of parts){out.set(p,at);at+=p.length}
  return {bytes:out,cut};
}
function offZip(bytes){
  const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),n=bytes.length,parts=new Map();
  if(n>8&&v.getUint32(0)===0xD0CF11E0){   // the container of Office 97, which also holds a file with a password
    const mark='EncryptedPackage';outer:for(let i=512;i+mark.length*2<=n;i+=64){for(let j=0;j<mark.length;j++)if(bytes[i+j*2]!==mark.charCodeAt(j)||bytes[i+j*2+1])continue outer;throw offBad(OFF_PASSWORD)}
    throw offBad(OFF_OLD);
  }
  let end=-1;for(let i=n-22;i>=0&&i>=n-22-65535;i--)if(v.getUint32(i,true)===0x06054b50){end=i;break}
  if(end<0)throw offBad();
  const count=v.getUint16(end+10,true);let at=v.getUint32(end+16,true);if(count>OFF_PARTS)throw offBad();
  for(let i=0;i<count;i++){
    if(at+46>n||v.getUint32(at,true)!==0x02014b50)break;
    const len=v.getUint16(at+28,true),name=new TextDecoder().decode(bytes.subarray(at+46,at+46+len)).replace(/\\/g,'/').replace(/^\/+/,'').toLowerCase();
    if(!parts.has(name))parts.set(name,{locked:v.getUint16(at+8,true)&1,how:v.getUint16(at+10,true),packed:v.getUint32(at+20,true),size:v.getUint32(at+24,true),at:v.getUint32(at+42,true)});
    at+=46+len+v.getUint16(at+30,true)+v.getUint16(at+32,true);
  }
  const zip={names:[...parts.keys()],has:p=>parts.has(String(p).toLowerCase()),
    async bytes(name,most){
      const p=parts.get(String(name).toLowerCase());if(!p)return null;if(p.locked)throw offBad(OFF_PASSWORD);
      if(p.at+30>n||v.getUint32(p.at,true)!==0x04034b50)throw offBad();
      const from=p.at+30+v.getUint16(p.at+26,true)+v.getUint16(p.at+28,true),raw=bytes.subarray(from,Math.min(n,from+p.packed));
      if(p.how===0)return {bytes:raw.subarray(0,most),cut:raw.length>most};if(p.how!==8)throw offBad();
      return offInflate(raw,most);
    },
    async xml(name,most=OFF_XML){const got=await zip.bytes(name,most);if(!got)return null;const x=offXml(offText(got.bytes));x.cut=x.cut||got.cut;return x}};
  return zip;
}
function offText(b){return new TextDecoder(b[0]===0xFF&&b[1]===0xFE?'utf-16le':b[0]===0xFE&&b[1]===0xFF?'utf-16be':'utf-8').decode(b)}
/* ---- XML ---- */
const OFF_ENT={amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"};
function offPlain(s){return s.includes('&')?s.replace(/&(#x[0-9a-f]{1,6}|#\d{1,7}|amp|lt|gt|quot|apos);/gi,(m,e)=>{if(e[0]!=='#')return OFF_ENT[e.toLowerCase()];const c=e[1]==='x'||e[1]==='X'?parseInt(e.slice(2),16):+e.slice(1);return c>8&&c<0x110000&&!(c>=0xD800&&c<0xE000)?String.fromCodePoint(c):''}):s}
const offSpace=c=>c===32||c===10||c===13||c===9;
function offXml(text){
  const root={n:'',s:'',k:[]},path=[root];let i=0,tags=0,cut=false;const n=text.length;
  while(i<n){
    const lt=text.indexOf('<',i),top=path[path.length-1];if(lt<0)break;
    if(lt>i&&path.length>1&&(top.n==='t'||top.n==='v'||top.n==='f'||top.n==='delText'))top.k.push(offPlain(text.slice(i,lt)));   // text stands nowhere else in these files
    const c=text.charCodeAt(lt+1);
    if(c===33||c===63){   // a comment, a CDATA part, an instruction; a DOCTYPE has no business here
      const [open,close]=c===63?['<?','?>']:text.startsWith('<!--',lt)?['<!--','-->']:text.startsWith('<![CDATA[',lt)?['<![CDATA[',']]>']:['',''];if(!open)throw offBad();
      const e=text.indexOf(close,lt+open.length);if(e<0){cut=true;break}if(open==='<![CDATA['&&path.length>1)top.k.push(text.slice(lt+9,e));i=e+close.length;continue;
    }
    if(c===47){const gt=text.indexOf('>',lt);if(gt<0){cut=true;break}if(path.length<2)throw offBad();path.pop();i=gt+1;continue}
    let j=lt+1;while(j<n&&!offSpace(text.charCodeAt(j))&&text[j]!=='>'&&text[j]!=='/')j++;
    const name=text.slice(lt+1,j),from=j;let shut=false;
    for(;;){   // to the end of the tag: a > may stand in a value
      if(j>=n)break;const x=text.charCodeAt(j);
      if(x===62)break;if(x===34||x===39){j=text.indexOf(text[j],j+1);if(j<0){j=n;break}}j++;
    }
    if(j>=n){cut=true;break}
    if(text[j-1]==='/')shut=true;
    const colon=name.indexOf(':'),node={n:colon<0?name:name.slice(colon+1),s:text.slice(from,shut?j-1:j),k:[]};top.k.push(node);
    if(++tags>=OFF_TAGS){cut=true;break}
    if(!shut){path.push(node);if(path.length>OFF_DEPTH)throw offBad()}
    i=j+1;
  }
  if(path.length>1)cut=true;
  const doc=root.k.find(x=>typeof x==='object');if(!doc)throw offBad();return {doc,cut};
}
/** One attribute by its name: 'val' finds w:val too, 'r:id' only that one. '' when it is not there. */
function offAt(node,name){
  if(!node||!node.s)return '';
  if(!node.a){node.a=new Map();for(const m of node.s.slice(0,200000).matchAll(/([^\s=]{1,100})\s{0,20}=\s{0,20}(?:"([^"]*)"|'([^']*)')/g)){const v=offPlain(m[2]??m[3]),at=m[1].indexOf(':');node.a.set(m[1],v);if(at>0&&!node.a.has(':'+m[1].slice(at+1)))node.a.set(':'+m[1].slice(at+1),v)}}
  return node.a.get(name)??node.a.get(':'+name)??'';
}
const offKids=(node,name)=>node?node.k.filter(x=>x.n===name):[],offKid=(node,name)=>node&&node.k.find(x=>x.n===name)||null;
function offFind(node,name){for(const x of node?node.k:[])if(typeof x==='object'){if(x.n===name)return x;const y=offFind(x,name);if(y)return y}return null}
function offWords(node){return node?node.k.map(x=>typeof x==='string'?x:x.n==='t'?x.k.filter(y=>typeof y==='string').join(''):offWords(x)).join(''):''}
const offOn=node=>!!node&&!/^(0|false|off|none)$/.test(offAt(node,'val'));
/* ---- which part is which ---- */
async function offRels(zip,part){
  const at=part.lastIndexOf('/')+1,dir=part.slice(0,at),x=await zip.xml(dir+'_rels/'+part.slice(at)+'.rels',OFF_PIC),all=new Map();
  for(const r of offKids(x&&x.doc,'Relationship')){
    const target=offAt(r,'Target'),out=offAt(r,'TargetMode')==='External',path=target.startsWith('/')?[]:dir.split('/').filter(Boolean);
    if(!out)for(const s of target.replace(/#.*$/,'').split('/'))if(s==='..')path.pop();else if(s&&s!=='.')path.push(s);
    all.set(offAt(r,'Id'),{out,target,path:out?'':path.join('/'),type:offAt(r,'Type').split('/').pop()});
  }
  return {get:id=>all.get(id),one:type=>[...all.values()].find(r=>r.type===type&&!r.out),all:()=>[...all.values()]};
}
/** {kind, zip, main, rels, macros, outside}: what an Office file is, by what is in it and not by its name. */
async function offOpen(bytes){
  const zip=offZip(bytes),top=await offRels(zip,''),main=(top.one('officeDocument')||{}).path||['word/document.xml','xl/workbook.xml','ppt/presentation.xml'].find(zip.has)||'';
  if(!main||!zip.has(main))throw offBad(zip.names.some(x=>x==='mimetype'||x==='content.xml')?'It is not a Word, Excel or PowerPoint file inside. Download it to open it.':OFF_BROKEN);
  const kind=/(^|\/)workbook[^/]*$/i.test(main)?'excel':/(^|\/)presentation[^/]*$/i.test(main)?'slides':'word';if(/\.bin$/i.test(main))throw offBad(OFF_OLD);
  const rels=await offRels(zip,main);
  return {kind,zip,main,rels,macros:zip.names.some(x=>/vbaproject\.bin$/.test(x)),outside:rels.all().filter(r=>r.out&&r.type!=='hyperlink').length};
}
const OFF_IMG={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',jpe:'image/jpeg',gif:'image/gif',webp:'image/webp',bmp:'image/bmp'};
/** What a picture's relation leads to: {part} to show, or {left} in words. */
function offPic(rel,alt){
  if(!rel||!rel.path&&!rel.out)return {t:'left',text:'A picture that is missing from the file'};if(rel.out)return {t:'left',text:'A picture from another place, not loaded'};
  const type=OFF_IMG[rel.path.split('.').pop().toLowerCase()];return type?{t:'img',part:rel.path,type,alt}:{t:'left',text:'A picture in a format that browsers do not show'};
}
const offHref=(rel,at)=>rel&&rel.out&&/^(https?:\/\/|mailto:)/i.test(rel.target)?rel.target+(at&&!rel.target.includes('#')?'#'+at:''):'';
/* ---- Word ---- */
const OFF_ROMAN=[[1000,'m'],[900,'cm'],[500,'d'],[400,'cd'],[100,'c'],[90,'xc'],[50,'l'],[40,'xl'],[10,'x'],[9,'ix'],[5,'v'],[4,'iv'],[1,'i']];
function offCount(n,how){
  if(/roman/i.test(how)){let r='',x=Math.min(n,3999);for(const [v,s] of OFF_ROMAN)while(x>=v){r+=s;x-=v}return how[0]==='u'?r.toUpperCase():r}
  if(/letter/i.test(how)&&n>0){const s=String.fromCharCode(97+(n-1)%26).repeat(Math.min(9,Math.ceil(n/26)));return how[0]==='u'?s.toUpperCase():s}
  return how==='decimalZero'&&n<10?'0'+n:how==='none'?'':String(n);
}
async function offWord(file){
  const {zip,main,rels}=file,part=async type=>{const r=rels.one(type);return r?zip.xml(r.path).catch(()=>null):null};
  const [x,styles,nums,feet,ends,talk]=await Promise.all([zip.xml(main),part('styles'),part('numbering'),part('footnotes'),part('endnotes'),part('comments')]),body=offKid(x&&x.doc,'body');if(!body)throw offBad();
  // Styles: what makes a paragraph a heading or a list, through what a style is based on.
  const byId=new Map(offKids(styles&&styles.doc,'style').map(s=>[offAt(s,'styleId'),s])),seen=new Map();
  const style=(id,deep=0)=>{
    if(!id||deep>20)return {};if(seen.has(id))return seen.get(id);const s=byId.get(id);if(!s)return {};
    const up=style(offAt(offKid(s,'basedOn'),'val'),deep+1),p=offKid(s,'pPr'),name=offAt(offKid(s,'name'),'val').toLowerCase(),h=/^heading ([1-9])$/.exec(name),line=offAt(offKid(p,'outlineLvl'),'val'),num=offKid(p,'numPr');
    const got={level:h?+h[1]:name==='title'?1:name==='subtitle'?2:/^[0-8]$/.test(line)?+line+1:up.level,num:num||up.num,quote:/quote/.test(name)||up.quote};seen.set(id,got);return got;
  };
  // Lists: the mark of each item is counted here, as Word does when it draws the page.
  const kinds=new Map(offKids(nums&&nums.doc,'abstractNum').map(a=>[offAt(a,'abstractNumId'),new Map(offKids(a,'lvl').map(l=>[+offAt(l,'ilvl'),{how:offAt(offKid(l,'numFmt'),'val')||'decimal',text:offAt(offKid(l,'lvlText'),'val'),start:+(offAt(offKid(l,'start'),'val')||1)}]))])),lists=new Map(),counts=new Map();
  for(const l of offKids(nums&&nums.doc,'num')){const over=offKids(l,'lvlOverride').filter(o=>offKid(o,'startOverride')).map(o=>[+offAt(o,'ilvl'),+offAt(offKid(o,'startOverride'),'val')||1]);lists.set(offAt(l,'numId'),{kind:offAt(offKid(l,'abstractNumId'),'val'),over})}
  const mark=(num,own)=>{
    const id=offAt(offKid(num,'numId'),'val'),level=Math.min(8,+offAt(offKid(own||num,'ilvl'),'val')||0),list=lists.get(id),levels=list&&kinds.get(list.kind);if(!id||id==='0'||!list)return null;
    const lvl=levels&&levels.get(level);if(!lvl||lvl.how==='bullet')return {level,text:'•'};
    let at=counts.get(list.kind);if(!at)counts.set(list.kind,at=[]);
    if(list.over.length){for(const [l,s] of list.over)at[l]=s-1;list.over=[]}
    at[level]=(at[level]??lvl.start-1)+1;at.length=level+1;
    return {level,text:lvl.text.replace(/%([1-9])/g,(m,d)=>{const l=levels.get(d-1);return l?offCount(at[d-1]??l.start,l.how):''})||(lvl.how==='none'?'':at[level]+'.')};
  };
  const doc={blocks:[],notes:[],comments:[],cut:x.cut,changes:0,left:0};
  const noteOf=new Map([['footnoteReference',feet],['endnoteReference',ends]].map(([k,x])=>[k,new Map(offKids(x&&x.doc,k.slice(0,-9)).map(f=>[offAt(f,'id'),f]))]));
  const said=new Map(offKids(talk&&talk.doc,'comment').map(c=>[offAt(c,'id'),c])),marks=(r,o)=>{
    const p=offKid(r,'rPr');if(!p)return o;const v=offAt(offKid(p,'vertAlign'),'val');
    return {...o,b:offOn(offKid(p,'b')),i:offOn(offKid(p,'i')),u:offOn(offKid(p,'u')),s:offOn(offKid(p,'strike'))||offOn(offKid(p,'dstrike')),v:v==='superscript'?'sup':v==='subscript'?'sub':'',hide:offOn(offKid(p,'vanish'))};
  };
  const runs=(node,out,o,rel,boxes)=>{
    for(const k of node.k){
      if(typeof k==='string')continue;
      switch(k.n){
        case 'r':{const m=marks(k,o);if(!m.hide)runs(k,out,m,rel,boxes);break}
        case 't':case 'delText':{const text=k.k.filter(y=>typeof y==='string').join('');if(text)out.push({t:'text',text,...o});break}
        case 'tab':case 'ptab':out.push({t:'text',text:'\t',...o});break;case 'cr':out.push({t:'br'});break;case 'noBreakHyphen':out.push({t:'text',text:'-',...o});break;
        case 'br':out.push(offAt(k,'type')==='page'?{t:'page'}:{t:'br'});break;
        case 'sym':out.push({t:'text',text:'•',...o});break;
        case 'hyperlink':runs(k,out,{...o,href:offHref(rel.get(offAt(k,'r:id')),offAt(k,'anchor'))},rel,boxes);break;
        case 'ins':case 'moveTo':doc.changes++;runs(k,out,{...o,ins:offAt(k,'author')||'somebody'},rel,boxes);break;
        case 'del':case 'moveFrom':doc.changes++;runs(k,out,{...o,del:offAt(k,'author')||'somebody'},rel,boxes);break;
        case 'footnoteReference':case 'endnoteReference':{const n=noteOf.get(k.n).get(offAt(k,'id'));if(n){doc.notes.push(n);out.push({t:'note',n:doc.notes.length})}break}
        case 'commentReference':{const c=said.get(offAt(k,'id'));if(c){doc.comments.push({by:offAt(c,'author'),text:offKids(c,'p').map(offWords).join('\n')});out.push({t:'comment',n:doc.comments.length})}break}
        case 'AlternateContent':runs(offKid(k,'Choice')||offKid(k,'Fallback')||{k:[]},out,o,rel,boxes);break;
        case 'drawing':case 'pict':case 'object':{
          const box=offFind(k,'txbxContent');if(box){boxes.push(box);break}
          const pic=offFind(k,'blip')||offFind(k,'imagedata'),alt=offAt(offFind(k,'docPr'),'descr');
          if(pic)out.push(offPic(rel.get(offAt(pic,'r:embed')||offAt(pic,'r:id')||offAt(pic,'r:link')),alt));else if(k.n!=='pict'){doc.left++;out.push({t:'left',text:offFind(k,'chart')?'A chart, shown only in Word':'A drawing or object, shown only in Word'})}break}
        case 'oMath':case 'oMathPara':{const text=offWords(k);if(text)out.push({t:'text',text,...o,i:true});break}
        case 'instrText':case 'rPr':case 'pPr':case 'fldChar':case 'annotationRef':case 'footnoteRef':case 'endnoteRef':case 'separator':case 'continuationSeparator':break;
        default:runs(k,out,o,rel,boxes);   // sdt, smartTag, fldSimple and what comes later: what is in it
      }
    }
  };
  const blocks=(node,out,rel)=>{
    for(const k of node.k){
      if(typeof k==='string')continue;
      if(k.n==='p'){
        const pr=offKid(k,'pPr'),st=style(offAt(offKid(pr,'pStyle'),'val')),own=offKid(pr,'numPr'),num=own&&offKid(own,'numId')?own:st.num,b={t:'p',level:st.level||0,quote:!!st.quote,list:num?mark(num,own||num):null,runs:[]},boxes=[];
        runs(k,b.runs,{},rel,boxes);if(b.runs.length||b.list)out.push(b);for(const x of boxes)blocks(x,out,rel);
      }else if(k.n==='tbl'){
        const rows=[],open=new Map();
        for(const tr of offAll(k,'tr')){
          const row=[];let at=0;
          for(const tc of offAll(tr,'tc')){
            const pr=offKid(tc,'tcPr'),span=Math.max(1,Math.min(OFF_COLS,+offAt(offKid(pr,'gridSpan'),'val')||1)),down=offKid(pr,'vMerge');
            if(down&&offAt(down,'val')!=='restart'&&open.has(at)){open.get(at).rows++;at+=span;continue}
            const cell={span,rows:1,blocks:[]};blocks(tc,cell.blocks,rel);row.push(cell);if(down)open.set(at,cell);else open.delete(at);at+=span;
          }
          rows.push(row);
        }
        if(rows.length)out.push({t:'table',rows});
      }else if(k.n==='altChunk'){doc.left++;out.push({t:'left',text:'A part that was pasted in from another file, shown only in Word'})}
      else if(k.n==='AlternateContent')blocks(offKid(k,'Choice')||offKid(k,'Fallback')||{k:[]},out,rel);
      else if(k.n!=='sectPr'&&k.n!=='tcPr'&&k.n!=='sdtPr')blocks(k,out,rel);
    }
  };
  blocks(body,doc.blocks,rels);
  const none={get:()=>undefined};for(let i=0;i<doc.notes.length&&i<5000;i++){const out=[];blocks(doc.notes[i],out,none);doc.notes[i]=out}
  return doc;
}
/** The rows of a table, or the cells of a row, also when a content control stands around them; never those of a table inside. */
function offAll(node,name){return node.k.flatMap(x=>typeof x==='string'?[]:x.n===name?[x]:x.n==='sdt'||x.n==='sdtContent'||x.n==='ins'||x.n==='customXml'?offAll(x,name):[])}
/* ---- Excel ---- */
const OFF_DAY=[14,15,16,17,27,28,29,30,31,36,50,51,52,53,54,55,56,57,58],OFF_TIME=[18,19,20,21,45,46,47],OFF_FMT={1:'0',2:'0.00',3:'#,##0',4:'#,##0.00',9:'0%',10:'0.00%',37:'#,##0',38:'#,##0',39:'#,##0.00',40:'#,##0.00'};
/** How the numbers of a format read: {day, time} or {pc, dec, group, sign}. */
function offFormat(id,code){
  if(OFF_DAY.includes(id))return {day:true};if(OFF_TIME.includes(id))return {time:true};if(id===22)return {day:true,time:true};
  const c=String(code||OFF_FMT[id]||'').slice(0,300),first=c.split(';')[0],money=/^(?:"([^"]{1,5})"|\[\$([^\]-]{0,5})[^\]]*\]|\\?([$€£¥]))/.exec(first.replace(/^[\s_(-]+/,'')),bare=first.replace(/"[^"]*"|\\.|_.|\*./g,'').replace(/\[(?!h+\]|m+\]|s+\])[^\]]*\]/gi,'');
  if(/[ymdhs]/i.test(bare)&&!/general/i.test(bare)){const day=/[yd]/i.test(bare)||/m/i.test(bare)&&!/[hs]/i.test(bare);return {day,time:/[hs]/i.test(bare)}}
  if(!/[0#]/.test(bare)||/E[+-]/i.test(bare))return {};
  const dec=/\.([0#?]+)/.exec(bare);return {pc:bare.includes('%'),dec:dec?dec[1].length:0,least:dec?dec[1].replace(/#/g,'').length:0,group:/[#0],[#0]/.test(bare),sign:money?money[1]||money[2]||money[3]||'':''};
}
function offNumber(v,f,from1904){
  const x=+v;if(v===''||!Number.isFinite(x))return v;
  if(f.day||f.time){
    const n=x+(from1904?1462:0);if(n<0||n>2958466)return v;
    const at=new Date(Math.round((n-25569+(n<60?1:0))*86400)*1000).toISOString();return [f.day&&at.slice(0,10),f.time&&(at.slice(17,19)==='00'?at.slice(11,16):at.slice(11,19))].filter(Boolean).join(' ');
  }
  if(f.dec===undefined)return String(+x.toPrecision(15));
  return (x<0&&f.sign?'-':'')+(f.sign||'')+(f.sign?Math.abs(x):f.pc?x*100:x).toLocaleString('en-US',{minimumFractionDigits:Math.min(f.least,15),maximumFractionDigits:Math.min(f.dec,15),useGrouping:f.group})+(f.pc?'%':'');
}
function offCol(ref){let n=0,i=0;for(;i<ref.length&&i<4;i++){const c=ref.charCodeAt(i)&~32;if(c<65||c>90)break;n=n*26+c-64}return n-1}
function offLetters(i){let s='';for(let n=i+1;n>0;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s}
async function offExcel(file){
  const {zip,main,rels}=file,part=async type=>{const r=rels.one(type);return r?zip.xml(r.path):null},[x,strings,styles]=await Promise.all([zip.xml(main),part('sharedStrings').catch(()=>null),part('styles').catch(()=>null)]);
  const pr=offKid(x.doc,'workbookPr'),from1904=/^(1|true)$/.test(offAt(pr,'date1904')),codes=new Map(offKids(offKid(styles&&styles.doc,'numFmts'),'numFmt').map(f=>[+offAt(f,'numFmtId'),offAt(f,'formatCode')]));
  const formats=offKids(offKid(styles&&styles.doc,'cellXfs'),'xf').map(f=>{const id=+offAt(f,'numFmtId')||0;return offFormat(id,codes.get(id))});
  const rich=n=>n.k.map(k=>k.n==='t'?offWords({k:[k]}):k.n==='r'?offWords(k):'').join(''),words=offKids(strings&&strings.doc,'si').map(rich);   // not rPh, which says how to read it aloud
  const sheets=offKids(offKid(x.doc,'sheets'),'sheet').map(s=>{const r=rels.get(offAt(s,'r:id'));return {name:offAt(s,'name')||'Sheet',hidden:/hidden/i.test(offAt(s,'state')),path:r&&r.path||'',chart:!!r&&r.type!=='worksheet'}});
  if(!sheets.length)throw offBad();
  /** One sheet: rows [{r, cells: [[column, text, is a number, formula]]}], from the top; cut when there is more than most characters of it. */
  const read=async(sheet,most=OFF_ROWS_XML)=>{
    if(sheet.chart||!sheet.path||!zip.has(sheet.path))return {rows:[],cols:0,cut:false,chart:sheet.chart};
    const s=await zip.xml(sheet.path,most),data=offKid(s.doc,'sheetData'),list=offKids(data,'row');if(s.cut&&list.length>1)list.pop();   // the last one ended in the middle
    const rows=[];let cols=0,r=0,pics=!!offKid(s.doc,'drawing');
    for(const row of list){
      r=+offAt(row,'r')||r+1;const cells=[];let col=-1;
      for(const c of offKids(row,'c')){
        const ref=offAt(c,'r');col=ref?offCol(ref):col+1;const type=offAt(c,'t'),v=offWords(offKid(c,'v'))||(offKid(c,'v')||{k:[]}).k.join(''),f=offKid(c,'f'),sum=f?f.k.join(''):'';let text=v,num=false;
        if(type==='s')text=words[+v]??(strings&&strings.cut?'(too far down in the file to read here)':'');else if(type==='inlineStr')text=rich(offKid(c,'is')||{k:[]});else if(type==='b')text=v==='1'?'TRUE':'FALSE';
        else if(!type||type==='n'){text=offNumber(v,formats[+offAt(c,'s')]||{},from1904);num=v!==''}
        if(!text&&sum)text='='+sum;if(text===''||col<0)continue;cells.push([col,text,num,sum]);cols=Math.max(cols,col+1);
      }
      if(cells.length)rows.push({r,cells});
    }
    return {rows,cols,cut:s.cut,pics,chart:false};
  };
  return {sheets,read};
}
/* ---- PowerPoint ---- */
async function offSlides(file){
  const {zip,main,rels}=file,x=await zip.xml(main),list=offKids(offKid(x.doc,'sldIdLst'),'sldId').map(s=>rels.get(offAt(s,'r:id'))).filter(r=>r&&r.path&&zip.has(r.path)).map(r=>r.path);
  const paras=(body,rel)=>offKids(body,'p').map(p=>{
    const pr=offKid(p,'pPr'),out={t:'p',level:Math.min(8,+offAt(pr,'lvl')||0),runs:[]};
    for(const r of p.k){
      if(r.n==='br')out.runs.push({t:'br'});else if(r.n==='r'||r.n==='fld'){const m=offKid(r,'rPr'),link=offKid(m,'hlinkClick'),text=offWords(offKid(r,'t')?{k:offKids(r,'t')}:null),y=+offAt(m,'baseline')||0;if(text)out.runs.push({t:'text',text,b:offAt(m,'b')==='1',i:offAt(m,'i')==='1',u:/^(?!none).+/.test(offAt(m,'u')),s:/Strike$/.test(offAt(m,'strike')),v:y>0?'sup':y<0?'sub':'',href:link?offHref(rel.get(offAt(link,'r:id'))):''})}
      else if(r.n==='AlternateContent'||r.n==='m'){const text=offWords(offKid(r,'Choice')||r);if(text)out.runs.push({t:'text',text,i:true})}
    }
    return out;
  }).filter(p=>p.runs.length);
  const shapes=(tree,out,rel)=>{
    for(const k of tree?tree.k:[]){
      if(k.n==='sp'){const at=offFind(offKid(k,'nvSpPr'),'ph'),type=offAt(at,'type'),text=paras(offKid(k,'txBody'),rel);if(/^(sldNum|dt|ftr|hdr)$/.test(type)||!text.length)continue;if(/^(title|ctrTitle)$/.test(type)&&!out.title)out.title=text.map(p=>p.runs.map(r=>r.text||' ').join('')).join(' ');else out.items.push(...text)}
      else if(k.n==='pic'){const b=offFind(k,'blip');out.items.push(offPic(rel.get(offAt(b,'r:embed')||offAt(b,'r:link')),offAt(offFind(k,'cNvPr'),'descr')));if(offFind(k,'videoFile')||offFind(k,'audioFile')||offFind(k,'media'))out.items.push({t:'left',text:'A film or a sound, played only in PowerPoint'})}
      else if(k.n==='graphicFrame'){const tbl=offFind(k,'tbl');if(tbl)out.items.push({t:'table',rows:offKids(tbl,'tr').map(tr=>offKids(tr,'tc').filter(c=>!/^(1|true)$/.test(offAt(c,'hMerge')||offAt(c,'vMerge'))).map(c=>({span:Math.max(1,Math.min(OFF_COLS,+offAt(c,'gridSpan')||1)),rows:Math.max(1,Math.min(1000,+offAt(c,'rowSpan')||1)),blocks:paras(offKid(c,'txBody'),rel)})))});else out.items.push({t:'left',text:offFind(k,'chart')?'A chart, shown only in PowerPoint':'A diagram or object, shown only in PowerPoint'})}
      else if(k.n==='grpSp')shapes(k,out,rel);else if(k.n==='AlternateContent')shapes(offKid(k,'Choice')||offKid(k,'Fallback'),out,rel);
    }
  };
  /** Slide i: {title, items, notes, hidden}. Read when it is about to show. */
  const read=async i=>{
    const out={title:'',items:[],notes:[],hidden:false,cut:false};
    try{
      const s=await zip.xml(list[i],OFF_PIC),rel=await offRels(zip,list[i]),talk=rel.one('notesSlide');out.hidden=/^(0|false)$/.test(offAt(s.doc,'show'));out.cut=s.cut;shapes(offKid(offKid(s.doc,'cSld'),'spTree'),out,rel);
      if(talk){const n=await zip.xml(talk.path,OFF_PIC).catch(()=>null);for(const sp of offKids(offKid(offKid(n&&n.doc,'cSld'),'spTree'),'sp'))if(offAt(offFind(offKid(sp,'nvSpPr'),'ph'),'type')==='body')out.notes.push(...paras(offKid(sp,'txBody'),{get:()=>undefined}))}
    }catch(e){if(!e.office)throw e;out.bad=e.message}
    return out;
  };
  return {count:list.length,read};
}
if(typeof module!=='undefined'&&module.exports)module.exports={offOpen,offWord,offExcel,offSlides,offXml,offAt,offZip,offFormat,offNumber,offCol,offLetters,offCount};
