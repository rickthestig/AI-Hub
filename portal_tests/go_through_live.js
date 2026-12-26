// node portal_tests/go_through_live.js <hub address> <json> (hub_tests/go_through_cases.py runs it, against its own local hub)
// Hub 1.301.0: one after another (static/js/go-through.js) with the portal's real scripts (Home, the Board's task pop-up, the decision page, reading a change, route.js) on a
// stand-in page whose history works like a browser's, asking that hub: a task over Home, a round through tasks and decisions, what others settle meanwhile, a hub that is
// slow or gone, the key, the end, and the answers in the window that shows a change.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),wait=ms=>new Promise(r=>setTimeout(r,ms||40));
const url=process.argv[2],at=JSON.parse(process.argv[3]);
const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
async function open(o={}){
  const h={slow:{},down:null,calls:[]};let busy=0;
  const api=async(op,a={})=>{
    h.calls.push([op,a]);busy++;
    try{
      if(h.slow[op])await wait(h.slow[op]);if(h.down&&h.down.test(op)){const e=Error('Could not reach the hub. Check your connection, then try again.');e.unreachable=true;throw e}
      const got=await ask(op,JSON.parse(JSON.stringify(a)));
      if(op==='board_list'){for(const k in got.columns)got.columns[k]=got.columns[k].filter(t=>t.project===at.project);got.items=[]}   // this test's own, whatever else the hub holds
      if(op==='decision_inbox')got.incidents=got.incidents.filter(e=>e.project===at.project);if(op==='people_tasks_list')got.tasks=[];if(op==='agent_asks_list')got.rows=[];if(op==='deploy_pipelines')got.projects=[];if(op==='unsaved_list')got.folders=[];if(op==='board_insights')got.checks=[];
      return got;
    }finally{busy--}
  };
  const p=page({api}),{env}=p,stack=[{hash:o.hash||'',state:o.state||null}],on={};let pos=0;
  const N=Object.getPrototypeOf(p.el('i'));p.doc.getElementById=p.$;
  N.close=function(){if(!this.open)return;this.open=false;setTimeout(()=>{const e=p.ev('close',{bubbles:false,target:this});this.dispatch(e);for(const x of p.doc.on.close||[])x[0](e)},0)};
  Object.defineProperty(N,'nextElementSibling',{get(){const a=this.parentNode?this.parentNode.children:[];return a[a.indexOf(this)+1]||null}});
  const query=N.querySelectorAll;N.querySelectorAll=function(s){return query.call(this,s.replace(/:scope\s*>\s*/g,''))};
  const fire=t=>{for(const f of on[t]||[])f({})},cut=u=>{const i=u.indexOf('#');return i<0?'':u.slice(i)},copy=s=>JSON.parse(JSON.stringify(s));
  env.addEventListener=(t,f)=>{(on[t]=on[t]||[]).push(f)};
  env.location={origin:'https://hub.test',pathname:'/ai/',search:'',hostname:'hub.test',get hash(){return stack[pos].hash},set hash(x){if(x===stack[pos].hash)return;stack.length=pos+1;stack.push({hash:x,state:null});pos++;setTimeout(()=>{fire('popstate');fire('hashchange')},0)}};
  env.history={get state(){return stack[pos].state},scrollRestoration:'auto',replaceState(s,t,u){stack[pos]={hash:cut(u),state:copy(s)}},pushState(s,t,u){stack.length=pos+1;stack.push({hash:cut(u),state:copy(s)});pos++},
    go(n){setTimeout(()=>{if(pos+n<0||pos+n>=stack.length)return;const was=stack[pos].hash;pos+=n;fire('popstate');if(stack[pos].hash!==was)fire('hashchange')},0)}};
  const put=(t,id,to)=>{const n=p.el(t);n.id=id;(to||p.doc.body).append(n);return n};
  const diff=put('dialog','diff-dialog');for(const [t,id] of [['h2','diff-title'],['p','diff-summary'],['div','diff-paths'],['pre','diff-file']])put(t,id,diff);const acts=p.el('div',undefined,'actions');diff.append(acts);put('button','diff-restore',acts);put('button','close-diff',acts).textContent='Close';
  for(const [t,id] of [['div','home-overview'],['p','home-state'],['button','home-refresh'],['button','home-tab'],['button','board-tab'],['div','board-view'],['main','main']])put(t,id);
  env.matchMedia=()=>({matches:false,addEventListener(){}});env.HTMLDialogElement=undefined;env.Option=function(t,v){const n=p.el('option');n.textContent=t;n.value=v;return n};env.getSelection=()=>null;env.MutationObserver=class{observe(){}disconnect(){}};
  p.run(`var viewTabSets={},SETTINGS_TABS=[['general','General']],settingsTabs=null,tabBars=[],detailPane='overview',views=[],scrollY=0;function scrollTo(){}
    projects=[{id:${JSON.stringify(at.project)},name:'Shop',revision:1}];currentView='home';function view(n){views.push(n);currentView=n;if(n==='home')homeRefresh()}function showPane(){}function renderDetail(){}var anim=()=>null,emptyState=()=>el('p'),reveal=()=>{};
    var portalWho=async()=>({hub_account:true}),portalWhoData={hub_account:true},portalDeadline=()=>undefined,timeEl=()=>el('time','then'),ago=()=>'a while ago',date=ago,shortDate=ago,fold=()=>{},countUp=()=>{},portalPlaces={},skelCards=()=>[],fmtMoney=x=>'$'+x,busyPressed=null,shut=d=>d.close(),sessionStorage=localStorage;
    var diffLines=()=>[],diffRow=()=>el('span'),paintFileDiff=()=>{},diffRestoreButton=()=>$('diff-restore'),diffState=null,tabBar=()=>({select(){}}),workLogTask=()=>{},rfShown=()=>null,fmtTime=()=>'now',fmtWhen=()=>'now';`);
  p.run('shortcutsNoStart=true');
  const H=read('home.js');for(const f of ['home.js','home-calm.js','board.js','board-views.js','approvals.js','board-plan.js','guided-review.js','review-surface.js','task-panel.js','route.js','shortcuts.js','go-through.js'])try{p.run(read(f))}catch(e){throw Error(f+': '+e.message)}
  p.run('homeRefresh=(f=>async(...a)=>f(...a))(homeRefresh)');
  const calm=async(ms=60)=>{for(let n=0;n<3;){await wait(12);p.frames(1);n=busy?0:n+1}await wait(ms)};
  await p.run('routeStart()');await calm();
  const task=()=>p.$('board-task-dialog'),dec=()=>p.run('approvalsDecisionDialog'),box=()=>p.run('nxBox'),bar=d=>d&&d.querySelector('.nx-bar');
  return Object.assign(p,{h,calm,task,dec,box,bar,diff,url:()=>env.location.hash,pos:()=>pos,stack:()=>stack.map(e=>e.hash),go:async x=>{env.location.hash=x;await calm()},
    back:async()=>{env.history.go(-1);await calm()},forward:async()=>{env.history.go(1);await calm()},
    title:()=>{const d=[box(),dec(),task()].find(x=>x&&x.open);return d?d.querySelector('h2').textContent:''},foot:()=>{const d=[dec(),task()].find(x=>x&&x.open),b=bar(d);return b?b.children.map(x=>x.textContent):null},
    tap:async(d,label)=>{const b=d.querySelectorAll('button').find(x=>x.textContent===label);assert(b,label+' among '+d.querySelectorAll('button').map(x=>x.textContent).join(' | '));
      const e=p.ev('click',{target:b});for(const x of p.doc.on.click||[])x[0](e);b.focus();b.click();await calm()},
    next:async()=>{await wait(420);const b=(box()&&box().open?box().querySelectorAll('button').at(-1):bar([dec(),task()].find(x=>x&&x.open)).querySelector('button'));b.click();await calm()},
    press:async k=>{const e=p.ev('keydown',{key:k});e.target=p.doc.activeElement;for(const x of p.doc.on.keydown||[]){if(e.stopped)break;x[0](e)}await calm()},
    at:()=>p.doc.activeElement.textContent});
}
(async()=>{
  const T=n=>n+' '+at.tag,[two,three,four,five]=at.tasks;
  let p=await open();
  // a task opens over Home, has an address, and Home is there again as it was: by Close, by Back, by Forward, and from a link the Board is under it
  const row=t=>p.$('home-overview').querySelectorAll('.home-row').find(b=>b.textContent.includes(T(t)));
  p.run('views.length=0');await row('Two').click();await p.calm();same([p.title(),p.run('currentView'),p.url(),p.run('views')],[T('Two'),'home','#board/task/'+two,[]]);
  assert.equal(p.foot(),null,'opened by itself: no bar');same(p.task().querySelectorAll('button').filter(b=>/^(Previous|Next)$/.test(b.textContent)).length,0);
  await p.tap(p.task(),'Close');same([p.url(),p.pos(),p.run('views')],['',0,[]]);
  await p.forward();same([p.title(),p.run('currentView')],[T('Two'),'home'],'Forward: over the same page');await p.back();same([p.title(),p.url(),p.run('currentView'),p.run('views')],['','','home',[]]);
  await p.go('#board/task/'+two);same([p.title(),p.run('currentView')],[T('Two'),'board'],'a link: the Board under it');await p.tap(p.task(),'Close');assert.equal(p.run('currentView'),'board');
  p=await open({hash:'#board/task/'+two,state:{r:1,i:1,y:0,pp:'home',base:'home'}});same([p.title(),p.run('currentView'),p.url()],[T('Two'),'home','#board/task/'+two],'a reload: over the page it was opened from');
  p=await open();
  // Home offers the round, in Home's order: decisions, then tasks
  const head=p.$('home-overview').querySelectorAll('.home-head').find(x=>x.textContent.includes('Needs attention')),go=()=>p.$('home-overview').querySelectorAll('button').find(b=>b.textContent==='Go through them');assert(go(),head.textContent);
  const order=p.$('home-overview').querySelectorAll('.home-widget')[0].querySelectorAll('.home-row strong').map(x=>x.textContent);assert.equal(order.length,7,order.join());
  await go().click();await p.calm();
  assert(p.dec().open);same(p.foot(),['6 left after this','Skip for now']);assert.equal(p.at(),p.title(),'the focus is on the title');const base=p.pos();
  // the first press after a step does nothing, so a double tap does not skip
  p.run('nx.opened=Date.now()');p.bar(p.dec()).querySelector('button').click();await p.calm();same(p.foot(),['6 left after this','Skip for now']);
  await p.next();assert(p.dec().open);same(p.foot()[0],'5 left after this');assert.equal(p.run('nx.skipped.size'),1);assert.equal(p.pos(),base,'one step of the history');
  // Approve: the question is the page's own, the next one is offered with the focus on it, and nothing moves on by itself
  const which=p.run('approvalsDecisionLast').items[0].id;await p.tap(p.dec(),'Approve change');same(p.foot(),['Approved','Next that needs you (5 left)']);assert.equal(p.at(),'Next that needs you (5 left)');assert(p.dec().open);
  assert(!p.dec().querySelectorAll('button').some(b=>b.textContent==='Next decision'),'one way on, not two');assert.equal((await ask('decision_page',{key:which})).state,'approved');
  // while you read, somebody else settles Two: it is not shown, and the count says so. What the hub cannot answer changes nothing.
  p.h.down=/board_list|decision_inbox/;await p.next();assert.match(p.said.at(-1),/Could not reach the hub/);same(p.foot()[1],'Next that needs you (5 left)');p.h.down=null;
  await ask('board_task_set',{id:two,status:'done'});await p.next();assert.equal(p.title(),T('One'));assert(!p.dec().open);same(p.foot(),['2 left after this','Skip for now'].map((x,i)=>i?x:p.foot()[0]));assert.match(p.foot()[0],/^3 left/);
  assert.equal(p.url(),'#board/task/'+at.one);assert.equal(p.pos(),base);
  // read its change and accept it in one window: the same question, the version that was read
  assert(!p.task().querySelector('.bv-partial'),p.task().textContent);
  await p.tap(p.task(),'Read what it changed, and write notes on lines');assert(p.diff.open,p.said.join());same(p.diff.querySelectorAll('.nx-answer').map(b=>b.textContent),['Send back','Mark done']);
  p.answers.push(true);const seen=p.run('nxView()').g.seen;p.run("nxView().g.seen='0'.repeat(32)");await p.tap(p.diff,'Mark done');assert.match(p.said.at(-1),/changed since you read it/);assert(p.diff.open);assert.equal(p.run('nxView()').g.seen,seen,'read again');same(p.diff.querySelectorAll('.nx-answer').map(b=>b.textContent),['Send back','Mark done']);
  assert.equal((await ask('board_task_get',{id:at.one})).status,'needs_you');assert.equal(p.asked.at(-1).title,'Mark this task done?');
  p.answers.push(false);await p.tap(p.diff,'Mark done');assert(p.diff.open,'No: nothing happens');
  p.answers.push(true);await p.tap(p.diff,'Mark done');await p.calm(700);assert(!p.diff.open&&p.task().open);same(p.foot(),['Marked done','Next that needs you (3 left)']);assert.equal(p.at(),'Next that needs you (3 left)');same(p.diff.querySelectorAll('.nx-answer').length,0);
  // the key, a reply, and typed words that stay
  await wait(420);await p.press('n');assert.equal(p.title(),T('Three'));p.$('board-reply-text').value='Make it blue';p.$('board-reply-text').focus();await wait(420);await p.press('n');assert.equal(p.title(),T('Three'),'n in a text box is a letter');
  await p.tap(p.task(),'Send back with this');same(p.foot(),['Sent back','Next that needs you (2 left)']);
  // a slow answer, and closing meanwhile: nothing opens behind your back
  p.h.slow.board_task_get=250;const b=p.bar(p.task()).querySelector('button');await wait(420);b.click();await wait(120);p.run("shut($('board-task-dialog'))");await p.calm(400);p.h.slow={};
  assert.equal(p.title(),'','closed while the next one was on its way');assert.equal(p.run('nxOn()'),false);assert.equal(p.url(),'');
  // again from Home, to the end
  p.run('homeRefresh()');await p.calm();await go().click();await p.calm();assert(p.dec().open);await p.tap(p.dec(),'Decline');same(p.foot()[0],'Declined');await p.next();assert.equal(p.title(),T('Four'));p.answers.push(true);
  const more=p.task().querySelectorAll('button').find(x=>x.textContent==='Mark done');assert(more);await p.tap(p.task(),'Mark done');await p.next();assert.equal(p.title(),T('Five'));same(p.foot(),['The last one','Skip for now']);
  await p.next();assert(p.box().open);assert.equal(p.title(),'That was the last one');assert.match(p.box().textContent,/You settled 2 things:/);assert.match(p.box().textContent,/The one you skipped still waits\./);assert(!p.task().open);
  await p.tap(p.box(),'Go through them');assert.equal(p.title(),T('Five'));p.answers.push(true);await p.tap(p.task(),'Mark done');same(p.foot(),['Marked done','That was the last one']);await p.next();
  assert.equal(p.title(),'Nothing waits for you');assert.match(p.box().textContent,/You settled 1 thing:.*Five/);await p.tap(p.box(),'Close');await wait(100);same([p.title(),p.url(),p.run('currentView')],['','','home']);assert.equal(go(),undefined);
  // outside a round: one opened by itself is settled, and the next is offered only when something waits
  at.project=at.second.project;p=await open();assert.equal(go(),undefined,'decisions are none and one task is not a round');
  at.project=at.third.project;p=await open();p.run('projects[0].id='+JSON.stringify(at.project));await row('Six').click();await p.calm();assert.equal(p.foot(),null);
  p.answers.push(true);await p.tap(p.task(),'Mark done');same(p.foot(),['Marked done','Next that needs you (1 left)']);assert.equal(p.at(),'Next that needs you (1 left)');
  await p.next();assert.equal(p.title(),T('Seven'));p.answers.push(true);await p.tap(p.task(),'Cancel task');same(p.foot(),['Cancelled','That was the last one']);await p.tap(p.task(),'Close');assert.equal(p.title(),'');assert.equal(p.run('nxOn()'),false);
  // offered after one of them, and another one opened by hand instead: that is no round, and nothing is asked of it
  at.project=at.fourth.project;p=await open();await row('Nine').click();await p.calm();p.answers.push(true);await p.tap(p.task(),'Mark done');same(p.foot(),['Marked done','Next that needs you (2 left)']);
  p.bar(p.task()).querySelector('button').click();await p.calm();assert.equal(p.title(),T('Nine'),'a second press right after the answer does not go on');
  await p.run('boardOpen('+JSON.stringify(at.fourth.tasks[1])+')');await p.calm();same([p.title(),p.foot(),p.run('nxOn()')],[T('Ten'),null,false]);await p.tap(p.task(),'Close');
  // a plan closes its own page when it is started: the next one is offered in a small box
  at.project=at.plan.project;p=await open();await go().click();await p.calm();const pd=p.$('board-plan-dialog');assert(pd&&pd.open,p.title()+p.said.join());same(p.bar(pd).children.map(x=>x.textContent),['1 left after this','Skip for now']);assert.equal(p.at(),'Plan: '+T('Shop page'));
  await p.tap(pd,'Start with 4 tasks');assert(!pd.open&&p.box().open,p.said.join());assert.equal(p.title(),'Started: 4 tasks on the board');assert.equal(p.at(),'Next that needs you (1 left)');await wait(420);await p.press('n');assert.equal(p.title(),T('Eight'));assert(!p.box().open);
  p.answers.push(true);await p.tap(p.task(),'Mark done');await p.next();assert.equal(p.title(),'Nothing waits for you');assert.match(p.box().textContent,/Plan: Shop page .*Started: 4 tasks on the board.*Eight/);
  // Approvals, Show changes: Send back asks for words and keeps them when they could not go; Approve asks the page's own question; History has neither
  const item=async()=>(await ask('approvals_inbox')).waiting.find(x=>x.id===at.third.change),show=async()=>{p.env.it=await item();await p.run('approvalsShowChanges(it)');await p.calm()};
  await show();same(p.diff.querySelectorAll('.nx-answer').map(b=>b.textContent),['Send back','Approve']);
  p.h.down=/decision_request_changes/;p.answers.push('Shorter, please');await p.tap(p.diff,'Send back');assert.match(p.said.at(-1),/Could not reach/);p.h.down=null;p.answers.push('Shorter, please');await p.tap(p.diff,'Send back');await p.calm();
  assert.equal(p.asked.at(-1).value,'Shorter, please');assert.match(p.said.at(-1),/^Sent to .*keeps waiting/);assert(!p.diff.open);
  await show();{const g=p.run('nxView().g'),seen=g.seen;g.seen='';await p.tap(p.diff,'Approve');assert.match(p.said.at(-1),/not on show any more, so nothing was decided/);assert(await item());g.seen=seen}
  p.answers.push(false);await p.tap(p.diff,'Approve');assert(p.diff.open);assert.equal(p.asked.at(-1).title,'Approve this change?');assert(await item());
  p.answers.push(true);await p.tap(p.diff,'Approve');await p.calm();assert(!p.diff.open);assert.equal(await item(),undefined);assert(p.h.calls.some(c=>c[0]==='approval_approve'&&/^[0-9a-f]{32}$/.test(c[1].seen||'')));
  console.log('go through, live: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
