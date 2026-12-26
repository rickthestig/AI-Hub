// node portal_tests/quick_notes_live.js <hub address> <step> <json> (hub_tests/quick_notes_cases.py runs it against its own local hub)
// Hub 1.292.0: static/js/quick-notes.js with the real board.js, people-tasks.js and file-editor.js, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}'),read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8');
const cut=(s,from,to)=>{const i=s.indexOf(from);return s.slice(i,s.indexOf(to,i))};
class Reader{readAsDataURL(f){f.arrayBuffer().then(b=>{this.result='data:;base64,'+Buffer.from(b).toString('base64');this.onload()})}}
(async()=>{
  const own=step==='own',p=env([],{now:Date.now(),pre:`currentView='home'`,ids:own?{'me-notice':'div','me-signout':'button'}:{'board-view':'section','board-tab':'button'}});let busy=0;if(own)p.body.className='me-page';
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  Object.assign(p.env,{crypto:globalThis.crypto,File,FileReader:Reader,Object,Array});
  p.run('innerWidth=390;history={state:null,replaceState(){},pushState(){}};said=[];notice=(t,e,o)=>{toasts.push(t);said.push(o||null)};askForm=async o=>{asked.push(o);return answer(o)};askChoice=askForm;routeWrite=()=>{};fmtMoney=x=>"$"+x');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  const auth=at.cookie?{Cookie:at.cookie}:{Authorization:'Bearer web-secret'};
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',...auth},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  const tick=async()=>{for(let still=0;still<4;){await p.advance(60);await settle();await new Promise(r=>setTimeout(r,8));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  p.env.hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500)+said());if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  if(own)p.run("me={user:'u',name:'M'}");else for(const f of ['usage-cost','plans','cost-stop','board-edit','people-tasks'])p.load('js/'+f+'.js');
  p.run(cut(read('views.js'),'function moreMenu(','/* ---- Status pills')+cut(read('views.js'),'function rowMore(','function pill('));p.load('js/request-files.js');
  if(!own){p.load('js/board.js');p.load('js/board-views.js');p.run(cut(read('file-editor.js'),'const ED_ACCESS_MS','\n')+';'+cut(read('file-editor.js'),'const edAccessCache','const edLangNames'));p.run('boardInsights=()=>{};homeRefresh=async()=>{}')}
  p.load('js/quick-notes.js');
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');if(!own)p.env.projects.push(...await ask('list_projects'));
  p.run('qnOpen()');await tick();const box=p.nodes['qn-text'],rows=()=>p.nodes['qn-list'].children,keep=async t=>{box.value=t;p.fire(box,'input');p.run('qnState.ui.form').onsubmit({preventDefault(){}});await tick()};
  if(own){
    await keep(at.words);assert.match(flat(rows()[0]),new RegExp(at.words));assert.equal(rows().length,1,'only their own');await press(rows()[0],'Pin');assert.match(flat(rows()[0]),/Pinned/);
    await press(rows()[0],'Delete');assert.equal(rows().length,0);await press(p.nodes['qn-said'],'Undo');assert.equal(rows().length,1,said());console.log('own ok');process.exit(0);
  }
  // with a picture, into the board: the item has the words, the project and a copy of the picture; the note says so
  p.env.fs=[new File([Buffer.from(at.png,'base64')],'mock.png',{type:'image/png'})];p.run('qnState.box.add(fs)');await tick();p.nodes['qn-project'].value=at.project;await keep(at.words+'\nMore about it');assert.match(flat(rows()[0]),/mock\.png/,said());
  await press(rows()[0],'Give to an agent');let d=p.nodes['board-add-dialog'];assert(d.open,said());assert.match(flat(d),/mock\.png/);await press(d,'Add');assert.equal(rows().length,0,said()+flat(d));
  // to a person, which has no files: gone under Sorted
  await keep('Call '+at.words);await press(rows()[0],'Task for a person');d=p.nodes['ppl-give-dialog'];assert(d.open);await press(d,'Give task');assert.equal(rows().length,0,said());
  // into a file of the project, twice: made, then added to
  p.env.answer=async o=>({project:at.project,path:o.fields[1].value});
  for(const t of ['File one ','File two ']){await keep(t+at.words);await press(rows()[0],'Add to a project file');assert.equal(rows().length,0,said())}
  // refused by the hub: said, and the words stay
  box.value='x'.repeat(8100);p.run('qnState.ui.form').onsubmit({preventDefault(){}});await tick();assert.match(said(),/at most 8000 characters/);assert.equal(box.value.length,8100);
  console.log('portal ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
