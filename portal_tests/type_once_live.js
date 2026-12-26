// node portal_tests/type_once_live.js <hub address> <json> (hub_tests/my_words_cases.py runs it against its own local hub)
// Hub 1.305.0: static/js/drafts.js, my-words.js and use-again.js with the real board.js, board-edit.js, task-panel.js, polish.js, routines.js, review-surface.js and prompt-handoffs.js, asking that hub over /api/rpc as the page does. A reload is
// a second page that shares the first one's storage.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8');
const cut=(s,from,to)=>{const i=s.indexOf(from);assert(i>=0,from);return s.slice(i,s.indexOf(to,i))};
class Reader{readAsDataURL(f){f.arrayBuffer().then(b=>{this.result='data:;base64,'+Buffer.from(b).toString('base64');this.onload()})}}
let busy=0;
const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
async function load(local){
  const p=env([],{now:Date.now(),pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button','connections-view':'section','checkpoint-form':'form'}});if(local)p.env.localStorage=local;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  Object.assign(p.env,{crypto:globalThis.crypto,File,FileReader:Reader,Object,Array,Intl,FormData:undefined,Event:class{constructor(type,o={}){this.type=type;Object.assign(this,o)}}});
  p.run('innerWidth=390;innerHeight=800;history={state:null,replaceState(){},pushState(){}};window.__AIHUB_BUNDLED=true;said=[];notice=(t,e,o)=>{toasts.push(t);said.push(o||null)};askForm=async o=>{asked.push(o);return answer(o)};routeWrite=()=>{};fmtMoney=x=>"$"+x;anim=()=>null;portalWhoData=null;portalWho=async()=>portalWhoData={hub_account:true}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);n.cloneNode=()=>{const c=p.document.createElement(t);c.textContent=n.textContent;c.value=n.value;c.label=n.label;c.append(...n.children.filter(x=>x.cloneNode).map(x=>x.cloneNode()));return c};if(!('parentElement' in n))Object.defineProperty(n,'parentElement',{get(){return n.parentNode}});
    if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children.flatMap(c=>c.tag==='optgroup'?c.children:[c])}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});Object.defineProperty(n,'selectedIndex',{get(){return Math.max(0,n.options.findIndex(o=>o.value===n.value))}});
      Object.defineProperty(n,'value',{get(){const all=n.options,o=all.includes(n._pick)?n._pick:all.find(o=>o.selected)||all[0];return o?o.value:''},set(v){n._pick=n.options.find(o=>o.value===String(v))}})}
    if(t==='textarea'||t==='input'){let v='';Object.defineProperty(n,'value',{get(){return v},set(s){v=String(s??'');n.selectionStart=n.selectionEnd=v.length}});n.value='';n.setSelectionRange=(a,b)=>{n.selectionStart=a;n.selectionEnd=b};n.maxLength=-1;n.type=t==='input'?'text':'textarea'}
    const send=n.dispatchEvent;n.dispatchEvent=e=>{send(e);if(e.bubbles)p.fire(p.document,e.type,{...e,target:n})};n.reset=()=>{for(const x of p.walk(n))if(['input','textarea'].includes(x.tag))x.value=''};return n};
  p.env.hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run(cut(read('views.js'),'function moreMenu(','/* ---- Status pills')+cut(read('views.js'),'function rowMore(','function pill('));
  for(const f of ['prefs','bring-in-read','prompt-blanks','drafts','my-words','use-again','request-files','board','board-views','board-edit','task-panel','routines','prompt-handoffs'])p.load('js/'+f+'.js');
  for(const id of ['summary','prompt','next-steps']){const t=p.document.createElement('textarea');t.id=id;p.nodes['checkpoint-form'].append(t)}
  p.load('js/polish.js');p.run('boardInsights=()=>{}');p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');p.env.projects.push(...await ask('list_projects'));
  p.tick=async()=>{for(let still=0;still<4;){await p.advance(60);await settle();await new Promise(r=>setTimeout(r,8));still=busy?0:still+1}};
  p.all=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' ');p.said=()=>p.run('toasts').join(' | ');
  p.press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+p.all(typeof root==='string'?p.nodes[root]:root).slice(0,900)+' '+p.said());if(b.type==='submit'||!b.onclick){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){},currentTarget:b});await p.tick()};
  p.type=(t,s)=>{for(const c of s){const a=t.selectionStart;t.value=t.value.slice(0,a)+c+t.value.slice(t.selectionEnd);t.setSelectionRange(a+1,a+1);p.fire(t,'input',{inputType:'insertText',type:'input'});p.fire(p.document,'input',{target:t,inputType:'insertText'})}};
  p.key=(t,key)=>p.fire(p.document,'keydown',{key,target:t,stopImmediatePropagation(){},stopPropagation(){}});
  await p.run('portalWho()');await p.run('boardRefresh()');await p.tick();return p;
}
(async()=>{
  const mine=await ask('my_words_save',{name_text:'Read '+at.t,words_text:'Read the start page first. '+at.t});
  let p=await load();p.run('boardAdd()');await p.tick();const d=()=>p.nodes['board-add-dialog'],boxes=()=>p.walk(d()).filter(n=>n.tag==='textarea'||n.tag==='input'&&n.type==='text'),proj=()=>p.walk(d()).filter(n=>n.tag==='select').find(s=>s.options[0].textContent==='No project'),title=()=>boxes()[0],detail=()=>boxes().find(b=>b.tag==='textarea');
  assert.match(p.all(d()),/In no project/);p.type(title(),at.words);p.type(detail(),'/re');await p.tick();p.key(detail(),'Enter');await p.tick();assert.equal(detail().value,'Read the start page first. '+at.t,'My words in the board\'s box');
  proj().value=at.project;proj().onchange();p.fire(proj(),'change');assert.match(p.all(d()),new RegExp('In.*'+at.project_name));p.env.fs=[new File([Buffer.from('hello')],'mock.txt')];p.walk(d()).find(n=>n.type==='file').files=p.env.fs;p.walk(d()).find(n=>n.type==='file').onchange();await p.tick();assert.match(p.all(d()),/mock\.txt/);
  // the page goes away
  p=await load(p.env.localStorage);p.run('boardAdd()');await p.tick();assert.equal(title().value,at.words);assert.match(p.all(d()),new RegExp('What you typed before is back, for '+at.project_name));assert.match(p.all(d()),/mock\.txt/);assert.equal(proj().value,at.project);
  await p.press(d(),'Add');let t=p.run('calls').filter(c=>c[0]==='board_task_add').at(-1)[1];assert.equal(t.project_id,at.project);assert.equal(t.files.length,1);assert(!d().open,p.said());
  p=await load(p.env.localStorage);p.run('boardAdd()');await p.tick();assert.equal(title().value,'','sent: gone');assert.equal(proj().value,at.project,'the project used last');p.run("shut($('board-add-dialog'))");
  // Start fresh is for good, files or not; a project that is gone does not become another one
  p.run('boardAdd()');await p.tick();p.type(title(),'Not wanted');await p.press(d(),'Cancel');p.run('boardAdd()');await p.tick();assert.equal(title().value,'Not wanted');await p.press(d(),'Start fresh');assert.equal(p.run('boardAddDraft'),null);assert.equal(p.run("wdDraftGet('add')"),null);
  p.run("boardAddDraft={title:'For a project that is gone',detail:'',project:'gone'};boardAdd()");await p.tick();assert.equal(proj().value,'');assert.match(p.all(d()),/Its project is not in the list now/);await p.press(d(),'Start fresh');await p.press(d(),'Cancel');
  // Edit task and the reply, through a reload
  const id=(await ask('board_list',{done:0})).items.find(x=>x.title===at.words).id,dlg=()=>p.nodes['board-task-dialog'];
  await p.run(`boardOpen('${id}')`);await p.tick();await p.press(dlg(),'Edit');const area=()=>p.walk(dlg()).find(n=>n.tag==='textarea');area().value='Changed detail';let form=area();while(!form.classList.contains('be-form'))form=form.parentNode;p.fire(form,'input');
  p=await load(p.env.localStorage);await p.run(`boardOpen('${id}')`);await p.tick();await p.press(dlg(),'Edit');assert.equal(area().value,'Changed detail');assert.match(p.all(dlg()),/What you typed before is back/);await p.press(dlg(),'Save changes');assert.equal((await ask('board_task_get',{id})).detail,'Changed detail',p.said());
  await p.run(`boardOpen('${id}')`);await p.tick();const reply=()=>p.nodes['board-reply-text'];assert(reply());reply().value='Use the blue one';p.fire(p.document,'input',{target:reply()});
  p=await load(p.env.localStorage);await p.run(`boardOpen('${id}')`);await p.tick();assert.equal(reply().value,'Use the blue one');assert.match(p.all(dlg()),/What you typed before is back/);await p.press(dlg(),/^(Send to the agent|Keep this for the agent|Send back with this|Send with the answer)$/);
  p=await load(p.env.localStorage);await p.run(`boardOpen('${id}')`);await p.tick();assert.equal(reply().value,'','sent: gone');
  // Use again
  await ask('board_task_set',{id,status:'cancelled'});await p.run(`boardOpen('${id}')`);await p.tick();await p.press(dlg(),'Use again');assert.equal(title().value,at.words);assert.equal(detail().value,'Changed detail');assert.match(p.all(d()),/mock\.txt/);assert.equal((await ask('board_list',{done:0})).items.filter(x=>x.title===at.words&&x.status!=='cancelled').length,0,'nothing is made yet');
  p.type(title(),' again');await p.press(d(),'Add');const two=(await ask('board_list',{done:0})).items.find(x=>x.title===at.words+' again');assert(two,p.said());const got=await ask('board_task_get',{id:two.id});assert.equal(got.files[0].name,'mock.txt');assert.equal(got.project,at.project);await ask('board_task_set',{id:two.id,status:'cancelled'});
  // a quick task: the form keeps its words, the row gives them back, and a routine can be made of it
  p.run("currentView='connections'");await p.run('promptRefresh(true)');await p.run('routinesRefresh(true)');await p.tick();const text=()=>p.nodes['prompt-text'];p.type(text(),'Count '+at.words);
  p=await load(p.env.localStorage);p.run("currentView='connections'");await p.run('promptRefresh(true)');await p.run('routinesRefresh(true)');await p.tick();assert.equal(text().value,'Count '+at.words);await p.press('prompt-form','Send task');assert.equal(text().value,'');
  const mineOf=async()=>(await ask('prompt_handoffs_list',{limit:200})).filter(x=>x.prompt==='Count '+at.words),[h]=await mineOf();await ask('prompt_handoff_cancel',{handoff_id:h.id});await p.run('promptRefresh(true)');await p.tick();p.env.H=(await mineOf())[0];const row=p.run('promptRow(H)');p.nodes['prompt-list'].append(row);await p.press(row,'Use again');assert.equal(text().value,'Count '+at.words);assert.equal((await mineOf()).length,1,'nothing goes out before Send');
  await p.press(row,'Keep as a saved prompt');assert(p.nodes['routine-new'].querySelector('form'),p.said());const rf=()=>p.nodes['routine-new'].querySelector('form'),rb=()=>p.walk(rf()).find(n=>n.classList.contains('routine-text'));assert.equal(rb().value,'Count '+at.words);
  p=await load(p.env.localStorage);p.run("currentView='connections'");await p.run('routinesRefresh(true)');await p.tick();p.nodes['routine-new'].open=true;p.nodes['routine-new'].ontoggle();await p.tick();assert.equal(rb().value,'Count '+at.words,'the routine form too');
  // a checkpoint's boxes, per project
  p.run("window.openProject=openProject=async id=>{current={id}}");p.run("polishDraftSwitch(null,'p1');current={id:'p1'}");p.nodes.summary.value='What changed';p.fire(p.document,'input',{target:p.nodes.summary});
  p=await load(p.env.localStorage);p.run("polishDraftSwitch(null,'p1')");assert.equal(p.nodes.summary.value,'What changed');assert.match(p.all(p.nodes['checkpoint-form']),/What you typed before is back/);p.run("polishDraftSwitch('p1','p2')");assert.equal(p.nodes.summary.value,'');assert(!/is back/.test(p.all(p.nodes['checkpoint-form'])));
  await ask('my_words_remove',{id:mine.id});console.log('type once live ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
