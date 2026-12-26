// node portal_tests/canvas_core_test.js (hub_tests/canvas_cases.py runs it)
// Hub 1.294.0: the parts of Canvas without a page (static/js/canvas-core.js): the JSON Canvas file kept byte for byte, two versions that become one checked
// against a plain model, steps back, Tidy up without overlaps and without moving a tidy canvas, the outline, tasks from cards and the first map of a project.
// Random cases come from a fixed seed, so a failure comes back the same.
const assert=require('node:assert/strict'),path=require('node:path');
const cv=require(path.join(__dirname,'..','static','js','canvas-core.js'));
let seed=20261225;const rnd=()=>{seed=(seed*1103515245+12345)%2147483648;return seed/2147483648},int=(a,b)=>a+Math.floor(rnd()*(b-a+1)),pick=l=>l[int(0,l.length-1)],same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const ids=list=>list.map(cv.cvId);
/* ---- the file ---- */
const obsidian='{\n\t"nodes":[\n\t\t{"id":"a1","type":"text","text":"# One\\n- two","x":0,"y":0,"width":250,"height":60},\n\t\t{"id":"b2","x":300,"y":0,"width":400,"height":400,"color":"3","type":"file","file":"docs/a b.md","subpath":"#Top","zz":{"k":[1,null]}},\n\t\t{"id":"g","type":"group","label":"G","x":-20,"y":-40,"width":300,"height":200,"background":"p.png","backgroundStyle":"cover"}\n\t],\n\t"edges":[\n\t\t{"id":"e","fromNode":"a1","fromSide":"right","toNode":"b2","toSide":"left","label":"then"}\n\t]\n}';
assert.equal(cv.cvWrite(cv.cvParse(obsidian)),obsidian,'the way Obsidian writes stays byte for byte');
assert.equal(cv.cvWrite(cv.cvParse(obsidian+'\n')),obsidian+'\n','and a line end after it');
assert.equal(cv.cvWrite(cv.cvParse('')),'{\n\t"nodes":[],\n\t"edges":[]\n}');
assert.equal(cv.cvWrite(cv.cvParse('{}')),'{}');same(JSON.parse(cv.cvWrite(cv.cvAdd(cv.cvParse('{}'),[{id:'a'}]))),{nodes:[{id:'a'}]});
assert.equal(cv.cvWrite(cv.cvParse(String.fromCharCode(0xFEFF)+'{"edges":[],"metadata":{"v":1}}')),'{\n\t"edges":[],\n\t"metadata":{"v":1}\n}');
for(const bad of ['{','[]','3','"x"','null','{"nodes":{}}','{"edges":"x"}'])assert.throws(()=>cv.cvParse(bad),/canvas/);
const odd='{"nodes":[null,5,"x",[1],{"no":"id"},{"id":"a","type":"timer","x":"12","y":1e999,"width":-5,"height":null},{"id":"a","type":"text","text":"twice"},{"id":7,"text":{"a":1}}],"edges":[null,{"id":"q","fromNode":"a","toNode":"gone"},{"id":"r","fromNode":"a","toNode":7}],"__proto__":{"x":1},"1":2}';
{const d=cv.cvParse(odd),l=cv.cvLook(d),w=cv.cvWrite(d),again=cv.cvParse(w);assert.equal(cv.cvWrite(again),w);assert(w.includes('"__proto__":{"x":1}'));assert.equal(JSON.parse(w).nodes.length,8);
  same(l.boxes.map(b=>[b.id,b.type,b.x,b.y,b.w,b.h]),[['a','timer',12,0,20,60],['7','text',0,0,250,60]]);assert.equal(l.odd,7);assert.equal(l.loose,1);same(ids(l.lines.map(x=>x.raw)),['r']);
  assert.equal(cv.cvTitle(l.boxes[0].raw),'A card of the kind "timer"');assert.equal(cv.cvTitle(l.boxes[1].raw),'Empty card');
  same(cv.cvParse(cv.cvWrite(cv.cvSet(d,new Map([['a',{x:40}]])))).nodes[5].x,40);assert.equal(cv.cvSet(d,new Map([['a',{x:'12'}]])),d,'no change gives the same document')}
{const many=cv.cvLook(cv.cvParse(JSON.stringify({nodes:Array.from({length:2100},(_,i)=>({id:'n'+i}))})));assert.equal(many.boxes.length,2000);assert.equal(many.more,100)}
/* ---- names and lines ---- */
for(const [t,want] of [['\n\n## **Plan** `it`\nx','Plan it'],['- [ ] [Buy](http://a.b) milk','Buy milk'],['1. First','First'],['---\nAfter','After'],['> quote','quote'],['',"Empty card"],['a*b','a*b'],['#tag','#tag']])assert.equal(cv.cvTitle({type:'text',text:t}),want);
assert.equal([...cv.cvTitle({type:'text',text:String.fromCodePoint(0x1F600).repeat(300)})].length,120);
assert.equal(cv.cvTitle({type:'file',file:'a/b/c.md',subpath:'#X'}),'c.md#X');assert.equal(cv.cvTitle({type:'link',url:'https://www.example.org/'}),'example.org');
for(const u of ['javascript:alert(1)','data:text/html,x','file:///etc','//x.y','http:/x',' ',null,{}])assert.equal(cv.cvWeb(u),'');assert.equal(cv.cvWeb(' https://a.b/c '),'https://a.b/c');
assert.equal(cv.cvColour('#FF00aa'),'#ff00aa');assert.equal(cv.cvColour('red;}'),'');assert.equal(cv.cvColour(3),'3');assert.equal(cv.cvColour('7'),'');
const W=(o)=>cv.cvWheel({deltaX:0,deltaY:0,deltaMode:0,...o});
assert.equal(W({deltaY:100,wheelDeltaY:-120}),'zoom');assert.equal(W({deltaY:3,deltaMode:1}),'zoom');assert.equal(W({deltaY:40,wheelDeltaY:-120}),'pan');assert.equal(W({deltaY:4,wheelDeltaY:-12}),'pan');assert.equal(W({deltaY:4,ctrlKey:true}),'zoom');assert.equal(W({deltaY:100,wheelDeltaY:-120,shiftKey:true}),'pan');
{const a={x:0,y:0,w:100,h:50},b={x:300,y:0,w:100,h:50},c={x:0,y:200,w:100,h:50};same(cv.cvFacing(a,b),['right','left']);same(cv.cvFacing(b,a),['left','right']);same(cv.cvFacing(a,c),['bottom','top']);same(cv.cvFacing(a,b,'top','nonsense'),['top','left']);
  const s=cv.cvSnap({x:4,y:120,w:100,h:50},[a],6);assert.equal(s.dx,-4);assert.equal(s.dy,0);same(s.guides[0],{x:0,y:0,w:0,h:170});same(cv.cvSnap({x:40,y:120,w:100,h:50},[a],6),{dx:0,dy:0,guides:[]})}
/* ---- random canvases and random work on them ---- */
function some(n=int(0,14)){
  const nodes=[],edges=[];
  for(let i=0;i<n;i++){const type=pick(['text','text','text','file','link','group']);nodes.push({id:'n'+i,type,...(type==='text'?{text:'Card '+i}:type==='file'?{file:'f'+i+'.md'}:type==='link'?{url:'https://x.y/'+i}:{label:'Group '+i}),x:int(-900,900),y:int(-900,900),width:type==='group'?int(200,900):int(60,400),height:type==='group'?int(200,900):int(30,300),...(rnd()<.2?{color:String(int(1,6))}:{}),...(rnd()<.1?{extra:int(1,9)}:{})})}
  for(let i=0;n&&i<int(0,n*1.5);i++)edges.push({id:'e'+i,fromNode:'n'+int(0,n-1),toNode:'n'+int(0,n-1),...(rnd()<.3?{fromSide:pick(['top','right','bottom','left'])}:{}),...(rnd()<.2?{label:'l'+i}:{}),...(rnd()<.1?{fromEnd:'arrow'}:{}),...(rnd()<.1?{toEnd:'none'}:{})});
  return cv.cvParse(JSON.stringify({nodes,edges}));
}
let made=0;
function step(d,who){   // one thing a person or an agent does
  const l=cv.cvLook(d),b=l.boxes.length?pick(l.boxes):null,b2=b&&pick(l.boxes),e=l.lines.length?pick(l.lines):null;
  switch(int(0,9)){
    case 0:case 1:return cv.cvAdd(d,[{id:who+made++,type:'text',text:who+' wrote',x:int(-500,500),y:int(-500,500),width:200,height:60}]);
    case 2:return b?cv.cvSet(d,new Map([[b.id,{x:b.x+int(-50,50),y:b.y+int(-50,50)}]])):d;
    case 3:return b&&b.type==='text'?cv.cvSet(d,new Map([[b.id,{text:who+' text '+made++}]])):d;
    case 4:return b?cv.cvSet(d,new Map([[b.id,{color:pick(['1','2',undefined])}]])):d;
    case 5:return b?cv.cvRemove(d,new Set([b.id])):d;
    case 6:return b&&b2!==b?cv.cvAdd(d,[],[{id:who+'e'+made++,fromNode:b.id,toNode:b2.id}]):d;
    case 7:return e?cv.cvSet(d,null,new Map([[e.id,{label:who+made++}]])):d;
    case 8:return e?cv.cvRemove(d,new Set(),new Set([e.id])):d;
    default:return b?cv.cvLift(d,new Set([b.id]),rnd()<.5):d;
  }
}
const work=(d,who,n=int(0,8))=>{for(let i=0;i<n;i++)d=step(d,who);return d},write=cv.cvWrite;
for(let round=0;round<400;round++){   // written and read again: everything is there; a way back gives the same bytes
  let d=some();const past=[];for(let i=0;i<12;i++){past.push([d,write(d)]);d=step(d,'u')}
  same(JSON.parse(write(d)),{nodes:d.nodes,edges:d.edges});assert.equal(write(cv.cvParse(write(d))),write(d));
  for(const [was,text] of past.reverse())assert.equal(write(was),text,'an older document was changed in place');
}
/* ---- merging, against a model ---- */
const loose=d=>cv.cvLook(d).loose;
for(let round=0;round<3000;round++){
  const b=some(),m=work(b,'m'),t=work(b,'t'),got=cv.cvMerge(b,m,t),d=got.doc,B=cv.cvLook(b).by,M=cv.cvLook(m).by,T=cv.cvLook(t).by,D=cv.cvLook(d).by;
  assert.equal(write(cv.cvMerge(b,m,b).doc),write(m),'only mine');assert.equal(write(cv.cvMerge(b,b,t).doc),write(t),'only theirs');assert.equal(write(cv.cvMerge(b,m,m).doc),write(m),'the same twice');
  assert.equal(loose(d),0,'no arrow without its card');assert.equal(new Set(ids(d.nodes)).size,d.nodes.length);
  const drew=(s,id)=>cv.cvLook(s).lines.some(l=>(l.from.id===id||l.to.id===id)&&!cv.cvSame(l.raw,(cv.cvLook(b).lineBy.get(l.id)||{}).raw));
  for(const id of new Set([...B.keys(),...M.keys(),...T.keys()])){
    const [x,y,z]=[B,M,T].map(k=>(k.get(id)||{}).raw),r=(D.get(id)||{}).raw;
    const want=y&&z?true:x?(y?!cv.cvSame(y,x)||drew(m,id):z?!cv.cvSame(z,x)||drew(t,id):false):true;
    assert.equal(!!r,want,`${id}: ${JSON.stringify([x,y,z])}`);if(!r)continue;
    if(!(y&&z)){same(r,y||z);continue}
    for(const f of new Set([...Object.keys(y),...Object.keys(z)])){const pair={x:'xy',y:'xy',width:'wh',height:'wh'}[f],of=o=>pair==='xy'?[o.x,o.y]:pair==='wh'?[o.width,o.height]:o[f],mine=!cv.cvSame([of(y)],[of(x)]);same(r[f],(mine?y:z)[f],`${id}.${f}`)}
  }
  for(const [s,o] of [[m,t],[t,m]])for(const l of cv.cvLook(s).lines){const was=cv.cvLook(b).lineBy.get(l.id);if(!was||!cv.cvSame(was.raw,l.raw))assert(cv.cvLook(d).lineBy.has(l.id),'an arrow somebody drew or changed is there')}
  // what each side changes twice, one after the other, comes together the same
  const t2=work(t,'v'),second=cv.cvMerge(t,d,t2).doc;assert.equal(loose(second),0);same(new Set(ids(second.nodes)).size,second.nodes.length);
}
{ // two new cards with one id: both stay, and my arrow follows mine
  const b=cv.cvParse('{"nodes":[{"id":"r","type":"text","text":"root"}],"edges":[]}'),m=cv.cvAdd(b,[{id:'1',type:'text',text:'mine'}],[{id:'e',fromNode:'r',toNode:'1'}]),t=cv.cvAdd(b,[{id:'1',type:'text',text:'theirs'}],[{id:'e',fromNode:'1',toNode:'r'}]),got=cv.cvMerge(b,m,t);
  same(got.doc.nodes.map(n=>[n.id,n.text]).sort(),[['1','theirs'],['1-2','mine'],['r','root']]);same(got.doc.edges.map(e=>[e.fromNode,e.toNode]).sort(),[['1','r'],['r','1-2']]);assert.equal(got.renamed.get('1'),'1-2');same(got.came.added,['1']);
  const both=cv.cvMerge(b,cv.cvSet(b,new Map([['r',{text:'m',color:'1'}]])),cv.cvSet(b,new Map([['r',{text:'t',x:5}]])));same(both.doc.nodes[0],{id:'r',type:'text',text:'m',color:'1',x:5});same(both.clashes,['r']);
  same(cv.cvMerge(cv.cvParse('{"nodes":[null,{"id":"a"}],"v":1}'),cv.cvParse('{"nodes":[null,{"id":"a"},{"x":1}],"v":1}'),cv.cvParse('{"nodes":[{"id":"a"}],"v":2,"w":3}')).doc.nodes,[{id:'a'},{x:1}]);
}
assert.equal(cv.cvSays({added:['a','b'],changed:['c'],moved:[],removed:[],arrows:1,other:0}),'2 cards added, 1 changed, 1 arrow changed');
/* ---- Tidy up ---- */
const meet=(a,b)=>a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h;
function check(d,n){
  const t=cv.cvTidy(d),l=cv.cvLook(t),up=cv.cvParents(l),old=cv.cvParents(cv.cvLook(d));same([...up].sort(),[...old].sort(),n+': each card stays in its group');
  const inside=(a,b)=>{for(let at=up.get(b.id);at;at=up.get(at))if(at===a.id)return true;return false};
  for(let i=0;i<l.boxes.length;i++)for(let j=i+1;j<l.boxes.length;j++){const a=l.boxes[i],b=l.boxes[j];if(!meet(a,b))continue;assert(inside(a,b)||inside(b,a),`${n}: ${a.id} lies over ${b.id}`)}
  for(const b of l.boxes){const g=l.by.get(up.get(b.id));if(g)assert(b.x>=g.x&&b.y>=g.y&&b.x+b.w<=g.x+g.w&&b.y+b.h<=g.y+g.h,n+': inside its group whole')}
  assert.equal(write(cv.cvTidy(t)),write(t),n+': a tidy canvas stays as it is');
  for(const b of l.boxes)if(b.type!=='group'){const o=cv.cvLook(d).by.get(b.id);same([b.w,b.h],[o.w,o.h])}
  return t;
}
for(let round=0;round<1500;round++)check(some(int(0,24)),'round '+round);
{ // arrows go one way, and a circle does not hang
  const chain=cv.cvParse(JSON.stringify({nodes:['a','b','c','d'].map((id,i)=>({id,type:'text',text:id,x:-i*50,y:i*7,width:100,height:50})),edges:[['a','b'],['b','c'],['a','d'],['d','c']].map(([f,t],i)=>({id:'e'+i,fromNode:f,toNode:t}))})),t=cv.cvLook(check(chain,'diamond')),x=id=>t.by.get(id).x;
  assert(x('a')<x('b')&&x('b')===x('d')&&x('b')<x('c'));assert(t.lines.every(l=>l.raw.fromSide==='right'&&l.raw.toSide==='left'));
  check(cv.cvAdd(chain,[],[{id:'z',fromNode:'c',toNode:'a'},{id:'s',fromNode:'a',toNode:'a'}]),'circle');
  const line=n=>cv.cvParse(JSON.stringify({nodes:Array.from({length:n},(_,i)=>({id:'n'+i,type:'text',text:'x',x:0,y:0,width:200,height:60})),edges:Array.from({length:n},(_,i)=>({id:'e'+i,fromNode:'n'+i,toNode:'n'+(i*7+1)%n}))}));
  let at=Date.now();check(line(500),'500 cards');assert(Date.now()-at<20000);at=Date.now();cv.cvTidy(line(2000));assert(Date.now()-at<20000);
}
/* ---- in words, tasks, linked cards ---- */
{
  const d=cv.cvParse(JSON.stringify({nodes:[{id:'g',type:'group',label:'Now',x:0,y:0,width:700,height:300},{id:'a',type:'text',text:'# Draw it\nWith care\n\nand more',x:20,y:20,width:200,height:60},{id:'b',type:'text',text:'Build it',x:400,y:20,width:200,height:60,color:'2'},{id:'c',type:'text',text:'Show it',x:900,y:20,width:200,height:60},{id:'t',type:'link',url:'#board/task/T1',x:900,y:200,width:200,height:60}],
    edges:[{id:'1',fromNode:'a',toNode:'b',label:'then'},{id:'2',fromNode:'c',toNode:'b',fromEnd:'arrow',toEnd:'none'},{id:'3',fromNode:'t',toNode:'b'},{id:'4',fromNode:'a',toNode:'c',toEnd:'none'}]}));
  assert.equal(cv.cvOutlineText(d),'- **Now**\n  - Draw it\n    With care\n    and more\n    - leads to: Build it (then)\n    - is joined with: Show it\n  - Build it\n    - leads to: Show it\n- Show it\n- Link: #board/task/T1\n  - leads to: Build it\n');
  const p=cv.cvTasks(d,new Set(['a','b','c','t','g']),u=>u.split('/').pop());same(p,{tasks:[{id:'a',title:'Draw it',detail:'With care\n\nand more',after:[],waits:[]},{id:'b',title:'Build it',detail:'',after:['a'],waits:['T1']},{id:'c',title:'Show it',detail:'',after:['b'],waits:[]}],round:0});
  const c=cv.cvTasks(cv.cvAdd(d,[],[{id:'9',fromNode:'c',toNode:'a'}]),new Set(['a','b','c']));assert.equal(c.round,1);assert.equal(c.tasks.length,3);
  for(let i=0;i<300;i++){const s=some(),r=cv.cvTasks(s,new Set(ids(s.nodes))),seen=new Set();for(const t of r.tasks){assert(t.after.every(x=>seen.has(x)));seen.add(t.id)}}
  same(cv.cvLinked(d,new Map([['b','https://h/#board/task/9'],['g','https://no']])).nodes[2],{id:'b',type:'link',x:400,y:20,width:200,height:60,color:'2',url:'https://h/#board/task/9'});
  const clip=cv.cvCopy(d,new Set(['a','b'])),put=cv.cvPaste(d,clip,10,20,rnd);assert.equal(put.doc.nodes.length,7);assert.equal(put.doc.edges.length,5);assert(!put.ids.includes('a'));same([put.doc.nodes[5].x,put.doc.nodes[5].y],[30,40]);
  same([...cv.cvWith(cv.cvLook(d),new Set(['g']))].sort(),['a','b','g']);same(cv.cvTurn({id:'1',fromNode:'a',toNode:'b',label:'x',fromSide:'top'}),{id:'1',fromNode:'b',toNode:'a',label:'x',toSide:'top'});
}
{ // the first map of a project
  const paths=['README.md','AI_CONTEXT.md','.github/x.yml','docs/plan.canvas',...Array.from({length:30},(_,i)=>`src/f${i}.py`),'docs/a.md'],d=cv.cvMap({name:'Paper',about:'A thing',paths,sizes:{'src/f3.py':9000,'src/f4.py':8000},start:'AI_CONTEXT.md',tasks:[{url:'u1'},{url:'u2'}],linked:[{url:'p1'}]},rnd),files=d.nodes.filter(n=>n.type==='file').map(n=>n.file);
  same(files,['README.md','AI_CONTEXT.md','src/f3.py','src/f4.py','docs/a.md']);assert.equal(d.nodes.filter(n=>n.type==='group').length,2);assert.equal(cv.cvLook(d).loose,0);assert.equal(cv.cvLook(cv.cvMap({},rnd)).boxes.length,1);
  const l=cv.cvLook(d).boxes;for(const a of l)for(const b of l)if(a!==b&&a.type!=='group'&&b.type!=='group')assert(!meet(a,b));
}
assert.throws(()=>cv.cvParse(null),/not text/);assert.equal(cv.cvParse('').nodes.length,0);
{ // lists inside lists without end are refused in words, not half read; words with brackets are only words
  const deep=n=>'{"nodes":[{"id":"a","type":"text","text":'+'['.repeat(n)+']'.repeat(n)+'}]}';assert.throws(()=>cv.cvParse(deep(60000)),/too many lists/);cv.cvParse(deep(50));cv.cvParse(JSON.stringify({nodes:[{id:'a',type:'text',text:'"'+'[{'.repeat(500)}]}));
  const a=cv.cvParse(deep(3)),b=cv.cvParse(cv.cvWrite(cv.cvAdd(a,[{id:'b'}]))),s=cv.cvShare(a,b);assert.equal(s.nodes[0],a.nodes[0]);assert.equal(cv.cvWrite(s),cv.cvWrite(b));
}
console.log('canvas core: ok');
