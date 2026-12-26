// node portal_tests/diagram_draw_test.js [<hub address> <json>] (hub_tests/diagrams_cases.py runs it, alone and against its own local hub)
// Hub 1.303.0: a ```mermaid block of a Markdown text on a stand-in page, with the real markdown.js, the canvas's hands and the portal's More menu: drawn, as text, large, copied,
// saved, in words for a screen reader, one after the other when there are many, and as text with a reason when it cannot be read.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),wait=ms=>new Promise(r=>setTimeout(r,ms||5)),F='```';
function start(o={}){
  const p=page(o);p.env.copyText=async t=>{p.copied=t;return !p.deaf};for(const f of ['diagram-read.js','diagram-lay.js','diagram-draw.js'])p.run(read(f));
  p.md=text=>{p.env.t_=text;const n=p.run("mdBuild(mdParse(t_),{path:'a.md',has:()=>false})");p.doc.body.append(n);return n};p.fig=text=>p.md(F+'mermaid\n'+text+'\n'+F).querySelector('.dg');
  p.names=root=>root.querySelectorAll('text').map(n=>n.textContent);return p;
}
const all=n=>[n,...n.children.flatMap(all)];
(async()=>{
let p=start();
if(process.argv[2]){   // a file an agent saved on a real hub, as the page reads it
  const at=JSON.parse(process.argv[3]),r=await fetch(process.argv[2]+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op:'read_file',args:{project_id:at.project,path:'docs/plan.md'}})}),d=await r.json(),text=(d.result||d).text;
  p.env.markWords=()=>null;const box=p.el('div');p.doc.body.append(box);p.env.b_=box;p.env.f_={project_id:at.project,revision:1,path:'docs/plan.md'};p.env.t_=text;p.run('fileInfo=typeof fileInfo==="undefined"?{}:fileInfo;mdPreview(b_,f_,t_)');
  const figs=box.querySelectorAll('.dg');assert.equal(figs.length,2);assert(p.names(figs[0]).includes('Plan it'));assert.match(figs[1].textContent,/Shown as text\. Git graphs/);console.log('diagrams live: ok');process.exit(0);
}
// drawn, in words, and nothing else of the text changes
let doc=p.md(`# Plan\n\n${F}mermaid\ngraph TD\nA[Plan it] -->|yes| B{Good?}\nB --> A\nC[Alone]\n${F}\n\n${F}js\nlet a=1;\n${F}\n\n~~~mmd\npie\n"a" : 3\n"b" : 1\n~~~`),figs=doc.querySelectorAll('.dg'),fig=figs[0];
assert.equal(figs.length,2);assert.equal(doc.querySelectorAll('pre').length,1,'other code stays code');const svg=fig.querySelector('svg');assert.equal(svg.attrs['aria-hidden'],'true');same(p.names(svg).sort(),['Alone','Good?','Plan it','yes']);
const told=fig.querySelector('.sr-only');same(told.querySelectorAll('li').map(n=>n.textContent),['Plan it leads to Good?: yes','Good? leads to Plan it','Alone stands alone']);assert.match(told.textContent,/^Flowchart with 3 boxes and 2 arrows\./);assert.equal(fig.attrs['aria-label'],'Flowchart');
same(figs[1].querySelectorAll('li').map(n=>n.textContent),['a: 75%','b: 25%']);assert.match(svg.style.width,/^\d+px$/);
// the page's policy: no style in markup, nothing that acts, no address, whatever the text says
const bad=p.fig('graph TD\nA["<img src=x onerror=alert(1)><script>alert(2)</script>"] --> B[javascript:alert(3)]\nclick B "javascript:alert(4)"\nstyle A fill:url(javascript:alert(5))\nclassDef x fill:expression(alert(6))\nB:::x');
for(const n of all(bad))for(const [k,v] of Object.entries(n.attrs)){assert(!/^on|^style$|href|^src$/.test(k),k);assert(!/alert/.test(v)||n.tag==='h2',k+' '+v)}assert(p.names(bad).join(' ').includes('<script>'),'a tag that is no layout stays words');assert(!all(bad).some(n=>/^(img|script|a|foreignobject|style|image|use)$/.test(n.tag)));
// as text, and back; the choice holds when the text is drawn again
const press=(root,label)=>p.press(root,label);
await press(fig,'Show the text');assert.equal(fig.querySelectorAll('svg.dg-svg').length,0);assert(fig.querySelector('pre').textContent.startsWith('graph TD\nA[Plan it]'));const again=p.fig('graph TD\nA[Plan it] -->|yes| B{Good?}\nB --> A\nC[Alone]');assert(again.querySelector('pre'),'still the text');await press(again,'Show the diagram');assert(again.querySelector('svg.dg-svg'));
// laid out once
p.run('var laid=0;{const f=dgLay;dgLay=(...a)=>{laid++;return f(...a)}}');p.fig('graph TD\nx-->y');p.fig('graph TD\nx-->y');assert.equal(p.run('laid'),1);
// More: copy and save
const more=async(f,label)=>{const m=f.querySelector('.more-menu');m.querySelector('button').onclick();await p.press(m,label);await wait()};
await more(again,'Copy as text');assert.equal(p.copied,'graph TD\nA[Plan it] -->|yes| B{Good?}\nB --> A\nC[Alone]');p.deaf=true;await more(again,'Copy as text');assert.match(p.said.at(-1),/^! The browser did not let/);
const files=[],env=p.env,N=Object.getPrototypeOf(p.el('i')),click=N.click;N.click=function(){if(this.tag==='a'){files.push(this.download);return}return click.call(this)};
N.cloneNode=function(){const c=p.doc.createElementNS('',this.tag);if(this.nodeType===3)c._t=this._t;for(const [k,v] of Object.entries(this.attrs))c.setAttribute(k,v);for(const k of this.kids)c.append(k.nodeType===3?k._t:k.cloneNode());return c};
N.getContext=function(){return {clearRect(){},fillRect(){},drawImage(){p.drawn=[this_.width,this_.height]},getImageData:()=>({data:[10,200,30,128]}),measureText:null}};const this_={};Object.defineProperty(N,'toBlob',{configurable:true,value(f){f(p.nopng?null:{png:true})}});
env.getComputedStyle=n=>({fontFamily:'"Segoe UI", sans-serif',fill:n.tag==='text'?'rgb(1, 2, 3)':'color(srgb 0.1 0.2 0.3 / 0.5)',stroke:'none',strokeWidth:'1px',strokeDasharray:'none',backgroundColor:'rgb(255, 255, 255)'});
const out=(n,s='')=>n.nodeType===3?n._t:`<${n.tag}${Object.entries(n.attrs).map(([k,v])=>` ${k}="${v}"`).join('')}>${n.kids.map(k=>out(k)).join('')}</${n.tag}>`;env.XMLSerializer=function(){this.serializeToString=n=>out(n)};
let blobs=[];env.Blob=function(parts,o){this.parts=parts;this.o=o;blobs.push(this)};env.URL=Object.assign(function(u){return new URL(u)},{createObjectURL:()=>'blob:x',revokeObjectURL(){}});env.Image=function(){const i=this;Object.defineProperty(i,'src',{set(v){p.src=v;setTimeout(()=>p.badpicture?i.onerror():i.onload(),0)}})};
const named=p.fig('---\ntitle: My plan / v2\n---\ngraph LR\na-->b');await more(named,'Save as SVG');assert.equal(files.at(-1),'my-plan-v2.svg');const file=blobs.at(-1).parts.join('');assert(file.startsWith('<?xml')&&file.includes('<title>My plan / v2</title>')&&file.includes('fill="#010203"')&&file.includes('fill="#0ac81e" fill-opacity="0.5"')&&file.includes("font-family=\"'Segoe UI', sans-serif\""),file.slice(0,600));assert(!/class=|style=|color\(|var\(/.test(file));
await more(named,'Save as PNG');await wait(20);assert.equal(files.at(-1),'my-plan-v2.png');assert(p.src.startsWith('data:image/svg+xml;charset=utf-8,%3Csvg'));p.badpicture=true;const n=files.length;await more(named,'Save as PNG');await wait(20);assert.equal(files.length,n);assert.match(p.said.at(-1),/Save as SVG works everywhere/);
// large: moved by hand, wheel and keys, closed
await press(again,'Large');const d=p.doc.body.querySelector('.dg-dialog'),stage=d.querySelector('.dg-stage'),bd=d._bd,ev=(t,x,y,o={})=>stage.dispatch(p.ev(t,{clientX:x,clientY:y,button:0,buttons:1,pointerId:1,isPrimary:true,pointerType:'mouse',deltaX:0,deltaY:0,deltaMode:0,...o}));
assert(d.open);assert.equal(d.querySelector('h2').textContent,'Flowchart');let cam={...bd.cam};ev('pointerdown',50,50);ev('pointermove',80,70);ev('pointermove',90,90);ev('pointerup',90,90);assert(bd.cam.x!==cam.x&&bd.cam.y!==cam.y&&bd.cam.z===cam.z,'dragged');
cam={...bd.cam};ev('wheel',100,100,{deltaY:-100,wheelDeltaY:120});assert(bd.cam.z>cam.z);cam={...bd.cam};ev('pointerdown',10,10,{pointerType:'touch'});ev('pointerdown',110,10,{pointerType:'touch',pointerId:2,isPrimary:false});ev('pointermove',210,10,{pointerType:'touch',pointerId:2,isPrimary:false});assert(bd.cam.z>cam.z*1.5,'two fingers');ev('pointerup',210,10,{pointerId:2});ev('pointerup',10,10);
cam={...bd.cam};const key=k=>{const e=p.ev('keydown',{key:k});stage.dispatch(e);return e.defaultPrevented};assert(key('ArrowLeft')&&bd.cam.x>cam.x);assert(key('1'));for(let i=0;i<80;i++)key('ArrowRight');assert(bd.cam.x>-1e4&&bd.cam.x+again.querySelector('svg').attrs.width*bd.cam.z>=39,'never out of sight');
const btn=p.button(d,'Zoom in');cam={...bd.cam};btn.click();assert(bd.cam.z>cam.z);again.querySelectorAll('.dg-bar button').find(b=>b.textContent==='Large').onclick();assert.equal(p.doc.body.querySelectorAll('.dg-dialog').length,1,'one at a time');p.button(d,'Close').click();d.dispatch(p.ev('close',{bubbles:false}));assert.equal(p.doc.body.querySelectorAll('.dg-dialog').length,0);
again.querySelector('text').dispatch(p.ev('click'));assert.equal(p.doc.body.querySelectorAll('.dg-dialog').length,1,'a press on the picture');
// not read: the text and why, never nothing
const no=p.fig('graph TD\nA[open --> B');assert.equal(no.querySelector('pre').textContent,'graph TD\nA[open --> B');assert.equal(no.querySelector('p').textContent,'Shown as text. Line 2: A bracket is opened and never closed: "[open --> B".');assert.match(p.fig('').textContent,/This diagram is empty/);
p.run('{const f=dgLay;var keep=f;dgLay=()=>{throw TypeError("a slip of ours")}}');assert.match(p.fig('graph TD\nslip').textContent,/^graph TD\nslipShown as text\. It could not be drawn\.$/);p.run('dgLay=keep');
// many on one page: the first at once, the rest after it, all of them in the end
p=start();const slow=p.run('dgLay');p.env.dgLay=(...a)=>{const t=Date.now();while(Date.now()-t<50);return slow(...a)};doc=p.md(Array.from({length:7},(_,i)=>`${F}mermaid\ngraph TD\nm${i}-->n\n${F}`).join('\n\n'));
assert(doc.querySelectorAll('svg.dg-svg').length<4,'not all at once');assert.match(doc.textContent,/Drawing/);for(let i=0;i<200&&doc.querySelectorAll('svg.dg-svg').length<7;i++)await wait(20);assert.equal(doc.querySelectorAll('svg.dg-svg').length,7);assert.doesNotMatch(doc.textContent,/Drawing/);
// one that cannot be put on the page takes nothing with it: not the text around it, nor the ones that wait behind it; a printer waits for all of them
p=start();p.run("{const f=dgTold;dgTold=d=>{if(d.nodes&&d.nodes[0].id==='m1'||d.nodes&&d.nodes[0].id==='m5')throw RangeError('a slip of ours');return f(d)}}");const slowly=p.run('dgLay');p.env.dgLay=(...a)=>{const t=Date.now();while(Date.now()-t<50);return slowly(...a)};
doc=p.md('Before\n\n'+Array.from({length:7},(_,i)=>`${F}mermaid\ngraph TD\nm${i}-->n\n${F}`).join('\n\n')+'\n\nAfter');assert.match(doc.textContent,/Before.*After/s);p.env.d_=doc;await p.run('dgDone(d_)');assert.equal(doc.querySelectorAll('svg.dg-svg').length,5);assert.equal((doc.textContent.match(/It could not be drawn/g)||[]).length,2);assert.doesNotMatch(doc.textContent,/Drawing/);
// under a text that is shown as it is written; on a canvas card
p=start();p.env.x_=`Words\n\n- in a list\n\n  ${F}mermaid\n  graph TD\n  a-->b\n  ${F}\n`;assert.equal(p.run('dgUnder(x_)').length,1);assert.equal(p.run("dgUnder('no diagram, only mermaid as a word')").length,0);
Object.defineProperty(Object.getPrototypeOf(p.el('i')),'nextElementSibling',{get(){const l=this.parentNode.children;return l[l.indexOf(this)+1]||null}});const pre=p.el('pre');p.doc.body.append(pre);p.env.n_=pre;p.run('dgAfter(n_,x_)');p.run('dgAfter(n_,x_)');assert.equal(p.doc.body.querySelectorAll('.dg-under').length,1);p.run("dgAfter(n_,'')");assert.equal(p.doc.body.querySelectorAll('.dg-under').length,0);
// words for the other kinds
const words=t=>p.fig(t).querySelector('.sr-only').textContent;assert.match(words('erDiagram\nA ||--o{ B : places'),/exactly one of A with any number of B: places/);assert.match(words('classDiagram\nAnimal <|-- Dog\nCar *-- "4" Wheel'),/Dog is a kind of Animal.*Car is made of Wheel \(4\)/);assert.match(words('sequenceDiagram\nA->>B: hi\nalt x\nB->>B: think\nelse y\nend'),/A to B: hiEither: xB to itself: thinkOr: yEnd/);
assert.match(words('gantt\nsection S\nA :done, 2026-01-02, 3d'),/S, A: 2026-01-02 to 2026-01-04, done/);assert.match(words('mindmap\n a\n  b'),/Mind map\.ab/);assert.match(words('stateDiagram-v2\n[*] --> A\nA --> [*]'),/Start leads to A.*A leads to End/);
p.env.helpOpen=o=>{p.helped=o.guide};const jump=p.run('window.jumpToExtras').flatMap(f=>f()).find(x=>x.label.startsWith('Diagrams'));assert(jump.words.includes('mermaid'));jump.run();assert.equal(p.helped,'docs/diagrams.md');
console.log('diagrams on a page: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
