// node portal_tests/office_files_test.js (hub_tests/office_files_cases.py runs it). Hub 1.334.0: Word, Excel and PowerPoint files in the file preview
// (static/js/office-read.js and office-files.js) on a stand-in page, with files made here part by part: text, lists, tables, notes, comments, changes, dates
// and formulas; then files that mean harm or are broken: one that unpacks to gigabytes, a macro, addresses outside, a DOCTYPE, tags without an end, a
// password, an old format, half a file. Nothing may run, load or hang, and each answer is a plain sentence.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {env,settle}=require('./portal_data_env.js');
const O=require('../static/js/office-read.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const IDS={};for(const m of fs.readFileSync(path.join(__dirname,'../static/js/files.js'),'utf8').matchAll(/\$\('([\w-]+)'\)/g))IDS[m[1]]='div';
function zip(parts,{flag=0,stored=false}={}){   // {name: text or bytes, or {raw, size}: packed already}
  const out=[],dir=[];let at=0;
  for(const [name,v] of Object.entries(parts)){
    const n=Buffer.from(name),plain=v.raw?null:Buffer.from(v),raw=v.raw||(stored?plain:zlib.deflateRawSync(plain)),size=v.raw?v.size:plain.length,h=Buffer.alloc(30),c=Buffer.alloc(46),how=stored?0:8;
    h.writeUInt32LE(0x04034b50,0);h.writeUInt16LE(flag,6);h.writeUInt16LE(how,8);h.writeUInt32LE(raw.length,18);h.writeUInt32LE(size,22);h.writeUInt16LE(n.length,26);
    c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(flag,8);c.writeUInt16LE(how,10);c.writeUInt32LE(raw.length,20);c.writeUInt32LE(size,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(at,42);
    out.push(h,n,raw);dir.push(c,n);at+=30+n.length+raw.length;
  }
  const d=Buffer.concat(dir),e=Buffer.alloc(22);e.writeUInt32LE(0x06054b50,0);e.writeUInt16LE(Object.keys(parts).length,8);e.writeUInt16LE(Object.keys(parts).length,10);e.writeUInt32LE(d.length,12);e.writeUInt32LE(at,16);
  return Buffer.concat([...out,d,e]);
}
const R='http://schemas.openxmlformats.org/officeDocument/2006/relationships/',rels=list=>`<?xml version="1.0"?><Relationships>${list.map(([id,type,to,out])=>`<Relationship Id="${id}" Type="${R}${type}" Target="${to}"${out?' TargetMode="External"':''}/>`).join('')}</Relationships>`;
const PNG=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==','base64');
const word=(body,more={},links=[])=>zip({'_rels/.rels':rels([['r1','officeDocument','word/document.xml']]),'word/document.xml':`<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="w"><w:body>${body}</w:body></w:document>`,'word/_rels/document.xml.rels':rels(links),...more});
const p=(t,pr='')=>`<w:p>${pr&&`<w:pPr>${pr}</w:pPr>`}<w:r><w:t xml:space="preserve">${t}</w:t></w:r></w:p>`;
const book=(sheets,more={},pr='')=>zip({'_rels/.rels':rels([['r1','officeDocument','/xl/workbook.xml']]),'xl/workbook.xml':`<workbook>${pr}<sheets>${sheets.map((s,i)=>`<sheet name="${s[0]}" sheetId="${i+1}" ${s[2]||''} r:id="s${i}"/>`).join('')}</sheets></workbook>`,
  'xl/_rels/workbook.xml.rels':rels([...sheets.map((s,i)=>['s'+i,'worksheet',`worksheets/sheet${i}.xml`]),['x','sharedStrings','sharedStrings.xml'],['y','styles','styles.xml']]),...Object.fromEntries(sheets.map((s,i)=>[`xl/worksheets/sheet${i}.xml`,`<worksheet><sheetData>${s[1]}</sheetData></worksheet>`])),...more});
function page(){
  const pg=env([],{ids:{...IDS,box:'div'}});
  Object.assign(pg.env,{atob:t=>Buffer.from(t,'base64').toString('latin1'),btoa:t=>Buffer.from(t,'latin1').toString('base64'),TextDecoder,TextEncoder,DecompressionStream,Blob,DataView,Uint8Array,ArrayBuffer,Intl,syntaxFor:()=>'',NodeFilter:{SHOW_TEXT:4},requestAnimationFrame:f=>f(),__AIHUB_BUNDLED:1});
  pg.document.createTreeWalker=()=>({nextNode:()=>null});pg.document.createDocumentFragment=()=>pg.make('div');if(!pg.document.createTextNode)pg.document.createTextNode=t=>{const n=pg.make('span');n.textContent=t;return n};
  for(const f of ['js/markdown.js','js/files.js','js/file-views.js','js/office-read.js','js/office-files.js'])pg.load(f);return pg;
}
const pg=page(),wait=async()=>{for(let i=0;i<4000&&(i<40||!pg.flat('box'));i++){await settle();await new Promise(r=>setTimeout(r,1))}},box=()=>pg.nodes.box,flat=()=>pg.flat('box'),txt=n=>pg.walk(n).filter(x=>!x.children.length).map(x=>x.textContent).join('');
const show=async(name,bytes,size=bytes&&bytes.length,words=[])=>{
  pg.env.answer_=(op)=>{assert.equal(op,'read_file');if(!bytes)throw Error('asked');return {content_base64:bytes.toString('base64'),size:bytes.length}};pg.run('calls.length=0;auto=(op,a)=>answer_(op,a)');pg.env.file_={project_id:'p',revision:3,path:name,hash:'h',size,parts:false};pg.env.words_=words;
  pg.run('renderPreview($("box"),file_,words_).catch(e=>toasts.push(e.message))');await wait();return flat();
};
(async()=>{
  // Word
  const styles='<w:styles><w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style><w:style w:styleId="Mine"><w:name w:val="Mine"/><w:basedOn w:val="H1"/></w:style><w:style w:styleId="Loop"><w:name w:val="Loop"/><w:basedOn w:val="Loop"/></w:style></w:styles>';
  const nums='<w:numbering><w:abstractNum w:abstractNumId="7"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl><w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1.%2)"/></w:lvl></w:abstractNum><w:num w:numId="2"><w:abstractNumId w:val="7"/></w:num></w:numbering>';
  const li=(t,l)=>p(t,`<w:numPr><w:ilvl w:val="${l}"/><w:numId w:val="2"/></w:numPr>`),cell=(t,pr='')=>`<w:tc><w:tcPr>${pr}</w:tcPr>${p(t)}</w:tc>`;
  const body=p('Goals &amp; more','<w:pStyle w:val="Mine"/>')+p('Round','<w:pStyle w:val="Loop"/>')+li('one',0)+li('one a',1)+li('one b',1)+li('two',0)+
    '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>fat</w:t></w:r><w:r><w:rPr><w:b w:val="0"/></w:rPr><w:t> thin</w:t></w:r><w:r><w:rPr><w:vanish/></w:rPr><w:t>unseen</w:t></w:r><w:r><w:footnoteReference w:id="4"/></w:r><w:hyperlink r:id="web"><w:r><w:t>site</w:t></w:r></w:hyperlink><w:hyperlink r:id="bad"><w:r><w:t>trap</w:t></w:r></w:hyperlink></w:p>'+
    '<w:p><w:ins w:author="Ana"><w:r><w:t>new</w:t></w:r></w:ins><w:del w:author="Bo"><w:r><w:delText>old</w:delText></w:r></w:del><w:r><w:commentReference w:id="1"/></w:r><w:r><w:instrText>PAGE</w:instrText></w:r></w:p>'+
    `<w:tbl><w:tr>${cell('wide','<w:gridSpan w:val="2"/>')}${cell('tall','<w:vMerge w:val="restart"/>')}</w:tr><w:tr>${cell('a')}${cell('b')}${cell('','<w:vMerge/>')}</w:tr></w:tbl>`+
    '<w:p><w:r><w:drawing><wp:docPr descr="A dot"/><a:blip r:embed="pic"/></w:drawing></w:r><w:r><w:drawing><a:blip r:link="far"/></w:drawing></w:r><w:r><w:drawing><c:chart r:id="c"/></w:drawing></w:r></w:p>'+p('&lt;script&gt;alert(1)&lt;/script&gt;');
  const doc=word(body,{'word/styles.xml':styles,'word/numbering.xml':nums,'word/footnotes.xml':`<w:footnotes><w:footnote w:id="4">${p('A note')}</w:footnote></w:footnotes>`,'word/comments.xml':`<w:comments><w:comment w:id="1" w:author="Cy">${p('Why?')}</w:comment></w:comments>`,'word/media/dot.png':PNG,'word/vbaProject.bin':'macro'},
    [['s','styles','styles.xml'],['n','numbering','numbering.xml'],['f','footnotes','footnotes.xml'],['k','comments','comments.xml'],['pic','image','media/dot.png'],['far','image','https://evil.test/x.png',1],['web','hyperlink','https://example.test/a',1],['bad','hyperlink','javascript:alert(1)',1]]);
  let t=await show('plan.docm',doc);
  assert(txt(box().querySelector('h1')).includes('Goals & more'),'a heading through what its style is based on');for(const want of ['1.','1.a)','1.b)','2.','fat','thin','[1]','A note','[Comment 1]','Why?','2 tracked changes and 1 comment','It holds macros; none runs here.','One part of it comes from another place','A picture from another place, not loaded','A chart, shown only in Word','<script>alert(1)</script>'])assert(t.includes(want),want+' in '+t);
  assert(!t.includes('unseen')&&!t.includes('PAGE'));same(box().querySelectorAll('a').map(a=>a.href),['https://example.test/a'],'only a web address is a link');same([box().querySelectorAll('ins').length,box().querySelectorAll('del').length],[1,1]);
  const tds=box().querySelectorAll('td');same([tds.length,tds[0].colSpan,tds[1].rowSpan],[4,2,2]);same(box().querySelectorAll('img').map(i=>[i.src.slice(0,22),i.alt]),[['data:image/png;base64,','A dot']]);
  const tags=new Set(pg.walk(box()).map(n=>n.tag));for(const x of ['script','iframe','object','embed'])assert(!tags.has(x),x);
  assert((await show('empty.docx',word(''))).includes('no text in this document'));
  t=await show('long.docx',word(Array.from({length:1700},(_,i)=>p('line '+i)).join('')));assert(t.includes('Show more. 200 parts are left')&&!t.includes('line 1600'));await pg.button('box',/Show more/).onclick({});await wait();assert(flat().includes('line 1699'));
  assert((await show('long.docx',word(Array.from({length:1700},(_,i)=>p('line '+i)).join('')),900,['1690'])).includes('line 1690'),'down to the word that was looked for');
  // Excel
  const strings='<sst><si><t>Name</t></si><si><r><t>Ri</t></r><r><t>ch</t></r><rPh><t>no</t></rPh></si></sst>',st='<styleSheet><numFmts><numFmt numFmtId="170" formatCode="d\\-mmm\\-yyyy\\ h:mm"/><numFmt numFmtId="171" formatCode="[$€-407]#,##0.00;[Red]-[$€-407]#,##0.00"/><numFmt numFmtId="172" formatCode="0 &quot;days&quot;"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="170"/><xf numFmtId="171"/><xf numFmtId="10"/><xf numFmtId="172"/></cellXfs></styleSheet>';
  const rows='<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row><row r="3"><c r="A3" s="1"><v>46382</v></c><c r="B3" s="2"><v>46382.604166667</v></c><c r="C3" s="3"><v>-1234.5</v></c><c r="D3" s="4"><v>0.256</v></c><c r="AA3"><v>0.30000000000000004</v></c></row><row r="4"><c t="b"><v>1</v></c><c t="e"><v>#DIV/0!</v></c><c t="inlineStr"><is><t>=HYPERLINK(1)</t></is></c><c><f>SUM(A1:A2)</f><v>7</v></c><c><f>NOW()</f></c><c s="5"><v>3</v></c></row>';
  const xl=book([['Money',rows],['Second','<row r="1"><c r="A1"><v>5</v></c></row>'],['Quiet','','state="veryHidden"']],{'xl/sharedStrings.xml':strings,'xl/styles.xml':st});
  t=await show('m.xlsx',xl);const cells=()=>box().querySelectorAll('tbody tr').map(r=>r.children.map(txt).filter(Boolean));
  same(cells(),[['1','Name','Rich'],['3','2026-12-26','2026-12-26 14:30','-€1,234.50','25.60%','0.3'],['4','TRUE','#DIV/0!','=HYPERLINK(1)','7','=NOW()','3']]);assert(t.includes('3 sheets')&&t.includes('Quiet (hidden)')&&t.includes('27 columns'));assert.equal(box().querySelectorAll('td').find(c=>txt(c)==='7').title,'=SUM(A1:A2)');
  await pg.button('box','Second').onclick({});await wait();same(cells(),[['1','5']]);await pg.button('box',/Quiet/).onclick({});await wait();assert(flat().includes('This sheet is empty.'));
  t=await show('m.xlsx',xl,900,['5']);assert(pg.button('box','Money').getAttribute('aria-pressed')==='true');
  same([O.offNumber('1',{day:true}),O.offNumber('61',{day:true}),O.offNumber('0',{day:true},true),O.offNumber('0.75',O.offFormat(20))],['1900-01-01','1900-03-01','1904-01-01','18:00']);same(['A1','Z9','AA3','XFD1','1'].map(O.offCol),[0,25,26,16383,-1]);same([0,25,26,701,702].map(O.offLetters),['A','Z','AA','ZZ','AAA']);same([O.offCount(1994,'upperRoman'),O.offCount(28,'lowerLetter')],['MCMXCIV','bb']);
  t=await show('many.xlsx',book([['S',Array.from({length:450},(_,i)=>`<row r="${i+1}"><c><v>${i}</v></c></row>`).join('')]]));assert.equal(cells().length,200);await pg.button('box',/Show 200 more of 250/).onclick({});await wait();assert.equal(cells().length,400);
  t=await show('big.xlsx',book([['S',Array.from({length:260000},(_,i)=>`<row r="${i+1}"><c r="A${i+1}"><v>${i}</v></c></row>`).join('')]]));assert(t.includes('read so far'),'a sheet too long to read whole');
  // PowerPoint
  const sp=(ph,text)=>`<p:sp><p:nvSpPr><p:cNvPr id="1"/><p:nvPr><p:ph type="${ph}"/></p:nvPr></p:nvSpPr><p:txBody>${text.map(([x,l])=>`<a:p><a:pPr lvl="${l||0}"/><a:r><a:rPr b="1"/><a:t>${x}</a:t></a:r></a:p>`).join('')}</p:txBody></p:sp>`,slide=(x,a='')=>`<p:sld ${a}><p:cSld><p:spTree>${x}</p:spTree></p:cSld></p:sld>`;
  const deck=(slides,more={})=>zip({'_rels/.rels':rels([['r1','officeDocument','ppt/presentation.xml']]),'ppt/presentation.xml':`<p:presentation><p:sldIdLst>${slides.map((_,i)=>`<p:sldId id="${256+i}" r:id="q${i}"/>`).join('')}</p:sldIdLst></p:presentation>`,'ppt/_rels/presentation.xml.rels':rels(slides.map((_,i)=>['q'+i,'slide',`slides/slide${i}.xml`])),...Object.fromEntries(slides.map((s,i)=>[`ppt/slides/slide${i}.xml`,s])),...more});
  t=await show('talk.pptx',deck([slide(sp('body',[['point',0],['under',1]])+sp('title',[['Hello']])+sp('sldNum',[['9']])),slide('<p:graphicFrame><a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>in a table</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl></p:graphicFrame>','show="0"'),'<broken'],
    {'ppt/slides/_rels/slide0.xml.rels':rels([['n','notesSlide','../notesSlides/n.xml']]),'ppt/notesSlides/n.xml':`<p:notes><p:cSld><p:spTree>${sp('body',[['Say hi']])}</p:spTree></p:cSld></p:notes>`}));
  same(box().querySelectorAll('h3').map(txt),['Hello','Slide 2','Slide 3']);for(const want of ['3 slides.','point','under','2 of 3, hidden','in a table','Speaker notes','Say hi','damaged'])assert(t.includes(want),want);assert(!t.includes(' 9 '));
  t=await show('many.pptx',deck(Array.from({length:30},(_,i)=>slide(sp('title',[['S'+i]])))));assert(t.includes('Show 10 more of 10 slides')&&!t.includes('S25'));await pg.button('box',/Show 10 more/).onclick({});await wait();assert(flat().includes('S29'));
  // Broken and hostile: a plain sentence each time, and quickly
  const cfb=x=>{const b=Buffer.alloc(4096);b.writeUInt32BE(0xD0CF11E0,0);b.write(x,1024,'utf16le');return b},took=async(what,name,bytes,want)=>{const at=Date.now(),said=await show(name,bytes);assert(want.test(said),what+': '+said.slice(0,300));assert(said.includes('Download')||/damaged/.test(said),what+' offers the download');assert(Date.now()-at<6000,what+' took '+(Date.now()-at)+' ms')};
  await took('a password','a.docx',cfb('EncryptedPackage'),/protected with a password/);await took('an old file under a new name','a.xlsx',cfb('Workbook'),/older Office format/);await took('a locked part','a.docx',zip({'word/document.xml':'x'},{flag:1}),/protected with a password/);
  await took('no ZIP','a.docx',Buffer.from('hello, I am text'),/could not be read/);await took('half a file','a.docx',doc.subarray(0,doc.length>>1),/could not be read/);await took('another kind','a.docx',zip({'mimetype':'application/epub+zip'}),/not a Word, Excel or PowerPoint file/);await took('no text part','a.docx',zip({'a.txt':'x'}),/could not be read/);
  await took('entities','a.docx',zip({'word/document.xml':'<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><w:document><w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>'}),/could not be read/);await took('no end to the levels','a.docx',word('<w:sdt>'.repeat(100000)),/could not be read/);
  const part=zlib.deflateRawSync(Buffer.alloc(64*1024*1024,'<w:p/>')),head=zlib.deflateRawSync(Buffer.from('x'));assert(part.length<400000&&head.length);const bomb=zip({'word/document.xml':{raw:part,size:64*1024*1024}});
  await took('a small file that unpacks to a large one','a.docx',bomb,/could not be read|too long, or damaged/);const at=Date.now();const x=await O.offZip(new Uint8Array(bomb)).bytes('word/document.xml',1000);same([x.bytes.length,x.cut],[1000,true]);assert(Date.now()-at<1500,'it stops at the limit');
  for(const [what,text] of [['open comments','<!--'.repeat(300000)],['open tags','<a '.repeat(300000)],['quotes','<a b="'.repeat(300000)],['signs','<w:t>'+'&'.repeat(1000000)],['spaces','<a'+' '.repeat(1000000)]]){const t0=Date.now();try{const d=O.offXml('<r>'+text);O.offAt(d.doc.k[0],'val')}catch(e){assert(e.office,what+e.stack)}assert(Date.now()-t0<2500,what+' took '+(Date.now()-t0))}
  assert((await show('old.doc',null,500)).includes('An older Office format'));assert.equal(pg.run('calls').length,0,'not even asked for');assert((await show('huge.docx',null,30e6)).includes('Too large to preview here'));assert.equal(pg.run('calls').length,0);
  await show('a.docx',doc);const first=pg.env.file_;pg.run('renderPreview($("box"),file_)');pg.env.file_={...first,path:'b.txt'};pg.env.answer_=()=>({text:'plain',size:5});pg.run('renderPreview($("box"),file_)');await wait();assert(flat().includes('plain')&&!flat().includes('Goals'),'a late file does not cover the next one');
  same(pg.run('toasts'),[]);console.log('office files: ok');
})().catch(e=>{console.error(e);process.exit(1)});
