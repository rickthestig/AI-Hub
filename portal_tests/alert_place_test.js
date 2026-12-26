// node portal_tests/alert_place_test.js (hub_tests/true_alerts_cases.py runs it)
// Hub 1.262.0: a tapped alert opens the thing it is about (static/js/alert-place.js with the real static/js/route.js), and the list with one word when the thing is
// gone, but not when the hub cannot be asked; a person's own page; and Always on, or comes and goes (static/js/computer-use.js).
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const PRE=`window.alertPlaceGo=undefined;var opened=[],setTimeout=f=>{Promise.resolve().then(f);return 1},clearTimeout=()=>{},setInterval=()=>0;
 function bar(keys){const t={current:keys[0],buttons:keys.map(k=>({dataset:{tab:k},hidden:false})),select(k){t.current=k}};return t}
 var viewTabSets={connections:bar(['computers','add','apps','tasks']),board:bar(['tasks','completed','lessons'])},SETTINGS_TABS=[['general','General'],['approvals','Approvals']],settingsTabs=bar(['general','approvals']);
 function openHubSettings(t){view('settings');settingsTabs.select(t||settingsTabs.current)}
 var statusAt='';async function statusGo(at){statusAt=at==='wrong'?at:'';view('status')}
 async function boardOpen(id){const t=await api('board_task_get',{id});opened.push('task '+t.id)}
 async function approvalsDecisionOpen(k){const t=await api('decision_page',{key:k});opened.push('decision '+t.key)}
 function talkShow(id){view('talk');opened.push('talk '+(id||''))}
 async function pplOpen(id){await api('people_task_get',{id});opened.push('person '+id)}
 async function laterOpen(id){await api('later_read',{id});opened.push('later '+id)}
 async function recipeFlowOpen(r){opened.push('flow '+r.name)}
 async function connectionsLoad(){}
 var connDetails=new Map([['k1',{}]]);function connShow(k){opened.push('computer '+k)}
 async function openProject(id){await api('get_project',{project_id:id});view('detail');current={id,revision:1,selected_revision:1};opened.push('project '+id)}
 var detailPane='overview';function showPane(p){detailPane=p}
 var hubHealth={last:{left:[{id:'left-one'}]}};`;
function portal(answers={},more=[]){
  const p=env([],{pre:'var window=globalThis;'+PRE,ids:{'detail-tabs':'div','routine-list':'div'}});
  p.run(`var stack=[{hash:'',state:null}],pos=0,location={pathname:'/ai/',search:'',get hash(){return stack[pos].hash}};var addEventListener=()=>{};
   var history={get state(){return stack[pos].state},replaceState(s,t,u){const i=u.indexOf('#');stack[pos]={hash:i<0?'':u.slice(i),state:s}},pushState(s,t,u){const i=u.indexOf('#');stack.length=pos+1;stack.push({hash:i<0?'':u.slice(i),state:s});pos++}};
   var ANSWERS=${JSON.stringify(answers)};auto=(op,a)=>{const x=ANSWERS[op];if(x===undefined)return {};if(x&&x.error)throw Error(x.error);return x}`);
  for(const f of more)p.load(f);p.load('js/alert-place.js');p.load('js/route.js');p.run('routeReady=true;currentView="home"');
  p.go=async h=>{p.run(`routeRun(${JSON.stringify(h)})`);await settle(900);return {opened:[...p.run('opened')],said:[...p.run('toasts')],view:p.run('currentView'),hash:p.run('location.hash')}};
  return p;
}
const SETTLED='That is already settled.';
async function opens(){
  for(const [h,answers,want,view] of [
    ['#board/task/bt_1',{board_task_get:{id:'bt_1'}},'task bt_1','board'],
    ['#decision/deploy%3Aab',{decision_page:{key:'deploy:ab'}},'decision deploy:ab','home'],
    ['#talk/tk_0123456789abcdef',{},'talk tk_0123456789abcdef','talk'],
    ['#board/person/pt_1',{},'person pt_1','board'],
    ['#connections/later/ls1',{},'later ls1','connections'],
    ['#connections/computers/k1',{},'computer k1','connections'],
    ['#connections/flow/r1',{routines_list:{routines:[{id:'r1',name:'Night build'}]}},'flow Night build','connections'],
    ['#project/site/settings/at/deps-panel',{},'project site','detail'],
  ]){const got=await portal(answers).go(h);assert.deepEqual(got.opened,[want],h);assert.deepEqual(got.said,[],h);assert.equal(got.view,view,h)}
}
async function gone(){
  for(const [h,answers,view,tab] of [
    ['#board/task/bt_9',{board_task_get:{error:'No such board task'}},'board',''],
    ['#decision/deploy%3Ano',{decision_page:{error:'No such decision: it may never have waited here'}},'settings','approvals'],
    ['#project/none',{get_project:{error:'Project not found'}},'projects',''],
    ['#talk/tk_0123456789abcdef',{talk_get:{error:'No such conversation of yours'}},'talk',''],
    ['#board/person/pt_9',{people_task_get:{error:'That task is not here any more'}},'board',''],
    ['#connections/flow/r9',{routines_list:{routines:[]}},'connections','tasks'],
    ['#connections/tasks/r9',{routines_list:{routines:[]}},'connections','tasks'],
    ['#connections/computers/k9',{},'connections','computers'],
    ['#status/wrong/home-silent%3Ax',{},'status',''],
  ]){
    const p=portal(answers),got=await p.go(h);assert.deepEqual(got.said,[h.startsWith('#project/')?'That project is not here. It may have been removed or renamed.':SETTLED],h+' once');assert.equal(got.view,view,h);assert.notEqual(got.hash,h,h+': the address is the list');
    if(tab&&view==='settings')assert.equal(p.run('settingsTabs.current'),tab);else if(tab)assert.equal(p.run('viewTabSets.connections.current'),tab);
  }
  const left=await portal().go('#status/wrong/left-one');assert.deepEqual(left.said,[],'left for a while is not settled');
  // as the page has it: static/js/board-views.js wraps the opening of a task, and an empty pop-up is no answer
  const real=portal({board_task_get:{error:'No such board task'}},['js/board-views.js']),at=await real.go('#board/task/bt_000000000000');
  assert.deepEqual([at.said,at.view,at.hash],[[SETTLED],'board','#board']);assert(!real.nodes['board-task-dialog']);
  // the hub cannot be asked: nothing is said to be settled
  const down=await portal({board_task_get:{error:'Failed to fetch'}}).go('#board/task/bt_1');assert.deepEqual(down.said,['Failed to fetch']);
}
async function ownPage(){
  const make=(hash,hidden)=>{const p=env([],{pre:`var window=globalThis,setTimeout=f=>{Promise.resolve().then(f);return 1},setInterval=()=>0,addEventListener=()=>{},location={hash:${JSON.stringify(hash)},pathname:'/ai/me',search:''},history={state:null,replaceState(s,t,u){location.hash=''}};`,ids:{'me-notice':'div','me-people-panel':'section'}});
    p.nodes['me-people-panel'].hidden=hidden;p.nodes['me-people-panel'].scrollIntoView=()=>p.run('var shown=1');p.run('var shown=0');p.load('js/alert-place.js');return p};
  let p=make('#me-people-panel',false);await settle(900);assert.equal(p.run('shown'),1);assert.deepEqual([...p.run('toasts')],[]);assert.equal(p.run('location.hash'),'');
  p=make('#me-people-panel',true);await settle(900);assert.equal(p.run('shown'),0);assert.deepEqual([...p.run('toasts')],[SETTLED]);
  p=make('#allow/x',true);await settle(900);assert.deepEqual([...p.run('toasts')],[]);
}
async function use(){
  const p=env([],{pre:'var window=globalThis,setInterval=()=>0;'});p.load('js/computer-use.js');
  const now=p.run('Date.now()')/1000,word=(uses,ago,extra={})=>p.run(`window.computerUse.word(${JSON.stringify({uses,last_seen:ago===null?null:now-ago,...extra})})`);
  assert.equal(word('sleeps',60),'');assert.equal(word('sleeps',7300),'off for 2 hours, comes and goes');assert.equal(word('on',3*86400),'off for 3 days');assert.equal(word('on',null),'never seen');assert.equal(word('on',7300,{clients:[{last_seen:now}]}),'','the newest of its keys');
  const f=p.run(`window.computerUse.field({id:'pc-1',name:'laptop',uses:'on'})`);p.main.append(f);const s=p.walk(f).find(n=>n.tag==='select');
  assert.equal(s.value,'on');assert.match(p.flat(f),/Always on/);s.value='sleeps';s.onchange();await settle();assert.equal(JSON.stringify(p.run('held.computer_use_set[0].a')),'{"id":"pc-1","uses":"sleeps"}');assert.match(p.flat(f),/waited an hour/);
  s.value='on';s.onchange();await settle();assert.equal(p.run('held.computer_use_set.length'),1,'one at a time');p.run('held.computer_use_set[0].y({})');await settle();assert.equal(p.run('held.computer_use_set.length'),2,'and the last choice counts');
  p.run("held.computer_use_set[1].n(Error('no connection'))");await settle();assert.equal(s.value,'sleeps','refused: not shown as made');assert.match([...p.run('toasts')].join(),/no connection/);
}
(async()=>{for(const f of [opens,gone,ownPage,use]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('alert place: ok')})().catch(e=>{console.error(e);process.exit(1)});
