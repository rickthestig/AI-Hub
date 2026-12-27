'use strict';
// Hub 1.337.0 (static/js/talk-sessions.js, talk.js, agents-now.js): conversations that began at a computer, in the list of Talk and opened there: what was said with the files of each
// real save, a reply that goes on in one or the reason why not, one conversation shown once, and Close in place of Archive. node portal_tests/talk_sessions_test.js
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const CS='cs_pc-aa11bb22cc33_0123456789ab',TK='tk_'+'a'.repeat(16),NOW=Math.floor(Date.now()/1000);
function make(auto){
  const p=env(['js/request-files.js','js/talk-sessions.js','js/talk.js'],{ids:{'talk-view':'section','talk-tab':'button'},pre:`
    var seen=[],opened=[];MutationObserver=class{constructor(f){seen.push(f)}observe(){}disconnect(){}};var requestAnimationFrame=f=>f(),innerHeight=800,scrollY=0,scrollBy=()=>{},scrollTo=()=>{};
    {const make=document.createElement;document.createElement=t=>{const n=make(t);if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});return n}}
    function routeWrite(){}function fmtDate(){return 'today'}async function openFileDialog(f){opened.push(f)}`});
  p.document.documentElement.scrollHeight=0;p.env.auto=auto;
  p.sent=op=>[...p.run('calls')].filter(c=>c[0]===op).map(c=>JSON.parse(JSON.stringify(c[1])));
  p.has=c=>p.walk(p.nodes['talk-view']).filter(n=>n.classList.contains(c)&&!n.hidden);p.say=c=>p.has(c).map(n=>p.flat(n)).join(' / ').replace(/ \| /g,' ').replace(/\s+/g,' ');
  p.box=()=>p.walk(p.nodes['talk-view']).find(n=>n.tag==='textarea');p.type=t=>{const b=p.box();b.value=t;p.fire(b,'input')};p.submit=async()=>{p.fire(p.walk(p.nodes['talk-view']).find(n=>n.tag==='form'),'submit');await settle()};
  p.show=async()=>{p.run("currentView='talk';seen.forEach(f=>f())");await settle()};return p;
}
const file=(path,op,revision=7)=>({path,op,hash:op==='delete'?'':'h'+path,size:3,revision}),save=(o={})=>({project:'lab-1',name:'Lab',revision:7,at:NOW,files:[file('a.md','change'),file('b<i>.md','add'),{...file('old.md','delete',5),hash:'hold'}],more:0,...o});
const st=(said,answer,ago,o={})=>({at:NOW-ago,end:NOW-ago+5,key:NOW-ago,said,answer,steps:[],earlier:0,saves:[],unsure:[],...o});
const ses=(turns,o={})=>({id:CS,agent:'claude',computer:'Desk',title:'Research on routers',folder:'lab',project:'lab-1',project_name:'Lab',read:true,waiting:false,error:'',state:'closed',busy:false,turns,more:false,part:false,cannot:'',why:'',closed:false,talk:'',stamp:'s'+turns.length,...o});
const srow=(o={})=>({id:CS,title:'Research on routers',agent:'claude',computer:'Desk',folder:'lab',project:'lab-1',project_name:'Lab',updated:NOW-50,text:'Three makers',state:'',messages:1,closed:false,...o});
const list=(rows,o={})=>({rows,more:false,on:{},waiting:false,notes:[],places:[],...o});
const PLACES=[{id:'pc-1',name:'Desk',listens:true,takes:true,goes_on:true,agents:[{id:'claude',name:'Claude Code'}]}];
const hub=h=>(op,a)=>{const x=op==='talk_places'?PLACES:h[op];return typeof x==='function'?JSON.parse(JSON.stringify(x(a))):x===undefined?undefined:JSON.parse(JSON.stringify(x))};

async function listedOpenedAndAnswered(){
  let s=ses([st('Which makers?','Three of them.',60,{steps:['I look first'],saves:[save()],unsure:[save({revision:8,files:[file('x.md','add',8)]})]})]);
  const p=make(hub({talks_list:{rows:[],more:false},session_list:list([srow()],{places:[{name:'Lap',state:'not_on',client:'aihub-1.107.0'}]}),session_get:a=>a.stamp===s.stamp?{same:true}:s,talk_get:{id:TK,title:'Research on routers',agent:'claude',target:'k1',computer:'Desk',archived:false,busy:true,cannot:'',turns:[{handoff:'h1',n:1,how:'session',quoted:0,said:'Name them',status:'pending',reply:'',reply_length:0,at:NOW,claimed:null,finished:null,files:[],doing:'',saves:[]}],more:false,older_gone:false,session:CS,copied:false,stamp:'t1'}}));
  await p.show();assert.match(p.say('talk-item'),/Research on routers.*Claude Code on Desk, Lab/);assert.match(p.say('talk-side-note'),/Lap: to read and answer its conversations here, type there: aihub\.py talks on/);
  p.has('talk-item')[0].click();await settle();assert.equal(p.run('talkHash()'),'#talk/'+CS);assert.match(p.say('talk-me'),/Which makers\?/);assert.match(p.say('talk-it'),/Three of them\./);assert.match(p.say('talk-steps'),/1 message on the way/);
  assert.match(p.say('talk-saves'),/Saved to the hub Lab, revision 7: 3 files Changed a\.md Added b<i>\.md Removed old\.md/);assert.match(p.say('talk-saves'),/can't tell whether it was this conversation/);
  const b=p.walk(p.nodes['talk-view']).filter(n=>n.tag==='button'&&/\.md$/.test(p.text(n)));assert.deepEqual(b.map(n=>p.text(n)),['a.md','b<i>.md','old.md','x.md']);b[0].click();b[2].click();await settle();
  assert.deepEqual(JSON.parse(JSON.stringify(p.run('opened'))),[{project_id:'lab-1',revision:7,path:'a.md',hash:'ha.md',size:3},{project_id:'lab-1',revision:5,path:'old.md',hash:'hold',size:3}],'a removed file opens as it was before');
  assert.match(p.say('talk-where'),/goes on in this same conversation, on Desk/);p.type('Name them');await p.submit();assert.deepEqual(p.sent('talk_send'),[{message:'Name them',id:CS}]);p.run('held').talk_send[0].y({id:TK,handoff:'h1',how:'session',quoted:0});await settle();
  assert.equal(p.run('talkHash()'),'#talk/'+TK,'on in the conversation of Talk that goes on in it');assert.match(p.say('talk-me'),/Which makers\?.*Name them/,'with what was said before');assert.match(p.say('talk-now'),/Waiting for Desk/);
}
async function onceAndInOrder(){
  const t=(h,n,said,at,o={})=>({handoff:h,n,how:n===1?'session':'resume',quoted:0,said,status:'answered',reply:'Reply to '+said,reply_length:9,at,claimed:at+2,finished:at+20,files:[],saves:[],...o});
  const s=ses([st('At the desk','One.',500),st('From Talk','Reply to From Talk',298,{saves:[save()],steps:['x']}),st('At the desk again','Two.',100)]),g={id:TK,title:'R',agent:'claude',target:'k1',computer:'Desk',archived:false,busy:false,cannot:'',turns:[t('h1',1,'From Talk',NOW-300)],more:false,older_gone:false,session:CS,copied:false,stamp:'t1'};
  const p=make(hub({talks_list:{rows:[{id:TK,title:'R',agent:'claude',computer:'Desk',updated:NOW-280,created:NOW-300,state:'answered',new:false,text:'old',archived:false}],more:false},session_list:list([],{on:{[TK]:srow({text:'Two.',updated:NOW-95})}}),session_get:s,talk_get:g}));
  await p.show();assert.match(p.say('talk-item'),/Two\./);p.run(`talkOpen('${TK}')`);await settle();const all=p.say('talk-turn');assert.equal(all.split('Reply to From Talk').length,2,'once');assert(all.indexOf('At the desk')<all.indexOf('From Talk')&&all.indexOf('From Talk')<all.indexOf('At the desk again'));assert.match(p.say('talk-saves'),/Lab, revision 7/);
}
async function whyNot(){
  const p=make(hub({talks_list:{rows:[],more:false},session_list:list([srow({agent:'codex'})]),session_get:ses([st('Count','12',60)],{agent:'codex',cannot:'Codex has no known safe way to go on with a conversation from here. Go on with it on Desk.'})}));
  await p.show();p.run(`talkOpen('${CS}')`);await settle();assert.match(p.say('talk-stuck'),/You cannot write in this conversation from here\. Codex has no known safe way.*start a new one about it here/);const b=p.button('talk-view','Start a new one');assert(b);p.type('Go on');await p.submit();
  assert.deepEqual(p.sent('talk_send'),[{message:'Go on',id:CS,fresh:true,to:'pc-1',agent:''}]);
  const q=make(hub({talks_list:{rows:[],more:false},session_list:list([srow()]),session_get:ses([st('Count','12',60)],{state:'busy',busy:true})}));await q.show();q.run(`talkOpen('${CS}')`);await settle();q.type('x');await q.submit();assert.equal(q.sent('talk_send').length,0);assert.match(q.say('talk-tell'),/at work in this conversation on Desk/);
  const r=make(hub({talks_list:{rows:[],more:false},session_list:list([srow()]),session_get:ses([],{read:false,why:'Lap is not on now.',cannot:'Lap is not on now.',report:{task:'Look into it',text:'It is done.',at:NOW,busy:'',saves:[save()]}})}));await r.show();r.run(`talkOpen('${CS}')`);await settle();
  assert.match(r.say('talk-mark'),/cannot be shown here\. Lap is not on now/);assert.match(r.say('talk-it'),/It is done\./);assert.match(r.say('talk-saves'),/a\.md/);
  const o=make(hub({talks_list:{rows:[],more:false},session_list:list([srow()]),session_get:ses([st('Count','12',60)],{state:'open'})}));await o.show();o.run(`talkOpen('${CS}')`);await settle();assert.match(o.say('talk-where'),/open on the screen of Desk, so your message goes on in a copy/);
}
async function closing(){
  let shut=false;const p=make(hub({talks_list:a=>({rows:[],more:false}),session_list:a=>list(a.q||a.closed===shut?[srow({closed:shut})]:[]),session_close:a=>{shut=a.closed;return a},session_get:()=>ses([st('Count','12',60)],{closed:shut,stamp:String(shut)})}));
  await p.show();p.run(`talkOpen('${CS}')`);await settle();assert.equal(p.button('talk-view','Archive'),undefined,'one word for one thing');p.has('talk-acts')[0].children.find(n=>p.text(n)==='Close').click();await settle();
  assert.deepEqual(p.sent('session_close'),[{id:CS,closed:true}]);assert.equal(p.has('talk-item').length,0);assert.equal(p.run('talkHash()'),'#talk');p.button('talk-view','Closed ones').click();await settle();assert.equal(p.has('talk-item').length,1);
  p.has('talk-item-shut')[0].click();await settle();assert.deepEqual(p.sent('session_close')[1],{id:CS,closed:false});p.button('talk-view','Back to ongoing ones').click();await settle();assert.equal(p.has('talk-item').length,1);
}
async function anOlderHubOrNoRight(){
  const p=make((op,a)=>op==='talks_list'?{rows:[],more:false}:op==='talk_places'?PLACES:undefined);await p.show();p.run('held').session_list[0].n(Error('Not allowed'));await settle();assert.match(p.say('talk-none'),/will be listed here/);
}
(async()=>{for(const f of [listedOpenedAndAnswered,onceAndInOrder,whyNot,closing,anOlderHubOrNoRight]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('talk_sessions_test: ok')})().catch(e=>{console.error(e);process.exit(1)});
