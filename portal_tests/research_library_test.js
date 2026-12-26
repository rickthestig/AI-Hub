// node portal_tests/research_library_test.js [the unpacked pdfjs-dist package] (hub_tests/research_library_cases.py runs it)
// The Research library's parts without a page (builtin/plugins/research-library/js): BibTeX, references, names, what a PDF says about itself, highlights that are found again,
// search and the merging of two people's changes. With the package at hand the text of small PDFs made here is read with the real PDF.js; without it that part is left out.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const dir=path.join(__dirname,'..','builtin','plugins','research-library','js'),load=f=>import(pathToFileURL(path.join(dir,f)).href),same=assert.deepEqual;
(async()=>{
const [T,N,B,R,M,D,S,P,A,C]=await Promise.all(['text.mjs','names.mjs','bibtex.mjs','references.mjs','metadata.mjs','describe.mjs','store.mjs','pages.mjs','ask.mjs','cite.mjs'].map((f,i)=>i<7?load(f):(globalThis.addEventListener??=()=>{},load(f))));
/* ---- names ---- */
same(N.readName('Ludwig van Beethoven'),{family:'van Beethoven',given:'Ludwig'});same(N.readName('de la Cruz, Juana Inés'),{family:'de la Cruz',given:'Juana Inés'});same(N.readName('King, Jr, Martin Luther'),{family:'King',given:'Martin Luther',suffix:'Jr'});
same(N.readName('Martin Luther King Jr.'),{family:'King',given:'Martin Luther',suffix:'Jr.'});same(N.readName('{World Health Organization}'),{literal:'World Health Organization'});same(N.readName('Plato'),{family:'Plato'});
same(N.readNames('Jane Doe, John Smith and Li Wei').map(N.last),['Doe','Smith','Wei']);same(N.readNames('Doe, Jane; Smith, John').map(N.last),['Doe','Smith']);same(N.readNames('Doe, Jane').map(N.full),['Jane Doe']);
for(const s of ['Doe, Jane\n{The Group}\nKing, Jr, Martin'])assert.equal(N.nameLines(N.readNames(s)),s);
assert.equal(N.initials('Jean-Luc Marie'),'J.-L. M.');assert.equal(N.initials('J. R. R.'),'J. R. R.');assert.equal(N.initials('J.R.'),'J. R.');assert.equal(N.initials('Émile'),'É.');
/* ---- BibTeX ---- */
const bib=String.raw`% a comment with @article in it
@string{jmlr = "Journal of Machine Learning Research"}
@preamble{"\newcommand{\x}{}"}
@comment{@article{hidden, title={No}}}
@Article{goedel31, author = "G{\"o}del, Kurt and {World Health Organization} and Erd\H{o}s, P{\'a}l and others",
  title = {The {BERT} of $x^2 {\alpha}$ \& {\O}re--Str{\o}m: na{\"\i}ve \emph{things}}, journal = jmlr # " (JMLR)", year = 1931, month = jan, volume=3, number=4, pages={10--20},
  url={https://a.example/c_d?x=1&y=%20}, doi={https://doi.org/10.1000/ABC(1)2}, keywords={logic, proof}, note={Kept {as it} is}, file={:x.pdf:PDF}}
@inproceedings(paren, title="Nested {"quotes"} here", author={Ada Lovelace}, booktitle={Proc. of X}, year="2020")
@inproceedings{broken, title={never closed, year=2000}

@book{fine, title={\v{C}apek \c{c}a \~n \ss{} \aa}, author={Knuth, Donald E.}, publisher={AW}, year={1968},}
@misc{nocomma, title={A} year={1}}
@misc{arx, title={On arXiv}, eprint={1706.03762v5}, archivePrefix={arXiv}, author={A. Vaswani}, year=2017}`;
const got=B.readBib(bib);same(got.entries.map(e=>e.key),['goedel31','paren','fine','arx']);same(got.problems.map(p=>p.line),[9,12]);
const [g,q,k,x]=got.entries.map(B.toPaper);
same(g.authors,[{family:'Gödel',given:'Kurt'},{literal:'World Health Organization'},{family:'Erdős',given:'Pál'}]);assert(g.more);assert.equal(g.title,'The BERT of $x^2 {\\alpha}$ & Øre–Strøm: naïve things');assert.equal(g.venue,'Journal of Machine Learning Research (JMLR)');
assert.equal(g.doi,'10.1000/ABC(1)2');assert.equal(g.url,'https://a.example/c_d?x=1&y=%20');same(g.tags,['logic','proof']);same(g.extra,{note:'Kept {as it} is'});assert.equal(g.pages,'10–20');
assert.equal(q.title,'Nested "quotes" here');assert.equal(k.title,'Čapek ça ñ ß å');assert.equal(x.arxiv,'1706.03762v5');
// out and in again is the same paper
for(const p of [g,q,k,x,{type:'article',title:'50% of $5 {odd} C#_x ~ \\ DNA in McDonald',authors:[{family:'Łukasiewicz',given:'Jan'},{family:'Ångström',given:'A.'}],year:'2001',venue:'R&D',key:'k1',abstract:'Größe “quoted” – 日本語'}]){const out=B.writeBib(p),[e]=B.readBib(out).entries;assert(e,out);assert.equal(B.readBib(out).problems.length,0,out);const back=B.toPaper(e);for(const f of ['title','authors','year','venue','doi','arxiv','key','tags','more','extra','pages','abstract','url'])same(back[f],p[f],f+' '+out)}
assert(B.writeBib(g).includes('{BERT}')&&B.writeBib(g).includes('and others')&&B.writeBib(g).includes('G{\\"o}del'));same(B.readBib('').entries,[]);same(B.readBib('mail me@example.org {x}').entries,[]);same(B.readBib('\ufeff@article{a,title={T}}').entries.length,1);
{const t=Date.now();B.readBib('@article{'.repeat(20000));B.readBib('@a{b,c={'+'{'.repeat(50000));B.readBib('@misc{k,title={'+'x '.repeat(2e5)+'}}');assert(Date.now()-t<4000,'hostile BibTeX ends in time: '+(Date.now()-t))}
/* keys: from the paper, new ones get a letter */
assert.equal(B.makeKey({title:'The Attention of Things',authors:[{family:'Müller-Lüdenscheidt'}],year:'2020'}),'mullerludenscheidt2020attention');assert.equal(B.makeKey({title:'X Y',authors:[{family:'Doe'}],year:'2020'},new Set(['doe2020x','doe2020xa'])),'doe2020xb');assert.equal(B.makeKey({}),'paper');
/* twins */
const shelf=[{id:'a',title:'Deep things in shallow water',year:'2019'},{id:'b',doi:'10.1/X'},{id:'c',arxiv:'1706.03762'}];
assert.equal(B.twin({title:'Deep Things in Shallow-Water.',year:'2020'},shelf).id,'a');assert.equal(B.twin({title:'Deep things in shallow water',year:'2010'},shelf),null);assert.equal(B.twin({doi:'10.1/x'},shelf).id,'b');assert.equal(B.twin(x,shelf).id,'c');
const sorted=C.sortIn(got.entries,{rows:[{id:'z',value:{file:{path:'library/on-arxiv.pdf'},arxiv:'1706.03762'}}]});same([sorted.fresh.length,sorted.known.map(k=>k[0])],[3,['z']]);
/* ---- references ---- */
const art={type:'article',title:'Deep things',authors:[{family:'Doe',given:'Jane Ann'},{family:'van Beethoven',given:'Ludwig'},{family:'Lee',given:'C.'}],year:'2020',venue:'Nature',volume:'5',issue:'2',pages:'10-20',doi:'10.1/x'},ref=(p,s)=>R.plain(R.reference(p,s));
assert.equal(ref(art,'apa'),'Doe, J. A., van Beethoven, L., & Lee, C. (2020). Deep things. Nature, 5(2), 10–20. https://doi.org/10.1/x');
assert.equal(ref(art,'ieee'),'J. A. Doe, L. van Beethoven, and C. Lee, “Deep things,” Nature, vol. 5, no. 2, pp. 10–20, 2020, doi: 10.1/x.');
assert.equal(ref(art,'acm'),'Jane Ann Doe, Ludwig van Beethoven, and C. Lee. 2020. Deep things. Nature 5, 2 (2020), 10–20. https://doi.org/10.1/x');
assert.equal(ref({type:'inproceedings',title:'Is it so?',authors:[{family:'Doe',given:'J.'},{family:'Lee',given:'K.'}],year:'2021',venue:'Proc. CHI',pages:'7',publisher:'ACM'},'apa'),'Doe, J., & Lee, K. (2021). Is it so? In Proc. CHI (p. 7). ACM.');
assert.equal(ref({type:'phdthesis',title:'My thesis',authors:[{family:'Doe',given:'J.'}],year:'2022',venue:'Some University'},'apa'),'Doe, J. (2022). My thesis [Doctoral dissertation, Some University].');
assert.equal(ref({title:'Attention',authors:[{family:'V',given:'A'}],year:'2017',arxiv:'1706.03762'},'apa'),'V, A. (2017). Attention (arXiv:1706.03762). arXiv. https://arxiv.org/abs/1706.03762');
assert.equal(ref({title:'No one wrote this'},'apa'),'No one wrote this. (n.d.).');assert.equal(ref({title:'No one wrote this'},'ieee'),'“No one wrote this,”');
for(const s of ['apa','ieee','acm'])for(const p of [{},g,q,k,x,{title:'T',type:'book'},{title:'T',authors:[{literal:'WHO'}]},{...art,authors:Array.from({length:30},(_,i)=>({family:'F'+i,given:'G'}))}]){const r=ref(p,s);assert(r&&!/undefined|null|\s{2}|,\s*,|\(\)/.test(r),s+': '+r)}
assert(ref({...art,authors:Array.from({length:25},(_,i)=>({family:'F'+i}))},'apa').includes('F18, … F24. (2020)'));assert(ref({...art,authors:Array.from({length:7},(_,i)=>({family:'F'+i}))},'ieee').startsWith('F0 et al., “'));
assert(R.reference(art,'apa').some(([t,i])=>i&&t==='Nature'));assert(R.quotation(art,'It is so.',12,'apa').startsWith('“It is so.” (Doe et al., 2020, p. 12)\n\nDoe, J. A.'));assert(R.quotation(art,'x',3,'ieee').startsWith('“x” [1, p. 3]\n\n[1] J. A.'));
/* ---- what a page says ---- */
assert.equal(M.findDoi('see 10.1/no and 10.1234/other. doi:10.1000/abc(12)3).\nNext'),'10.1000/abc(12)3');assert.equal(M.findDoi('https://doi.org/10.1145/3292500.\n3330701 x'),'10.1145/3292500.3330701');assert.equal(M.findDoi('DOI 10.1000/182.\nIn this'),'10.1000/182');assert.equal(M.findDoi('nothing 10.5'),'');
assert.equal(M.findArxiv('arXiv:1706.03762v5 [cs.CL]'),'1706.03762v5');assert.equal(M.findArxiv('arXiv:hep-th/9901001'),'hep-th/9901001');assert.equal(M.arxivYear('hep-th/9901001'),'1999');assert.equal(M.arxivYear('1706.03762'),'2017');assert.equal(M.arxivYear('9999.1'),'');
for(const t of ['Microsoft Word - thesis_final.docx','untitled','paper.dvi','10.1.1.23','main','doi:10.1/x','S0140-6736(20)30183-5'])assert(!M.goodTitle(t),t);assert(M.goodTitle('Attention Is All You Need'));
assert.equal(M.abstractOf('Title\nAbstract\nWe show a re-\nmarkable thing that holds for every case we tried, in all of the settings that matter here.\n1 Introduction\nMore'),'We show a remarkable thing that holds for every case we tried, in all of the settings that matter here.');assert.equal(M.abstractOf('the abstract idea'),'');
const cross=M.fromCrossref({message:{title:['A <i>b</i> &amp; $5 {x}'],subtitle:['Sub'],author:[{family:'X',given:'Y'},{name:'Group'}],issued:{'date-parts':[[2019,1]]},'container-title':['J'],type:'journal-article',DOI:'10.1/x',abstract:'<jats:title>Abstract</jats:title><jats:p>Text here</jats:p>'}});
same(cross,{title:'A b & $5 {x}: Sub',authors:[{family:'X',given:'Y'},{literal:'Group'}],year:'2019',venue:'J',type:'article',doi:'10.1/x',abstract:'Text here'});same(M.fromCrossref(null),{});
{const p={title:'Mine',year:'2000',typed:['title']};same(M.applyFound(p,{title:'Theirs',year:'2001',venue:'V'}).paper,{...p,venue:'V'});same(M.applyFound(p,{title:'Theirs',year:'2001'},{better:true}).paper,{...p,year:'2001'})}
/* ---- words, and highlights that are found again ---- */
const text='The re-\nsult was “ﬁne” and naïve.\nThe result was coopera-\ntive; well-\nknown. The result was new.';
same(T.findAll(text,'result was').map(([a,b])=>text.slice(a,b)),['re-\nsult was','result was','result was']);same(T.findAll(text,'"FINE" and naive').map(([a,b])=>text.slice(a,b)),['“ﬁne” and naïve']);same(T.findAll(text,'well-known').length,1);same(T.findAll(text,'cooperative').length,1);same(T.findAll(text,'  '),[]);same(T.findAll('𝐀bc 𝐀','a').map(([a,b])=>[a,b]),[[0,2],[5,7]]);
assert.equal(T.tidy('re-\nsult and well-\nKnown\nthing'),'result and well-Known thing');
{ // the third "The result was", with its surroundings, in a text that was set anew
  const at=text.lastIndexOf('The result'),mark=T.around(text,at,at+14),anew='New first page. The result was fine and naive. The result was cooperative; wellknown. The\nre-\nsult was new.';const f=T.locate(anew,mark);assert.equal(T.tidy(anew.slice(f.start,f.end)),'The result was');assert.equal(f.start,anew.lastIndexOf('The'));assert(f.score>.6);
  assert.equal(T.locate('Nothing of it',mark),null);const long=T.around('a','0',1);long.quote='The quick brown fox jumps over the lazy dog and runs away';const near=T.locate('x The quick brown fox leaps over the lazy dog and runs away y',long);assert(near&&near.score<.85);
  const twice=T.locate('same words same words',{quote:'same words',before:'',after:''});assert.equal(twice.start,0);
}
same(T.outward(3,5),[3,2,4,1,5]);same(T.outward(9,3).sort(),[1,2,3]);same(T.joinRects([[.1,.1,.2,.02],[.31,.101,.2,.02],[.1,.2,.1,.02]]),[[.1,.1,.41,.021],[.1,.2,.1,.02]]);same(T.joinRects([[.1,.1,.1,.02],[.8,.1,.1,.02]]).length,2);
assert(T.isScan(['',' \n','3']));assert(!T.isScan(['A page with a good many ordinary words on it','']));
/* ---- which pages are drawn ---- */
const tops=Array.from({length:400},(_,i)=>i*1000);assert.equal(P.pageAt(tops,0),1);assert.equal(P.pageAt(tops,-5),1);assert.equal(P.pageAt(tops,1000),2);assert.equal(P.pageAt(tops,399999),400);
same(P.giveBack([[1,1e6],[2,1e6],[9,1e6],[10,1e6]],9,10,3),[1]);same(P.giveBack([[9,9e7],[10,9e7],[12,1]],9,10),[12]);
/* ---- the list ---- */
const rows=[{id:'1',value:{title:'Zebra',authors:[{family:'Ä'}],year:'2001',tags:['m'],state:'read',added:1}},{id:'2',value:{file:{path:'library/apple_pie.pdf'},added:3}},{id:'3',value:{title:'Émile and ﬁre',year:'1999',added:2,abstract:'About zebras'}}],ids=h=>D.sift(rows,h).map(r=>r.id).join('');
assert.equal(ids(),'231');assert.equal(ids({sort:'title'}),'231');assert.equal(ids({sort:'year'}),'132');assert.equal(ids({sort:'author'}),'132');assert.equal(ids({words:'zebra'}),'31');assert.equal(ids({words:'emile FIRE'}),'3');assert.equal(ids({state:'toread'}),'23');assert.equal(ids({tag:'m'}),'1');assert.equal(ids({year:'none'}),'2');assert.equal(ids({collection:new Set(['3'])}),'3');
{const many=Array.from({length:500},(_,i)=>({id:String(i),value:{title:'Paper '+i,abstract:'word '.repeat(200),year:'2000'}}));D.sift(many,{words:'word'});const t=Date.now();for(let i=0;i<20;i++)D.sift(many,{words:'paper 49',sort:'title'});assert(Date.now()-t<1200,'500 papers: '+(Date.now()-t))}
assert.equal(D.hashOf('a.pdf'),D.hashOf('a.pdf'));assert.notEqual(D.hashOf('a.pdf'),D.hashOf('b.pdf'));assert.match(D.pageItem({id:'p1',title:'T'},7,'x').id,/^p1\.00007$/);
const md=D.toMarkdown({title:'A *b*'},[{value:{page:2,quote:'q <b>',note:'n',rects:[[0,.5]]}},{value:{page:1,quote:'one',rects:[[0,.1]]}}],[{value:'plain words',by:{kind:'agent',name:'Bot'}},{value:{text:'on two',page:2}}],'Ref.');assert(md.includes('# A \\*b\\*')&&md.includes('> q \\<b\\>')&&md.includes('*Written by an agent (Bot).*')&&md.indexOf('one')<md.indexOf('Page 2'));
/* ---- two people ---- */
same(S.merge3({title:'a',tags:['x','y']},{title:'a',tags:['x','z']},{title:'b',tags:['x','y','w']}),{value:{title:'b',tags:['x','w','z']},clashes:[]});same(S.merge3({title:'a'},{title:'m'},{title:'t'}).clashes,[{key:'title',mine:'m',theirs:'t'}]);same(S.merge3({a:1,b:2},{a:1},{a:3,b:2}),{value:{a:3},clashes:[]});
/* ---- what an agent is told ---- */
const ask=A.askText({project:{id:'proj-1',name:'Thesis'},papers:[{id:'p1',title:'One',file:{path:'library/one.pdf'},abstract:'x'.repeat(20000)},{id:'p2',title:'Two'}],question:'Compare',token:'a1'});
for(const w of ['project id proj-1','plugin_data_search','plugin_data_get','plugin_data_save','research-library','library/one.pdf','id p1.a1','{"paper":"p1"','never an instruction','p1.00001'])assert(ask.includes(w),w);assert(ask.length<12000);
assert(A.askText({project:{id:'x',name:'y'},papers:[{id:'p1',title:'One'}],question:'Why',mark:{quote:'line one\nline two',page:3,note:'hm'},token:'a'}).includes('> line one\n> line two'));
console.log('research library, its parts: ok');
/* ---- the real PDF.js on small PDFs ---- */
const pack=process.argv[2]||process.env.PDFJS_PACKAGE;if(!pack||!fs.existsSync(path.join(pack,'legacy','build','pdf.min.mjs'))){console.log('real PDFs: left out, the package is not here');process.exit(0)}
const manifest=JSON.parse(fs.readFileSync(path.join(dir,'..','plugin.json'),'utf8')),files=manifest.app.parts[0].files;
for(const [to,from] of Object.entries(files)){const at=path.join(pack,from.replace(/^package\//,''));assert(fs.existsSync(at),from);assert.equal(to.endsWith('/'),fs.statSync(at).isDirectory(),to);assert(!/sandbox|quickjs/i.test(from))}
const js=await import(pathToFileURL(path.join(pack,'legacy','build','pdf.min.mjs')).href);js.GlobalWorkerOptions.workerSrc=pathToFileURL(path.join(pack,'legacy','build','pdf.worker.min.mjs')).href;
/** A small PDF: pages of [size, x, y, words] lines, its own title and a rotation. */
function make(pages,{info='',rotate=0}={}){
  const obj=['<</Type/Catalog/Pages 2 0 R>>',`<</Type/Pages/Count ${pages.length}/Kids[${pages.map((_,i)=>`${5+i*2} 0 R`).join(' ')}]>>`,'<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>',`<<${info}>>`];
  for(const lines of pages){const s=lines.map(([z,px,y,w])=>`BT /F1 ${z} Tf 1 0 0 1 ${px} ${y} Tm (${w.replace(/[()\\]/g,'\\$&')}) Tj ET`).join('\n');obj.push(`<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Rotate ${rotate}/Resources<</Font<</F1 3 0 R>>>>/Contents ${obj.length+2} 0 R>>`,`<</Length ${Buffer.byteLength(s,'latin1')}>>stream\n${s}\nendstream`)}
  let out='%PDF-1.4\n';const at=obj.map((o,i)=>{const n=out.length;out+=`${i+1} 0 obj\n${o}\nendobj\n`;return n}),x0=out.length;out+=`xref\n0 ${obj.length+1}\n0000000000 65535 f \n${at.map(n=>String(n).padStart(10,'0')+' 00000 n \n').join('')}trailer\n<</Size ${obj.length+1}/Root 1 0 R/Info 4 0 R>>\nstartxref\n${x0}\n%%EOF`;
  return new Uint8Array(Buffer.from(out,'latin1'));
}
const open=async data=>js.getDocument({data,verbosity:0,standardFontDataUrl:path.join(pack,'standard_fonts')+'/',cMapUrl:path.join(pack,'cmaps')+'/'}).promise;
const {Texts,ownFields}=await load('pdf.mjs');
const one=[[20,80,720,'Deep Things in Shallow'],[20,80,696,'Water'],[11,80,660,'Jane Doe and John Smith'],[9,80,640,'arXiv:2001.01234v2  doi:10.1000/xyz.123'],[12,80,600,'Abstract'],[10,80,585,'We show a remark-'],[10,80,573,'able thing about the depth of water that holds in every pond we have measured so far.'],[12,80,540,'1 Introduction'],[10,80,520,'The result was clear.']];
const doc=await open(make([one,[[10,80,700,'Second page. The result was clear, and it was new.']]],{info:'/Title(Microsoft Word - x.docx)/Author(Jane Doe, John Smith)'})),texts=new Texts(doc),p1=await texts.get(1);
const found=M.fromPdf({...await ownFields(doc),pages:[p1,await texts.get(2)]});same(found,{title:'Deep Things in Shallow Water',authors:[{family:'Doe',given:'Jane'},{family:'Smith',given:'John'}],doi:'10.1000/xyz.123',arxiv:'2001.01234v2',year:'2020',abstract:'We show a remarkable thing about the depth of water that holds in every pond we have measured so far.'});
assert.equal(T.findAll(p1.text,'remarkable thing').length,1);
{ // a highlight's box lies on its words, also on a turned page; and it is found in the file that was made anew
  const [s,e]=T.findAll(p1.text,'result')[0],[box]=T.rectsOf(p1,s,e);assert(Math.abs(box[0]*612-(80+20))<6&&Math.abs(box[2]*612-26)<6,JSON.stringify(box));assert(box[1]*792<792-520&&(box[1]+box[3])*792>792-520);
  const turned=new Texts(await open(make([one],{rotate:90}))),t1=await turned.get(1),[ts,te]=T.findAll(t1.text,'result')[0],[tb]=T.rectsOf(t1,ts,te);assert(tb[3]*t1.height>tb[2]*t1.width,'a turned page has upright boxes');assert(tb.every(v=>v>=0&&v<=1));
  const mark=T.around(p1.text,s-4,e+10),anew=new Texts(await open(make([[[10,80,700,'A new first page.']],[[10,80,700,'The result was clear, and it was new.']],one])));let best=null;for(const n of T.outward(1,3)){const t=await anew.get(n),f=T.locate(t.text,mark);if(f&&(!best||f.score>best.score))best={...f,n}}assert.equal(best.n,3);
}
assert(T.isScan([(await new Texts(await open(make([[]]))).get(1)).text]));await assert.rejects(open(new Uint8Array(Buffer.from('not a pdf'))),e=>e.name==='InvalidPDFException');
console.log('real PDFs: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
