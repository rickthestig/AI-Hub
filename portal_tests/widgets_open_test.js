// What a widget opens, ready-made widgets, limits and copies (hub 1.240.0; static/js/widgets-open.js with widgets.js): node
// portal_tests/widgets_open_test.js, run by hub_tests/widget_ready_cases.py when node is installed. A stand-in portal and a stand-in own page read
// widgets from made-up answers; the test presses rows, numbers, bars and parts and looks at where they lead.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page}=require('./smalls_env.js');
const plain=x=>JSON.parse(JSON.stringify(x)),same=(a,b,m)=>assert.deepEqual(plain(a),plain(b),m);
const COLS=o=>Object.entries(o).map(([id,label])=>({id,label}));
const SOURCES=[
  {id:'projects',label:'Projects',text:'',op:'list_projects',filters:['words'],displays:['list','number','table'],needs:[],columns:COLS({project:'Project',revision:'Revision',when:'Last save'}),by:'',days:false},
  {id:'saves',label:'Saves',text:'',op:'project_activity_summary',filters:['project','days'],displays:['number','bars','chart','list','table'],needs:[],columns:COLS({project:'Project',saves:'Saves'}),by:'day',days:true},
  {id:'board',label:'Board',text:'',op:'board_list',filters:['project'],displays:['list','number','table','chart'],needs:[],columns:COLS({task:'Task',where:'Where',when:'Updated'}),by:'where',days:true},
  {id:'audit',label:'Audit trail',text:'',op:'audit_trail_list',filters:['project','person','words','days'],displays:['list','table','number','chart'],needs:[],columns:COLS({call:'Call',outcome:'Outcome',who:'Who',when:'When'}),by:'outcome',days:true},
  {id:'handoffs',label:'Quick tasks',text:'',op:'prompt_handoffs_list',filters:['words'],displays:['list','number','table','chart'],needs:[],columns:COLS({task:'Task',state:'State',to:'To',when:'When'}),by:'state',days:true},
  {id:'computers',label:'Computers',text:'',op:'computers_list',filters:['words'],displays:['list','number','table','chart'],needs:[],columns:COLS({computer:'Computer',now:'Now',when:'Last seen'}),by:'now',days:false},
  {id:'memories',label:'Memories',text:'',op:'memory_find',filters:['words'],displays:['list'],needs:['words'],columns:COLS({memory:'Memory',where:'Where',text:'Text'}),by:'',days:false},
  {id:'file',label:'A file',text:'',op:'read_file',filters:['project','path'],displays:['text'],needs:['project','path'],columns:[],by:'',days:false},
  {id:'cost',label:'Cost and tokens',text:'',op:'usage_cost',filters:['project','days'],displays:['number','bars','chart','table'],needs:[],columns:COLS({project:'Project',agent:'Agent',model:'Model',cost:'Cost',tokens:'Tokens'}),by:'day',days:true,measures:['cost','tokens']}];
const READY=[{id:'board-by-status',text:'How the open board tasks are spread',spec:{kind:'data',title:'Board by status',size:'small',source:'board',filters:{},display:'chart',refresh:300,rows:5,chart:'donut',by:'where'}},
  {id:'failed',text:'Calls that failed',spec:{kind:'data',title:'Failed calls this week',size:'small',source:'audit',filters:{days:7},display:'number',refresh:300,rows:5,where:[{column:'outcome',how:'is',value:'failed'}],limits:{warn:1,bad:50,way:'up'}}}];
function start(opts={}){
  const me=!!opts.me,w=opts.page||(me?'me':'projects'),env_=page({globals:{MutationObserver:function(){this.observe=()=>{}},requestAnimationFrame:()=>1,cancelAnimationFrame(){},matchMedia:()=>({matches:true}),getComputedStyle:()=>({columnGap:'24px'}),URL,encodeURIComponent,innerHeight:900}});
  const {env,body,make,run,load,main}=env_,calls=[],went=[];
  // A name's own global object: `window.x` and `x` are one, as in a browser.
  const answers={list_projects:[{id:'p1',name:'Hub <b>#board</b>',revision:4,updated:1766290000},{id:'p2',name:'Lab',revision:2,updated:1766200000}],...opts.answers};
  env.api=async(op,args)=>{calls.push([op,plain(args||{})]);if(!(op in answers))throw Error('Unknown operation '+op);const a=answers[op];return typeof a==='function'?a(args||{}):a};
  if(me){
    body.className='me-page';body.classList.contains=c=>c==='me-page';
    for(const [id,h] of [['me-allow-panel',''],['me-projects-panel','me-projects-h'],['me-keys-panel','me-keys-h'],['me-usage-panel','me-usage-h'],['me-approvals-panel','me-approvals-h']]){const s=make('section');s.id=id;if(h){const t=make('h2');t.id=h;t.getClientRects=()=>[1];t.focus=()=>went.push('focus '+h);s.append(t)}main.append(s)}
    env.openProject=p=>went.push('project '+p.id+' '+p.name);
  }else{
    const over=make('div');over.id='home-overview';main.append(over);body.dataset.view='home';
    for(const t of ['projects','connections','board','skills','memories','status','settings']){const b=make('button');b.id=t+'-tab';b.hidden=(opts.hide||[]).includes(t);main.append(b)}
    Object.assign(env,{routeGo(){},openHubSettings:(...a)=>went.push('settings '+a.join(' ')),approvalsWidgetGo:id=>went.push('approval '+id),openSearchHit:(k,h)=>went.push(k+' '+h.name),openFoundFile:f=>went.push('file '+[f.project,f.revision,f.path].join(' ')),
      connections:async()=>{went.push('connections')},auditTrailEntry:e=>{const n=make('div');n.textContent='entry '+e.id;return n},auditTrailNow:{built:false,names:{}},connDetails:new Map([['k9',{}]]),connShow:k=>went.push('key '+k),viewTabSets:{},
      statusPage:async()=>{env.currentView='status'},popupOpen:k=>went.push('popup '+k),currentView:'home'});
    const tokens=make('div');tokens.id='tokens';main.append(tokens);
  }
  const widgets=(opts.widgets||[]).map((spec,i)=>({id:'w_'+i,spec:{kind:'data',size:'small',filters:{},refresh:0,rows:5,title:'Widget '+i,...spec},mine:true,shared:false,by:'x',usable:true,why:'',updated:1,locked:false,...(opts.each||{})}));
  const lay={...(w==='projects'?{v:2}:{}),order:widgets.map(x=>x.id),size:{},removed:[],hidden:{},place:{},came:'yours'};
  const state=()=>plain({mode:'single',surface:me?'me':'portal',pages:[{id:w,name:'x'}],may:{build:true,hub:false,share:false},count:{mine:widgets.length,max:40},sources:SOURCES,ready:opts.ready===undefined?READY:opts.ready,defaults:{[w]:[]},home:{},layouts:{[w]:lay},widgets});
  answers[me?'me_widgets_get':'widgets_get']=state;answers[me?'me_widget_save':'widget_save']=state;
  for(const f of ['widget-grid','widgets-arrange','widgets-open','widgets'])load('js/'+f+'.js');
  const flush=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};
  const all=n=>env_.walk(n),slot=i=>all(body).find(n=>n.dataset&&n.dataset.widgetId==='w_'+i),dialog=()=>all(body).find(n=>n.tag==='dialog'),text=n=>env_.walk(n).filter(x=>!x.children.length).map(x=>x.textContent).join(' ').replace(/\s+/g,' ').trim();
  const links=n=>all(n).filter(x=>x.tag==='a'||x.tag==='button'),press=async(n,ev={})=>{const e={preventDefault(){e.stopped=true},...ev};n.onclick(e);await flush();return e};
  const words=n=>links(n).map(x=>text(x)).filter(Boolean),find=(n,t)=>links(n).find(x=>text(x)===t||x.attrs['aria-label']===t);
  return {...env_,env,calls,went,slot,dialog,all,links,press,words,find,text,flush,async go(){env_.fire(env,'load');await env_.advance(1);await flush();await flush()}};
}
const now=1766300000,BOARD={columns:{todo:[{id:'t1',title:'Write it',updated:now-60}],underway:[{id:'t2',title:'Build it',updated:now-90}],review:[{id:'t3',title:'Read it',updated:now-99},{id:'t4',title:'Try it',updated:now-99}],needs_you:[]}};
const ENTRIES=[['ok','p1',60],['failed','p1',120],['failed','p9',86400*2]].map(([outcome,project,s],i)=>({id:i+1,op:'patch_files',target:'',project,outcome,person:'Sam',at:now-s}));
const COST={days:['2025-12-19','2025-12-20','2025-12-21'],unpriced_tokens:12000,rows:[{project:'p1',project_name:'Hub',agent:'claude',model:'m-1',cost:3.5,tokens:21000,unpriced_tokens:12000,per_day:[[0,1.5,1000],[2,2,20000]]},{project:'gone',project_name:'A deleted project',agent:'codex',model:'m-2',cost:0.25,tokens:900,per_day:[[2,0.25,900]]}]};
async function portal(){
  const t=start({answers:{board_list:BOARD,audit_trail_list:a=>({entries:a.outcome?ENTRIES.filter(e=>e.outcome===a.outcome):ENTRIES,more:false}),project_activity_summary:{p1:[now-60,now-120,now-86400],p2:[now-90]},usage_cost:COST,
      computers_list:[{id:'pc-1',name:'Desk',last_seen:now-10,clients:[{id:'k1'}]},{id:'',name:'New',last_seen:0,clients:[{id:'k9'}]}],memory_find:[{name:'A fact',hub_wide:true,project_id:'',body:'x'}],read_file:{text:'one',total_lines:200,revision:4}},
    widgets:[{source:'projects',display:'list',rows:1},{source:'board',display:'chart',chart:'donut',by:'where',title:'Board by status'},{source:'saves',display:'bars'},{source:'audit',display:'table'},
      {source:'audit',display:'number',where:[{column:'outcome',how:'is',value:'failed'}],filters:{days:7},limits:{warn:2,bad:50,way:'up'}},{source:'computers',display:'table'},{source:'memories',display:'list',filters:{words:'x'}},
      {source:'file',display:'text',filters:{project:'p1',path:'docs/a.md'}},{source:'cost',display:'bars',measure:'cost'},{source:'cost',display:'chart',chart:'bars',by:'model',measure:'tokens'},{source:'computers',display:'number',limits:{warn:3,bad:1,way:'down'}},{source:'cost',display:'table',measure:'cost'},
      {source:'board',display:'chart',chart:'line',by:'day'}]});
  await t.go();
  // A row is a real link to its place, made from its id; "+1 more" opens every row, with a way on to the page.
  const [name,more]=t.links(t.slot(0));same([name.tag,name.href,t.text(name)],['a','#project/p1','Hub <b>#board</b>']);same(t.text(more),'+1 more');
  await t.press(more);let d=t.dialog();assert.ok(d.open);
  same(t.links(d).filter(n=>n.tag==='a').map(n=>[t.text(n),n.href]),[['Hub <b>#board</b>','#project/p1'],['Lab','#project/p2'],['Open Projects','#projects']]);
  const link=t.find(d,'Lab');let e=await t.press(link,{ctrlKey:true});assert.ok(d.open&&!e.stopped,'a new tab leaves the pop-up');e=await t.press(link);assert.ok(!d.open&&!e.stopped,'the browser follows the address, the pop-up closes');
  // A part of the donut: the rows with that value, and the condition said; its tasks are links.
  await t.press(t.find(t.slot(1),'Where in review: 2'));assert.match(t.text(d),/Board by status Only where Where is "in review"\./);
  same(t.links(d).filter(n=>n.tag==='a').map(n=>n.href),['#board/task/t3','#board/task/t4','#board']);
  const part=t.all(t.slot(1)).find(n=>n.tag==='circle'&&/is-live/.test(n.attrs.class));d.close();t.fire(part,'click');await t.flush();assert.ok(d.open,'a mouse presses the ring itself');d.close();
  // Bars: one stop, the arrows go through the days that have something, Enter opens that day with that day's numbers.
  const hits=t.all(t.slot(2)).filter(n=>n.attrs.class==='widget-hit');same(hits.map(n=>n.attrs.tabindex),['-1','0']);assert.match(hits[1].attrs['aria-label'],/^2025-12-2\d: 3$/);
  t.fire(hits[1],'keydown',{key:'ArrowLeft'});same(hits.map(n=>n.attrs.tabindex),['0','-1']);assert.ok(hits[0].focused);
  t.fire(hits[1],'keydown',{key:'Enter'});await t.flush();assert.match(t.text(d),/On 2025-12-2\d\./);same(t.all(d).filter(n=>n.tag==='tr').slice(1).map(tr=>tr.children.map(td=>t.text(td))),[['Hub <b>#board</b>','2'],['Lab','1']]);d.close();
  await t.press(t.links(t.slot(2)).pop());same(t.all(d).filter(n=>n.tag==='tr').length,3,'the line under the bars: every day');d.close();
  assert.equal(t.all(t.slot(12)).filter(n=>n.attrs.class==='widget-hit').length,1,'a line has its days too');
  // The first cell of a table; an audit entry opens in the pop-up itself, with its project only where the viewer has it.
  await t.press(t.links(t.slot(3))[0]);assert.match(t.text(d),/Audit trail entry entry 1/);same(t.words(d),['Open the project','Open the audit trail','Close']);
  await t.press(t.find(d,'Open the audit trail'));same(t.went.pop(),'settings security settings-audit');assert.ok(!d.open);
  await t.press(t.links(t.slot(3))[2]);same(t.words(d),['Open the audit trail','Close'],'a project the viewer does not have is no link');d.close();
  // A number: what it counts, its limit in color, mark and words, and the rows behind it.
  const num=t.slot(4);assert.match(t.text(num),/2 entries that match ▲ Warning: at or above 2/);assert.ok(t.all(num).some(n=>n.className==='widget-number is-warn'));
  assert.equal(t.calls.filter(c=>c[0]==='audit_trail_list'&&c[1].outcome==='failed'&&c[1].limit===500&&c[1].since>now-8*86400).length,1);
  await t.press(t.links(num)[0]);assert.match(t.text(d),/2 entries that match\. Only where Outcome is "failed"\./);d.close();
  assert.match(t.text(t.slot(10)),/1 of 2 computers online ✕ Bad: at or below 1/);
  // A computer: Connect devices at its key; a memory, a file.
  await t.press(t.find(t.slot(5),'New'));same(t.went.splice(0),['connections','key k9']);
  await t.press(t.find(t.slot(6),'A fact'));await t.press(t.find(t.slot(7),'Open the file'));same(t.went.splice(0),['memories A fact','file p1 4 docs/a.md']);
  // Cost: money for a day, tokens by model, what has no price said, and no link for a project that is gone.
  assert.match(t.text(t.slot(8)),/\$3\.75 in 3 days · highest \$2\.25 12K tokens have no price/);
  const day=t.all(t.slot(8)).filter(n=>n.attrs.class==='widget-hit').pop();same(day.attrs['aria-label'],'2025-12-21: $2.25');t.fire(day,'click');await t.flush();
  same(t.all(d).filter(n=>n.tag==='tr').slice(1).map(tr=>tr.children.map(td=>t.text(td))),[['Hub','claude','m-1','$2.00','20K'],['A deleted project','codex','m-2','$0.25','900']]);
  same(t.words(d),['Hub','Open Usage and cost','Close']);await t.press(t.find(d,'Open Usage and cost'));same(t.went.splice(0),['popup usage-cost']);
  same(t.words(t.slot(9)),['m-1 21K','m-2 900']);assert.match(t.text(t.slot(11)),/Tokens Hub claude m-1 \$3\.50 21K/);
  // While the page is arranged nothing reacts.
  const chip=t.all(t.body).find(n=>/widgets-arrange/.test(n.className));t.all(t.body).filter(n=>n.className==='widgets-grid').forEach(n=>n.clientWidth=1176);await chip.onclick();await t.flush();
  assert.ok(t.all(t.body).some(n=>n.className==='widget-frame'),'arranging');
  e=await t.press(t.links(t.slot(0)).find(n=>n.tag==='a'));assert.ok(e.stopped);await t.press(t.links(t.slot(4)).pop());t.fire(t.all(t.slot(8)).filter(n=>n.attrs.class==='widget-hit').pop(),'click');await t.flush();assert.ok(!d.open);
}
async function roles(){   // a page this role does not have: its rows stay plain text, and no button leads there
  const t=start({hide:['board','status'],answers:{board_list:BOARD,usage_cost:COST},widgets:[{source:'board',display:'list'},{source:'board',display:'number'},{source:'cost',display:'number',measure:'cost'}]});await t.go();
  same(t.links(t.slot(0)).length,0);assert.match(t.text(t.slot(0)),/Write it/);await t.press(t.links(t.slot(1))[0]);same(t.words(t.dialog()),['Close']);
  t.dialog().close();await t.press(t.links(t.slot(2))[0]);same(t.words(t.dialog()),['Hub','Close']);
}
async function building(){
  const t=start({answers:{board_list:BOARD,audit_trail_list:{entries:ENTRIES,more:true}},widgets:[{source:'projects',display:'list',title:'My projects'}]});await t.go();
  const custom=()=>t.all(t.body).find(n=>/widgets-customize/.test(n.className)).onclick();
  await custom();await t.press(t.find(t.dialog(),'Duplicate My projects'));
  const saved=()=>t.calls.filter(c=>c[0]==='widget_save').pop()[1];same([saved().beside,saved().page,saved().spec.title,saved().spec.source],['w_0','projects','My projects (copy)','projects']);
  const asked=t.find(t.dialog(),'Add widget');t.document.activeElement=asked;await t.press(asked);assert(t.links(t.dialog()).concat(t.dialog().querySelectorAll('h2')).some(n=>n.id==='widgets-dialog-title'&&n.focused),'1.258.1: the keyboard is on the new heading, not on a button that is gone');same(t.links(t.dialog()).filter(n=>/widget-ready-one/.test(n.className)).map(n=>t.text(n.children[0])),['My projects','Board by status','Failed calls this week']);
  await t.press(t.links(t.dialog()).find(n=>t.text(n).startsWith('Failed calls')));await t.advance(500);
  assert.match(t.text(t.dialog()),/2\+ entries that match ▲ Warning/);   // the hub has more than it sent
  assert.ok(!t.links(t.all(t.dialog()).find(n=>/widget-preview/.test(n.className))).length,'a preview opens nothing');
  const input=l=>t.all(t.dialog()).find(n=>n.tag==='label'&&n.textContent===l).children[0];same([input('Warn at').value,input('Bad at').value],[1,50]);
  input('Bad at').value='';input('Bad at').oninput();input('Warn at').value='7.5';input('Warn at').oninput();
  t.dialog().reportValidity=()=>true;t.all(t.dialog()).find(n=>n.tag==='form').reportValidity=()=>true;
  await t.press(t.find(t.dialog(),'Save and add'));same(saved(),{spec:{...READY[1].spec,limits:{way:'up',warn:7.5}},page:'projects'});
  // The same copy from Arrange: the Options of a widget's bar.
  t.dialog().close();t.all(t.body).filter(n=>n.className==='widgets-grid').forEach(n=>n.clientWidth=1176);await t.all(t.body).find(n=>/widgets-arrange$/.test(n.className)).onclick();await t.flush();
  const was=t.calls.length;t.all(t.slot(0)).find(n=>n.className==='widget-more').onclick();await t.press(t.find(t.dialog(),'Duplicate'));
  same(t.calls.slice(was).filter(c=>c[0]==='widget_save').map(c=>c[1].beside),['w_0']);assert.ok(!t.dialog().open);
  // Straight to an empty builder where the hub offers nothing to start from (an older hub has no copies either).
  const old=start({ready:null,answers:{},widgets:[{source:'projects',display:'list',title:'My projects'}]});await old.go();
  await old.all(old.body).find(n=>/widgets-customize/.test(n.className)).onclick();assert.ok(!old.find(old.dialog(),'Duplicate My projects'));
  await old.press(old.find(old.dialog(),'Add widget'));await old.press(old.find(old.dialog(),'Build your own'));assert.match(old.text(old.dialog()),/Live data from this hub/);
}
async function mine(){   // a person's own page: its own parts and nothing else
  const t=start({me:true,answers:{project_activity_summary:{p1:[now-60]},computers_list:[{id:'pc-1',name:'Desk',last_seen:now-10,clients:[]}],memory_find:[{name:'A fact',hub_wide:true,body:'x'}],me_approvals:{waiting:[{id:'deploy:1',what:'send it',at:now}]}},
    widgets:[{source:'projects',display:'list'},{source:'computers',display:'number'},{source:'memories',display:'list',filters:{words:'x'}},{source:'computers',display:'list'}]});await t.go();
  assert.ok(!t.all(t.body).some(n=>n.tag==='a'),'no address of the portal');
  await t.press(t.find(t.slot(0),'Lab'));same(t.went.splice(0),['project p2 Lab']);
  same(t.links(t.slot(2)).length,0,'a memory has no page here');
  await t.press(t.find(t.slot(3),'Desk'));same(t.went.splice(0),['focus me-keys-h']);
  await t.press(t.links(t.slot(1))[0]);await t.press(t.find(t.dialog(),'Open Your computers and apps'));same(t.went.splice(0),['focus me-keys-h']);assert.ok(!t.dialog().open);
}
// A limit about a number the hub did not count to the end says so, and one that is reached whatever is left stays reached.
async function limits(){
  const entries=n=>Array.from({length:n},(_,i)=>({id:n-i,op:'x',target:'',project:'p1',outcome:'failed',person:'Sam',at:now-i})),audit=(l,where)=>({source:'audit',display:'number',filters:{days:7},limits:l,...(where?{where}:{})});
  let t=start({answers:{audit_trail_list:a=>({entries:entries(a.limit),more:true})},widgets:[audit({warn:1000,bad:2000,way:'up'}),audit({warn:10,way:'up'},[{column:'who',how:'is',value:'Nobody'}]),audit({bad:600,way:'down'}),audit({warn:400,bad:900,way:'up'}),audit({bad:300,way:'down'})]});await t.go();
  assert.match(t.text(t.slot(0)),/500\+ .* \? Not known: only the newest 500 were counted$/);assert.ok(t.all(t.slot(0)).some(n=>n.className==='widget-number is-unknown'));
  assert.match(t.text(t.slot(1)),/^Widget 1 0\+ .* \? Not known: only the newest 500/);assert.match(t.text(t.slot(2)),/\? Not known/);
  assert.match(t.text(t.slot(3)),/▲ Warning: at or above 400$/);assert.match(t.text(t.slot(4)),/✓ Fine: above 300$/);
  // Quick tasks: the open ones are asked for first, so the number is whole as soon as a finished one came along.
  const tasks=(open,all)=>a=>Array.from({length:Math.min(a.limit,all)},(_,i)=>({id:'h'+i,prompt:'x',status:i<open?'pending':'done',created:now-i}));
  for(const [open,all,want] of [[900,900,/^Widget 0 200\+ quick tasks waiting \? Not known: only the newest 200 were counted$/],[3,900,/^Widget 0 3 quick tasks waiting ✓ Fine: below 250$/],[3,5,/^Widget 0 3 quick tasks waiting ✓ Fine/]]){
    t=start({answers:{prompt_handoffs_list:tasks(open,all)},widgets:[{source:'handoffs',display:'number',limits:{warn:250,way:'up'}},{source:'handoffs',display:'list'}]});await t.go();assert.match(t.text(t.slot(0)),want);
    same(t.calls.filter(c=>c[0]==='prompt_handoffs_list').map(c=>c[1]),[{limit:200,waiting_first:true},{limit:50}]);
  }
  // Money: added up to four places, and with more figures where the number and its limit would read the same.
  const row=(o)=>({project:'p1',project_name:'Hub',agent:'a',model:'m',cost:0,tokens:1,unpriced_tokens:0,per_day:[],...o}),cost=(rows,...l)=>start({answers:{usage_cost:a=>({days:['2025-12-21'],unpriced_tokens:rows.reduce((n,r)=>n+r.unpriced_tokens,0),rows:rows.filter(r=>!a.project||r.project===a.project)})},widgets:l.map(x=>({source:'cost',display:'number',measure:'cost',...x}))});
  t=cost(Array.from({length:8},(_,i)=>row({agent:'a'+i,cost:0.1})),{limits:{warn:0.8,way:'up'}});await t.go();assert.match(t.text(t.slot(0)),/^Widget 0 \$0\.80 .* ▲ Warning: at or above \$0\.80$/);
  t=cost([row({cost:0.7996,tokens:19600})],{limits:{warn:0.8,way:'up'}},{limits:{warn:0.2,bad:0.8,way:'up'}},{measure:'tokens',limits:{warn:20000,way:'up'}});await t.go();
  assert.match(t.text(t.slot(0)),/^Widget 0 \$0\.7996 .* ✓ Fine: below \$0\.8000$/);assert.match(t.text(t.slot(1)),/^Widget 1 \$0\.7996 /);assert.match(t.text(t.slot(2)),/^Widget 2 19,600 tokens .* ✓ Fine: below 20,000$/);
  t=cost([row({tokens:999999}),row({project:'p2',tokens:999499}),row({project:'p3',tokens:2.04e6}),row({project:'p4',tokens:999999999})],...['p1','p2','p3','p4'].map(project=>({measure:'tokens',filters:{project}})));await t.go();
  same([0,1,2,3].map(i=>t.text(t.slot(i)).split(' ')[2]),['1M','999K','2M','1B']);
  // One project: asked of the hub, and what has no price is counted for the rows the widget counts.
  t=cost([row({cost:3.5}),row({project:'p2',project_name:'Lab',agent:'b',unpriced_tokens:12000})],{filters:{project:'p1'}},{filters:{project:'p2'}},{},{where:[{column:'agent',how:'is',value:'a'}]});await t.go();
  same(t.calls.filter(c=>c[0]==='usage_cost').map(c=>c[1]),[{days:14,project:'p1'},{days:14,project:'p2'},{days:14}]);same([0,1,2,3].map(i=>/12K tokens have no price/.test(t.text(t.slot(i)))),[false,true,true,false]);
}
// Reads: twelve widgets share one, a failure is not kept, and one that was under way when a pop-up opened waits for it to close.
async function reading(){
  let t=start({answers:{board_list:BOARD},widgets:Array.from({length:12},()=>({source:'board',display:'number'}))});await t.go();
  same(['list_projects','board_list'].map(op=>t.calls.filter(c=>c[0]===op).length),[1,1]);
  let up=false;t=start({answers:{list_projects:()=>{if(!up)throw Error('busy');return [{id:'p1',name:'Hub',revision:1,updated:now}]},project_activity_summary:{p1:[now]}},widgets:[{source:'saves',display:'list',refresh:30}]});await t.go();
  same(t.links(t.slot(0)).length,0);up=true;await t.advance(60000);same(t.links(t.slot(0)).map(n=>n.href),['#project/p1']);
  for(const bad of [false,true]){
    let n=0,end;const slow=new Promise((y,no)=>end=()=>bad?no(Error('gone')):y(BOARD));
    t=start({answers:{board_list:()=>n++?slow:BOARD},widgets:[{source:'board',display:'number',refresh:30}]});await t.go();await t.advance(45000);
    const opener=t.links(t.slot(0))[0],here=()=>t.all(t.body).includes(opener);await t.press(opener);end();await t.flush();assert.ok(t.dialog().open&&here(),'what opened the pop-up is still there');
    t.dialog().close();await t.flush();assert.ok(!here(),'read again once it closed');assert.match(t.text(t.slot(0)),bad?/Could not read it: gone/:/4 open tasks/);
  }
}
// A press on a chart beside its days opens the nearest one that has something, and nothing twice.
async function nearest(){
  const t=start({answers:{usage_cost:COST},widgets:[{source:'cost',display:'bars',measure:'cost'},{source:'cost',display:'chart',chart:'line',by:'day',measure:'cost'}]});await t.go();
  for(const i of [0,1]){
    const svg=t.all(t.slot(i)).find(n=>n.tag==='svg'&&n.attrs.role==='group'),hits=t.all(svg).filter(n=>n.attrs.class==='widget-hit');hits.forEach((n,j)=>n.getBoundingClientRect=()=>({left:100+40*j,right:104+40*j}));
    for(const [x,day] of [[5,'2025-12-19'],[121,'2025-12-19'],[123,'2025-12-21'],[300,'2025-12-21']]){t.fire(svg,'click',{clientX:x});await t.flush();assert.ok(t.text(t.dialog()).includes('On '+day+'.'),x+': '+day);t.dialog().close()}
    t.fire(svg,'click',{clientX:300,target:hits[0]});await t.flush();assert.ok(!t.dialog().open,'a day answers its own press');
  }
}
// A copy's title is cut between characters, never inside an emoji.
async function copies(){
  const t=start({widgets:[{source:'projects',display:'list',title:'A'.repeat(72)+String.fromCodePoint(0x1f600)+' cost'}]});await t.go();
  await t.all(t.body).find(n=>/widgets-customize/.test(n.className)).onclick();await t.press(t.links(t.dialog()).find(n=>/^Duplicate/.test(n.attrs['aria-label']||'')));
  same(t.calls.filter(c=>c[0]==='widget_save').pop()[1].spec.title,'A'.repeat(72)+String.fromCodePoint(0x1f600)+' (copy)');
}
// 1.306.2: widgets switched on and off over and over, with the hub's real messages (base.js) and the pop-up closed and opened between: every message shows,
// none is an error, the box they show in is never lost, and the hub is sent each choice, which is there again after a reload.
async function switching(){
  const kept={},make=layout=>start({widgets:[{source:'projects',display:'list',title:'Mine one'},{source:'projects',display:'number',title:'Mine two'}],answers:{}});
  const t=make(),env=t.env,box=t.make('div');box.id='notice';t.main.append(box);
  const base=fs.readFileSync(path.join(__dirname,'..','static/js/base.js'),'utf8');env.anim=()=>null;env.SPRING='';
  t.run('{const el=window.el,$=window.$,icon=window.icon;'+base.slice(base.indexOf('const TOAST_MS'),base.indexOf('const API_BAD')).replace(/^const noticeListeners.*$/m,'').replace('const notice=','window.notice=').replace('function noticeBox()','window.noticeBox=noticeBox;function noticeBox()')+'}');
  const ask=env.api,all=env.document.querySelectorAll;let sent=null;
  env.document.querySelectorAll=q=>q==='dialog[open]'?t.all(t.body).filter(n=>n.tag==='dialog'&&n.open).map(n=>{n.matches=()=>true;return n}):all.call(env.document,q);
  env.api=async(op,args)=>{if(/widgets?_(layout_)?set$/.test(op)){sent=plain(args.layout);const s=plain(await ask('widgets_get',{}));s.layouts[args.page]={...s.layouts[args.page],...sent};kept.state=s;return s}
    return op==='widgets_get'&&kept.state?plain(kept.state):ask(op,args)};
  await t.go();
  const open=async()=>{await t.all(t.body).find(n=>/widgets-add/.test(n.className)).onclick();await t.flush()},one=()=>t.links(t.dialog()).find(b=>/^Mine two/.test(t.text(b)));
  const said=()=>t.all(box).filter(n=>/toast-text/.test(n.className)).map(n=>t.text(n)),bad=()=>t.all(box).filter(n=>/toast error/.test(n.className)).length,here=()=>t.all(t.body).includes(box);
  let on=true;
  for(let round=0;round<3;round++){
    await open();
    for(let i=0;i<3;i++){await t.press(one());on=!on;assert.ok(here(),'the box is on the page');assert.equal(bad(),0);assert.ok(said().includes('Mine two is '+(on?'on':'off')+' the page'),said().join('|'));assert.equal(one().attrs['aria-pressed'],String(on));assert.equal(sent.order.includes('w_1'),on)}
    if(round===1)await t.press(t.find(t.dialog(),'Build your own'));   // another part of the same pop-up takes its place
    t.dialog().close();await t.flush();assert.ok(here(),'closing the pop-up leaves the box on the page');assert.equal(box.parentNode,t.main);
  }
  assert.equal(on,false);env.notice('Still heard',true);assert.equal(bad(),1);
  assert.ok(!kept.state.layouts.projects.order.includes('w_1'),'the choice is kept');
}
(async()=>{await switching();await portal();await roles();await building();await mine();await limits();await reading();await nearest();await copies();console.log('widgets open ok')})().catch(e=>{console.log('FAIL '+e.stack);process.exit(1)});
