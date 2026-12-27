// Ask the hub (hub 1.252.0, static/js/hub-answers.js beside talk.js) on a stand-in page: node portal_tests/hub_answers_test.js. Sources at once and no
// model without a press, late answers only where they belong, numbers that open their source, a sentence without one marked, what the rules leave out said
// before anything is sent, nobody's choice under the hand, Jump to and Search everything, the address, a person's own page.
// With AIHUB_ASK_HUB=http://127.0.0.1:port (hub_tests/answers_cases.py) the same page talks to a real hub.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const ID=c=>'aq_'+c.repeat(16);
function make({me=false}={}){
  const host=me?'me-talk':'talk-view';
  const p=env(['js/request-files.js','js/talk-sessions.js','js/talk.js','js/search-all.js','js/hub-answers.js'],{ids:me?{'me-talk-panel':'section','me-talk':'div'}:{'talk-view':'section','talk-tab':'button',search:'input','memory-form':'form','memory-new-name':'input','memory-new-body':'textarea','memory-new-scope':'select'},pre:`
    var seen=[],routes=[],opened=[];MutationObserver=class{constructor(f){seen.push(f)}observe(){}disconnect(){}};
    var requestAnimationFrame=f=>f(),innerHeight=800,scrollY=0,scrollBy=()=>{},scrollTo=()=>{};
    {const make=document.createElement;document.createElement=t=>{const n=make(t);if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});n.scrollIntoView=()=>{};return n}}
    function routeWrite(){routes.push(talkHash())}function fmtDate(){return 'today'}
    ${me?"var me={name:'Sam'};":''}`});
  p.document.documentElement.scrollHeight=0;p.host=p.nodes[host];
  p.show=async()=>{p.run("currentView='talk';seen.forEach(f=>f())");await settle()};
  p.sent=op=>[...p.run('calls')].filter(c=>c[0]===op).map(c=>JSON.parse(JSON.stringify(c[1])));p.hub=()=>p.run('held');
  p.has=c=>p.walk(p.host).filter(n=>n.classList.contains(c));p.see=c=>p.has(c).map(n=>p.text(n)).join(' / ');
  p.press=l=>{const b=p.button(p.has('askhub')[0]||p.host,l);assert(b,'no button '+l);b.click();return b};
  p.box=()=>p.walk(p.has('askhub')[0]).find(n=>n.tag==='textarea');
  p.type=t=>{const b=p.box();b.value=t;p.fire(b,'input')};p.submit=async()=>{p.fire(p.has('askhub-form')[0],'submit');await settle()};
  return p;
}
const src=(n,over={})=>({n,kind:'memory',kind_name:'Memory',ref:'M'+n,project:'p1',project_name:'Shop',revision:0,title:'Note '+n,text:'We wait with the deploy until Monday',hits:['deploy'],at:1766300000,gone:false,hidden:false,changed:false,...over});
const turn=(id,over={})=>({id,question:'Why wait?',project:'',project_name:'',created:1766300000,sources:[src(1),src(2)],fixed:null,writer:null,left:0,state:'',why:'',parts:[],text:'',removed:false,...over});
const W=[{id:'pc|ollama|small',computer:'pc',agent:'ollama',model:'small',local:true,label:'small on desk (stays on that computer)',left_out:0},{id:'pc|claude|',computer:'pc',agent:'claude',model:'',local:false,label:'Claude Code on desk (uses your plan)',left_out:1}];
const thread=(t,turns,over={})=>({thread:t,id:turns[turns.length-1].id,turns,busy:['waiting','working'].includes(turns[turns.length-1].state),writers:W,stamp:JSON.stringify(turns),...over});
const base=(rows=[],threads={})=>(op,a)=>{op=op.replace(/^me_/,'');return op==='talk_places'?[]:op==='talks_list'?{rows:[],more:false}:op==='asks_list'?{rows,more:false}:op==='list_projects'?[{id:'p1',name:'Shop',updated:2},{id:'p2',name:'Site',updated:3},{id:'p3',name:'Old',archived:true,updated:9}]:op==='ask_get'&&threads[a.id]?(a.stamp===threads[a.id].stamp?{same:true}:JSON.parse(JSON.stringify(threads[a.id]))):undefined};
const wrote={state:'answered',writer:{label:W[0].label,name:'desk',agent:'Ollama',model:'small',local:true},text:'Because of Monday. Probably. The rest.',parts:[{item:false,says:[{text:'Because of Monday.',n:[1,2],plain:false},{text:'Probably.',n:[],plain:true}]},{item:true,says:[{text:'The rest.',n:[2],plain:false}]}]};

async function sourcesThenAnswer(){
  const p=make(),A=ID('a'),threads={};p.env.auto=base([],threads);await p.show();
  assert.equal(p.has('askhub').length,0,'Talk itself shows first');p.button(p.host,'Ask the hub').click();await settle();
  assert.equal(p.host.dataset.ask,'1');assert.equal(p.run('talkHash()'),'#talk/ask-hub');assert.match(p.see('askhub-examples'),/What is left to do in Site\?/);assert.doesNotMatch(p.see('askhub-examples'),/Old/,'no archived project');
  await p.submit();assert.match(p.see('askhub-tell'),/Write a question first/);assert.equal(p.sent('ask_sources').length,0);
  p.type('Why wait?');await p.submit();await p.submit();assert.deepEqual(p.sent('ask_sources'),[{question:'Why wait?',project_id:''}],'one press, one question');
  p.hub().ask_sources[0].y(threads[A]=thread(A,[turn(A)]));await settle();
  assert.equal(p.run('talkHash()'),'#talk/'+A);assert.match(p.see('askhub-found'),/What the hub found: 2 sources/);assert.match(p.see('askhub-source'),/Note 1.*Memory · Shop/);assert(p.has('hl').length,'the word that matches is marked');
  assert.equal(p.sent('ask_write').length,0,'nothing is written without a press');assert.equal(p.box().value,'');
  const sel=p.walk(p.has('askhub-write')[0]).find(n=>n.tag==='select');assert.equal(sel.value,W[0].id);assert.match(p.see('askhub-who'),/stay on that computer/);
  sel.value=W[1].id;p.fire(sel,'change');assert.match(p.see('askhub-who'),/Leaves out 1 of 2 sources: the rules of its project keep it from this writer\. Your question and the sources go to that agent's model/);
  sel.value=W[0].id;p.fire(sel,'change');const kept=p.has('askhub-found')[0];
  p.press('Write an answer');await settle();assert.deepEqual(p.sent('ask_write'),[{id:A,writer:{computer:'pc',agent:'ollama',model:'small'}}]);
  const B=ID('b');threads[A]=thread(A,[turn(B,{state:'waiting',writer:wrote.writer})],{writers:[]});p.hub().ask_write[0].y(threads[A]);await settle();
  assert.match(p.see('askhub-state'),/Waiting for desk to take it/);assert.equal(p.has('askhub-write').length,0);assert.equal(p.has('askhub-found')[0],kept,'the sources stay where they are');
  threads[A]=thread(A,[turn(B,{state:'working',writer:wrote.writer})],{writers:[]});await p.advance(3000);await settle();assert.match(p.see('askhub-state'),/small on desk is writing the answer/);
  threads[A]=thread(A,[turn(B,wrote)]);await p.advance(3000);await settle();
  assert.match(p.see('askhub-answer'),/Because of Monday\./);assert.equal(p.has('askhub-mark').length,1);assert.match(p.see('is-plain'),/Probably\..*not from a source/);assert.match(p.see('askhub-answer'),/Written by small on desk, which stays on that computer/);
  const ref=p.has('askhub-ref')[1];assert.equal(ref.textContent,'2');assert.equal(ref.attrs['aria-label'],'Source 2: Note 2');ref.onfocus();assert(p.has('askhub-sources')[0].children[1].classList.contains('is-lit'));ref.onblur();
  ref.click();await settle();p.hub().ask_source[0].y({n:2,kind:'memory',kind_name:'Memory',ref:'M2',project:'p1',project_name:'Shop',title:'Note 2',revision:0,at:1766300000,hits:['deploy'],text:'<b>whole</b> deploy',cut:false,changed:true,older:false,gone:false,hidden:false});await settle();
  const d=p.walk(p.html).find(n=>n.classList.contains('askhub-sheet'));assert(d.open);assert.match(p.text(d),/Source 2: Note 2.*It changed since the question was asked.*<b>whole<\/b> deploy/,'as text');assert(p.button(d,'Open where it lives'));
  assert.equal(p.local.getItem('aihub.ask.writer|/|hub-account'),W[0].id,'the choice is remembered');
}
async function lateAndOther(){
  const p=make(),A=ID('a'),B=ID('b'),threads={};p.env.auto=(op,a)=>op==='ask_get'?undefined:base([{id:A,thread:A,title:'In A',count:1,at:1,state:''},{id:B,thread:B,title:'In B',count:2,at:1,state:'answered'}],threads)(op,a);
  await p.show();p.run(`talkShow('${A}')`);await settle();p.run(`talkShow('${B}')`);await settle();const [a,b]=p.hub().ask_get;
  b.y(thread(B,[turn(B,{question:'Q of B'})]));await settle();a.y(thread(A,[turn(A,{question:'Q of A'})]));await settle();
  assert.match(p.see('askhub-question'),/Q of B/);assert.doesNotMatch(p.see('askhub-question'),/Q of A/,'an answer for another question is not drawn here');
  // Write pressed while an older look is on its way: that look says nothing any more
  await p.advance(16000);await settle();const old=p.hub().ask_get[2];assert.equal(old.a.id,B);
  p.press('Write an answer');await settle();p.hub().ask_write[0].y(thread(B,[turn(ID('c'),{question:'Q of B',state:'waiting',writer:wrote.writer})],{writers:[]}));await settle();
  old.y(thread(B,[turn(B,{question:'Q of B',state:'answered',text:'Old words.',parts:[{item:false,says:[{text:'Old words.',n:[],plain:true}]}]})]));await settle();
  assert.match(p.see('askhub-state'),/Waiting for desk/);assert.doesNotMatch(p.see('askhub-answer'),/Old words/);
  // a question asked, and you went elsewhere before it came back
  p.press(/All questions/);await settle();p.type('Slow one');await p.submit();p.run('talkOpen("tk_'+'a'.repeat(16)+'")');await settle();
  p.hub().ask_sources[0].y(thread(ID('d'),[turn(ID('d'))]));await settle();assert.equal(p.host.dataset.ask,undefined);assert.equal(p.run('talkHash()'),'#talk/tk_'+'a'.repeat(16),'it does not pull you back');
}
async function followStopAndForget(){
  const p=make(),A=ID('a'),threads={[A]:thread(A,[turn(A,{...wrote,parts:[{item:false,says:[{text:'Words only.',n:[],plain:true}]}],left:2})])};p.env.auto=base([],threads);await p.show();p.run(`talkShow('${A}')`);await settle();
  assert.match(p.see('askhub-answer'),/No sentence of this answer names a source/);assert.match(p.see('askhub-answer'),/2 sources were left out: the rules of their projects keep them/);assert.equal(p.has('askhub-form')[0].hidden,true);
  p.press('Ask a follow-up');assert.equal(p.has('askhub-form')[0].hidden,false);p.type('And then?');await p.submit();assert.deepEqual(p.sent('ask_sources'),[{question:'And then?',project_id:'',after:A}]);
  p.hub().ask_sources[0].n(Error('The hub does not answer'));await settle();assert.match(p.see('askhub-tell'),/does not answer/);assert.equal(p.box().value,'And then?','nothing typed is lost');await p.submit();
  const B=ID('b');threads[A]=thread(A,[turn(A,wrote),turn(B,{question:'And then?',sources:[],})],{writers:[]});p.hub().ask_sources[1].y(threads[A]);await settle();
  assert.match(p.see('askhub-found'),/found nothing about this/);assert.equal(p.has('askhub-write').length,0);assert.equal(p.has('askhub-turn').length,2);
  threads[A]=thread(A,[turn(A,wrote),turn(B,{state:'working',writer:wrote.writer})],{writers:[]});await p.advance(16000);await settle();p.press('Stop');await settle();assert.deepEqual(p.sent('ask_stop'),[{id:B}]);
  threads[A]=thread(A,[turn(A,wrote),turn(B,{state:'stopped',writer:wrote.writer})]);p.hub().ask_stop[0].y({...threads[A],stopping:false});await settle();assert.match(p.see('askhub-state'),/Stopped\. No answer was written/);assert(p.button(p.host,'Write an answer'));
  threads[A]=thread(A,[turn(A,wrote),turn(B,{})],{writers:[]});await p.advance(16000);await settle();assert.match(p.see('askhub-write'),/No computer that can write is on\. You still have the sources\./);
  p.press('Ask again');await settle();assert.deepEqual(p.sent('ask_sources')[2],{again:B});p.hub().ask_sources[2].y(threads[A]);await settle();
  p.press('Forget');await settle();assert.deepEqual(p.sent('ask_forget'),[{id:B}]);p.hub().ask_forget[0].y({forgotten:2});await settle();assert.equal(p.run('talkHash()'),'#talk/ask-hub');
}
async function keepAndGoOn(){
  const p=make(),A=ID('a'),threads={[A]:thread(A,[turn(A,{...wrote,project:'p1'})])};p.env.auto=base([],threads);p.run("async function memories(){view('memories');$('memory-new-scope').append(Object.assign(document.createElement('option'),{value:'p1'}))}");await p.show();p.run(`talkShow('${A}')`);await settle();
  p.press('Keep as a memory');await settle();assert.equal(p.nodes['memory-new-body'].value,wrote.text);assert.equal(p.nodes['memory-new-name'].value,'Why wait?');assert.equal(p.nodes['memory-new-scope'].value,'p1');assert.equal(p.sent('memory_save').length,0,'nothing is saved by itself');
  await p.show();p.press('Go on in Talk');await settle();const talk=p.walk(p.has('talk')[0]).find(n=>n.tag==='textarea');assert.match(talk.value,/I asked the hub: Why wait\?\n\nIt answered:\n> Because of Monday/);assert.equal(p.sent('talk_send').length,0,'and nothing sent');assert.equal(p.host.dataset.ask,undefined);
}
async function fromElsewhere(){
  const p=make();p.env.auto=base();await p.show();const lines=q=>JSON.parse(JSON.stringify(p.run(`jumpToTyped.flatMap(f=>f(${JSON.stringify(q)})).map(x=>[x.group,x.label])`)));
  assert.deepEqual(lines('Why wait?'),[['Ask the hub','Ask the hub: Why wait?']]);assert.equal(lines('one two three four five').length,1);assert.deepEqual([lines('settings'),lines('a?'),lines('New project please')],[[],[],[]]);
  p.nodes.search.value='why the deploy waits';const [box]=p.run('searchAskThis()');p.button(box,'Ask this').click();await settle();assert.deepEqual(p.sent('ask_sources'),[{question:'why the deploy waits',project_id:''}],'finding costs nothing, so it asks at once');
  const demo=make();demo.env.auto=base();demo.run('portalMay=op=>!/ask_/.test(op)');await demo.show();assert.equal(demo.has('askhub-strip').length,0,'not for who may not');assert.equal(demo.run('searchAskThis()').length,0);
}
async function ownPage(){
  const p=make({me:true}),A=ID('a');p.nodes['me-talk-panel'].hidden=true;p.env.auto=base();p.run('0');
  await settle();for(const h of p.hub().me_asks_list||[])h.y({rows:[],more:false});for(const h of p.hub().me_talks_list||[])h.n(Error('none'));await settle();
  assert.equal(p.nodes['me-talk-panel'].hidden,false);p.button(p.host,'Ask the hub').click();await settle();p.type('Mine?');await p.submit();assert.deepEqual(p.sent('me_ask_sources'),[{question:'Mine?',project_id:''}]);
  p.hub().me_ask_sources[0].y(thread(A,[turn(A,wrote)]));await settle();assert.match(p.see('askhub-answer'),/Because of Monday/);assert.equal(p.button(p.host,'Keep as a memory'),undefined,'no memory editor on that page');
}
async function realHub(url){   // the client starts beside it, slowly on a busy computer: a writer may take a while
  const p=make(),wait=ms=>new Promise(y=>setTimeout(y,ms));
  p.env.api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args})}),b=await r.json();if(!r.ok)throw Error(b.error);return b};
  const until=async(what,ok,tries=600)=>{for(let i=0;i<tries;i++){if(ok())return;await p.advance(3000);await wait(100)}throw Error('waited too long for '+what+': '+p.see('askhub-main')+' '+JSON.stringify(p.run('toasts')))};
  await p.show();p.button(p.host,'Ask the hub').click();p.type(process.env.AIHUB_ASK_QUESTION);await p.submit();await until('the sources',()=>p.has('askhub-source').length);
  const found=p.see('askhub-sources');await until('a writer',()=>p.button(p.host,'Write an answer'),1500);p.press('Write an answer');await until('the answer',()=>p.has('askhub-say').length);
  p.has('askhub-ref')[0].click();await until('the source',()=>p.walk(p.html).some(n=>n.classList.contains('askhub-text')));
  console.log(JSON.stringify({hash:p.run('talkHash()'),found,answer:p.see('askhub-answer'),marks:p.see('askhub-mark'),source:p.walk(p.html).filter(n=>n.classList.contains('askhub-text')).map(n=>p.text(n)).join(),toasts:p.run('toasts').join()}));process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_ASK_HUB)return realHub(process.env.AIHUB_ASK_HUB);
  for(const f of [sourcesThenAnswer,lateAndOther,followStopAndForget,keepAndGoOn,fromElsewhere,ownPage]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}
  console.log('hub-answers.js: ok');
})().catch(e=>{console.error(e);process.exit(1)});
