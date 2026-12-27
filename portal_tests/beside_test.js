// node portal_tests/beside_test.js (hub_tests/beside_cases.py runs it): two things side by side (static/js/beside.js, docs/beside.md) with the real files, task,
// talk and address scripts on the page as index.html has it. A stand-in page: no layout, but pop-ups that are modal or not, events that are captured first,
// and a close event that comes after the close, as in a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {page}=require('./canvas_page.js');
const STATIC=path.join(__dirname,'..','static'),read=f=>fs.readFileSync(path.join(STATIC,f),'utf8'),settle=async(n=30)=>{for(let i=0;i<n;i++)await new Promise(r=>setImmediate(r))};
const TASK=(id,o={})=>({id,title:'Task '+id,status:'todo',kind:'task',created_by_label:'me',detail:'Do it',group:'',folders:[],events:[],acceptance:{total:0,met:0,unmet:0,waiting:0,criteria:[]},...o});
const T1='tk_'+'1'.repeat(16),T2='tk_'+'2'.repeat(16);
const talk=id=>({id,title:'Talk '+id.slice(3,4),agent:'claude',target:'pc-1',computer:'Desk',archived:false,busy:false,cannot:'',more:false,older_gone:false,stamp:'s',turns:[{handoff:'h'+id,n:1,how:'new',quoted:0,said:'Hello',status:'answered',reply:'Hi',reply_length:2,at:1766300000,finished:1766300100,taken_by:'Desk',files:[],doing:''}]});
function build({width=1600,session=new Map(),hash=''}={}){
  const hub={files:{'plan.md':['h1','# Plan\n\n[code](src/app.py)\n'],'src/app.py':['h2','print(1)\n']},revision:4,calls:[],tasks:{a:TASK('a'),b:TASK('b')},talks:{[T1]:talk(T1),[T2]:talk(T2)}};
  const answer=(op,a)=>{
    hub.calls.push([op,a]);
    const by={get_project:()=>({id:a.project_id,name:'Shop',revision:hub.revision,manifest:Object.fromEntries(Object.entries(hub.files).map(([k,v])=>[k,v[0]]))}),file_sizes:()=>({sizes:{},parts_only:[]}),
      read_file:()=>({text:hub.files[a.path][1],size:3}),file_history:()=>({complete:true,versions:[{revision:hub.revision,hash:(hub.files[a.path]||['gone'])[0],op:hub.files[a.path]?'change':'delete',created:1}]}),
      board_task_get:()=>{if(!hub.tasks[a.id])throw Error('No such board task');return structuredClone(hub.tasks[a.id])},talks_list:()=>({rows:Object.values(hub.talks).map(t=>({id:t.id,title:t.title,agent:'claude',computer:'Desk',updated:1,state:'answered',new:false,text:'Hi'})),more:false}),
      talk_get:()=>{if(!hub.talks[a.id])throw Error('No such conversation');return structuredClone(hub.talks[a.id])},talk_places:()=>[{id:'pc-1',name:'Desk',listens:true,takes:true,goes_on:true,agents:[]}],talk_set:()=>({archived:a.archived,title:'x'})};
    if(!by[op])return {};return by[op]();
  };
  const p=page({api:async(op,a)=>answer(op,a),width}),{env,doc,el,ev}=p,P=Object.getPrototypeOf(el('div'));
  // events: captured from the document down, then at the target, then up
  P.addEventListener=function(t,f,o){(this.on[t]=this.on[t]||[]).push([f,!!(o&&o.once),o===true||!!(o&&o.capture)])};
  doc.addEventListener=(t,f,o)=>P.addEventListener.call(doc,t,f,o);
  const send=(node,e)=>{
    e.target=node;let halt=false;e.stopImmediatePropagation=()=>{halt=e.stopped=true};e.cancelable??=true;const up=[];for(let n=node;n;n=n.parentNode)up.push(n);if(up.at(-1)===doc.documentElement)up.push(doc);
    const run=(n,cap)=>{e.currentTarget=n;for(const x of [...(n.on[e.type]||[])]){if(halt)return;if(cap!==null&&x[2]!==cap)continue;if(x[1])n.on[e.type]=n.on[e.type].filter(y=>y!==x);x[0].call(n,e)}if(cap!==true&&!halt&&typeof n['on'+e.type]==='function')n['on'+e.type].call(n,e)};
    for(const n of up.slice(1).reverse()){if(e.stopped)return !e.defaultPrevented;run(n,true)}
    if(e.stopped)return !e.defaultPrevented;run(node,null);
    if(e.bubbles)for(const n of up.slice(1)){if(e.stopped)break;run(n,false)}
    return !e.defaultPrevented;
  };
  P.dispatch=function(e){return send(this,e)};P.dispatchEvent=function(e){return send(this,ev(e.type,{bubbles:!!e.bubbles,cancelable:!!e.cancelable}))};
  P.click=function(){if(!this.disabled)return this.onclick&&this.onclick.call(this,ev('click',{target:this}))};
  const matches=P.matches;P.matches=function(s){return s===':modal'?!!this.open&&!!this.modal:matches.call(this,s)};
  Object.defineProperty(P,'options',{get(){return this.children}});
  P.show=function(){if(!this.open){this.open=true;this.modal=false}};P.showModal=function(){if(this.open)throw Error('open already');this.open=this.modal=true};
  P.close=function(){if(!this.open)return;this.open=this.modal=false;setImmediate(()=>send(this,ev('close',{bubbles:false})))};
  P.getClientRects=function(){for(let n=this;n;n=n.parentNode)if(n.hidden||n.tag==='dialog'&&!n.open)return [];return [1]};P.setPointerCapture=()=>{};P.focus=function(){for(let n=this;n;n=n.parentNode)if(n.inert||n.disabled)return;const was=doc.activeElement;doc.activeElement=this;if(was!==this)send(this,ev('focusin'))};
  // index.html itself
  const src=read('index.html'),stack=[doc.body],VOID=/^(input|br|hr|img|meta|link|path|circle|rect)$/;
  for(const m of src.slice(src.indexOf('<body')).matchAll(/<!--[\s\S]*?-->|<(\/?)([a-z][\w-]*)([^>]*)>|([^<]+)/g)){
    if(m[4]){if(stack.at(-1).tag!=='body'&&m[4].trim())stack.at(-1).append(m[4]);continue}
    if(!m[2]||m[2]==='body'||m[2]==='script'||m[2]==='html')continue;
    if(m[1]){const i=stack.map(n=>n.tag).lastIndexOf(m[2]);if(i>0)stack.length=i;continue}
    const n=el(m[2]);for(const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)){if(a[1]==='hidden')n.hidden=true;else n.setAttribute(a[1],a[2]??'')}
    stack.at(-1).append(n);if(!VOID.test(m[2])&&!m[3].endsWith('/'))stack.push(n);
  }
  const rule=(text,sel)=>({media:{mediaText:text},cssRules:[{selectorText:sel}]});
  doc.styleSheets=[{cssRules:[rule('(max-width: 1100px)','.columns'),rule('(min-width: 761px) and (max-width: 1100px)','aside'),rule('(max-width: 760px)','main'),rule('(max-width: 1179.9px)','.bs-put'),rule('(min-width: 900px)','#week-dialog.wide'),{selectorText:'main'}]},{get cssRules(){throw Error('elsewhere')}}];
  const hist=[{state:null,url:'/'+hash}];let at=0;
  Object.assign(env,{setImmediate,structuredClone,HTMLDialogElement:{prototype:P},Event:class{constructor(t,o={}){Object.assign(this,o);this.type=t}},WeakMap,Symbol,Option:function(t,v){const o=el('option',t);o.value=v;return o},matchMedia:q=>({matches:(/min-width:\s*(\d+)/.exec(q)||[0,0])[1]<=env.innerWidth&&!/max-width/.test(q)&&/min-width/.test(q),addEventListener(){}}),MutationObserver:class{constructor(f){(p.seen=p.seen||[]).push(f)}observe(){}disconnect(){}},
    sessionStorage:{getItem:k=>session.get(k)??null,setItem:(k,v)=>session.set(k,String(v)),removeItem:k=>session.delete(k)},prefAccount:()=>'me',portalWho:async()=>({hub_account:true}),anim(){},SPRING:'',skelRows:()=>[],motionOK:()=>false,scrollY:0,scrollTo(){},scrollBy(){},
    run:f=>async function(...a){try{return await f.apply(this,a)}catch(e){p.said.push('! '+e.message)}},dispatchEvent:e=>{for(const f of p.win[e.type]||[])f(e)},detailPane:'overview',settingsTabs:null,viewTabSets:{},
    location:{origin:'https://hub.test',pathname:'/',search:'',get hash(){const u=hist[at].url,i=u.indexOf('#');return i<0?'':u.slice(i)}},history:{get state(){return hist[at].state},replaceState(s,_,u){hist[at]={state:s,url:u}},pushState(s,_,u){hist.length=++at;hist.push({state:s,url:u})},go(n){at+=n;setImmediate(()=>{for(const f of p.win.popstate||[])f({})})}}});
  const loadProject=env.fxLoadProject,cache=new Map();env.fxLoadProject=async id=>{const x=await loadProject(id);cache.set(id+'@'+x.revision,x);return x};env.fxCached=(id,r)=>cache.get(id+'@'+r)||null;
  p.win={};env.addEventListener=(t,f)=>{(p.win[t]=p.win[t]||[]).push(f)};
  env.view=n=>{env.currentView=n;for(const v of doc.querySelectorAll('.view'))v.hidden=v.id!==n+'-view';for(const f of p.seen||[])try{f([])}catch(e){}};
  const load=(name,code)=>vm.runInContext(code,env,{filename:name}),js=f=>load(f,read('js/'+f)),from=(f,a,b)=>{const s=read('js/'+f),i=s.indexOf(a);assert(i>=0,f+': '+a);return s.slice(i,b?s.indexOf(b,i):undefined)};
  doc.getElementById=p.$;js('beside.js');load('base.js',from('base.js','function openDialog(d){','for(const d of document'));
  for(const d of doc.querySelectorAll('dialog'))d.addEventListener('cancel',e=>{e.preventDefault();env.shut(d)});
  load('helpers.js',from('helpers.js','function countNoun')); 
  delete env.edAccess;env.edAccess=async()=>env.access;env.edRefusal=()=>'';
  load('files.js',from('files.js','function searchWords','// File and section locks'));js('request-files.js');js('talk-sessions.js');js('talk.js');
  env.boardOpen=undefined;js('board.js');js('board-views.js');js('task-panel.js');js('access-keys.js');js('route.js');js('file-link.js');
  env.boardRefresh=async()=>{};p.hub=hub;p.hist=()=>hist.map(h=>h.url);
  for(const [f] of doc.on.DOMContentLoaded||[])f({});
  p.b=()=>p.run('bs');p.d=id=>p.$(id);p.file=n=>({project_id:'shop',revision:hub.revision,path:n,hash:hub.files[n][0],size:3,parts:false});
  p.key=(k,n=doc.activeElement)=>{const e=ev('keydown',{key:k});send(n,e);return e.defaultPrevented};
  p.wide=async w=>{env.innerWidth=w;for(const f of p.win.resize||[])f({type:'resize'});await settle()};
  p.start=async()=>{await p.run('routeStart()');await settle()};
  return p;
}
const ok=[];
async function pure(){
  const p=build(),r=p.run;
  assert.equal(r('bsRoom(1179)'),false);assert.equal(r('bsRoom(1180)'),true);
  for(const w of [1180,1280,1400,1920,2560])for(const s of [.01,.3,.42,.7,.99]){const n=r(`bsWidth(${w},${s})`);assert(n>=380&&w-n>=761,`${w} ${s}: ${n}`)}
  assert.equal(r("bsShift('(max-width: 1100px)',500)"),'(max-width: 1600px)');assert.equal(r("bsShift('(min-width: 761px) and (max-width: 1100px)',500)"),'(min-width: 761px) and (max-width: 1600px)');
  assert.equal(r("bsShift('(max-width: 760px)',500)"),'(max-width: 760px)');assert.equal(r("bsShift('(min-width:1180px)',10)"),'(min-width: 1190px)');ok.push('widths');
}
async function file(){
  const p=build(),{env,doc}=p;await p.start();env.view('projects');
  await env.openFileDialog(p.file('plan.md'));await settle();assert(p.d('file-dialog').modal,'a pop-up as always');assert.match(env.location.hash,/^#file\/shop\/plan/);
  const put=p.button(p.d('file-dialog'),'Open this file beside');await put.click();await settle();
  assert(!p.d('file-dialog').open);assert.equal(p.d('beside').hidden,false);assert.equal(p.d('beside-name').textContent,'plan.md');assert.match(p.d('beside-body').textContent,/Plan/);
  assert(doc.body.classList.contains('bs-open'));assert.equal(doc.documentElement.style['--bs-w'],'672px');assert.equal(doc.activeElement.id,'beside-name');
  assert.equal(env.location.hash,'#projects','the address is the left half\'s');
  const m=doc.styleSheets[0].cssRules.slice(0,5).map(r=>r.media.mediaText);assert.deepEqual(m,['(max-width: 1772px)','(min-width: 761px) and (max-width: 1772px)','(max-width: 760px)','(max-width: 1179.9px)','(min-width: 900px)']);
  // another file opens at the left, and the pane stays in use
  await env.openFileDialog(p.file('src/app.py'));await settle();const d=p.d('file-dialog');
  assert(d.open&&!d.modal&&d.classList.contains('bs-left'));assert.equal(p.d('main').inert,true);assert.match(env.location.hash,/^#file\/shop\/src/);
  assert(p.key('Escape',p.d('beside-name')),'Escape in the pane closes the pane');await settle();
  assert(d.open&&d.modal&&!d.classList.contains('bs-left'),'the file at the left is a pop-up again');assert.equal(p.d('main').inert,false);assert.match(env.location.hash,/^#file\/shop\/src/,'nobody heard of a close');
  assert.equal(doc.styleSheets[0].cssRules[0].media.mediaText,'(max-width: 1100px)');assert.equal(p.d('beside').hidden,true);
  await p.run(`bsHold({kind:'file',file:${JSON.stringify(p.file('plan.md'))}})`);await settle();assert(d.classList.contains('bs-left'),'and goes back beside it');
  p.key('Escape',d);await settle();assert(!d.open,'Escape at the left closes what lies there');assert(p.b(),'and not the pane');assert.equal(p.d('main').inert,false);assert.equal(env.location.hash,'#projects');
  // the menu stays in use
  await env.openFileDialog(p.file('src/app.py'));await settle();const nav=p.d('board-tab');p.d('sidebar').dispatch(p.ev('click'));nav.dispatch(p.ev('click'));await settle();assert(!d.open);
  await env.openFileDialog(p.file('src/app.py'));d._typed=true;await settle();nav.dispatch(p.ev('click'));await settle();assert(d.open,'typed text holds it');assert.match(p.said.at(-1),/something you typed/);d._typed=false;p.run('bsClear()');await settle();
  // a link in the held file opens at the left
  const a=p.d('beside-body').querySelectorAll('button,a').find(x=>x.textContent==='code');assert(a,'the link is there');await a.click();await settle();assert.equal(p.d('file-title').textContent,'src/app.py');assert(d.classList.contains('bs-left'));
  // swap, twice
  await p.button(p.d('beside'),'Swap the two halves').click();await settle();assert.equal(p.d('beside-name').textContent,'app.py');assert.equal(p.d('file-title').textContent,'plan.md');assert(d.classList.contains('bs-left'));
  p.run('bsClear()');await settle();await p.button(p.d('beside'),'Swap the two halves').click();await settle();assert(!p.b());assert(d.modal,'with nothing at the left it goes there alone');
  assert.deepEqual(p.said.filter(x=>x[0]==='!'&&!/something you typed/.test(x)),[]);ok.push('files');
}
async function news(){
  const p=build(),{env}=p;await p.start();await p.run(`bsHold({kind:'file',file:${JSON.stringify(p.file('plan.md'))}})`);await settle();const line=()=>p.d('beside').querySelector('.bs-news');
  assert(line().hidden);p.hub.revision=5;p.hub.files['plan.md']=['h9','# Newer\n'];p.run('bs.seen=0');await p.run('bsLook()');assert.match(line().textContent,/Revision 5 changed it/);assert.match(p.d('beside-body').textContent,/Plan/,'it does not change while you read');
  await p.button(line(),'Show it').click();await settle();assert.match(p.d('beside-body').textContent,/Newer/);assert(line().hidden);
  delete p.hub.files['plan.md'];p.hub.revision=6;p.run('bs.seen=0');await p.run('bsLook()');assert.match(line().textContent,/deleted or moved/);
  const n=p.hub.calls.length;p.run('bs.seen=0');await p.run('bsLook()');assert.equal(p.hub.calls.length,n,'not asked again');
  await p.run("bsHold({kind:'file',file:{project_id:'shop',path:'nope.md'}}).catch(e=>notice(e.message,true))");await settle();assert(!p.b());assert.equal(p.d('beside').hidden,true);assert.match(p.said.at(-1),/nope.md is not in Shop/);ok.push('a newer version');
}
async function task(){
  const p=build(),{env,doc}=p;await p.start();env.view('home');
  await env.boardOpen('a');await settle();const d=p.d('board-task-dialog');assert(d.modal);assert.equal(env.location.hash,'#board/task/a');assert.doesNotMatch(d.textContent,/could not load/);
  await p.button(d,'Open beside').click();await settle();assert(d.open&&!d.modal&&d.classList.contains('tp-docked'));assert.equal(p.b().kind,'task');assert.equal(env.location.hash,'');
  assert(!d.querySelectorAll('button').some(b=>b.textContent==='Open beside'));
  env.view('projects');await settle();assert(d.open,'it stays while you walk around');assert.equal(p.d('main').inert||false,false);
  const box=p.d('board-reply-text');if(box){box.value='half a reply';box.dispatch(p.ev('input'))}
  await env.openFileDialog(p.file('plan.md'));await settle();const f=p.d('file-dialog');assert(f.classList.contains('bs-left'),'its file beside it');
  p.key('Escape',f);await settle();assert(!f.open&&d.open,'Escape at the left leaves the task');
  await env.boardOpen('b');await settle();assert.equal(p.b().id,'b');assert(d.classList.contains('tp-docked'));assert.equal(env.location.hash,'#projects');
  await env.boardOpen('a');await settle();if(box)assert.equal(p.d('board-reply-text').value,'half a reply');
  // it changes on the hub
  p.run('bs.seen=0');await p.run('bsLook()');p.hub.tasks.a.status='review';p.hub.tasks.a.result='Done it';doc.activeElement=doc.body;p.run('bs.seen=0');await p.run('bsLook()');await settle();assert.match(p.d('board-task-body').textContent,/Done it/);
  // swap with a file
  await env.openFileDialog(p.file('plan.md'));await settle();await p.run('bsSwap()');await settle();assert.equal(p.b().kind,'file');assert(d.open&&d.classList.contains('bs-left')&&!d.classList.contains('tp-docked'));
  await p.run('bsSwap()');await settle();assert.equal(p.b().kind,'task');assert(d.classList.contains('tp-docked')&&!d.classList.contains('bs-left'));assert(f.classList.contains('bs-left')&&f.open);
  // closed by its own button: the pane goes
  p.run('bsClear()');await settle();p.key('Escape',p.d('board-task-title'));await settle();assert(!d.open);assert(!p.b());assert.equal(p.d('beside').hidden,true);
  // a task that is gone
  await p.run("bsHold({kind:'task',id:'zz'}).catch(e=>notice(e.message,true))");await settle();assert(!p.b());
  // on the Board of a wide window the task docks by itself; a file put beside takes that place
  env.view('board');await env.boardOpen('a');await settle();assert(d.classList.contains('tp-docked'));await p.run(`bsHold({kind:'file',file:${JSON.stringify(p.file('plan.md'))}})`);await settle();
  assert(d.open&&d.classList.contains('bs-left')&&!d.classList.contains('tp-docked'));p.run('bsClose()');await settle();assert(d.open&&d.classList.contains('tp-docked'),'and docks again');ok.push('tasks');
}
async function conversation(){
  const p=build(),{env,doc}=p;await p.start();env.view('talk');await settle();env.talkOpen(T1);await settle();const main=doc.querySelector('.talk-main'),home=main.parentNode;assert.equal(env.location.hash,'#talk/'+T1);
  const box=main.querySelector('textarea');box.value='not sent';box.dispatch(p.ev('input'));
  await p.button(main,'Open this conversation beside').click();await settle();assert.equal(main.parentNode.id,'beside-body');assert(home.classList.contains('talk-away'));assert.equal(env.location.hash,'#talk');assert.equal(main.querySelector('textarea').value,'not sent');
  env.view('projects');await settle();assert.equal(env.location.hash,'#projects');env.talkOpen(T2);await settle();assert.equal(env.currentView,'projects','it opens in the pane');assert.match(main.textContent,/Talk 2/);
  env.talkOpen(T1);await settle();assert.equal(box.value,'not sent');
  await env.openFileDialog(p.file('plan.md'));await settle();assert(p.d('file-dialog').classList.contains('bs-left'),'a chat next to its file');
  await p.run('bsSwap()');await settle();assert.equal(p.b().kind,'file');assert.equal(env.currentView,'talk');assert.equal(main.parentNode,home);assert.equal(box.value,'not sent');assert.equal(env.location.hash,'#talk/'+T1);
  await p.run('bsSwap()');await settle();assert.equal(p.b().kind,'talk');assert.equal(box.value,'not sent');
  p.run('bsClear()');await settle();env.view('projects');await settle();await p.button(main,'Close').click();await settle();assert(!p.b(),'closed: the pane goes');assert.equal(env.currentView,'projects');assert.equal(main.parentNode,home);ok.push('conversations');
}
async function review(){   // faults a second reader found
  let p=build(),{env,doc}=p;await p.start();const hold=(kind,x)=>p.run(`bsHold(${JSON.stringify(kind==='file'?{kind,file:p.file(x)}:{kind,id:x})})`);
  // an editor taken out of the page while it is open leaves nothing inert
  await hold('file','plan.md');await settle();const make=()=>{const d=p.el('dialog');d.id='file-editor';d.addEventListener('cancel',()=>env.shut(d));doc.body.append(d);env.openDialog(d);return d};
  const one=make();assert(one.classList.contains('bs-left'));one.remove();const two=make();assert.equal(p.run('bsOver').length,1);env.shut(two);await settle();assert.equal(p.d('main').inert,false);
  // a question over the editor stays on top when the room goes
  const three=make(),ask=p.el('dialog');ask.className='ask-dialog';doc.body.append(ask);ask.showModal();await p.wide(1000);assert(!three.modal&&three.open,'it waits');ask.close();await settle();await new Promise(r=>setTimeout(r,5));assert(three.modal&&!three.classList.contains('bs-left'));three.close();await settle();assert.equal(p.d('main').inert,false);await p.wide(1600);
  // Back over a conversation that is beside
  p=build();({env,doc}=p);await p.start();env.view('projects');await settle();env.view('talk');await settle();env.talkOpen(T1);await settle();await hold('talk',T1);await settle();assert.equal(env.location.hash,'#talk');
  const n=env.history.state.i;env.history.go(-1);await settle(60);assert.equal(env.history.state.i,n-1,'Back is not taken back');assert.equal(p.b().id,T1);env.history.go(-1);await settle(60);assert.equal(env.history.state.i,n-2);
  // another conversation in the pane is the one that is kept
  env.talkOpen(T2);await settle();assert.equal(p.b().id,T2);assert.match(env.sessionStorage.getItem('aihub.beside.last'),new RegExp(T2));
  // closed before the hub answered: the task does not open later
  let let_=null;const ask_=env.api;env.api=(op,a)=>op==='board_task_get'?new Promise(y=>{let_=()=>y(ask_(op,a))}):ask_(op,a);const on=hold('task','a');await settle();p.run('bsClose()');let_();await on;await settle();assert(!(p.d('board-task-dialog')||{}).open);env.api=ask_;
  // a task that comes back by itself leaves the focus; the address wins over it
  const box=p.d('search');env.view('projects');box.focus();await p.run("bsHold({kind:'task',id:'a'},{focus:false})");await settle();assert(p.d('board-task-dialog').open);assert.equal(doc.activeElement,box);
  assert(p.d('board-task-dialog').classList.contains('bs-held'));assert.equal(doc.querySelector('dialog[open]:not(.bs-held)'),null,'the keys of the page work beside it');
  // its list of tools has no draft: too narrow, it is a pop-up
  p.run('boardToolsOpen=true');await p.wide(1000);const d=p.d('board-task-dialog');assert(d.open&&d.modal&&!d.classList.contains('bs-held'));assert(!p.b());
  const session=new Map([['aihub.beside.last',JSON.stringify({who:'me',at:'/',kind:'task',id:'a'})]]),q=build({session,hash:'#board/task/b'});await q.start();await q.run('bsBack()');await settle();assert(!q.b());assert.equal(q.d('board-task-title').textContent,'Task b');ok.push('second reader');
}
async function room(){
  const session=new Map(),p=build({session}),{env}=p;await p.start();env.view('talk');await settle();env.talkOpen(T1);await settle();const box=p.doc.querySelector('.talk-main').querySelector('textarea');box.value='words';box.dispatch(p.ev('input'));
  await p.run(`bsHold({kind:'talk',id:'${T1}'})`);await settle();await p.wide(1000);assert.equal(p.d('beside').hidden,true);assert.equal(p.doc.querySelector('.talk-main').parentNode.className.includes('talk-away'),false);assert.equal(box.value,'words');
  await p.wide(1500);assert.equal(p.b().kind,'talk');assert.equal(p.d('beside').hidden,false);
  assert.equal(await p.run(`(innerWidth=900,bsHold({kind:'task',id:'a'}))`),false);p.env.innerWidth=1500;
  // the line between, by keyboard; kept in this browser
  const bar=p.d('beside-bar'),was=p.run('bsPx');p.key('ArrowLeft',bar);assert(p.run('bsPx')>was);const now=p.run('bsPx');p.key('End',bar);assert.equal(p.run('bsPx'),380);p.key('ArrowRight',bar);assert.equal(p.run('bsPx'),380);p.key('Home',bar);assert.equal(p.run('bsPx'),739);assert(now<739);assert.equal(bar.getAttribute('aria-valuenow'),'51');
  bar.dispatch(p.ev('dblclick'));assert.equal(p.run('bsPx'),630);
  // a reload of this tab
  const q=build({session});await q.start();await q.run('bsBack()');await settle();assert.equal(q.b().kind,'talk');assert.equal(q.b().id,T1);assert.notEqual(q.doc.activeElement.id,'beside-name','the focus stays where it is');
  const x=build({session});x.env.prefAccount=()=>'other';await x.start();await x.run('bsBack()');await settle();assert(!x.b(),'not for the next person');
  q.run('bsClose()');const z=build({session});await z.start();await z.run('bsBack()');assert(!z.b());ok.push('room and reload');
}
(async()=>{for(const f of [pure,file,news,task,conversation,review,room])await f();console.log('beside: ok ('+ok.join(', ')+')');process.exit(0)})().catch(e=>{console.error(e);process.exit(1)});
