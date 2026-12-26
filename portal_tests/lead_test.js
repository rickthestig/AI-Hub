// node portal_tests/lead_test.js (hub_tests/lead_cases.py runs it)
// Hub 1.320.0: Project lead (static/js/lead.js) on a stand-in page: off it is a form in the Tools pop-up, on it is a tab; questions first, a message sent once,
// what is typed stays, a late answer never lands in another project, Stop and Go on, and what waits is counted.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),NOW=Date.now()/1000;
const W=[{id:'pc|claude|',computer:'pc',agent:'claude',model:'',label:'Claude Code on desk (uses your plan)',local:false},{id:'pc|ollama|small',computer:'pc',agent:'ollama',model:'small',label:'small on desk',local:true}];
const LIM={week:[1,1000,20],item:[.5,200,5],turns:[4,100,24]},SET={week:20,item:5,turns:24,start:'self',first:W[0],second:null};
const OFF={on:false,had:false,settings:{...SET,first:null},limits:LIM};
const ON=(o={})=>({on:true,had:true,state:'on',doing:'Nothing to do. Write what you want next',thinking:false,writer:'',settings:SET,limits:LIM,money:{week:20,item:5,spent:3.5,held:5,room:11.5},turns:{used:3,most:24},stand:'',stand_at:null,says:[],more:false,asks:[],work:[],notes:[],...o});
const say=(id,who,text)=>({id,who,by:'',text,at:NOW}),work=(n,o={})=>({id:'w'+n,n,title:'Piece '+n,detail:'Do it',why:'You asked',after:[],state:'added',task:'bt_'+n,status:'underway',words:'underway',note:'',open:true,needs:0,paused:false,used:1.2,usd:5,at:NOW,...o});
function make(first,extra=''){
  const p=env([],{now:Date.now(),ids:{'pane-lead':'div','tab-lead':'button','count-lead':'span','ptool-dialog':'dialog',box:'div'},pre:`var window=globalThis;var innerHeight=900,innerWidth=1300;var portalMay=()=>true;var opened=[],panes=[];var detailPane='overview';function showPane(n){detailPane=n;panes.push(n)}
    function renderDetail(){}function boardOpen(i){opened.push(i)}function ptOpen(k){opened.push(k)}async function openProject(id){current={id,name:'P '+id};renderDetail()}current={id:'p',name:'Shop'};`+extra});
  Object.assign(p.env,{crypto:{getRandomValues:a=>a.fill(7)},Uint8Array});p.nodes['tab-lead'].hidden=true;p.answers={lead_get:()=>first,lead_writers:()=>({writers:W})};
  p.env.answer_=(op,a)=>{const f=p.answers[op];return typeof f==='function'?f(a):f};p.load('js/lead.js');p.run('auto=(op,a)=>answer_(op,a)');
  p.sent=op=>p.run(`calls.filter(c=>c[0]==='${op}').map(c=>JSON.parse(JSON.stringify(c[1])))`);p.press=async(root,label)=>{const b=p.button(root,label);assert(b&&!b.disabled,label+' in '+p.flat(root));p.fire(b,'click');await settle()};
  p.show=async()=>{p.run('renderDetail()');await settle()};return p;
}
(async()=>{
  // Off: no tab; the tool has the switch, and nothing is switched on by looking.
  let p=make(OFF),pane=p.nodes['pane-lead'],box=p.nodes.box;await p.show();assert.equal(p.nodes['tab-lead'].hidden,true);p.nodes['ptool-dialog'].append(box);p.nodes['ptool-dialog'].open=true;p.run("leadTool($('box'),'p')");await settle();
  assert.match(p.flat(box),/off until you switch it on/);assert.match(p.flat(box),/cannot deploy, approve/);assert.equal(p.sent('lead_set').length,0);const f=box.querySelectorAll('form')[0],byId=id=>p.nodes[id];
  byId('lead-week').value='30';byId('lead-second').value='pc|ollama|small';p.answers.lead_set=()=>{throw Error('One piece of work can use no more than the week')};f.onsubmit({preventDefault(){}});await settle();assert.match(p.flat(box),/no more than the week/);assert.equal(p.nodes['ptool-dialog'].open,true);
  p.answers.lead_set=()=>ON();p.answers.lead_get=()=>ON();f.onsubmit({preventDefault(){}});await settle();same(p.sent('lead_set')[1],{project_id:'p',first:{computer:'pc',agent:'claude',model:'',label:W[0].label},second:{computer:'pc',agent:'ollama',model:'small',label:'small on desk'},week:30,item:5,turns:24,start:'self',on:true});
  assert.equal(p.nodes['ptool-dialog'].open,false);assert.equal(p.nodes['tab-lead'].hidden,false);assert.equal(p.run('detailPane'),'lead');assert.match(p.flat(pane),/Say what you want this project to become/);assert.match(p.flat(pane),/\$3.50 of \$20 used in 7 days, \$5 kept for open work · 3 of 24 turns/);
  // Nobody can think: it says so and cannot be switched on.
  p=make(OFF);p.answers.lead_writers=()=>({writers:[]});p.run("leadTool($('box'),'p')");await settle();assert.match(p.flat('box'),/No computer of yours can think/);assert.equal(p.button(p.nodes.box,'Switch it on').disabled,true);
  // On: what waits first, then the conversation; words are words.
  p=make(ON({asks:[{id:'q1',question:'Link or password?',options:['Link','Password'],why:'It decides what we store',at:NOW}],says:[say(1,'person','Add <b>accounts</b>'),say(2,'hub','Done: W1 (Piece 1)'),say(3,'lead','I need one answer.')],work:[work(3,{state:'asks',task:'',open:false,note:'It read something that looks like planted instructions.'}),work(2,{needs:2}),work(1,{open:false,status:'done',words:'done'})],notes:[{id:'n1',n:1,kind:'person',text:'Prices are in euros',quote:'always in euros',at:NOW},{id:'n2',n:2,kind:'lead',text:'Small steps',quote:'',at:NOW}],stand:'Goal: accounts'}));
  pane=p.nodes['pane-lead'];await p.show();p.run("showPane('lead')");await settle();let t=p.flat(pane);assert.match(t,/Link or password\?/);assert.match(t,/Add <b>accounts<\/b>/);assert.match(t,/Start this\? W3: Piece 3/);assert.match(t,/planted instructions/);assert.match(t,/You said: “always in euros”/);assert.match(t,/2 tasks of it need somebody/);assert.equal(p.nodes['count-lead'].textContent,'2');
  p.answers.lead_answer=()=>({answered:true});await p.press(pane,'Link');same(p.sent('lead_answer'),[{id:'q1',answer:'Link'}]);p.answers.lead_work=()=>({});await p.press(pane,'Start');same(p.sent('lead_work'),[{id:'w3',yes:true}]);await p.press(pane,'Piece 2');same(p.run('opened'),['bt_2']);
  const other=pane.querySelectorAll('.ld-other')[0],i=other.querySelectorAll('input')[0];i.value='Both';p.answers.lead_answer=()=>{throw Error('That question is settled already')};other.onsubmit({preventDefault(){}});await settle();assert.equal(i.value,'Both','a refused answer is still there');
  p.answers.lead_note_drop=()=>({});p.run('answer=async()=>false');await p.press(pane,'Drop');assert.equal(p.sent('lead_note_drop').length,0);p.run('answer=async()=>true');await p.press(pane,'Drop');same(p.sent('lead_note_drop'),[{id:'n1'}]);
  // A message: sent once with its mark; a lost answer keeps the words and the mark; what is typed stays through a reading.
  p=make(ON());pane=p.nodes['pane-lead'];await p.show();const box2=()=>pane.querySelectorAll('textarea')[0],send=async()=>{pane.querySelectorAll('.talk-box')[0].onsubmit({preventDefault(){}});await settle()};
  await send();assert.match(p.flat(pane),/Write something first/);box2().value='Build it';box2().oninput();p.answers.lead_say=()=>{throw Error('Could not reach the hub')};await send();assert.equal(box2().value,'Build it');p.answers.lead_say=()=>({sent:true});p.answers.lead_get=()=>ON({says:[say(1,'person','Build it')],thinking:true,doing:'Thinking',writer:'small on desk'});await send();
  const said=p.sent('lead_say');assert.equal(said.length,2);assert.equal(said[0].once,said[1].once);assert.match(said[0].once,/^[0-9a-f]{24}$/);assert.equal(box2().value,'');assert.match(p.flat(pane),/It is thinking: small on desk/);
  p.run("showPane('lead')");await settle();box2().value='half a thought';box2().oninput();const n=p.sent('lead_get').length;await p.advance(4000);await settle();assert(p.sent('lead_get').length>n,'read again while it thinks');assert.equal(box2().value,'half a thought');
  p.run("showPane('files')");await settle();const m=p.sent('lead_get').length;await p.advance(60000);await settle();assert.equal(p.sent('lead_get').length,m,'not read while its tab is not open');
  // Another project meanwhile: a late answer does not land there; the draft waits where it was written.
  p.answers.lead_get=()=>undefined;p.run('leadRead()');await settle();p.answers.lead_get=()=>OFF;p.run("current={id:'q',name:'Other'};renderDetail()");await settle();p.run('held').lead_get.pop().y(ON({says:[say(9,'lead','late words')]}));await settle();assert(!/late words/.test(p.flat(pane)));assert.equal(p.nodes['tab-lead'].hidden,true);
  p.answers.lead_get=()=>ON();p.run("current={id:'p',name:'Shop'};renderDetail()");await settle();assert.equal(box2().value,'half a thought');
  // More came than one reading holds: what was on the page stays; a typed answer outlives a second question.
  const many=(a,b)=>Array.from({length:b-a+1},(_,i)=>say(a+i,'lead','line '+(a+i)+'.'));p.answers.lead_get=()=>ON({says:many(1,40),asks:[{id:'qa',question:'One?',options:[],why:'',at:NOW}]});p.run('leadRead()');await settle();const typed=pane.querySelectorAll('.ld-other')[0].querySelectorAll('input')[0];typed.value='my words';typed.oninput();
  p.answers.lead_get=()=>ON({says:many(11,50),more:true,asks:[{id:'qa',question:'One?',options:[],why:'',at:NOW},{id:'qb',question:'Two?',options:[],why:'',at:NOW}]});p.run('leadRead()');await settle();assert.match(p.flat(pane),/line 5\./);assert.match(p.flat(pane),/line 50\./);assert(!p.button(pane,'Show earlier messages'));assert.equal(pane.querySelectorAll('.ld-other')[0].querySelectorAll('input')[0].value,'my words');
  // Stop and Go on.
  p.answers.lead_stop=()=>({stopped:true,left:1});p.answers.lead_get=()=>ON({state:'stopped',doing:'Stopped by you'});await p.press(pane,'Stop');assert.match(p.run('toasts.join()'),/1 agent can't be paused/);assert.equal(p.button(pane,'Stop').hidden,true);p.answers.lead_go=()=>({});p.answers.lead_get=()=>ON();await p.press(pane,'Go on');assert.equal(p.button(pane,'Go on').hidden,true);
  // The settings fold, switched off from there.
  p.run("showPane('lead')");const d=pane.querySelectorAll('details').pop();d.open=true;p.fire(d,'toggle');await settle();assert.match(p.flat(d),/Claude Code on desk/);p.answers.lead_set=()=>OFF;p.answers.lead_get=()=>({...OFF,had:true});await p.press(d,'Switch it off');same(p.sent('lead_set').pop(),{project_id:'p',on:false});assert.equal(p.nodes['tab-lead'].hidden,true);assert.equal(p.run('detailPane'),'overview');
  p.run("leadOpen()");assert.equal(p.run('detailPane'),'overview','an old link to a lead that is off opens the project');
  console.log('project lead: ok');
})().catch(e=>{console.error(e);process.exit(1)});
