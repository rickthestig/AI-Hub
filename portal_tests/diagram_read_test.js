// node portal_tests/diagram_read_test.js (hub_tests/diagrams_cases.py runs it)
// Hub 1.303.0: diagrams in Markdown, without a page. Every diagram of diagrams_corpus.md, and some hundred made-up graphs that are the same every time, are read
// (static/js/diagram-read.js) and get their places (static/js/diagram-lay.js): no box lies on another, words are inside their box, arrows end on the outline of what they
// join and run through nothing else. Then what cannot be read says so with its line, and hostile text ends in time.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),env=vm.createContext({console});vm.runInContext(read('diagram-read.js')+read('diagram-lay.js'),env);
const {dgRead,dgLay,dgPoints,dgOutline,dgWords,dgTone,dgDate}=vm.runInContext('({dgRead,dgLay,dgPoints,dgOutline,dgWords,dgTone,dgDate})',env),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wide=(s,size,weight)=>{let w=0;for(const c of s)w+=/[ilj.,:;'|!()[\]{} ]/.test(c)?.32:/[mwMW@%]/.test(c)?.92:c.codePointAt(0)>0x2e80?1:/[A-Z_]/.test(c)?.68:.57;return w*size*(weight>=600?1.06:1)};
const ends=()=>{const t=Date.now();return ()=>Date.now()-t<400};
const cross=(a,b,by=0)=>Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x)>by&&Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y)>by,inside=(a,b)=>a.x>=b.x-.6&&a.y>=b.y-.6&&a.x+a.w<=b.x+b.w+.6&&a.y+a.h<=b.y+b.h+.6;
/** What is wrong with a picture, in words. */
function look(d,s){
  const bad=[],say=(...x)=>bad.push(x.join(' ')),boxes=s.marks.filter(m=>m.t==='box'&&m.id!==undefined&&!m.area),areas=s.marks.filter(m=>m.t==='box'&&m.area),words=s.marks.filter(m=>m.t==='box'&&m.words&&!m.cap&&m.shape==='words'),of=new Map([...areas,...boxes].map(b=>[b.id,b]));
  for(const m of s.marks)for(const v of [m.x,m.y,m.w,m.h,m.cx,m.cy,...(m.pts||[]).flatMap(p=>p.slice(1))])if(v!==undefined&&!Number.isFinite(v))say('a number is missing in',m.t,m.id||'');
  for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++)if(cross(boxes[i],boxes[j],.5))say(boxes[i].id,'lies on',boxes[j].id);
  for(const a of areas)for(const b of [...boxes,...areas])if(a!==b&&cross(a,b,.5)&&!inside(b,a)&&!inside(a,b))say(b.id,'is half in',a.id);
  for(const t of s.marks)if(t.t==='text'){
    const r={x:t.left?t.x:t.x-t.w/2,y:t.y-t.size*.5,w:t.w,h:t.size};if(!inside(r,{x:0,y:0,w:s.w,h:s.h}))say('words outside of the picture:',t.s);
    if(t.of!==undefined){const b=of.get(t.of);if(!b)say('words without a box:',t.s);else if(!inside(r,b))say('words outside of their box:',t.s)}
  }
  if(d.kind==='graph')for(let i=0;i<words.length;i++){for(const b of boxes)if(cross(words[i],b,2))say('the words of an arrow lie on',b.id);for(let j=i+1;j<words.length;j++)if(cross(words[i],words[j],1))say('the words of two arrows lie on each other')}
  for(const l of s.marks)if(l.t==='line'&&!l.loose){
    const pts=dgPoints(l.pts);
    for(const [e,p] of [[l.ends[0]],[l.ends[1]]]){
      const b=of.get(e.id);if(!b){say('an arrow without a box',e.id);continue}
      const cx=b.x+b.w/2,cy=b.y+b.h/2,level=Math.abs(e.dx)>Math.abs(e.dy);let off;
      if(b.area)off=Math.min(Math.abs(e.x-b.x),Math.abs(e.x-b.x-b.w),Math.abs(e.y-b.y),Math.abs(e.y-b.y-b.h));
      else{const side=level?(e.x<cx?'left':'right'):(e.y<cy?'top':'bottom');off=Math.abs(Math.abs(level?e.x-cx:e.y-cy)-dgOutline(b,side,level?e.y-cy:e.x-cx))}
      if(off>1.2)say('an arrow ends',off.toFixed(1),'away from',b.id);
      if(e.x<b.x-1.5||e.x>b.x+b.w+1.5||e.y<b.y-1.5||e.y>b.y+b.h+1.5)say('an arrow ends beside',b.id);
      const at=[pts[0],pts.at(-1)];if(!at.some(q=>Math.hypot(q[0]-e.x,q[1]-e.y)<.6))say('an end is not on its line',b.id);
    }
    const thin=[];for(let i=1;i<pts.length;i++){const [a,b]=[pts[i-1],pts[i]],n=Math.max(1,Math.ceil(Math.hypot(a[0]-b[0],a[1]-b[1])/6));for(let k=1;k<=n;k++)thin.push([a[0]+(b[0]-a[0])*k/n,a[1]+(b[1]-a[1])*k/n])}
    for(const b of boxes)if(thin.some(p=>p[0]>b.x+2&&p[0]<b.x+b.w-2&&p[1]>b.y+2&&p[1]<b.y+b.h-2)&&!((b.id===l.ends[0].id||b.id===l.ends[1].id)&&!['rect','class','entity'].includes(b.shape)))say('an arrow runs through',b.id,'on its way from',l.ends[0].id,'to',l.ends[1].id);
  }
  return bad;
}
module.exports={look,dgRead,dgLay,wide};
if(require.main!==module)return;
/* ---- the corpus ---- */
const corpus=[...fs.readFileSync(path.join(__dirname,'diagrams_corpus.md'),'utf8').matchAll(/^(\d+) (.*)\n\n```mermaid\n([\s\S]*?)^```/gm)];
assert(corpus.length>=48,'the corpus is there');
let slow=0,wrong=[];
for(const [,n,about,text] of corpus){
  const t=Date.now();let d,s;try{d=dgRead(text);s=dgLay(d,wide,ends())}catch(e){wrong.push(n+' '+about+' '+(e.dg?e.message:e.stack));continue}
  slow=Math.max(slow,Date.now()-t);for(const w of look(d,s))wrong.push(n+' '+w);if(!s.marks.length)wrong.push(n+' is empty');
}
same(wrong,[],wrong.join('\n'));
/* ---- made-up graphs: boxes, groups in groups, arrows between all of them, every direction ---- */
const rnd=seed=>()=>{seed=Math.imul(seed^seed>>>15,2246822519)+0x9e3779b9|0;let t=seed^seed>>>13;t=Math.imul(t,3266489917);return ((t^t>>>16)>>>0)/4294967296};
let cases=0;const many=+process.argv[2]||300;
for(let k=1;k<=many;k++){
  const r=rnd(k*7919),pick=a=>a[Math.floor(r()*a.length)],n=2+Math.floor(r()*(k%10?14:45)),out=['flowchart '+pick(['TB','LR','BT','RL'])],names=[],groups=[];
  const shape=i=>pick([`[Box ${i}]`,`(Round ${i} with more words in it)`,`{Is it ${i}?}`,`[(Store ${i})]`,`((${i}))`,`{{Six ${i}}}`,`[/Lean ${i}/]`,`>Flag ${i}]`,`([Pill ${i}])`,'']);
  const put=deep=>{const c=1+Math.floor(r()*4);for(let i=0;i<c&&names.length<n;i++){const id='n'+names.length;names.push(id);out.push(id+shape(names.length))}if(deep<3&&r()<.45){const id='g'+groups.length;groups.push(id);out.push(`subgraph ${id} ["Group ${groups.length}${r()<.3?' with a long name of many words':''}"]`);if(r()<.2)out.push('direction '+pick(['TB','LR']));put(deep+1);out.push('end')}};
  while(names.length<n)put(0);
  const e=Math.floor(n*(.5+r()*1.2));for(let i=0;i<e;i++){const a=r()<.1&&groups.length?pick(groups):pick(names),b=r()<.1&&groups.length?pick(groups):pick(names);out.push(`${a} ${pick(['-->','-->','---','-.->','==>','<-->','--->'])}${r()<.35?`|${pick(['yes','no','when it is ready','a rather long remark on this arrow'])}|`:''} ${b}`)}
  const text=out.join('\n');let d,s;
  try{d=dgRead(text)}catch(x){if(!x.dg)throw x;assert.match(x.message,/something inside it/);continue}
  const t=Date.now();s=dgLay(d,wide,ends());slow=Math.max(slow,Date.now()-t);cases++;const bad=look(d,s);assert.equal(bad.length,0,`made-up graph ${k}: ${bad.slice(0,5).join('; ')}\n${text}`);
}
assert(cases>many*.6);
/* ---- words, colours, dates ---- */
for(const [a,b] of [['"a<br/>b"','a\nb'],['"`**bold** and _slanted_ snake_case`"','bold and slanted snake_case'],['x\\ny','x\ny'],['List<String> <b>x</b>','List<String> x'],['fa:fa-car Car','Car'],['#quot;a#quot; &lt;b&gt; #35;','"a" <b> #'],['#0; #55296;','#0; #55296;'],['<script>alert(1)</script>','<script>alert(1)</script>']])assert.equal(dgWords(a),b);
for(const [a,b] of [['#f96','orange'],['#c8e6c9','green'],['rgb(200, 220, 255)','blue'],['hsl(300 50% 50%)','pink'],['lightblue','blue'],['#fff',''],['#333333',''],['white',''],['url(x)',''],['constructor','']])assert.equal(dgTone(a),b,a);
assert.equal(dgDate('2026-02-03','YYYY-MM-DD'),Date.UTC(2026,1,3));assert.equal(dgDate('3 Feb 2026','D MMM YYYY'),Date.UTC(2026,1,3));assert.equal(dgDate('2026-13-03','YYYY-MM-DD'),null);assert.equal(dgDate('7d','YYYY-MM-DD'),null);
/* ---- what is read from it ---- */
const edge=t=>{const e=dgRead('graph LR\n'+t).edges[0];return [e.from,e.to,e.text,e.line,e.head,e.tail,e.len]};
same(edge('A-->|yes| B'),['A','B','yes','solid','arrow','',1]);same(edge('A -- yes, now --> B'),['A','B','yes, now','solid','arrow','',1]);same(edge('A---order'),['A','order','','solid','none','',1],'an arrow to a name with an o');same(edge('A --o B'),['A','B','','solid','circle','',1]);
same(edge('A <-.-> B'),['A','B','','dotted','arrow','arrow',1]);same(edge('A ===> B'),['A','B','','thick','arrow','',2]);same(edge('my-node-->B'),['my-node','B','','solid','arrow','',1]);same(edge('A->B'),['A','B','','solid','arrow','',1]);
let g=dgRead('graph TD\nA & B --> C & D\nsubgraph S\nA\nend\nS --> C');same(g.edges.length,5);same(g.nodes.map(n=>[n.id,n.group]),[['A','S'],['B',null],['C',null],['D',null]]);same(g.edges.at(-1).from,'S');
g=dgRead('graph TD\nA[one]\nA-->A2\nstyle A fill:#f00\nclick A "javascript:alert(1)"');same([g.nodes[0].text,g.nodes[0].tone,g.nodes.length],['one','red',2]);
const er=dgRead('erDiagram\nA ||--o{ B : has').edges[0];same([er.tail,er.head],['one','any']);const cl=dgRead('classDiagram\nA <|-- B\nA "1" o-- "*" C : keeps');same(cl.edges.map(e=>[e.tail,e.head,e.near,e.far,e.text]),[['tri','none','','',''],['hollow','none','1','*','keeps']]);
const plan=dgRead('gantt\nexcludes weekends\nA :a, 2026-01-02, 2d\nB :after a, 1d');same(plan.tasks.map(t=>[t.from,t.to]),[[Date.UTC(2026,0,2),Date.UTC(2026,0,6)],[Date.UTC(2026,0,6),Date.UTC(2026,0,7)]],'Friday and Monday');
{const t=dgRead('gantt\nexcludes 2026-01-05, weekends\nA :a, 2026-01-02, 2d').tasks[0];same(t.to,Date.UTC(2026,0,7),'Friday and Tuesday')}
{const at=Date.now();try{dgRead('gantt\nexcludes weekends\n'+Array.from({length:290},(_,i)=>`A${i} : 2020-01-01, 3900d`).join('\n'))}catch(e){if(!e.dg)throw e}assert(Date.now()-at<4000,'days left out, in time')}
const sq=dgRead('sequenceDiagram\nA->>+B: hi: there\nB--xA: no');same(sq.steps.map(s=>[s.t,s.text]),[['say','hi: there'],['busy',null],['say','no']].map(([a,b])=>b===null?[a]:[a,b]).map(x=>x.length===1?[x[0],undefined]:x));
/* ---- what cannot be read says so, with its line ---- */
for(const [t,want] of [['',/^This diagram is empty/],['%% only a comment',/empty/],['graph TD',/nothing in this diagram yet/],['gitGraph\ncommit',/^Git graphs are not drawn here yet\.$/],['xychart-beta\nx',/^XY charts/],['hello there',/"hello there" is not a kind of diagram/],['constructor\nx',/not a kind/],
  ['graph TD\nA[open --> B',/^Line 2: A bracket is opened and never closed/],['graph TD\nA -->',/^Line 2: An arrow leads nowhere/],['graph TD\n\n%% x\nA B C',/^Line 4: "B C" could not be read/],['graph TD\nsubgraph x\nA',/never closed with "end"/],['graph TD\nend',/^Line 2: "end" closes/],['graph TD\nsubgraph x\nA\nend\nA --> x',/^Line 5: An arrow joins "x" with something inside it/],
  ['sequenceDiagram\nloop x\nA->>B: y',/"loop" is opened and never closed/],['sequenceDiagram\nhello',/^Line 2: "hello" could not/],['stateDiagram-v2\nstate A {\nB --> C',/never closed with "}"/],['classDiagram\nclass A {\n+x',/never closed/],['erDiagram\nA has B',/^Line 2/],['pie\n"a" : x',/^Line 2/],['pie\n"a" : 0',/nothing in this pie/],
  ['gantt\nA : 2026-99-01, 3d',/^Line 2: "2026-99-01" is not a date in the form YYYY-MM-DD/],['gantt\nA : after zz, 3d',/which is not in the plan/],['gantt\nA :a, after b, 1d\nB :b, after a, 1d',/waits for/],['mindmap\na\nb',/^Line 3: "b" stands beside the root/],['x'.repeat(60001),/longer than 60,000/],
  ['gantt\ndateFormat X\nA : 99999999999999999999, 3d',/^Line 3: "A" lies too far/],['gantt\nA : 2020-01-01, 999999999y',/too far/],['gantt\nexcludes weekends, monday tuesday wednesday thursday friday\nA : 2020-01-01, 3d',/Every day of the week/],['graph TD\nA['+'w'.repeat(5000)+']',/^Line 2: This line is longer than 5,000/],
  ['graph TD\n'+Array.from({length:301},(_,i)=>'n'+i).join('\n'),/more than 300 boxes/],['graph TD\n'+'a-->b\n'.repeat(601),/more than 600 arrows/]])assert.throws(()=>dgRead(t),e=>e.dg===true&&want.test(e.message)||assert.fail(e.message),t.slice(0,60));
/* ---- hostile and huge: an answer or a sentence in time, never an error of ours ---- */
const all=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('\n'),big={
  tangle:'graph TD\n'+all(300,i=>`n${i*7%100}[Box] -->|words| n${i*13%100}`),chain:'graph LR\n'+all(299,i=>`a${i}-->a${i+1}`),'all back':'graph LR\n'+all(290,i=>`a${i}-->a${i+1}\na${i+1}-->a0`),fan:'graph LR\n'+all(299,i=>`a-->|w|b${i}`),net:'graph TD\n'+Array.from({length:24},(_,i)=>'a'+i).join(' & ')+' --> '+Array.from({length:24},(_,i)=>'b'+i).join(' & '),
  groups:'graph TD\n'+all(60,i=>`subgraph g${i}\nx${i}-->y${i}-->z${i}\nend\nx${i}-->z${i*7%60}`),brackets:'graph TD\n'+'A['.repeat(15000),parens:'graph TD\nA'+'('.repeat(50000),quotes:'graph TD\n'+'A["x\n'.repeat(9000),dashes:'graph TD\nA'+'-'.repeat(50000),words:'graph TD\nA -- '+'a -'.repeat(15000),dots:'graph TD\nA -.'+' .'.repeat(25000),
  semicolons:'graph TD\n'+';'.repeat(50000),spaces:'sequenceDiagram\nA'+' '.repeat(50000)+'B',names:'erDiagram\n'+'a-'.repeat(25000),classes:'classDiagram\n'+'a-'.repeat(25000)+' "',tildes:'classDiagram\nclass '+'a~'.repeat(25000),tags:'graph TD\nA["'+'<b '.repeat(18000)+'"]',stars:'graph TD\nA["`'+'*a '.repeat(18000)+'`"]',states:'stateDiagram\nstate '+'a '.repeat(25000),
  plan:'gantt\n'+'a '.repeat(25000)+':',commas:'graph TD\nclass '+'a,'.repeat(25000),styles:'graph TD\nstyle a '+'fill:('.repeat(9000),directives:'%%{'.repeat(18000),word:'graph TD\nA['+'w'.repeat(55000)+']',colons:'timeline\n'+'a : '.repeat(12000),talk:'sequenceDiagram\n'+all(600,i=>`P${i%30}->>P${i*7%30}: message number ${i}`)};
for(const [name,t] of Object.entries(big)){const from=Date.now();try{const d=dgRead(t),s=dgLay(d,wide,ends());same(look(d,s).slice(0,3),[],name)}catch(e){if(!e.dg)throw e}const ms=Date.now()-from;assert(ms<15000,name+' took '+ms+' ms');if(ms>700)console.log(name,ms+'ms')}
console.log('corpus',corpus.length,'made-up',cases,'slowest',slow+'ms');
