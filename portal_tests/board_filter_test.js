// node portal_tests/board_filter_test.js (hub_tests/board_arrange_cases.py runs it)
// Hub 1.239.0: the board's filter (static/js/board-filter.js) with the real board.js, board-views.js and route.js: it narrows the loaded tasks in
// every part with counts, says so and clears, never leaves a hidden card ticked, is part of the address, and has named views kept per account.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.env.URLSearchParams=URLSearchParams;p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}}');
  for(const f of ['access-keys','board','prefs','board-views','board-edit','board-arrange','board-filter','task-panel','search-all','route'])p.load('js/'+f+'.js');
  p.run(`var cols={},items=[],account={sync:true,prefs:{}},name='';askText=async o=>{asked.push(o);return name};projects=[{id:'p1',name:'Jobsite'},{id:'p2',name:'Greenhouse'}];
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',project:'p1',updated:1,created_by_label:'me',handoff:'',folders:[],...more});
   auto=(op,a)=>{if(op==='board_list')return {items,columns:cols,counts:Object.fromEntries(Object.entries(cols).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]}};
     if(op==='account_prefs_get')return JSON.parse(JSON.stringify(account));if(op==='account_prefs_set'){Object.assign(account.prefs,a.changes);return JSON.parse(JSON.stringify(account))}
     if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown')return {};throw Error('Unknown operation')};
   boardAgentsState={agents:[{id:'e1',agent:'claude',target:'pc-1',target_label:'laptop (computer)'}],installed:[{agent:'claude',name:'Claude Code'}]};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  p.run(`items=[T('x',{kind:'product',status:'underway',title:'Shop front',parts:{todo:1}}),T('z',{kind:'product',title:'Other item'})];
   cols={todo:[T('a',{title:'Fix login page',priority:1}),T('b',{product:'x',detail:'A basket'}),T('c',{project:'p2',folders:[{state:'needs_ok'}]})],
    underway:[T('u',{status:'underway',handoff:'h',assignee:'e1',pickup:{alert:'stalled',taken_by:'k1',computer:'laptop'}}),T('v',{status:'underway',handoff:'h',assignee:'any:codex@pc-2',project:'p2',pickup:{taken_by:'k2',computer:'server'}})],review:[],
    needs_you:[T('n',{status:'needs_you',result:'Done',project:''})]}`);
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};await draw();
  const panel=p.nodes['board-panel'],cards=()=>p.walk(panel).filter(n=>n.classList.contains('board-card')).map(n=>n.dataset.id).join(),bar=p.nodes['bf-bar'],count=k=>p.walk(p.walk(panel).find(n=>n.dataset&&n.dataset.col===k)).find(n=>n.classList.contains('board-count')).textContent;
  const set=f=>p.run(`bfSet(${JSON.stringify(f)})`),press=async label=>{const b=p.button(bar,label);assert(b,label);await b.onclick({preventDefault(){}});await p.advance(1);await settle()},reads=()=>p.run(`calls.filter(c=>c[0]==='board_list').length`);
  const everything='x,z,a,c,b,u,v,n';assert.equal(cards(),everything);assert.equal(count('todo'),'3');assert(p.nodes['bf-clear'].hidden&&p.nodes['bf-picks'].hidden&&p.nodes['bf-views'].hidden,'nothing touched: one quiet row');
  // Words: all of them, also in the item's title; an item shows with its task; counts say how many of how many; nothing is read again.
  const r=reads(),q=p.nodes['bf-q'];q.value='LOGIN fix';p.fire(q,'input');await p.advance(200);assert.equal(cards(),'a');assert.equal(count('todo'),'1 of 3');assert.equal(count('needs_you'),'0 of 1');assert.equal(p.nodes['bf-said'].textContent,'1 of 6 tasks');assert.match(p.flat('board-cols'),/None match/);
  set({q:'shop'});assert.equal(cards(),'x,b');set({q:'basket'});assert.equal(cards(),'x,b','the item of a task that fits shows too');set({q:'greenhouse'});assert.equal(cards(),'c,v');assert.equal(reads(),r);
  await press('Clear');assert.equal(cards(),everything);assert.equal(count('todo'),'3');assert.equal(q.value,'');
  // The board has only the start of a long detail: the bar says so while words are looked for.
  p.run(`cols.todo[0].detail='x'.repeat(599)+'…'`);await draw();set({q:'login'});assert.match(p.nodes['bf-said'].textContent,/^1 of 6 tasks\. Of a long detail, only the first 600 characters are searched here/);set({me:'1'});assert.doesNotMatch(p.nodes['bf-said'].textContent,/600/);p.run(`cols.todo[0].detail=''`);set({});await draw();
  // The chips.
  await press('Needs me');assert.equal(cards(),'c,n');assert.equal(p.button(bar,'Needs me').attrs['aria-pressed'],'true');await press('Needs me');await press('Stuck');assert.equal(cards(),'u');await press('Stuck');
  await press('More filters');assert(!p.nodes['bf-picks'].hidden);const pick=k=>p.nodes['bf-picks'].children.find(s=>s.dataset.key===k),opts=k=>pick(k).children.map(o=>o.textContent);
  same([opts('project'),opts('agent'),opts('computer'),opts('priority')],[['Any project','Greenhouse','Jobsite','No project'],['Any agent','Claude Code','codex'],['Any computer','laptop','server'],['Any priority','First','Normal','Later']]);
  pick('agent').value='Claude Code';pick('agent').onchange();assert.equal(cards(),'u');pick('computer').value='server';pick('computer').onchange();assert.equal(cards(),'','both must hold');await press('Clear');
  set({project:'(none)'});assert.equal(cards(),'n');set({priority:'1'});assert.equal(cards(),'a');
  // A redraw keeps the filter; a ticked card it hides is no longer ticked.
  await draw();assert.equal(cards(),'a');await press('Clear');p.button(panel,'Select').onclick();p.run(`bvSelected.add('a');bvSelected.add('c');bvBulkBar()`);set({priority:'1'});assert.equal([...p.run('bvSelected')].join(),'a');await press('Clear');
  // The address: written, read back, and nothing odd in it gets through.
  set({q:'a b/c',project:'p1',me:'1'});assert.equal(p.run('routeViewHash()'),'#board/find/'+encodeURIComponent('q=a+b%2Fc&project=p1&me=1'));const hash=p.run('routeViewHash()');set({});assert.equal(p.run('routeViewHash()'),'#board');
  await p.run(`routeGo(${JSON.stringify(hash)})`);same(p.run('bfNow'),{q:'a b/c',project:'p1',me:'1'});assert.equal(p.run('routePlace')(hash),'board');
  same(p.run('bfRead')('priority=9&me=0&status=x&__proto__=1&q=%20&agent='+'y'.repeat(300)),{agent:'y'.repeat(100)});set({});
  // Views: saved with the account, shown as a chip, pressed when it is what you see, offered in Jump to; Undo after Delete.
  set({stuck:'1'});p.run(`name=' Stuck ones '`);await press('Save view');same(JSON.parse(p.run(`account.prefs['aihub.board.views']`)),[{n:'Stuck ones',f:'stuck=1'}]);assert.match(p.run('toasts.pop()'),/saved with your account/);
  assert(p.button(bar,'Delete view')&&!p.button(bar,'Save view'));await press('Stuck ones');assert.equal(cards(),everything);assert.equal(p.button(bar,'Stuck ones').attrs['aria-pressed'],'false');await press('Stuck ones');assert.equal(cards(),'u');
  same(p.run('jumpToExtras.flatMap(f=>f())').map(x=>x.label),['Board view: Stuck ones']);
  p.run(`account.prefs['aihub.board.views']=JSON.stringify([{n:'From the phone',f:'me=1'},{n:'Stuck ones',f:'stuck=1'}])`);   // another device saved one meanwhile: it stays
  set({q:'x1'});p.run(`name='Third'`);await press('Save view');same(JSON.parse(p.run(`account.prefs['aihub.board.views']`)).map(v=>v.n),['From the phone','Stuck ones','Third']);
  p.run(`var undo=null;notice=(t,e,o)=>{toasts.push(t);if(o&&o.action)undo=o.action.run}`);await press('Delete view');same(p.run('bfViews').map(v=>v.n),['From the phone','Stuck ones']);await p.run('undo()');same(p.run('bfViews').map(v=>v.n),['From the phone','Stuck ones','Third']);
  p.run(`name='n'.repeat(40)`);for(let i=0;i<9;i++){set({q:'w'+i});p.run(`name='View ${i}'`);await press('Save view')}set({q:'one too many'});p.run(`name='No room'`);await press('Save view');assert.match(p.run('toasts.pop()'),/12 views, which is the most/);
  // An account that is not synced: kept in this browser.
  p.run(`account={sync:false,prefs:{}};bfViews=[]`);p.run(`name='Here'`);await press('Save view');assert.match(p.run('toasts.pop()'),/saved in this browser/);same(p.run(`prefGet('aihub.board.views',[])`).map(v=>v.n),['Here']);
  // A board task found by the hub's search opens over the page you are on (1.301.0).
  same(p.run('searchHitLines')('board',{title:'Fix it',status:'needs_you',name:'Jobsite',item:false}),['Fix it','Board task · Needs you · Jobsite']);
  p.run(`var opened='';boardOpen=async id=>{opened=currentView+':'+id};currentView='projects'`);await p.run(`openSearchHit('board',{id:'a'})`);assert.equal(p.run('opened'),'projects:a');
  console.log('board filter: ok');
})().catch(e=>{console.error(e);process.exit(1)});
