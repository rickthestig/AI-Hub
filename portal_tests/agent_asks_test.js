// A waiting agent's question (hub 1.251.0, static/js/agent-asks.js) on a stand-in page: node portal_tests/agent_asks_test.js. The whole command stands above
// the button that allows it, a card never becomes another one, words stay while the list refreshes, and a question that closes meanwhile says so. With
// AIHUB_ASK_HUB=http://127.0.0.1:port and AIHUB_ASK_COOKIE (hub_tests/agent_asks_cases.py) the same page talks to a real hub, agents now and all.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const ID=c=>'aq_'+c.repeat(16),later=()=>new Promise(r=>setImmediate(r));
function make(api,{me=false,view='talk',hash='',globals={}}={}){
  const p=page({now:Date.now()}),{env,run,document}=p,seen=[];p.calls=[];
  const words=p.text=n=>(n.textContent||'')+n.children.map(words).join('');   // the stand-in keeps a node's own text apart from its children's
  env.MutationObserver=class{constructor(f){seen.push(f)}observe(){}};env.location.hash=hash;
  env.history={state:null,replaceState(_s,_t,url){env.location.hash=url.includes('#')?url.slice(url.indexOf('#')):''}};
  env.api=async(op,args={})=>{p.calls.push([op,JSON.parse(JSON.stringify(args))]);const v=await api(op,args);return JSON.parse(JSON.stringify(v))};
  Object.assign(env,globals);
  const made=document.createElement;document.createElement=t=>{const n=made(t);n.focus=()=>{n.focused=true;document.activeElement=n};return n};
  run(`var currentView=${JSON.stringify(view)},routes=0,talked=[];function routeWrite(){routes++}function timeTag(){return el('time','now')}
    function pill(t,k){return el('span',t,'pill pill-'+k)}function timeEl(){return el('time','now')}function motionOK(){return false}function anim(){return null}function openProject(){}
    function talkOpen(id){talked.push(id)}`);
  env.view=v=>{env.currentView=v;run(`currentView=${JSON.stringify(v)}`);seen.forEach(f=>f())};
  const host=document.createElement('section');host.id=me?'me-asks':'talk-view';
  if(me){const panel=document.createElement('section');panel.id='me-asks-panel';panel.hidden=true;panel.append(host);p.main.append(panel)}else p.main.append(host);
  p.host=host;p.find=(c,within=host)=>p.walk(within).filter(n=>n.classList&&n.classList.contains(c));p.words=(c,w)=>p.find(c,w).map(n=>p.text(n)).join(' / ');
  p.buttons=(within=host)=>p.walk(within).filter(n=>n.tagName==='BUTTON'&&!n.hidden);p.button=(t,w)=>p.buttons(w).find(b=>p.text(b)===t);
  p.settle=async()=>{for(let i=0;i<12;i++)await later()};p.pass=async ms=>{await p.advance(ms);await p.settle()};
  p.press=async(t,w)=>{const b=p.button(t,w);assert.ok(b,`no button "${t}" among ${p.buttons(w).map(x=>p.text(x)).join(', ')}`);b.click();await p.settle()};
  p.box=()=>p.walk(host).find(n=>n.tagName==='TEXTAREA');p.type=t=>{const b=p.box();b.value=t;p.fire(b,'input')};p.sent=op=>p.calls.filter(c=>c[0]===op).map(c=>c[1]);
  return p;
}
const load=async p=>{p.load('js/agent-asks.js');await p.pass(1100);return p};
const row=(c,over={})=>({id:ID(c),client:'k1',computer:'laptop',agent:'claude',session:'s1',kind:'permission',created:1766300000,state:'open',mine:true,title:'may I run npm install?',project:'site',project_name:'Shop site',folder:'site',fp:'fp-'+c,how:'',decided:0,why:'',...over});
const full=(r,over={})=>({...r,tool:'Bash',whole:true,hid:'',stopped:'',run:r.kind==='permission',parts:[{label:'Command',text:'npm install\n  && rm -rf build',code:true},{label:'What the agent says it is for',text:'<b>Install</b>',code:false}],...over});
/* A hub of its own: rows and what each looks like whole. */
function hub(rows,whole={},on={k1:['claude']}){
  const h={rows,on,old:[],answer:null,fail:null};
  h.api=(name,a)=>{const op=name.replace(/^me_/,'');
    if(h.fail)throw Error(h.fail);
    if(op==='agent_asks_list')return {rows:h.rows,on:h.on,old:h.old};
    const r=h.rows.find(x=>x.id===a.id);
    if(op==='agent_ask_get'){if(!r)throw Error('That question is no longer here');return full(r,whole[a.id])}
    if(h.answer)return h.answer(op,a,r);
    r.state='answered';throw Error('unexpected '+op);
  };
  return h;
}

async function allowing(){
  const h=hub([row('a')]),p=await load(make(h.api));
  assert.equal(p.find('ask-card').length,0,'a question is a row until you open it');assert.match(p.words('ask-row'),/May I run npm install\?.*Claude on laptop · Shop site/);
  await p.press('Answer');
  assert.equal(p.run('agentAskHash()'),'#talk/ask/'+ID('a'));assert.equal(p.document.activeElement.textContent,'May I run this?');
  const code=p.find('ask-code')[0];assert.equal(code.textContent,'npm install\n  && rm -rf build','the whole of it, as it is');assert.equal(code.dir,'ltr');
  assert.equal(p.walk(p.host).filter(n=>n.tagName==='B').length,0);assert.match(p.words('ask-text'),/<b>Install<\/b>/);
  const order=p.walk(p.host);assert.ok(order.indexOf(code)<order.indexOf(p.button('Allow once')),'read first, then the button');
  assert.equal(p.buttons().some(b=>/always/i.test(p.text(b))),false);
  let give;h.answer=op=>op==='agent_ask_allow'?new Promise(r=>{give=r}):0;
  p.type('use pnpm');await p.press('Allow once');assert.equal(p.sent('agent_ask_allow').length,0,'words are not lost with a yes');assert.match(p.words('ask-say'),/goes only with "Don't allow"/);
  p.type('');await p.press('Allow once');await p.press('Allow once').catch(()=>{});
  assert.deepEqual(p.sent('agent_ask_allow'),[{id:ID('a'),fp:'fp-a'}],'one press, one yes');
  h.rows[0]=row('a',{state:'sent',how:'allow'});give({id:ID('a'),status:'allow'});await p.settle();
  assert.match(p.words('ask-say'),/Sent\. Waiting for laptop/);assert.equal(p.button('Allow once'),undefined);
  h.rows[0]=row('a',{state:'taken',how:'allow'});await p.pass(4000);assert.match(p.words('ask-say'),/laptop has your yes, for this one time\. If somebody had already said no there, it does not run\./);
  await p.press('Close');assert.equal(p.run('agentAskHash()'),'');assert.equal(p.host.children[0].hidden,true);
}
async function wordsStay(){
  const h=hub([row('a'),row('b',{title:'may I run make?',session:'s2'})]),p=await load(make(h.api));
  p.run(`agentAskOpen('${ID('b')}')`);await p.settle();p.type('not now, first');const box=p.box(),card=p.find('ask-card')[0];
  h.rows=[row('c',{session:'s3'}),...h.rows];await p.pass(4000);
  assert.equal(p.box(),box,'the box you type in is the same one');assert.equal(box.value,'not now, first');assert.equal(p.find('ask-card')[0],card);assert.equal(p.find('ask-row').length,2,'new ones go below');
  p.run(`agentAskOpen('${ID('a')}')`);await p.settle();assert.equal(p.box().value,'');p.run(`agentAskOpen('${ID('b')}')`);await p.settle();assert.equal(p.box().value,'not now, first','and it stays with its question');
  p.button("Don't allow").focus();h.rows=h.rows.map(r=>r.id===ID('b')?{...r,state:'closed',why:'here'}:r);await p.pass(4000);
  assert.match(p.words('ask-say'),/Answered on the computer\. What you wrote was not sent\./);assert.equal(p.box().value,'not now, first');assert.equal(p.box().readOnly,true);assert.equal(p.button("Don't allow"),undefined);
  assert.equal(p.document.activeElement,p.find('ask-say')[0],'the keyboard is where the reason is');assert.equal(p.find('ask-card')[0],card,'no other question takes its place');
}
/* A connected tool with a "command" is not "run this": the card names the tool, in its heading and first. */
async function namesTheTool(){
  const h=hub([row('a',{title:'may I use ssh_exec of prod_server?'})],{[ID('a')]:{tool:'mcp__prod_server__ssh_exec',run:false,parts:[{label:'Tool',text:'mcp__prod_server__ssh_exec',code:true},{label:'command',text:'npm test',code:true}]}}),p=await load(make(h.api));
  await p.press('Answer');const card=p.find('ask-card')[0];assert.equal(p.document.activeElement.textContent,'May I use ssh_exec of prod_server?');assert.ok(!/run this/i.test(p.text(card)));assert.deepEqual(p.find('ask-code').map(n=>n.textContent),['mcp__prod_server__ssh_exec','npm test']);
}
/* A no is not confirmed as if nothing ran: it says what it cannot know, and is put right when the computer finds out. */
async function aLateNo(){
  const h=hub([row('a')]),p=await load(make(h.api));await p.press('Answer');h.answer=(op,a)=>({id:a.id,status:'deny'});await p.press("Don't allow");
  h.rows=[row('a',{state:'taken',how:'deny'})];await p.pass(4000);assert.match(p.words('ask-say'),/laptop has your no\. If somebody had already allowed it there, it still runs\./);
  h.rows=[row('a',{state:'taken',how:'deny',why:'ran'})];await p.pass(21000);assert.match(p.words('ask-say'),/It ran all the same: somebody had allowed it at the computer/);
  h.rows=[row('a',{state:'taken',how:'answer',why:'left'})];await p.pass(21000);assert.match(p.words('ask-say'),/could not use your answer, so it does not count/);
}
async function saysWhyNot(){
  const h=hub([row('a')],{[ID('a')]:{whole:false,hid:'long',caution:'characters a person cannot see (line 1)'}}),p=await load(make(h.api));p.run(`agentAskOpen('${ID('a')}')`);await p.settle();
  assert.equal(p.button('Allow once'),undefined);assert.match(p.words('ask-cannot'),/too long to show whole here, so it can only be allowed on laptop/);assert.match(p.words('ask-caution'),/characters a person cannot see/);
  h.answer=(op,a)=>{throw Error('That was answered already')};p.type('use pnpm');await p.press("Don't allow");
  assert.deepEqual(p.sent('agent_ask_answer'),[{id:ID('a'),fp:'fp-a',action:'deny',words:'use pnpm'}]);assert.match(p.words('ask-say'),/answered already/);assert.equal(p.box().value,'use pnpm');
  h.rows=[row('a',{state:'away'})];await p.pass(4000);assert.match(p.words('ask-say'),/laptop stopped waiting/);assert.equal(p.button("Don't allow"),undefined);
  h.rows=[row('a')];await p.pass(4000);assert.ok(p.button("Don't allow"),'it is back');assert.equal(p.box().readOnly,false);
  h.fail='Could not reach the hub.';await p.pass(8000);assert.match(p.words('ask-say'),/may be out of date/);h.fail=null;await p.pass(4000);assert.equal(p.words('ask-say'),'');
}
async function choices(){
  const r=row('a',{kind:'choice',title:'Which color? (and 1 more)'}),h=hub([r],{[ID('a')]:{parts:[],questions:[{question:'Which color?',header:'Color',multi:false,options:[{label:'Red',description:'warm',preview:''},{label:'Blue',description:'',preview:'a\n b'}]},{question:'Sizes?',header:'',multi:true,options:[{label:'S',description:'',preview:''},{label:'M',description:'',preview:''}]}]}});
  const p=await load(make(h.api));p.run(`agentAskOpen('${ID('a')}')`);await p.settle();
  const inputs=p.walk(p.host).filter(n=>n.tagName==='INPUT'),marks=inputs.filter(n=>n.type!=='text'),[own1,own2]=inputs.filter(n=>n.type==='text');assert.deepEqual(marks.map(n=>n.type),['radio','radio','radio','checkbox','checkbox','checkbox']);
  await p.press('Send answer');assert.match(p.words('ask-say'),/Answer every question first/);
  marks[1].checked=true;marks[3].checked=true;own2.value='and XL';p.fire(own2,'input');assert.equal(marks[5].checked,true,'writing picks "Something else"');void own1;
  h.answer=(op,a)=>{h.rows=[{...r,state:'sent',how:'answer'}];return {id:a.id,status:'answer'}};await p.press('Send answer');
  assert.deepEqual(p.sent('agent_ask_answer'),[{id:ID('a'),fp:'fp-a',action:'answer',choices:[{pick:[1],own:''},{pick:[0],own:'and XL'}]}]);assert.match(p.words('ask-say'),/Sent\. Waiting for laptop/);
}
async function goingOnAndPerson(){
  const r=row('a',{kind:'turn',title:'Shall I update the docs?'}),h=hub([r],{[ID('a')]:{parts:[{label:'',text:'I did it. Shall I update the docs?',code:false}]}}),p=await load(make(h.api,{me:true,hash:'#talk/ask/'+ID('a')}));
  assert.equal(p.document.getElementById('me-asks-panel').hidden,false);assert.match(p.words('ask-body'),/a copy of that session on laptop\. The copy works on by itself in the project's folder there.*may change files/);
  h.answer=(op,a)=>({id:a.id,status:'go_on',talk:'tk_1'});await p.press('Go on with it');assert.match(p.words('ask-say'),/Write your answer first/);p.type('Yes');await p.press('Go on with it');
  assert.deepEqual(p.sent('me_agent_ask_answer'),[{id:ID('a'),fp:'fp-a',action:'go_on',words:'Yes'}]);assert.deepEqual([...p.run('talked')],['tk_1']);assert.equal(p.env.location.hash,'');
  assert.ok(p.calls.every(c=>c[0].startsWith('me_')),'every call is the person\'s own');
}
async function agentsNow(){
  const h=hub([row('a'),row('m',{mine:false,client:'k9',person:'Maya',title:'asks to run a command or use a tool'})]);let now=[];
  const p=make((op,a)=>op==='agent_status_list'?now:h.api(op,a),{view:'home'}),{document}=p,home=document.createElement('section');home.id='home-view';const wrap=document.createElement('div'),toggle=document.createElement('button');toggle.id='toggle-archived';wrap.append(toggle);home.append(wrap);p.main.append(home);
  const s=(over={})=>({client:'k1',client_label:'laptop key',computer_name:'laptop',agent:'claude',session:'s1',state:'asking',task:'Do it',updated:Date.now()/1000,stale:false,...over});
  now=[s(),s({session:'s2'}),s({session:'s3',agent:'opencode',updated:1}),s({client:'k9',session:'s4',person:'Maya'}),s({client:'k1',session:'s5',state:'working'})];
  p.load('js/agents-now.js');await load(p);await p.run('agentsNow()');await p.settle();
  const rows=()=>p.find('now-row',document.getElementById('now-front')),of=k=>rows().find(n=>p.text(n).includes(k)),texts=rows().map(n=>p.text(n));
  assert.equal(texts.filter(t=>/Answer$|Answer[^ ]/.test(t)&&!/Answer it on/.test(t)).length,1);assert.equal(texts.filter(t=>/Answer it on laptop/.test(t)).length,2,'the others say where');assert.equal(texts.filter(t=>/Maya/.test(t))[0].includes('Answer'),false,'nothing to press for another person\'s agent');
  const open=p.find('ask-hint',home).find(n=>n.tagName==='DETAILS');assert.match(p.text(open),/aihub\.py answers on/);open.open=true;await p.run('agentsNow()');await p.settle();assert.ok(p.walk(home).includes(open)&&open.open,'the line stays open while the list refreshes');void of;
  p.button('Answer',home).click();await p.settle();assert.equal(p.run('currentView'),'talk');assert.match(p.words('ask-card'),/May I run this\?/);
}
async function olderHub(){
  const p=await load(make(()=>{throw Error('Unknown operation')}));assert.equal(p.host.children.length?p.host.children[0].hidden:true,true);const n=p.calls.length;await p.pass(60000);assert.equal(p.calls.length,n,'it is not asked again');
}
/* The page against a hub on this machine: prints what became of each question. */
async function realHub(url,cookie){
  const p=make(async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Cookie:cookie},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d});
  const until=async(what,f)=>{for(let i=0;i<400;i++){const v=f();if(v)return v;await p.advance(1000);await new Promise(r=>setTimeout(r,50))}throw Error(what+': '+p.text(p.host))};
  p.load('js/agent-asks.js');
  const open=async words=>{const b=await until('no '+words,()=>p.find('ask-row').find(n=>p.text(n).includes(words)));p.button('Answer',b).click();await until('no card',()=>p.find('ask-body').some(n=>n.children.length))};
  const done=async words=>{const t=await until('not taken: '+words,()=>new RegExp(words).test(p.words('ask-say'))&&p.words('ask-say'));p.button('Close').click();return t};
  const out={};
  await open('npm install');out.code=p.find('ask-code')[0].textContent;p.button('Allow once').click();out.allow=await done('has your yes');
  await open('rm -rf');p.type('leave it');p.button("Don't allow").click();out.deny=await done('has your no');
  await open('Which color');p.walk(p.host).filter(n=>n.type==='radio')[1].checked=true;p.button('Send answer').click();out.choose=await done('has your answer');
  console.log(JSON.stringify(out));process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_ASK_HUB)return realHub(process.env.AIHUB_ASK_HUB,process.env.AIHUB_ASK_COOKIE);
  for(const f of [allowing,namesTheTool,aLateNo,wordsStay,saysWhyNot,choices,goingOnAndPerson,agentsNow,olderHub])await f();
  console.log('agent-asks.js: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
