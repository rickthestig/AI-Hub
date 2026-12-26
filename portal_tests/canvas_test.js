// node portal_tests/canvas_test.js (hub_tests/canvas_cases.py runs it)
// Hub 1.294.0: Canvas on a page (static/js/canvas-view.js, canvas-edit.js) as a person uses it: with a mouse, by touch and with the keys, against a small stand-in
// hub: seeing it, writing, moving, joining, steps back, saving (also slow, refused, lost and overtaken), what somebody else saved, drafts, tasks and files that lie.
const assert=require('node:assert/strict'),{page}=require('./canvas_page.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const START={nodes:[{id:'g',type:'group',label:'Now',x:-20,y:-20,width:640,height:200},{id:'a',type:'text',text:'# Draw it\nWith care',x:0,y:0,width:240,height:80},{id:'b',type:'text',text:'Build it',x:340,y:0,width:240,height:80},{id:'f',type:'file',file:'docs/note.md',x:0,y:300,width:240,height:160},{id:'l',type:'link',url:'https://example.org/x',x:340,y:300,width:240,height:80},{id:'t',type:'link',url:'https://hub.test/#board/task/T1',x:700,y:300,width:240,height:96}],edges:[{id:'e',fromNode:'a',toNode:'b',label:'then'}]};
function hub(files={}){   // one project P: revisions, a lock-free patch_files with event ids, a board
  const h={rev:1,files:{'README.md':'# Paper\n\nA thing that measures how long it takes.','docs/note.md':'# Note\nHello **you**\n<img src=x onerror=1>','src/a.py':'print(1)',...files},log:[],events:new Map(),sent:[],tasks:[{id:'T1',title:'An old task',status:'underway',created:1}],calls:[],next:null,wait:null};
  const hash=t=>'h'+[...t].reduce((n,c)=>(n*31+c.charCodeAt(0))|0,7);
  h.save=(path,text,by='Codex',session='s')=>{h.rev++;if(text===null)delete h.files[path];else h.files[path]=text;h.log.unshift({path,revision:h.rev,by,session});return h.rev};
  h.api=async(op,a={})=>{
    h.calls.push([op,JSON.parse(JSON.stringify(a))]);if(h.wait)await h.wait;const n=h.next&&h.next(op,a);if(n instanceof Error)throw n;
    if(op==='get_project')return {id:'P',name:'Paper',revision:h.rev,manifest:Object.fromEntries(Object.entries(h.files).map(([k,v])=>[k,hash(v)]))};
    if(op==='file_sizes')return {sizes:Object.fromEntries(Object.entries(h.files).map(([k,v])=>[k,v.length]))};
    if(op==='file_versions')return {revision:h.rev,files:Object.fromEntries(a.paths.map(p=>[p,{hash:h.files[p]===undefined?null:hash(h.files[p]),changed:h.log.find(l=>l.path===p)?.revision||1}]))};
    if(op==='read_file'){if(h.files[a.path]===undefined)throw Error('No such file');return {text:h.files[a.path],size:h.files[a.path].length}}
    if(op==='file_history')return {versions:h.log.filter(l=>l.path===a.path)};
    if(op==='patch_files'){
      if(h.events.has(a.event_id))return {revision:h.events.get(a.event_id),duplicate:true};
      if(a.base_revision!==h.rev)throw Error(`Conflict: server revision is ${h.rev}; read the files again`);
      const r=h.save(a.edits[0].path,a.edits[0].content,'You',a.session);h.events.set(a.event_id,r);if(n==='lost'){const e=TypeError('Could not reach the hub. Check your connection, then try again.');e.unreachable=true;throw e}
      return {revision:r,hashes:{[a.edits[0].path]:hash(a.edits[0].content)}};
    }
    if(op==='propose_change'){h.sent.push({session:a.session,title:a.title,state:'open'});if(n==='lost'){const e=TypeError('Could not reach the hub.');e.unreachable=true;throw e}return {id:'c1'}}
    if(op==='proposals_mine')return {proposals:h.sent};
    if(op==='board_list')return {columns:{todo:h.tasks},items:[]};
    if(op==='board_task_get')throw Error('No such board task');
    if(op==='board_task_add'){const t={id:'N'+h.tasks.length,title:a.title,status:'todo',created:Date.now()/1000,depends:a.depends};h.tasks.push(t);if(n==='lost'){const e=TypeError('Could not reach the hub.');e.unreachable=true;throw e}return t}
    if(op==='impact_map')return {uses:[{project:'Q'}],used_by:[]};
    if(op==='lock_files')return {ok:true,locks:[]};if(op==='unlock_files')return {};if(op==='list_projects')return [{id:'P',name:'Paper',revision:h.rev},{id:'Q',name:'Other',revision:4}];
    throw Error('Unknown operation '+op);
  };
  h.count=op=>h.calls.filter(c=>c[0]===op).length;return h;
}
const cv=require('../static/js/canvas-core.js'),text=d=>cv.cvWrite(cv.cvParse(typeof d==='string'?d:JSON.stringify(d)));
async function open(doc=START,o={}){
  const h=hub(doc===null?{}:{'plan.canvas':text(doc),...(o.files||{})}),p=page({...o,api:h.api});p.h=h;
  await p.run('cvOpen')({project_id:'P',path:'plan.canvas'},o.open||{});await p.settle();return p;
}
const node=(p,id)=>p.doc_().nodes.find(n=>n.id===id),words=n=>n.textContent;
async function save(p){await p.e.go.onclick(p.ev('click'));await p.settle()}
const tests={
  async 'the preview draws it, and a list has the same in words'(){
    const h=hub({'plan.canvas':text(START)}),p=page({api:h.api,width:900,height:500});p.env.current={id:'P',name:'Paper',selected_revision:1,revision:1};
    p.env.current.manifest=(await h.api('get_project')).manifest;p.run('fileInfo={sizes:{},parts:new Set()}');
    const box=p.el('div');p.doc.body.append(box);assert.equal(await p.run('fvShow')(box,{project_id:'P',revision:1,path:'plan.canvas'},h.files['plan.canvas'],[]),true);await p.settle(12);
    assert.match(words(box),/5 cards, 1 arrow, 1 group\./);const stage=box.querySelector('.cv'),cards=stage.querySelectorAll('.cv-card');assert.equal(cards.length,5);assert(!stage.querySelector('.cv-tools'),'nothing to change it with here');
    assert.equal(stage.querySelector('.cv-label').textContent,'then');assert(words(stage).includes('Hello you'),words(stage));assert(words(stage).includes('<img src=x onerror=1>'),'HTML in a file stays text');assert.equal(stage.querySelectorAll('img').length,0);
    assert.match(words(cards.find(c=>c.dataset.id==='t')),/Task.*An old task/);const a=stage.querySelector('a');assert.equal(a.href,'https://example.org/x');assert.equal(a.target,'_blank');assert.match(a.rel,/noopener noreferrer/);
    assert.match(cards.find(c=>c.dataset.id==='a').attrs['aria-label'],/^Card: Draw it\. Leads to Build it$/);
    await cards.find(c=>c.dataset.id==='f').querySelector('button').click();await p.settle();same(p.opened.at(-1),['file','docs/note.md']);
    let stopped=false;stage.dispatch(p.ev('wheel',{deltaX:0,deltaY:100,deltaMode:0,wheelDeltaY:-120,clientX:5,clientY:5,preventDefault(){stopped=true}}));assert(!stopped,'the wheel scrolls the page here');stage.dispatch(p.ev('wheel',{deltaX:0,deltaY:-100,deltaMode:0,ctrlKey:true,clientX:5,clientY:5,preventDefault(){stopped=true}}));assert(stopped);
    p.button(box,'As a list').click();await p.settle();assert.match(words(box),/Now.*Draw it.*With care.*Leads to Build it \(then\)/s);p.button(box,'Raw text').click();assert(words(box).includes('"fromNode":"a"'));
    const bad=p.el('div');await p.run('fvShow')(bad,{project_id:'P',revision:1,path:'x.canvas'},'{"nodes":3',[]);assert.match(words(bad),/could not be read.*\{"nodes":3/s);
  },
  async 'a mouse: choose, move with its group, resize, sweep, steps back'(){
    const p=await open(),first=cv.cvWrite(p.doc_());assert.equal(p.e.state.textContent,'Saved');
    const [x,y]=p.spot('b'),z=p.e.bd.cam.z;p.tap(x,y);same(p.chosen,['b']);assert(!p.e.strip.hidden);assert(p.e.strip.querySelectorAll('button').some(b=>b.textContent==='Edit'));
    p.drag([x,y],[x+100*z,y+37*z],{altKey:true});same([node(p,'b').x,node(p,'b').y],[440,37]);assert.equal(p.e.state.textContent,'Not saved yet');assert.equal(p.e.past.length,1);
    assert(p.key('z',{ctrlKey:true}));assert.equal(cv.cvWrite(p.doc_()),first);p.key('z',{ctrlKey:true,shiftKey:true});same(node(p,'b').x,440);p.key('z',{ctrlKey:true});assert.equal(p.e.state.textContent,'Saved');
    const label=p.stage.querySelector('.cv-label-group'),at=p.e.bd.to(0,-30);p.drag([at.x,at.y],[at.x+50*z,at.y],{altKey:true},label);same(['g','a','b','f'].map(i=>node(p,i).x),[30,50,390,0],'the group takes its cards along');p.key('z',{ctrlKey:true});
    p.tap(...p.spot('a'));const grip=p.e.frame.querySelector('.cv-grip-se'),c=p.spot('a',1,1);p.drag(c,[c[0]+60*z,c[1]+20*z],{altKey:true},grip);same([node(p,'a').width,node(p,'a').height],[300,100]);p.drag(p.spot('a',1,1),[-900,-900],{altKey:true},grip);same([node(p,'a').width,node(p,'a').height],[60,40],'never less than can be seen');p.key('z',{ctrlKey:true});p.key('z',{ctrlKey:true});
    const s=p.e.bd.to(-10,250),e=p.e.bd.to(600,500);p.drag([s.x,s.y],[e.x,e.y],{},p.stage);same(p.chosen.sort(),['f','l']);p.tap(5,5,{},p.stage);same(p.chosen,[]);
    p.tap(...p.spot('a'));p.tap(...p.spot('b'),{shiftKey:true});same(p.chosen,['a','b']);assert.match(words(p.e.strip),/2 chosen/);p.fire('pointerdown',...p.spot('a'));p.fire('pointermove',p.spot('a')[0]+90,300,{},p.stage);p.frames();assert.notEqual(node(p,'a').x,0);p.key('Escape');assert.equal(cv.cvWrite(p.doc_()),first,'Escape puts back what is held');assert.equal(p.e.past.length,0);
    p.fire('pointerdown',...p.spot('a'));p.fire('pointermove',p.spot('a')[0]+90,300,{},p.stage);p.fire('pointercancel',0,0,{},p.stage);p.frames();assert.equal(cv.cvWrite(p.doc_()),first);
    p.tap(...p.spot('a'));const B=p.spot('b');p.fire('pointermove',...B,{buttons:0});p.frames();assert(!p.e.nearFrame.hidden,'a card under the mouse shows its dots');p.fire('pointermove',p.spot('b',1,.5)[0]+15,B[1],{buttons:0},p.stage);p.frames();assert(!p.e.nearFrame.hidden,'and keeps them on the way there');p.fire('pointermove',5,5,{buttons:0},p.stage);p.frames();assert(p.e.nearFrame.hidden);
    const near=p.spot('b');p.tap(...near);p.drag(near,[near[0]+3.9*z,near[1]+150*z]);assert.equal(node(p,'b').x,340,'nearly in line comes in line');
  },
  async 'writing: a new card, words that grow it, nothing written leaves nothing'(){
    const p=await open();let n=p.doc_().nodes.length;const w=p.e.bd.to(700,60),free=[w.x,w.y];
    p.tap(...free,{},p.stage);p.tap(...free,{again:true},p.stage);let f=p.doc.activeElement;assert.equal(f.tag,'textarea');assert.equal(p.doc_().nodes.length,n+1);f.value='x';f.value='';p.key('Escape');assert.equal(p.doc_().nodes.length,n);assert.equal(p.e.past.length,0);assert(!p.e.writing);
    p.tap(...free,{},p.stage);p.tap(...free,{again:true},p.stage);f=p.doc.activeElement;f.value='One\ntwo\nthree\nfour\nfive';f.dispatch(p.ev('input'));assert(!p.key('a'),'letters go to the field');p.key('Enter',{ctrlKey:true});assert.equal(p.doc_().nodes.length,n+1);const made=p.doc_().nodes.at(-1);same([made.type,made.text,made.height],['text','One\ntwo\nthree\nfour\nfive',128]);assert.equal(p.e.past.length,1,'one step');
    p.key('z',{ctrlKey:true});assert.equal(p.doc_().nodes.length,n);
    p.tap(...p.spot('a'));p.tap(...p.spot('a'),{again:true});f=p.doc.activeElement;assert.equal(f.value,'# Draw it\nWith care');f.value='<b>Bold</b> [x](javascript:alert(1)) ![p](https://e.org/p.png)';p.tap(5,5,{},p.stage);assert.equal(node(p,'a').text,f.value,'a press beside it keeps it');await p.settle();
    const card=p.e.bd.card('a');assert(words(card).includes('<b>Bold</b>'));assert.equal(card.querySelectorAll('img').length,0,'no picture from outside');assert(card.querySelectorAll('a').every(a=>/^https:/.test(a.href)));
    p.tap(...p.spot('g',.5,0),{},p.stage.querySelector('.cv-label-group'));p.key('Enter');f=p.doc.activeElement;assert.equal(f.tag,'input');f.value='Later';p.key('Enter');assert.equal(node(p,'g').label,'Later');
    const line=p.stage.querySelectorAll('g').find(g=>g.dataset.line==='e');p.tap(500,5,{},line);assert.equal(p.e.bd.line,'e');p.key('Enter');p.doc.activeElement.value='';p.key('Enter');assert(!('label' in p.doc_().edges[0]));
  },
  async 'joining: from a side to a card, to nowhere, and with the keys'(){
    const p=await open();p.tap(...p.spot('b'));const dot=p.e.frame.querySelector('.cv-dot-bottom');
    p.drag(p.spot('b',.5,1),p.spot('l',.5,.1),{},dot);let e=p.doc_().edges.at(-1);same([e.fromNode,e.fromSide,e.toNode,e.toSide],['b','bottom','l','top']);assert.equal(p.e.bd.line,e.id);
    p.tap(...p.spot('b'));const w=p.e.bd.to(760,120);p.drag(p.spot('b',1,.5),[w.x,w.y],{},p.e.frame.querySelector('.cv-dot-right'));const f=p.doc.activeElement;assert.equal(f.tag,'textarea');f.value='Show it';p.key('Escape');e=p.doc_().edges.at(-1);const made=p.doc_().nodes.at(-1);same([e.fromNode,e.fromSide,e.toNode,e.toSide,made.text],['b','right',made.id,'left','Show it']);assert.equal(p.e.past.length,2);
    p.tap(...p.spot('f'));assert(p.key('j'));assert.match(words(p.e.strip),/Press the card it leads to/);p.key('Tab');const to=p.e.bd.hot;assert(to&&to!=='f');p.key('Enter');e=p.doc_().edges.at(-1);same([e.fromNode,e.toNode],['f',to]);assert.match(p.e.said.textContent,/leads to/);
    p.key('Escape');p.tap(...p.spot('f'));p.key('j');p.tap(...p.spot('a'));same([p.doc_().edges.at(-1).fromNode,p.doc_().edges.at(-1).toNode],['f','a']);
    const n=p.doc_().nodes.length;p.tap(...p.spot('l'));p.key('Enter',{shiftKey:true});p.doc.activeElement.value='Next';p.key('Escape');assert.equal(p.doc_().nodes.length,n+1);assert.equal(p.doc_().edges.at(-1).fromNode,'l');
  },
  async 'the keys alone: go through, move, resize, copy, delete, group, colour'(){
    const p=await open();assert.equal(p.doc.activeElement,p.stage);const seen=[];for(let i=0;i<6;i++){assert(p.key('Tab'));seen.push(p.chosen[0]);assert.equal(p.doc.activeElement.dataset.id,p.chosen[0])}same(seen,['g','a','b','f','l','t']);
    assert(!p.key('Tab'),'after the last card Tab goes on');p.key('Tab',{shiftKey:true});same(p.chosen,['l']);
    p.key('ArrowRight');p.key('ArrowRight');same(node(p,'l').x,380);assert.equal(p.e.past.length,1,'one step while you go on');p.key('ArrowDown',{shiftKey:true});same(node(p,'l').height,100);p.key('ArrowLeft',{ctrlKey:true});same(node(p,'l').x,379);
    p.key('d',{ctrlKey:true});assert.equal(p.doc_().nodes.length,7);p.key('Delete');assert.equal(p.doc_().nodes.length,6);
    const [copy]=p.doc.on.copy,[paste]=p.doc.on.paste;let kept='';p.tap(...p.spot('a'));copy[0](p.ev('copy',{clipboardData:{setData:(t,v)=>{kept=v}}}));assert.equal(JSON.parse(kept).nodes[0].id,'a');paste[0](p.ev('paste',{clipboardData:{getData:()=>kept}}));assert.equal(p.doc_().nodes.length,7);assert.notEqual(p.doc_().nodes.at(-1).id,'a');
    paste[0](p.ev('paste',{clipboardData:{getData:()=>'https://a.b/c'}}));assert.equal(p.doc_().nodes.at(-1).type,'link');paste[0](p.ev('paste',{clipboardData:{getData:()=>'{"not":"a canvas"}'}}));assert.equal(p.doc_().nodes.at(-1).text,'{"not":"a canvas"}');
    p.key('a',{ctrlKey:true});assert.equal(p.chosen.length,9);p.key('Escape');same(p.chosen,[]);assert(!p.key('Tab'),'Escape, then Tab leaves the cards');
    p.tap(...p.spot('a'));p.tap(...p.spot('b'),{shiftKey:true});await p.press(p.e.strip,'Yellow');same([node(p,'a').color,node(p,'b').color],['3','3']);p.key('g',{ctrlKey:true});assert.equal(p.doc.activeElement.tag,'input');p.key('Escape');assert.equal(p.doc_().nodes.at(-1).type,'group');
    p.tap(...p.spot('a'));p.key('a');assert.equal(p.e.bd.line,'e');p.key('Delete');assert.equal(p.doc_().edges.length,0);p.key('1');p.key('0');assert.equal(p.e.bd.cam.z.toFixed(3),'1.000');
    p.key('Escape');const x=p.e.bd.cam.x;p.key('ArrowLeft');assert.equal(p.e.bd.cam.x,x+60,'nothing chosen: the view moves');
  },
  async 'touch: a finger moves the view, then the chosen card; two fingers zoom; holding chooses several'(){
    const p=await open(START,{width:390,height:700}),T={pointerType:'touch'},x0=p.e.bd.cam.x;
    p.drag(p.spot('a'),[p.spot('a')[0]+60,p.spot('a')[1]+40],T);assert.equal(Math.round(p.e.bd.cam.x-x0),60);same(p.chosen,[]);assert.equal(p.e.past.length,0);
    p.tap(...p.spot('a'),T);same(p.chosen,['a']);const z=p.e.bd.cam.z;p.drag(p.spot('a'),[p.spot('a')[0]+30*z,p.spot('a')[1]+230*z],{...T,altKey:true});same([node(p,'a').x,node(p,'a').y],[30,230]);p.button(p.stage,'Undo').onclick();p.frames();assert.equal(node(p,'a').x,0);
    const two=(t,a,b)=>{p.fire(t,...a,{...T,pointerId:1},p.stage);p.fire(t,...b,{...T,pointerId:2,isPrimary:false},p.stage)};const mid=p.e.bd.at(200,300);two('pointerdown',[150,300],[250,300]);two('pointermove',[100,320],[300,320]);p.frames();assert(Math.abs(p.e.bd.cam.z-2*z)<.01,'twice as far apart, twice as large');const now=p.e.bd.at(200,320);assert(Math.abs(now.x-mid.x)<1&&Math.abs(now.y-mid.y)<1);two('pointerup',[100,320],[300,320]);
    p.button(p.stage,'Show all of it').onclick();p.frames();p.fire('pointerdown',...p.spot('b'),T);await new Promise(r=>setTimeout(r,560));p.fire('pointerup',...p.spot('b'),T);p.frames();p.tap(...p.spot('f'),T);same(p.chosen,['a','b','f'],'held, then tapped: added to what was chosen');
    p.tap(5,690,T,p.stage);same(p.chosen,[]);
  },
  async 'saving: an ordinary revision, somebody faster, an answer that was lost, a refusal'(){
    const p=await open(),h=p.h;p.tap(...p.spot('a'));p.key('ArrowDown');await save(p);assert.equal(h.count('patch_files'),1);const sent=h.calls.find(c=>c[0]==='patch_files')[1];assert.equal(sent.merge,false);assert.equal(sent.summary,'Change plan.canvas: 1 card moved');assert.equal(JSON.parse(h.files['plan.canvas']).nodes[1].y,20);assert.equal(p.e.state.textContent,'Saved');assert.equal(p.store.size,0,'no draft is left');
    const was=text(START).split('\n'),now=h.files['plan.canvas'].split('\n');assert.equal(was.length,now.length);assert.equal(was.filter((l,i)=>l!==now[i]).length,1,'one card is one line');
    // an agent changes another card at the same moment
    let once=true;h.next=(op)=>{if(op==='patch_files'&&once){once=false;const d=JSON.parse(h.files['plan.canvas']);d.nodes.find(n=>n.id==='b').text='Build it well';d.nodes.push({id:'new',type:'text',text:'From Codex',x:900,y:0,width:200,height:60});h.save('plan.canvas',text(d))}};
    p.key('ArrowDown');await save(p);h.next=null;const got=JSON.parse(h.files['plan.canvas']);same([got.nodes[1].y,got.nodes[2].text,got.nodes.at(-1).text],[40,'Build it well','From Codex']);assert.match(words(p.e.news),/Codex changed this canvas: 1 card added, 1 changed\./);
    p.key('z',{ctrlKey:true});assert.equal(node(p,'a').y,20);assert.equal(node(p,'b').text,'Build it well','a step back keeps what the agent did');assert(node(p,'new'));p.key('y',{ctrlKey:true});
    // saved, but the answer is lost; pressed again it is not saved twice
    h.next=op=>op==='patch_files'?'lost':null;p.key('ArrowDown');const before=h.rev;await save(p);assert.match(p.said.at(-1),/^! The hub did not answer.*never saved twice/);assert.equal(p.e.state.textContent,'Not saved yet');h.next=null;await save(p);assert.equal(h.rev,before+1);assert.equal(p.e.state.textContent,'Saved');
    // lost, then more work: what was saved is recognised, nothing doubles
    h.next=op=>op==='patch_files'?'lost':null;p.key('n');p.doc.activeElement.value='Mine';p.key('Escape');await save(p);h.next=null;p.tap(...p.spot(p.doc_().nodes.at(-1).id));p.key('ArrowDown');await save(p);assert.equal(JSON.parse(h.files['plan.canvas']).nodes.filter(n=>n.text==='Mine').length,1);assert.equal(p.e.state.textContent,'Saved');
    h.next=op=>op==='patch_files'?Error('Someone else holds a lock on plan.canvas'):null;p.key('ArrowDown');await save(p);assert.equal(p.said.at(-1),'! Someone else holds a lock on plan.canvas');assert.equal(p.e.state.textContent,'Not saved yet');h.next=null;
    const n=h.count('patch_files');await Promise.all([p.run('cvSave')(p.e),p.run('cvSave')(p.e)]);assert.equal(h.count('patch_files'),n+1,'pressed twice, saved once');
  },
  async 'what comes in while you work: yours is kept, a card nobody loses'(){
    const p=await open(),h=p.h,theirs=f=>{const d=JSON.parse(h.files['plan.canvas']);f(d);h.save('plan.canvas',text(d))},take=async()=>{await p.run('cvTakeIn')(p.e);await p.settle()};
    p.tap(...p.spot('a'));p.key('Enter');p.doc.activeElement.value='Mine';theirs(d=>{d.nodes[1].text='Theirs';d.nodes[1].color='4';d.nodes=d.nodes.filter(n=>n.id!=='l')});await take();assert(p.e.writing,'nothing comes in under your hands');p.key('Escape');await take();
    same([node(p,'a').text,node(p,'a').color,!!node(p,'l')],['Mine','4',false]);assert.match(words(p.e.news),/You both changed "Theirs": yours is kept\./);await p.press(p.e.news,'Use theirs');assert.equal(node(p,'a').text,'Theirs');p.key('z',{ctrlKey:true});assert.equal(node(p,'a').text,'Mine');
    p.fire('pointerdown',...p.spot('b'));p.fire('pointermove',p.spot('b')[0]+40,p.spot('b')[1],{},p.stage);theirs(d=>{d.nodes.push({id:'z',type:'text',text:'late',x:0,y:900,width:100,height:50})});await take();assert(!node(p,'z'));p.fire('pointerup',...p.spot('b'),{},p.stage);await take();assert(node(p,'z'));
    h.save('plan.canvas','{"nodes":[');await take();assert.match(words(p.e.news),/newest version of this file is not a canvas/);await save(p);assert.match(p.said.at(-1),/not a canvas/);assert.equal(h.files['plan.canvas'],'{"nodes":[','it is not written over');
    const real=h.api;let no=true;p.env.api=async(o,a)=>{const r=await real(o,a);return no&&o==='read_file'?{...r,text:null}:r};h.save('plan.canvas','bytes that are no text');await take();assert(node(p,'a'),'bytes that are no text take no card away');no=false;
    h.save('plan.canvas',null);await take();assert.match(words(p.e.news),/removed from the project/);await save(p);assert.equal(JSON.parse(h.files['plan.canvas']).nodes.find(n=>n.id==='a').text,'Mine');
  },
  async 'drafts: closed without saving, opened again, nothing is lost'(){
    const p=await open(),h=p.h;p.tap(...p.spot('a'));p.key('ArrowDown');p.answers.push('keep');await p.run('cvLeave')();assert.equal(p.run('cvE'),null);assert.equal(p.store.size,1);
    const d=JSON.parse(h.files['plan.canvas']);d.nodes[2].text='Changed meanwhile';h.save('plan.canvas',text(d));
    await p.run('cvOpen')({project_id:'P',path:'plan.canvas'});await p.settle();same([node(p,'a').y,node(p,'b').text],[20,'Changed meanwhile']);assert.match(words(p.e.news),/not saved yet, are back/);await p.press(p.e.news,'Leave them out');assert.equal(node(p,'a').y,0);
    p.tap(...p.spot('a'));p.key('ArrowDown');p.answers.push(null);assert.equal(await p.run('cvLeave')(),false);assert(p.e);p.answers.push('drop');await p.run('cvLeave')();assert.equal(p.run('cvE'),null);assert.equal(p.store.size,0);
    await p.run('cvOpen')({project_id:'P',path:'plan.canvas'});p.tap(...p.spot('a'));p.key('ArrowDown');p.answers.push('save');await p.run('cvLeave')();assert.equal(JSON.parse(h.files['plan.canvas']).nodes[1].y,20);same(p.opened.at(-1),['after','plan.canvas']);assert.equal(await p.run('cvLeave')(),true);
    await p.run('cvOpen')({project_id:'P',path:'plan.canvas'});p.tap(...p.spot('a'));p.key('ArrowDown');const e=p.ev('beforeunload');p.listeners.beforeunload(e);assert(e.defaultPrevented);assert.equal(p.store.size,1);
  },
  async 'drafts and tabs: a look first, another tab, two presses, a proposal whose answer was lost'(){
    const wait=ms=>new Promise(r=>setTimeout(r,ms)),store=new Map(),a=await open(START,{store}),b=await open(START,{store});a.tap(...a.spot('b'));a.key('ArrowRight');a.run('cvDraftKeep')(a.e);b.run('cvDone')(b.e);assert.equal(store.size,1,'closing an unchanged canvas leaves the draft of another tab');
    const p=await open(START,{store,open:{look:true}}),d=JSON.parse(p.h.files['plan.canvas']);d.nodes.push({id:'z',type:'text',text:'Z',x:900,y:900,width:200,height:60});p.h.save('plan.canvas',text(d));await p.run('cvTakeIn')(p.e);await p.settle();assert(node(p,'z'));
    await p.e.go.onclick(p.ev('click'));await p.settle();assert.equal(node(p,'b').x,360,'the draft is back, also when somebody saved while it was only looked at');assert(node(p,'z'));p.answers.push('drop');await p.run('cvLeave')();assert.equal(store.size,0);
    const h=hub({'plan.canvas':text(START)});let go=null,slow=true;const q=page({api:async(op,x)=>{if(op==='read_file'&&slow){slow=false;await new Promise(r=>go=r)}return h.api(op,x)}});q.run('cvOpen')({project_id:'P',path:'plan.canvas'});await q.settle();q.run('cvOpen')({project_id:'P',path:'plan.canvas'});await q.settle();
    const first=q.e;q.tap(...q.spot('b'));q.key('ArrowRight');go();await q.settle();assert.equal(q.e,first,'the late one does not take the place of the open one');assert.equal(node(q,'b').x,360);
    const r=await open();r.env.access.review='propose';r.tap(...r.spot('b'));r.key('ArrowRight');r.h.next=op=>op==='propose_change'?'lost':null;await save(r);assert.match(r.said.at(-1),/did not answer/);r.h.next=null;await save(r);assert.equal(r.h.count('propose_change'),1,'sent once');assert.equal(r.run('cvE'),null);
    const t=await open(START,{width:390,height:700}),T={pointerType:'touch'},[x,y]=t.spot('a');t.fire('pointerdown',x,y,T);t.fire('pointerdown',x+80,y+60,{...T,pointerId:2,isPrimary:false},t.stage);t.fire('pointermove',x+120,y+90,{...T,pointerId:2,isPrimary:false},t.stage);await wait(600);same(t.chosen,[],'two fingers on a card zoom and choose nothing');assert(!t.e.many);
  },
  async 'a new one: a map of the project, an empty one, tasks of its cards'(){
    const p=await open(null,{open:{fresh:cv.cvEmpty()}}),h=p.h;assert.equal(p.e.state.textContent,'New');assert(!p.e.hint.hidden);p.key('n');p.doc.activeElement.value='First\nand why';p.key('Escape');p.key('Enter',{shiftKey:true});p.doc.activeElement.value='Second';p.key('Escape');
    await p.run('cvMake')(p.e);assert.equal(p.doc.querySelectorAll('.cv-make-row').length,1,'the chosen card alone');await p.press(p.doc.querySelector('.cv-make'),'Cancel');p.key('Escape');
    p.run('cvMake')(p.e);const d=p.doc.querySelector('.cv-make');assert.match(words(d),/Make 2 tasks\?.*First.*and why.*Second.*Waits for First/s);h.next=(op,a)=>op==='board_task_add'&&a.title==='Second'?'lost':null;await p.press(d,'Make 2 tasks');await p.settle(20);h.next=null;
    const adds=h.calls.filter(c=>c[0]==='board_task_add').map(c=>c[1]);same(adds.map(a=>[a.title,a.kind,a.depends]),[['First','item',[]],['Second','item',['N1']]]);assert.match(adds[0].detail,/^and why\n\nFrom the canvas plan\.canvas\.$/);
    const saved=JSON.parse(h.files['plan.canvas']);same(saved.nodes.map(n=>[n.type,n.url]),[['link','https://hub.test/#board/task/N1'],['link','https://hub.test/#board/task/N2']]);assert.match(words(p.stage),/Task.*First/s);
    for(let i=0;i<9;i++)p.key('z',{ctrlKey:true});assert(!p.doc_().nodes.some(n=>n.type==='text'&&n.text),'a step back brings no card back whose task is there');
    p.run('cvDone')(p.e);const m=await p.run('cvMapOf')(await p.env.fxLoadProject('P'));same(m.nodes.slice(0,3).map(n=>n.text||n.file),['# Paper\n\nA thing that measures how long it takes.','README.md','**docs/**\n1 file, 42 bytes']);assert(m.nodes.some(n=>n.url==='https://hub.test/#project/Q'));
    p.answers.push({path:'notes/Idea',from:'project'});assert.equal(await p.run('cvNew')({id:'P'}),true);await p.settle();assert.equal(p.e.path,'notes/Idea.canvas');assert(p.e.bd.doc.nodes.length>5);assert.equal(p.e.state.textContent,'New, not saved yet');const f=p.asked.at(-1).fields[0];assert.match(f.check('plan'),/already/);assert.match(f.check('a//b'),/Give it a name/);assert.equal(f.check('x/y'),'');
    await save(p);assert(h.files['notes/Idea.canvas']);p.key('t');
  },
  async 'who may only look looks; review sends it for a yes; an agent is asked through the Add box'(){
    const p=await open(START,{open:{look:true}});assert.equal(p.e.go.textContent,'Edit');assert(!p.stage.querySelector('.cv-tools'));await p.e.go.onclick(p.ev('click'));await p.settle();assert(p.stage.querySelector('.cv-tools'));assert.equal(p.e.go.textContent,'Save');
    p.env.access.review='propose';p.tap(...p.spot('a'));p.key('ArrowDown');await save(p);const c=p.h.calls.find(x=>x[0]==='propose_change')[1];assert.equal(c.title,'Change plan.canvas: 1 card moved');assert.equal(p.run('cvE'),null);assert.match(p.said.at(-1),/for review/);
    p.env.access={...p.env.access,may_edit:false,why:'Your role reads only.'};await p.run('cvOpen')({project_id:'P',path:'plan.canvas'});await p.settle();assert(p.e.go.hidden);assert.equal(p.e.state.textContent,'Your role reads only.');assert(!p.stage.querySelector('.cv-tools'));p.key('Delete');assert.equal(p.doc_().nodes.length,6);
    p.run('cvDone')(p.e);p.env.access={...p.env.access,may_edit:true,review:'save'};await p.run('cvOpen')({project_id:'P',path:'plan.canvas',revision:1,hash:'older'},{look:true});await p.settle();assert.match(p.e.state.textContent,/older version/);assert.equal(p.e.go.textContent,'Show the newest');await save(p);assert.equal(p.e.go.textContent,'Edit');p.run('cvDone')(p.e);
    await p.run('cvOpen')({project_id:'P',path:'plan.canvas'});await p.settle();p.tap(...p.spot('b'));p.env.projects.push({id:'P'});await p.run('cvAsk')(p.e);const g=p.opened.at(-1).given;assert.equal(g.project,'P');assert.match(g.detail,/^\n\n---\nThe canvas is the file plan\.canvas.*- b: Build it.*JSON Canvas 1\.0/s);assert(g.detail.length<4000);
  },
  async 'files that lie: odd numbers, colours and addresses, and 500 cards'(){
    const odd={nodes:[{id:'a',type:'text',text:'x',x:1e300,y:-1e300,width:1e9,height:-3,color:'red;background:url(//e)'},{id:'b',type:'link',url:'javascript:alert(1)',x:0,y:0,width:200,height:90,color:'#ff0000'},{id:'c',type:'file',file:'../../etc/passwd',x:0,y:200,width:200,height:100},{id:'d',type:'link',url:'https://hub.test.evil.org/#board/task/T1',x:0,y:400,width:200,height:90},{id:'__proto__',type:'text',text:'p',x:300,y:0,width:100,height:50},{id:'v',type:'video',src:'https://e.org/x',x:300,y:200,width:100,height:50}],edges:[{id:'q',fromNode:'b',toNode:'b'},{id:'constructor',fromNode:'b',toNode:'__proto__'}]};
    const p=await open(odd);assert.equal(p.stage.querySelectorAll('a').length,0);p.run('cvPick')(p.e,['b']);p.frames();assert(!p.e.strip.querySelectorAll('a').length);p.run('cvPick')(p.e,['d']);p.frames();assert.equal(p.e.strip.querySelector('a').href,'https://hub.test.evil.org/#board/task/T1');assert(!p.h.calls.some(c=>c[0]==='read_file'&&c[1].path.includes('passwd')));
    for(const n of p.stage.querySelectorAll('.cv-card'))assert(/^(-?\d+px)?$/.test(n.style.left));p.key('a',{ctrlKey:true});p.key('ArrowDown');p.run('cvNeat')(p.e);await save(p);assert.equal(JSON.parse(p.h.files['plan.canvas']).nodes.at(-1).src,'https://e.org/x');
    const many=await open({nodes:Array.from({length:500},(_,i)=>({id:'n'+i,type:'text',text:'Card '+i,x:i%25*300,y:Math.floor(i/25)*120,width:240,height:80})),edges:Array.from({length:499},(_,i)=>({id:'e'+i,fromNode:'n'+i,toNode:'n'+(i+1)}))});
    assert(many.stage.classList.contains('cv-far'));many.key('0');const n=many.stage.querySelectorAll('.cv-card').length;assert(n>5&&n<60,'only what is in view is on the page: '+n);const t=Date.now();for(let i=0;i<50;i++){many.e.bd.move(many.e.bd.cam.x-50,many.e.bd.cam.y);many.frames(1)}assert(Date.now()-t<20000);
  },
  async 'the tool of a project and the widget on Home'(){
    const h=hub({'plan.canvas':text(START),'b.canvas':text({nodes:[]})}),p=page({api:h.api});p.env.current={id:'P',name:'Paper',selected_revision:1,revision:1,manifest:(await h.api('get_project')).manifest};p.run('fileInfo={sizes:{},parts:new Set()}');p.env.renderPreview=async(box,f)=>{await p.run('fvShow')(box,f,h.files[f.path],[])};h.save('b.canvas',text({nodes:[]}));
    const out=p.el('div');p.doc.body.append(out);await p.run('cvTool')(out,'P');await p.settle();assert.equal(out.querySelector('select').children[0].value,'b.canvas','the newest first');assert.equal(out.querySelectorAll('.primary').length,1);
    const none=hub(),q=page({api:none.api}),o=q.el('div');q.doc.body.append(o);await q.run('cvTool')(o,'P');assert.match(words(o),/board to think on.*Start from this project.*Start empty/s);
    let kept=null;p.env.prefGet=(k,f)=>k==='aihub.canvas.home'?kept:f;p.env.prefSet=(k,v)=>{kept=v};let w=p.run('cvHomePanel')();assert.match(words(w),/Choose a canvas/);kept={project:'P',path:'plan.canvas'};w=p.run('cvHomePanel')();p.doc.body.append(w);await p.settle(10);assert.equal(w.querySelectorAll('.cv-card').length,5);assert.equal(p.run('cvHomePanel')(),w,'the same panel while nothing changed');
    h.save('plan.canvas',null);p.run('cvHome.at=0');p.run('cvHomePanel')();await p.settle(10);assert.match(words(w),/not in Paper any more/);
  }
};
(async()=>{
  const only=process.argv[2];
  for(const [name,f] of Object.entries(tests)){if(only&&!name.includes(only))continue;try{await f()}catch(e){console.error('FAILED: '+name);console.error(e);process.exit(1)}}
  console.log('canvas on a page: ok');process.exit(0);
})();
