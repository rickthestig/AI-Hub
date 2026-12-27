// The conversation page (hub 1.241.0, static/js/talk.js and request-files.js) on a stand-in page: node portal_tests/talk_test.js. Late answers go where
// they belong, a second press sends nothing twice, what you typed stays with its conversation, a message that is there is not drawn again, Stop,
// starting afresh, and files on their way. With AIHUB_TALK_HUB=http://127.0.0.1:port and AIHUB_TALK_COMPUTER (hub_tests/talk_cases.py) the same page talks to a real hub.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const ID=c=>'tk_'+c.repeat(16);
function make(){
  const p=env(['js/request-files.js','js/talk-sessions.js','js/talk.js'],{ids:{'talk-view':'section','talk-tab':'button'},pre:`
    var seen=[],routes=0,files={};MutationObserver=class{constructor(f){seen.push(f)}observe(){}disconnect(){}};
    var requestAnimationFrame=f=>f(),innerHeight=800,scrollY=0,scrollBy=()=>{},scrollTo=()=>{};
    var FileReader=class{readAsDataURL(f){this.result='data:'+f.type+';base64,'+f.b64;this.onload()}};
    {const make=document.createElement;document.createElement=t=>{const n=make(t);if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});return n}}
    function routeWrite(){routes++}function fmtDate(){return 'today'}`});
  p.document.documentElement.scrollHeight=0;
  p.show=async()=>{p.run("currentView='talk';seen.forEach(f=>f())");await settle()};
  p.hub=()=>p.run('held');p.sent=op=>[...p.run('calls')].filter(c=>c[0]===op).map(c=>JSON.parse(JSON.stringify(c[1])));
  p.box=()=>p.walk(p.nodes['talk-view']).find(n=>n.tag==='textarea');p.form=()=>p.walk(p.nodes['talk-view']).find(n=>n.tag==='form');
  p.type=t=>{const b=p.box();b.value=t;p.fire(b,'input')};
  p.submit=async()=>{p.fire(p.form(),'submit');await settle()};
  p.has=c=>p.walk(p.nodes['talk-view']).filter(n=>n.classList.contains(c));
  p.seenText=c=>p.has(c).map(n=>p.text(n)).join(' / ');
  return p;
}
const PLACES=[{id:'pc-1',name:'Desk',listens:true,takes:true,goes_on:true,agents:[{id:'claude',name:'Claude Code'},{id:'codex',name:'Codex'}]},{id:'pc-2',name:'Laptop',listens:false,takes:true,goes_on:false,agents:[]}];
const turn=(n,said,over={})=>({handoff:'h'+n,n,how:n===1?'new':'resume',quoted:0,said,status:'answered',reply:'Answer '+n,reply_length:8,at:1766300000+n,finished:1766300100+n,taken_by:'Desk',files:[],doing:'',...over});
const talk=(id,turns,over={})=>({id,title:'Talk '+id.slice(3,4),agent:'claude',target:'pc-1',computer:'Desk',archived:false,busy:turns.some(t=>['pending','claimed'].includes(t.status)),cannot:'',turns,more:false,older_gone:false,stamp:turns.map(t=>t.status+t.doing).join(),...over});
const row=(id,over={})=>({id,title:'Talk '+id.slice(3,4),agent:'claude',computer:'Desk',updated:1766300000,state:'answered',new:false,text:'Answer',...over});
const base=(rows,talks)=>(op,a)=>op==='talk_places'?PLACES:op==='talks_list'?{rows,more:false}:op==='talk_get'&&talks[a.id]?(a.stamp===talks[a.id].stamp?{same:true}:JSON.parse(JSON.stringify(talks[a.id]))):undefined;

async function lateAnswers(){
  const p=make(),A=ID('a'),B=ID('b');p.env.auto=(op,a)=>base([row(A),row(B)],{})(op,a);
  await p.show();
  p.run(`talkOpen('${A}')`);await settle();p.run(`talkOpen('${B}')`);await settle();
  const [a,b]=p.hub().talk_get;assert.equal(a.a.id,A);assert.equal(b.a.id,B);
  b.y(talk(B,[turn(1,'In B')]));await settle();assert.match(p.seenText('talk-me'),/In B/);
  a.y(talk(A,[turn(1,'In A')]));await settle();assert.doesNotMatch(p.seenText('talk-me'),/In A/,'an answer for another conversation is not drawn here');
  assert.equal(p.run('talkHash()'),'#talk/'+B);
}
async function draftsAndSending(){
  const p=make(),A=ID('a'),B=ID('b'),talks={[A]:talk(A,[turn(1,'In A')]),[B]:talk(B,[turn(1,'In B')])};p.env.auto=base([row(A),row(B)],talks);
  await p.show();p.run(`talkOpen('${A}')`);await settle();
  p.type('half a thought');p.run(`talkOpen('${B}')`);await settle();assert.equal(p.box().value,'');p.type('for B');
  p.run(`talkOpen('${A}')`);await settle();assert.equal(p.box().value,'half a thought');
  assert.equal(JSON.parse(p.local.getItem('aihub.talk.drafts|/|hub-account'))[B].t,'for B');
  const first=p.has('talk-turn')[0];
  await p.submit();await p.submit();assert.deepEqual(p.sent('talk_send'),[{message:'half a thought',id:A}],'one press, one message');
  assert.match(p.seenText('talk-tell'),/on its way/);
  p.type('half a thought and more');   // typed on while it was on its way
  talks[A]=talk(A,[turn(1,'In A'),turn(2,'half a thought',{status:'claimed',reply:'',reply_length:0,doing:'reading notes'})]);
  p.hub().talk_send[0].y({id:A,handoff:'h2',how:'resume',quoted:0});await settle();
  assert.equal(p.box().value,'and more','what was typed meanwhile stays');assert.equal(p.has('talk-turn')[0].dataset.h,'h1');
  assert.match(p.seenText('talk-now'),/Claude Code is working on Desk/);assert.match(p.seenText('talk-doing'),/reading notes/);
  await p.submit();assert.equal(p.sent('talk_send').length,1,'not while the agent works');assert.match(p.seenText('talk-tell'),/still has your last message/);
  const kept=p.has('talk-turn')[0];
  talks[A]=talk(A,[turn(1,'In A'),turn(2,'half a thought')]);await p.advance(3000);await settle();
  assert.match(p.seenText('talk-it'),/Answer 2/);assert.equal(p.has('talk-turn')[0],kept,'a message that is there is not drawn again');assert.equal(p.box().value,'and more');
  assert.equal(p.has('talk-now').length,0);void first;
}
async function stopAndErrors(){
  const p=make(),A=ID('a'),talks={[A]:talk(A,[turn(1,'Long',{status:'claimed',reply:'',reply_length:0})])};p.env.auto=base([row(A)],talks);
  await p.show();p.run(`talkOpen('${A}')`);await settle();
  const b=p.button('talk-view','Stop');b.click();await settle();assert.deepEqual(p.sent('talk_stop'),[{id:A}]);
  talks[A]=talk(A,[turn(1,'Long',{status:'cancelled',reply:'',reply_length:0,why:'Stopped'})]);p.hub().talk_stop[0].y({stopped:true,note:''});await settle();
  assert.match(p.seenText('talk-it'),/Stopped/);assert(p.button('talk-view','Send it again'));
  p.type('another');await p.submit();p.hub().talk_send[0].n(Error('The hub does not answer'));await settle();
  assert.match(p.seenText('talk-tell'),/does not answer/);assert.equal(p.box().value,'another','nothing typed is lost');
}
async function afresh(){
  const p=make(),A=ID('a'),talks={[A]:talk(A,[turn(1,'Remember 7')],{cannot:'The AI Hub client on Desk is older.'})};p.env.auto=base([row(A)],talks);
  await p.show();p.run(`talkOpen('${A}')`);await settle();
  assert.match(p.seenText('talk-stuck'),/cannot go on where it was\. The AI Hub client on Desk is older/);assert(p.button('talk-view','Start afresh'));assert.equal(p.has('talk-pick')[0].hidden,false);
  p.type('Which number?');await p.submit();
  assert.deepEqual(p.sent('talk_send'),[{message:'Which number?',id:A,fresh:true,to:'pc-1',agent:'claude'}]);
}
async function againWithItsFiles(){
  const p=make(),A=ID('a'),files=[{id:'af_9',name:'plan.txt',size:3,mime:''}],talks={[A]:talk(A,[turn(1,'Read the plan',{status:'cancelled',reply:'',reply_length:0,why:'Stopped',files})])};p.env.auto=base([row(A)],talks);
  await p.show();p.run(`talkOpen('${A}')`);await settle();
  p.button('talk-view','Send it again').click();await settle();assert.deepEqual(p.sent('talk_send'),[{message:'Read the plan',id:A,again:'h1'}],'its files go along');
  p.hub().talk_send[0].n(Error('The hub does not answer'));await settle();
  assert.match(p.seenText('talk-goes'),/With the files of that message: plan\.txt/);await p.submit();assert.equal(p.sent('talk_send')[1].again,'h1','also when it is sent by hand after that');
  p.hub().talk_send[1].n(Error('Not now'));await settle();p.button('talk-view','Leave them out').click();await settle();assert.equal(p.has('talk-goes')[0].hidden,true);
  await p.submit();assert.equal('again' in p.sent('talk_send')[2],false);
  p.hub().talk_send[2].y({id:A,handoff:'h2',how:'resume',quoted:0});await settle();
}
async function sentAfterYouLeft(){
  const p=make(),A=ID('d'),talks={[A]:talk(A,[turn(1,'Hello')])};p.env.auto=base([row(A)],talks);
  await p.show();p.type('Hello');await p.submit();p.run("view('board')");
  p.hub().talk_send[0].y({id:A,handoff:'h1',how:'new'});await settle();
  assert.equal(p.run('currentView'),'board','an answer that comes after you left does not pull you back');
  await p.show();assert.match(p.seenText('talk-me'),/Hello/,'and it is open when you come back');assert.equal(p.run('talkHash()'),'#talk/'+A);assert.equal(p.box().value,'');
  p.type('More');await p.submit();p.run("view('board')");p.hub().talk_send[1].n(Error('Refused'));await settle();assert.match(p.run('toasts').join(),/not sent: Refused/i,'a refusal is said where you are');
}
async function goesOnAgain(){
  const p=make(),A=ID('a'),talks={[A]:talk(A,[turn(1,'Hi')])};p.env.auto=base([row(A)],talks);
  await p.show();p.run(`talkOpen('${A}')`);await settle();p.type('And?');await p.submit();
  p.hub().talk_send[0].y({id:A,cannot:'Desk needs an update.'});await settle();assert.match(p.seenText('talk-stuck'),/Desk needs an update/);assert(p.button('talk-view','Start afresh'));
  await p.advance(16000);await settle();assert.equal(p.has('talk-stuck')[0].hidden,true,'the hub says that it can go on again');assert(p.button('talk-view','Send'));assert.equal(p.box().value,'And?');
  await p.submit();assert.deepEqual(p.sent('talk_send')[1],{message:'And?',id:A});
}
async function eachAccountItsOwn(){
  const seen=async(p,w)=>{p.env.auto=base([],{});p.run(`portalWho=async()=>(${JSON.stringify(w)})`);await p.show();await settle()};
  const a=make();await seen(a,{user:'u1',name:'Ann'});a.type('for my eyes');
  const text=a.local.getItem('aihub.talk.drafts|/|u1');assert.match(text,/for my eyes/);
  const again=w=>{const p=make();p.local.setItem('aihub.talk.drafts|/|u1',text);return seen(p,w).then(()=>p)};
  assert.equal((await again({user:'u2',name:'Bob'})).box().value,'','another person in the same browser');
  assert.equal((await again({user:'u1',name:'Ann'})).box().value,'for my eyes');
  const none=make();await seen(none,null);none.type('nobody known');assert.equal(none.local.getItem('aihub.talk.drafts|/|'),null,'kept nowhere until the hub said whose it is');assert.equal(none.box().value,'nobody known');
}
async function startAndFiles(){
  const p=make(),A=ID('c'),talks={};p.env.auto=(op,a)=>base([],talks)(op,a);
  await p.show();assert.equal(p.has('talk')[0].dataset.none,'1');assert.match(p.seenText('talk-start'),/Write to an agent/);
  await p.submit();assert.match(p.seenText('talk-tell'),/Write a message first/);assert.equal(p.sent('talk_send').length,0);
  const file=(name,type,size)=>({name,type,size,b64:'QUJD'});p.env.list=[file('photo.png','image/png',3),file('big.zip','application/zip',11*1048576)];
  p.fire(p.has('talk-main')[0],'drop',{dataTransfer:{types:['Files'],files:p.env.list}});await settle();
  assert.deepEqual(p.sent('talk_file_put'),[{name:'photo.png',data:'QUJD'}]);
  p.type('Look at this');await p.submit();assert.match(p.seenText('talk-tell'),/still being added/);assert.equal(p.sent('talk_send').length,0);
  p.hub().talk_file_put[0].y({id:'af_1',name:'photo.png',size:3,mime:'image/png',warnings:[]});await settle();
  assert.match(p.seenText('rf-item'),/photo\.png/);assert.match(p.seenText('rf-item'),/big\.zip.*Not added: it is 11\.0 MB/);
  await p.submit();const [s]=p.sent('talk_send');assert.deepEqual(s,{message:'Look at this',files:['af_1'],to:'pc-1',agent:''});
  talks[A]=talk(A,[turn(1,'Look at this',{status:'pending',reply:'',files:[{id:'af_1',name:'photo.png',size:3,mime:''}]})]);
  p.hub().talk_send[0].y({id:A,handoff:'h1',how:'new'});await settle();
  assert.equal(p.run('talkHash()'),'#talk/'+A);assert.match(p.seenText('rf-shown'),/photo\.png/);assert.equal(p.box().value,'');assert.match(p.seenText('talk-now'),/Waiting for Desk to take it/);
  p.fire(p.box(),'paste',{clipboardData:{files:[file('image.png','image/png',3)],getData:()=>'some words'}});await settle();assert.equal(p.sent('talk_file_put').length,1,'a paste with words stays words');
}
// The real hub: the same page, its calls over HTTP. A stand-in computer (the test's receiver) answers.
async function realHub(url){
  const p=make(),wait=ms=>new Promise(y=>setTimeout(y,ms));
  p.env.api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args})}),b=await r.json();if(!r.ok)throw Error(b.error);return b};
  const until=async(what,ok)=>{for(let i=0;i<600;i++){if(ok())return;await p.advance(3000);await wait(100)}throw Error('waited too long for '+what+': '+p.seenText('talk-main')+' '+JSON.stringify(p.run('toasts')))};
  await p.show();const want=process.env.AIHUB_TALK_COMPUTER,select=p.walk(p.nodes['talk-view']).filter(n=>n.tag==='select');
  await until('the computer',()=>select[0].children.some(o=>o.value===want&&!/not listening/.test(o.textContent)));
  select[0].value=want;p.fire(select[0],'change');await until('its agents',()=>select[1].children.some(o=>o.value==='claude'));select[1].value='claude';p.fire(select[1],'change');
  const png=Buffer.from('note for the agent').toString('base64');
  p.fire(p.has('talk-main')[0],'drop',{dataTransfer:{types:['Files'],files:[{name:'note.txt',type:'text/plain',size:18,b64:png}]}});await until('the file',()=>p.has('rf-ready').length===1);
  p.type('Remember the number 7');p.fire(p.form(),'submit');
  await until('the first answer',()=>p.has('talk-foot').length===1);
  const one=p.seenText('talk-it');p.type('Which number?');p.fire(p.form(),'submit');
  await until('the second answer',()=>p.has('talk-foot').length===2);
  console.log(JSON.stringify({hash:p.run('talkHash()'),one,all:p.seenText('talk-it'),files:p.seenText('rf-shown'),box:p.box().value}));
  process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_TALK_HUB)return realHub(process.env.AIHUB_TALK_HUB);
  for(const f of [lateAnswers,draftsAndSending,stopAndErrors,afresh,againWithItsFiles,sentAfterYouLeft,goesOnAgain,eachAccountItsOwn,startAndFiles])await f();
  console.log('talk.js: ok');
})().catch(e=>{console.error(e);process.exit(1)});
