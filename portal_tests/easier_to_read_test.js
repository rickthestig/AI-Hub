// node portal_tests/easier_to_read_test.js [<hub address> <json: project, revision, big>] (hub_tests/easier_to_read_cases.py runs it, alone and against its own local hub)
// Hub 1.302.0: formulas (math-lite.js), footnotes, call-outs, Contents and heading links (read-view.js), JSON, YAML and TOML (file-tree-view.js), logs and long text
// (long-text.js), the print sheet (print-one.js) and a picture before and after (picture-pair.js), with the real renderPreview and markdown.js, on a page without a layout.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page:canvasPage}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
function page(api){
  const p=canvasPage({api}),e=p.env,doc=p.doc,texts=n=>n.nodeType===3?[n]:n.kids.flatMap(texts);
  Object.assign(e,{NodeFilter:{SHOW_TEXT:4},MathMLElement:class{},getSelection:()=>({isCollapsed:true}),skelRows:()=>[],MutationObserver:class{observe(){}disconnect(){}},TypeError,Error,Promise,motionOK:()=>false,removeEventListener(){},previewed:[],
    openFileDialog:async f=>{p.opened.push(f)},FileReader:class{readAsDataURL(b){this.result='data:x;base64,'+b.b64;Promise.resolve().then(()=>this.onload())}}});
  doc.createTreeWalker=root=>{const l=texts(root);let i=-1;return {nextNode:()=>l[++i]||null}};
  doc.title='AI Hub';doc.execCommand=()=>false;e.copyNoStart=true;
  const box=p.el('div');box.id='file-dialog-body';const acts=p.el('div'),dl=p.el('a','Download');dl.id='download-file';acts.append(dl);const dlg=p.el('dialog');dlg.id='file-dialog';dlg.append(box,acts);doc.body.append(dlg);dlg.open=true;p.boxed=box;p.acts=acts;
  Object.defineProperty(Object.getPrototypeOf(box),'offsetParent',{configurable:true,get(){for(let n=this;n&&n.nodeType===1;n=n.parentNode)if(n.hidden)return null;return doc.body}});
  Object.defineProperty(Object.getPrototypeOf(box),'nodeValue',{configurable:true,get(){return this.nodeType===3?this._t:null}});Object.getPrototypeOf(box).cloneNode=function(){const n=doc.createElement(this.tag);n.className=this.className;return n};
  const cut=(f,a,b)=>{const s=read(f);return s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)))};
  p.run(cut('files.js','function searchWords','function fileMeta('));p.run(cut('who-wrote.js','function wwSplit(','function wwLines('));p.run(read('copy.js'));
  p.run(cut('helpers.js','function paneShow(','/* The open project'));p.run('var routeWrite=()=>{};'+read('file-link.js'));
  for(const f of ['math-lite.js','read-view.js','file-tree-view.js','long-text.js','print-one.js','picture-pair.js'])p.run(read(f));
  p.show=async(file,words)=>{e.file_={project_id:'p1',revision:3,hash:'h',size:10,parts:false,...file};e.words_=words||[];await p.run('renderPreview($("file-dialog-body"),file_,words_)');await p.settle(20);return box};
  return p;
}
const f=t=>typeof t[2]==='string'?t[2]:t[0]+'('+t[2].map(f).join(' ')+')',lines=n=>n.querySelectorAll('.rd-text').map(x=>x.textContent);
async function alone(){
  /* ---- Formulas ---- */
  const files=new Map(),asked=[];let hold=null;
  const p=page(async(op,a)=>{asked.push([op,a]);if(op!=='read_file')throw Error('unexpected '+op);if(hold)await hold;const t=files.get(a.path);if(t===undefined)throw Error('File not found');
    if(t.b64)return {text:null,content_base64:t.b64,size:9};
    if(a.start_line){const l=t.split(/(?<=\n)/),part=l.slice(a.start_line-1,a.start_line-1+a.line_count);return {text:part.join(''),start_line:a.start_line,line_count:part.length,total_lines:l.length}}return {text:t,size:t.length,revision:a.revision}});
  p.env.current={id:'p1',name:'Rocket',selected_revision:3,revision:3,manifest:{'docs/a.md':'h1','pic.png':'h2','docs/b.md':'h3'}};p.env.fileInfo={sizes:{},parts:new Set()};p.env.fxCached=()=>null;
  const tex=s=>{p.env.t_=s;const t=p.run('rdTex(t_)');return t&&f(t)};
  same(tex('E = mc^2'),'mrow(E = m msup(c 2))');same(tex('\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}'),'mrow(mfrac(mrow(− b ± msqrt(mrow(msup(b 2) − 4 a c))) mrow(2 a)))');
  same(tex('\\sum_{i=1}^{n} x_i'),'mrow(munderover(∑ mrow(i = 1) n) msub(x i))');same(tex('\\int\\limits_0^1 f'),'mrow(munderover(∫ 0 1) f)');same(tex("f''(x)"),'mrow(msup(f ′′) ( x ))');
  same(tex('\\begin{bmatrix}1&0\\\\0&1\\end{bmatrix}'),'mrow(mrow([ mtable(mtr(mtd(1) mtd(0)) mtr(mtd(0) mtd(1))) ]))');
  const good=['\\alpha+\\beta\\leq\\Gamma','\\hat{y}=\\mathbf{W}x+b','P(A\\mid B)=\\frac{P(B\\mid A)P(A)}{P(B)}','\\lim_{x\\to 0}\\frac{\\sin x}{x}=1','\\mathcal{L}(\\theta)=-\\sum_i y_i\\log\\hat{y}_i','\\operatorname*{arg\\,max}'.replace('\\,',' ')+'_x f(x)','x \\in \\mathbb{R}^{n\\times m}','\\left\\{\\frac12\\right\\}','\\left. x\\right|_{x=0}',
    '\\begin{aligned}a&=b\\\\&=c\\end{aligned}','\\begin{cases}1&\\text{if }x>0\\\\0&\\text{otherwise}\\end{cases}','a \\\\ b','\\text{precision}=\\frac{TP}{TP+FP}','\\overline{AB}\\parallel\\vec{v}','\\binom{n}{k}','n!\\approx\\sqrt{2\\pi n}\\left(\\frac ne\\right)^n','\\nabla\\cdot\\vec E=\\frac{\\rho}{\\varepsilon_0}','90\\%','a\\not=b','\\underbrace{x+y}_{\\text{sum}}','\\begin{array}{lr}a&b\\end{array}','O(n \\log n)','{\\displaystyle \\sum x}','\\big( x \\big)','x\\equiv 1\\pmod{n}','e^{i\\pi}+1=0','\\|x\\|_2','a \\, b \\quad c','\\mathrm{d}x','\\xrightarrow{f}','\\boxed{42}','\\tag{1} x','\\substack{a\\\\b}'];
  for(const t of good)assert(tex(t),'known: '+t);
  for(const t of ['\\constructor x','\\toString','\\begin{constructor}x\\end{constructor}','\\foo','\\color{red}x','\\href{javascript:alert(1)}{x}','{a','a}','x^a^b','a & b','\\begin{foo}x\\end{foo}','\\frac{1}','\\left( x','','   ','$x','\\def\\a{b}','x_','\\text{\\foo}','{'.repeat(500)+'}'.repeat(500),'x'.repeat(7000)])assert.equal(tex(t),null,'not known: '+t.slice(0,40));
  for(const t of ['{'.repeat(3000),'\\frac'.repeat(1000),'\\left('.repeat(900),'\\begin{matrix}'.repeat(300),"x'".repeat(2000),'\\sqrt['.repeat(900)]){const at=Date.now();tex(t);assert(Date.now()-at<2000,'quick: '+t.slice(0,12))}
  /* ---- Markdown ---- */
  const md=(t,ctx)=>{p.env.t_=t;p.env.c_=ctx||{};return p.run('mdBuild(mdParse(t_),c_)')},math=n=>n.querySelectorAll('math').map(m=>m.attrs.alttext);
  for(const t of ['It costs $5 and $6.','From $5-$10 a month','US$5 or C$ 6','Set $HOME and $PATH','`$x$` is code','a $ b $ c','$5, $6 and $7','echo $$ and $!','\\$x\\$','between $5 to $ 7','"$FOO/$BAR"','5$ and 6$','$1,000 or 2,000$','cost ($5/mo) vs ($9/mo)'])same(math(md(t)),[],t);
  same(md('It costs $5 and $6.').textContent,'It costs $5 and $6.');same(math(md('So $x_1$ and $y^2$, or $a_i * b_i$.')),['x_1','y^2','a_i * b_i']);same(md('See $\\foo{a}_1 *b* c$ here').textContent,'See $\\foo{a}_1 *b* c$ here');
  same(math(md('Text\n$$\n\\frac{a}{b}\n$$\nmore $$x^2$$ end\n\n```math\n\\pi r^2\n```\n\n$$E=mc^2$$')),['\\frac{a}{b}','x^2','\\pi r^2','E=mc^2']);assert(md('$$\n\\nope{x}\n$$').textContent.includes('$$\n\\nope{x}\n$$'));assert(md('$$ never closed\n\nnext').textContent.includes('$$ never closed'));
  same(math(md('| a | b |\n|---|---|\n| $x$ | $5 |\n\n- item $k$\n\n> q $z$')),['x','k','z']);
  p.run('var MathWas=MathMLElement;MathMLElement=undefined');same(md('So $x_1$ is').textContent,'So $x_1$ is');p.run('MathMLElement=MathWas');   // a browser that draws no formulas
  let n=md('One[^a], two[^b], one again[^a], none[^zz].\n\n[^b]: Second *note*.\n[^a]: First\n    goes on.\n\n    And a part.\n[^c]: Nobody names it.\n\nAfter.');
  const refs=n.querySelectorAll('.rd-ref').map(r=>r.textContent);same(refs,['1','2','1']);assert(n.textContent.includes('none[^zz].'));let sec=n.querySelector('.rd-notes'),li=sec.querySelectorAll('li');
  same(li.map(l=>l.value),[1,2,3]);assert(/First\s+goes on\..*And a part\./s.test(li[0].textContent)&&/Second note/.test(li[1].textContent)&&/Nobody names it/.test(li[2].textContent));same(li.map(l=>l.querySelectorAll('.rd-back').length),[1,1,0]);assert.equal(n.lastChild,sec);
  p.doc.body.append(n);const second=n.querySelectorAll('.rd-ref button')[2];second.click();assert.equal(p.doc.activeElement,li[0]);li[0].querySelector('.rd-back').click();assert.equal(p.doc.activeElement,second,'back to the one that was pressed');n.remove();
  n=md('> [!WARNING]\n> Do not *press*.\n> - [ ] box\n\n> [!note] A title\n> x\n\n> [!OTHER]\n> y');const calls=n.querySelectorAll('.rd-call');same(calls.map(c=>[c.attrs['aria-label'],c.children[0].textContent]),[['Warning','Warning'],['Note','Note: A title']]);assert(n.querySelector('blockquote').textContent.includes('[!OTHER]'));
  p.run(read('md-ticks.js').slice(0,read('md-ticks.js').indexOf('function mtId(')));p.env.t_='> [!TIP]\n> - [ ] one\n\n- [ ] two\n\nx[^1]\n\n[^1]: - [ ] not a box to press\n';let ticks=0;same(p.run('mtTasks(mdParse(t_)).map(t=>t.name)'),['one','two']);md(p.env.t_,{tick:()=>ticks++});assert.equal(ticks,2,'boxes in a note are only looked at');assert(p.run('mtToggle(t_,1,true)').includes('- [x] two'));
  same(md('See [this](#50%), [that](b.md#%) and *more*.').textContent,'See this, that and more.','one odd % in a link does not stop the drawing');{const at=Date.now();md('$$ a\n'.repeat(75000));assert(Date.now()-at<5000,'beginnings of a formula without an end: '+(Date.now()-at))}
  n=md('```js\nlet a = "<b>...</b>";\n```');n.querySelector('.copy-btn').click();await p.settle();assert.equal(p.env.copied,'let a = "<b>...</b>";');
  const hostile=['$'.repeat(20000),'$x '.repeat(6000),'[^'.repeat(9000),'[^a]: '.repeat(3000),'$$\n'.repeat(5000),'> [!NOTE]\n'.repeat(4000),'\\$'.repeat(9000)];for(const t of hostile){const at=Date.now();md(t);assert(Date.now()-at<4000,'quick: '+t.slice(0,8)+' '+(Date.now()-at))}
  n=md('<script>alert(1)</script> $\\text{<img src=x onerror=1>}$ [^1]\n\n[^1]: <iframe src=x>\n\n> [!NOTE] <b>x</b>\n> y');assert(!n.querySelectorAll('script,img,iframe,b').length);
  /* ---- A file: Contents, heading links, the heading an address names ---- */
  const doc='# Plan\n\n## One\n\ntext\n\n### Deep $x$\n\n## Two\n\n## Three\n';files.set('docs/a.md',doc);let box=await p.show({path:'docs/a.md'});
  let toc=box.querySelector('.rd-toc');same(toc.querySelectorAll('li').map(l=>[l.className,l.textContent]),[['rd-toc-1','One'],['rd-toc-2','Deep x'],['rd-toc-1','Two'],['rd-toc-1','Three']]);assert(!toc.open,'no room: a fold');
  toc.querySelectorAll('button')[2].click();assert.equal(p.doc.activeElement,box.querySelectorAll('.md-h')[3]);
  box.querySelectorAll('.rd-anchor')[1].click();await p.settle();assert.equal(p.env.copied,'https://hub.test/#file/p1/docs%2Fa.md/~one');
  files.set('docs/s.md','# A\n\n## B\n');box=await p.show({path:'docs/s.md'});assert(!box.querySelector('.rd-toc'));box=await p.show({path:'docs/s.md',revision:2});assert(!box.querySelector('.rd-anchor'),'an older revision has no address');
  p.run("fileLinkShown({project_id:'p1',path:'docs/a.md',revision:3,anchor:'two'})");assert.equal(p.run('fileLinkNow()'),'#file/p1/docs%2Fa.md/~two');assert.equal(box._rdAnchor,'two');const at=[];p.env.at_=at;p.run('mdScrollTo=(r,a)=>at_.push(a)');await p.show({path:'docs/a.md'});same(at,['two']);await p.show({path:'docs/a.md'});same(at,['two'],'once');
  p.run("var routeSeq=1,routeReady=false,routeEntry=()=>null,routeGo=async()=>{},currentView='detail'");p.env.fxLoadProject=async()=>({id:'p1',name:'Rocket',revision:3,manifest:{'docs/a.md':'h1','odd/~x':'h5'},sizes:{},parts:new Set()});p.opened.length=0;
  p.doc.querySelector('dialog').open=false;await p.run("fileLinkGo('p1','docs/a.md/~two')");await p.run("fileLinkGo('p1','odd/~x')");same(p.opened.map(o=>[o.path,o.anchor]),[['docs/a.md','two'],['odd/~x',null]].map(([a,b])=>[a,b||undefined]));await assert.rejects(p.run("fileLinkGo('p1','gone.md/~two')"),/not in Rocket/);p.doc.querySelector('dialog').open=true;
  /* ---- JSON ---- */
  const js='{"id": 12345678901234567890, "id": 1.0, "scenarios": ['+Array.from({length:450},(_,i)=>`{"name":"s${i}","state":"${i===399?'fail':'ok'}","n":{"x y":[]}}`).join(',')+'], "text": "a\\n\\"b\\"", "z": null}';files.set('r.json',js);
  box=await p.show({path:'r.json'});const row=t=>box.querySelectorAll('.rd-row').find(r=>r.textContent.startsWith(t)),rows=()=>box.querySelectorAll('.rd-row').length;
  assert(row('"id": 12345678901234567890')&&row('"id": 1.0'),'as written');assert(row('"scenarios": [ ] 450 items'));assert.equal(rows(),6);assert.equal(row('"scen').attrs['aria-expanded'],'false');
  row('"scen').dispatch(p.ev('click'));assert.equal(rows(),206);same(box.querySelector('.rd-path').textContent,'scenarios');p.button(box,'Show 200 more of 250').click();assert.equal(rows(),406);
  const find=box.querySelector('input');find.value='fail';find.onkeydown(p.ev('keydown',{key:'Enter'}));same(box.querySelectorAll('.rd-hit').map(h=>h.textContent),['scenarios[399].state"fail"']);assert.equal(box.querySelector('.rd-path').textContent,'scenarios[399].state');assert.equal(p.doc.activeElement._n.t,'s');
  await p.press(box,'Copy path');assert.equal(p.env.copied,'scenarios[399].state');await p.press(box,'Copy value');assert.equal(p.env.copied,'fail');p.key('ArrowLeft');assert.equal(box.querySelector('.rd-path').textContent,'scenarios[399]');await p.press(box,'Copy value');assert.equal(p.env.copied,'{\n  "name": "s399",\n  "state": "fail",\n  "n": {\n    "x y": []\n  }\n}');
  const r399=box.querySelectorAll('.rd-row').find(r=>r.textContent.startsWith('399'));r399.focus();p.key('ArrowLeft');assert.equal(r399.attrs['aria-expanded'],'false');p.key('ArrowRight');assert.equal(r399.attrs['aria-expanded'],'true');p.key('ArrowDown');assert.equal(box.querySelector('.rd-path').textContent,'scenarios[399].name');p.key('Home');assert.equal(box.querySelector('.rd-path').textContent,'The whole file');
  find.value='nothing here';find.onkeydown(p.ev('keydown',{key:'Enter'}));assert(box.textContent.includes('Not found'));
  await p.press(box,'Raw text');assert.equal(box.querySelector('.preview-text').textContent,js);box=await p.show({path:'r.json'});assert(!box.querySelector('.rd-tree'),'the choice is kept');await p.press(box,'Tidy');
  const far='['+Array.from({length:30000},(_,i)=>i).join(',')+']';files.set('far.json',far);box=await p.show({path:'far.json'},['29000']);assert(rows()<500,'far down without drawing all: '+rows());assert.equal(box.querySelector('.rd-path').textContent,'[29000]');assert(p.button(box,'Show 200 more of 28,780'));p.button(box,'Show 200 more of 28,780').click();assert(p.button(box,'Show 200 more of 28,580'));
  files.set('bad.json','{\n "a": 1,\n "b" 2\n}');box=await p.show({path:'bad.json'});assert(box.textContent.includes('a colon is missing (line 3, column 6)')&&box.querySelector('.preview-text').textContent===files.get('bad.json'));
  files.set('c.json','// hi\n{"a": [1, 2,], /* x */ "b": "<img src=x>"}');box=await p.show({path:'c.json'});assert(box.textContent.includes('Comments in this file'));assert(!box.querySelector('img'));
  files.set('l.jsonl','{"a":1}\n\nnot json\n{"b":2}\n{"c":3}\n');box=await p.show({path:'l.jsonl'});assert(row('Line 1 { } 1 name')&&row('Line 3 not json not JSON')&&row('Line 5'));
  files.set('deep.json','['.repeat(5000)+']'.repeat(5000));box=await p.show({path:'deep.json'});assert(box.querySelector('.preview-text')&&box.textContent.includes('deeper'));files.set('e.json','');box=await p.show({path:'e.json'});assert.equal(box.querySelector('pre').textContent,'');
  for(const t of ['1\n'+'{\n'.repeat(250000),'1\n'+'/*\n'.repeat(250000),'1\n'+'{"a":[\n'.repeat(80000)]){files.set('h.json',t);const at=Date.now();box=await p.show({path:'h.json'});assert(box.textContent.match(/^Shown as it is: (more text after the end|a comment that is not closed) \(line 2, column 1\)/),box.textContent.slice(0,120));assert(Date.now()-at<8000,'many broken lines in time: '+(Date.now()-at))}
  /* ---- YAML, TOML: the text does not change ---- */
  const y='# c\na:\n  b: 1\n  c:\n  - x\n  - y: |\n      text\n\n      more\n\nd: "<b>"\nl:\n- 1\n- 2\n';files.set('x.yml',y);box=await p.show({path:'x.yml'});let pre=box.querySelector('pre');assert(pre.classList.contains('preview-text'));assert.equal(pre.textContent,y);
  same(pre.querySelectorAll('.rd-turn').map(b=>b.attrs['aria-label']),['Line 2, a:: 7 lines','Line 4, c:: 5 lines','Line 6, - y: |: 3 lines','Line 12, l:: 2 lines']);const turn=pre.querySelector('.rd-turn');turn.click();assert.equal(turn.attrs['aria-expanded'],'false');assert.equal(pre.textContent,y);p.button(box,'Open all').click();assert.equal(turn.attrs['aria-expanded'],'true');
  files.set('t.toml','a = 1\n[one]\nb = [\n  1,\n]\n[two]\nc = 2\n');box=await p.show({path:'t.toml'});same(box.querySelectorAll('.rd-turn').length,3);files.set('s.yml','a: 1\nb: 2\n');box=await p.show({path:'s.yml'});assert(!box.querySelector('.rd-turn')&&box.querySelector('.preview-text').textContent==='a: 1\nb: 2\n');
  /* ---- Logs ---- */
  const esc=String.fromCharCode(27),log=Array.from({length:1200},(_,i)=>i===700?esc+'[31mERROR'+esc+'[0m disk <b>full</b>':i===900?'WARN slow':`INFO line ${i+1} no error`).join('\n');files.set('a.log',log);box=await p.show({path:'a.log'});
  assert.equal(lines(box).length,500);assert(box.textContent.includes('Lines 1 to 500 of 1,200'));await p.press(box,'Later 500 lines');assert.equal(lines(box).length,1000);assert.equal(lines(box)[700],'ERROR disk <b>full</b>');assert.equal(box.querySelector('.rd-level').textContent,'Error');assert(!box.querySelector('b'));
  await p.press(box,'End');assert.equal(lines(box).length,500);assert(box.textContent.includes('Lines 701 to 1,200 of 1,200'));await p.press(box,'Earlier 500 lines');assert.equal(lines(box)[0],'INFO line 201 no error');
  await p.press(box,'Errors and warnings');same(lines(box),['ERROR disk <b>full</b>','WARN slow']);assert(box.textContent.includes('2 lines found'));const only=box.querySelector('input');only.value='slow';only.onkeydown(p.ev('keydown',{key:'Enter'}));await p.settle();same(lines(box),['WARN slow']);
  box.querySelector('button.rd-num').click();await p.settle();assert.equal(only.value,'');assert.equal(box.querySelector('.rd-here .rd-num').textContent,'901');await p.press(box,'Raw text');assert.equal(box.querySelector('pre').textContent,log);p.run("localStorage.removeItem('aihub.data.view')");
  /* ---- Long text, read by its lines ---- */
  const big=Array.from({length:45000},(_,i)=>`row ${i+1}${i===44000?' needle':''}\n`).join('');files.set('big.txt',big);asked.length=0;box=await p.show({path:'big.txt',size:3e6});assert(asked.every(a=>a[1].start_line),'never whole');assert(box.textContent.includes('Lines 1 to 500 of 45,000')&&!box.textContent.includes('Errors and warnings'));
  await p.press(box,'End');assert.equal(lines(box).at(-1),'row 45000');const word=box.querySelector('input');word.value='NEEDLE';word.onkeydown(p.ev('keydown',{key:'Enter'}));await p.settle(20);same(lines(box),['row 44001 needle']);same(box.querySelectorAll('mark').map(m=>m.textContent),['needle']);
  box=await p.show({path:'big.txt',size:3e6,line:44001});assert.equal(box.querySelector('.rd-here .rd-num').textContent,'44001','a line asked for by its number');box=await p.show({path:'big.txt',size:3e6});const again=box.querySelector('input');
  again.value='row';again.onkeydown(p.ev('keydown',{key:'Enter'}));await p.settle(20);assert(box.textContent.includes('The first 2,000 lines that fit'));
  let go;hold=new Promise(r=>{go=r});await p.press(box,'Start');files.set('n.txt','new');const late=p.show({path:'n.txt'});hold=null;go();await late;await p.settle(20);assert.equal(box.textContent,'new','a late answer draws nothing');
  files.set('one.txt','x'.repeat(3e6));box=await p.show({path:'one.txt',size:3e6});assert(lines(box)[0].length===2000);box.querySelector('.link-button').click();assert.equal(box.querySelector('.rd-text').textContent.length,200000);
  asked.length=0;box=await p.show({path:'v.zip',size:3e6});assert(box.textContent.includes('Too large to preview')&&!asked.length);files.set('w.dat','\0'.repeat(9)+'\n');box=await p.show({path:'w.dat',size:3e6});assert(box.textContent.includes('Too large to preview'));box=await p.show({path:'huge.log',size:9e7});assert(box.textContent.includes('Too large'));
  // The hub ends lines at more signs than a browser does: its count leads, so no line comes twice and the look through it comes to an end.
  const ends=new RegExp('(?<=\\r\\n|[\\n\\f'+String.fromCharCode(0x2028)+'])'),feed=Array.from({length:21000},(_,i)=>'page '+i+(i%3?'\f':i%2?String.fromCharCode(0x2028):'\n')).join('');files.set('feed.txt',feed);
  {const was=files.get;files.get=function(k){const t=was.call(files,k);return k==='feed.txt'?Object.assign(new String(t),{split:()=>String(t).split(ends)}):t}}
  asked.length=0;box=await p.show({path:'feed.txt',size:3e6});assert(box.textContent.includes('Lines 1 to 500 of 21,000'),box.textContent.slice(0,200));await p.press(box,'Later 500 lines');same([lines(box).length,lines(box)[500]],[1000,'page 500']);
  const seek=box.querySelector('input');seek.value='page 20999';asked.length=0;seek.onkeydown(p.ev('keydown',{key:'Enter'}));await new Promise(r=>setTimeout(r,50));await p.settle(20);same(lines(box),['page 20999']);assert.equal(asked.length,2,'each part once');
  /* ---- Print ---- */
  files.set('docs/p.md','# Report\n\nSee [the site](https://a.test/x), https://b.test and [other](b.md).\n\n![p](../pic.png)\n\n```py\nx = 1\n```\n');files.set('pic.png',{b64:'AAAA'});box=await p.show({path:'docs/p.md'});const more=p.acts.querySelector('.more-menu');assert(more&&!more.hidden);
  let sheet='';p.env.print=()=>{const s=p.$('rd-print');sheet=[s.parentNode===p.doc.body,p.doc.body.classList.contains('rd-printing'),p.doc.title,s.textContent,s.querySelectorAll('img').map(i=>i.src),s.querySelectorAll('.copy-btn,.rd-anchor').length];p.listeners.afterprint()};
  p.button(more,'Print or save as PDF').click();await p.settle(30);same(sheet.slice(0,3),[true,true,'p.md']);assert(sheet[3].includes('Rocket · docs/p.md · revision 3')&&sheet[3].includes('the site (https://a.test/x)')&&!sheet[3].includes('https://b.test ('));same(sheet.slice(4),[['data:image/png;base64,AAAA'],0]);
  assert(!p.$('rd-print')&&!p.doc.body.classList.contains('rd-printing')&&p.doc.title==='AI Hub');box=await p.show({path:'pic.png'});assert(more.hidden,'not for a picture');await p.show({path:'a.log'});assert(!more.hidden);
  // Another More in the row (Rename, Move to ..., for somebody who may change the file): the entry stands there while that one shows, in its own otherwise.
  const other=p.run("moreMenu('other-more','More','More for this file')");p.acts.append(other.wrap);await p.show({path:'a.log'});assert(more.hidden&&other.menu.textContent==='Print or save as PDF');other.wrap.hidden=true;await p.show({path:'a.log'});assert(!more.hidden&&!other.menu.textContent);other.wrap.remove();
  files.set('long.txt','x\n'.repeat(150000));await p.show({path:'long.txt'});p.answers.push(false);sheet='';p.button(more,'Print or save as PDF').click();await p.settle(20);assert(p.asked.at(-1).title.includes('Print about 115 pages')&&sheet==='');
  assert(p.env.jumpToExtras.some(g=>/Print the open file/.test(g()[0].label)));
  /* ---- Pictures ---- */
  const stored={old:'T0xE',now:'TkVX'};p.env.fetch=async u=>{const h=u.split('/').pop();return {ok:!!stored[h],status:stored[h]?200:404,headers:{get:()=>null},blob:async()=>({size:3,b64:stored[h]})}};
  Object.defineProperty(Object.getPrototypeOf(p.el('img')),'src',{configurable:true,get(){return this._src},set(v){this._src=v;this.naturalWidth=20;this.naturalHeight=10;if(this.onload)Promise.resolve().then(()=>this.onload&&this.onload())}});
  let pair=p.run("rdPairDiff('a.png',{binary:true,old_hash:'old',new_hash:'now'})");await p.settle(20);same(pair.querySelectorAll('img').map(i=>i.src),['data:image/png;base64,T0xE','data:image/png;base64,TkVX']);same(pair.querySelectorAll('figcaption').map(c=>c.textContent),['Before · 20 × 10 · 3 B','After · 20 × 10 · 3 B']);
  await p.press(pair,'Slide');const range=pair.querySelector('input');range.value='30';range.oninput();same(pair.querySelectorAll('img').map(i=>i.style.clipPath),['inset(0 70% 0 0)','inset(0 0 0 30%)']);await p.press(pair,'Side by side');same(pair.querySelectorAll('img').map(i=>i.style.clipPath),['','']);
  pair=p.run("rdPairDiff('a.svg',{old_hash:null,new_hash:'now'})");await p.settle(20);assert(pair.textContent.startsWith('New picture')&&!pair.querySelector('input'));pair=p.run("rdPair('a.png','gone','')");await p.settle(20);assert(pair.textContent.includes('no longer kept'));stored.gone='R09O';await p.press(pair,'Try again');await p.settle(20);assert(pair.querySelector('img').src.endsWith('R09O'));
  assert.equal(p.run("rdPairDiff('a.py',{old_hash:'old',new_hash:'now'})"),null);assert.equal(p.run("rdPairDiff('a.png',{old_hash:'old',new_hash:'old'})"),null);
  same(p.said.filter(s=>s.startsWith('! ')),[]);console.log('easier to read: ok');
}
async function live(url,o){
  let calls=0;const head={'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'};
  const p=page(async(op,args)=>{calls++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:head,body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.status);return d.result===undefined?d:d.result}finally{calls--}}),wait=async()=>{for(let k=0;k<4;){await new Promise(r=>setTimeout(r,15));await p.settle(2);k=calls?0:k+1}};
  p.env.current={id:o.project,name:'Live',selected_revision:o.revision,revision:o.revision,manifest:{}};p.env.fileInfo={sizes:{},parts:new Set()};
  let box=await p.show({project_id:o.project,revision:o.revision,path:'big.log',size:o.big});await wait();assert(box.textContent.includes(`of ${(60000).toLocaleString()}`),box.textContent.slice(0,200));
  p.button(box,'Errors and warnings').click();await wait();await wait();same(lines(box),['ERROR at 59000']);await p.press(box,'End');await wait();assert.equal(lines(box).at(-1),'INFO 60000');
  box=await p.show({project_id:o.project,revision:o.revision,path:'big.dat',size:o.big});await wait();assert(box.textContent.includes('Too large to preview'),'binary');
  const guide=await p.run('api')('review_guide',{project_id:o.project,a:1,b:2}),pic=guide.sections.flatMap(s=>s.files).find(e=>e.path==='a.png');assert(pic.pic.every(h=>/^[0-9a-f]{64}$/.test(h)));
  for(const h of pic.pic){const r=await fetch(url+'/api/blob/'+h,{headers:head});assert.equal(r.status,200);assert((await r.arrayBuffer()).byteLength>0)}
  console.log('live: ok');
}
(process.argv[2]?live(process.argv[2],JSON.parse(process.argv[3])):alone()).then(()=>process.exit(0),e=>{console.error(e);process.exit(1)});
