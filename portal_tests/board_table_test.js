// node portal_tests/board_table_test.js (hub_tests/board_table_cases.py runs it)
// Hub 1.244.0: the board as a table (static/js/board-table.js) with the real board.js, board-views.js, board-filter.js, task-panel.js and
// route.js: rows, columns, sorting, groups, widths, the same filter, ticks and bulk actions, a layout per account and in named views, a file.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.env.URLSearchParams=URLSearchParams;p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{};fmtMoney=x=>"$"+x.toFixed(2)');
  for(const f of ['access-keys','board','prefs','board-views','board-edit','board-arrange','board-filter','board-table','task-panel','search-all','route'])p.load('js/'+f+'.js');
  p.run(`var cols={},items=[],account={sync:true,prefs:{}},name='',figures={};askText=async o=>{asked.push(o);return name};projects=[{id:'p1',name:'Jobsite'},{id:'p2',name:'Greenhouse'}];
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',project:'p1',updated:1000,created_by_label:'me',handoff:'',folders:[],...more});
   auto=(op,a)=>{if(op==='board_list')return {items,columns:cols,counts:Object.fromEntries(Object.entries(cols).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]},queue:{order:['b','a','c'],goes_with:{}}};
     if(op==='account_prefs_get')return JSON.parse(JSON.stringify(account));if(op==='account_prefs_set'){Object.assign(account.prefs,a.changes);return JSON.parse(JSON.stringify(account))}
     if(op==='board_figures')return {figures};
     if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown'||op==='board_task_set')return {};throw Error('Unknown operation')};
   boardAgentsState={agents:[{id:'e1',agent:'claude',target:'pc-1',target_label:'laptop (computer)'}],installed:[{agent:'claude',name:'Claude Code'}]};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  p.run(`items=[T('x',{kind:'product',status:'underway',title:'Shop front',parts:{todo:1}})];
   cols={todo:[T('a',{title:'Fix login page',priority:1,updated:3000}),T('b',{product:'x',detail:'A basket',updated:2000,depends:['a','gone']}),T('c',{project:'p2',title:'=SUM(A1), "quoted"'})],
    underway:[T('u',{status:'underway',handoff:'h',assignee:'e1',pickup:{taken_by:'k1',computer:'laptop'}})],review:[],needs_you:[T('n',{status:'needs_you',result:'Done',project:''})]}`);
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};await draw();
  const panel=p.nodes['board-panel'],all=c=>p.walk(panel).filter(n=>n.classList&&n.classList.contains(c)),rows=()=>all('bt-row').map(n=>n.dataset.id).join(),bar=()=>p.nodes['bf-bar'],press=async(root,label)=>{const b=p.button(root,label);assert(b,String(label));await b.onclick({preventDefault(){}});await p.advance(1);await settle()};
  assert.equal(panel.dataset.view,'board');assert(!p.nodes['board-table'],'the board as it was until someone presses Table');assert(all('board-card').length);assert(!p.run('calls').some(c=>c[0]==='board_figures'));
  // The table: what needs you first, To do in the order it goes out, no cards left behind, the usual columns.
  await press(panel,'Table');assert.equal(panel.dataset.view,'table');assert.equal(all('board-card').length,0);assert.equal(rows(),'n,x,u,b,a,c');assert.equal(p.run(`prefGet('aihub.board.view','')`),'table');
  const heads=()=>all('bt-h').map(n=>n.dataset.col).join(),cell=(id,k)=>p.walk(all('bt-row').find(r=>r.dataset.id===id)).find(n=>n.classList.contains('bt-c-'+k)),text=n=>p.walk(n).map(x=>x.children.length?'':x.textContent).filter(Boolean).join(' ').trim();
  assert.equal(heads(),'title,state,project,agent,priority,changed');assert.match(text(cell('u','state')),/Running on laptop/);assert.equal(text(cell('u','agent')),'Claude Code');assert.equal(text(cell('a','priority')),'First');assert.equal(text(cell('n','project')),'–');
  assert.equal(p.nodes['bt-said'].textContent,'6 rows');assert.equal(p.walk(cell('u','title')).find(n=>n.tag==='a').href,'#board/task/u');same(p.run('bvOrder()'),['n','x','u','b','a','c'],'Previous and Next follow the table');
  // A redraw keeps the rows that say the same.
  const kept=all('bt-row').find(r=>r.dataset.id==='a');p.run(`cols.todo[2].title='New words'`);await draw();assert.equal(all('bt-row').find(r=>r.dataset.id==='a'),kept);assert.match(text(cell('c','title')),/New words/);p.run(`cols.todo[2].title='=SUM(A1), "quoted"'`);await draw();
  // Sorting: once, the other way, back to the board's order; what is empty stays last both ways.
  const head=k=>p.walk(all('bt-h').find(n=>n.dataset.col===k)).find(n=>n.tag==='button'),sort=async k=>{head(k).onclick({preventDefault(){}});await settle()};
  await sort('project');assert.equal(rows(),'c,x,u,b,a,n');assert.equal(all('bt-h')[2].attrs['aria-sort'],'ascending');await sort('project');assert.equal(rows(),'x,u,b,a,c,n');assert.equal(all('bt-h')[2].attrs['aria-sort'],'descending');await sort('project');assert.equal(rows(),'n,x,u,b,a,c');
  await sort('changed');assert.equal(rows(),'a,b,n,x,u,c','the newest first');await sort('changed');await sort('changed');
  // Groups: an item is the heading of its tasks, a group folds, and the choice stays.
  p.nodes['bt-group'].value='item';p.nodes['bt-group'].onchange();const groups=()=>all('bt-fold').map(b=>b.attrs['aria-label']);
  same(groups(),['Shop front, 1 task','Tasks on their own, 4 tasks']);assert.equal(rows(),'b,n,u,a,c');assert.equal(all('bt-group')[0].dataset.id,'x');
  all('bt-fold')[1].onclick();assert.equal(rows(),'b');all('bt-fold')[1].onclick();
  for(const [g,want] of [['project',['Greenhouse, 1 task','Jobsite, 4 tasks','No project, 1 task']],['agent',['Claude Code, 1 task','Nobody yet, 5 tasks']],['state',['Needs you, 1 task','Underway, 2 tasks','To do, 3 tasks']]]){p.nodes['bt-group'].value=g;p.nodes['bt-group'].onchange();same(groups(),want,g)}
  p.nodes['bt-group'].value='';p.nodes['bt-group'].onchange();assert.equal(all('bt-fold').length,0);
  // Widths: by key, with a floor, Enter for the usual one; kept with the account a moment later, one save for many steps.
  const edge=k=>p.walk(all('bt-h').find(n=>n.dataset.col===k)).find(n=>n.classList.contains('bt-edge')),key=(k,key,shiftKey)=>edge(k).onkeydown({key,shiftKey,preventDefault(){}});
  const sets=()=>p.run(`calls.filter(c=>c[0]==='account_prefs_set')`).length,was=sets();key('project','ArrowRight');key('project','ArrowRight',true);assert.equal(edge('project').attrs['aria-valuenow'],'230');for(let i=0;i<30;i++)key('project','ArrowLeft');assert.equal(edge('project').attrs['aria-valuenow'],'60');
  await p.advance(1000);await settle();assert.equal(sets(),was+1);assert.match(p.run(`account.prefs['aihub.board.table']`),/w=project\.60/);key('project','Enter');assert.equal(edge('project').attrs['aria-valuenow'],'150');
  // Columns: pick and order; runs, cost and tokens are asked for only then, and a cost nobody reported says so.
  assert(!p.run('calls').some(c=>c[0]==='board_figures'));p.run(`figures={u:{runs:3,known:2,cost:.4,unpriced:0,tokens:12000},a:{runs:1,known:0,cost:null,unpriced:0,tokens:null}}`);
  await press(panel,'Columns');const dlg=p.nodes['bt-columns'],box=n=>p.walk(dlg).find(x=>x._bt==='on:'+n);assert(box('title').disabled);
  for(const k of ['runs','cost','item','waits']){const b=box(k);b.checked=true;b.onchange()}await settle();assert.equal(heads(),'title,state,project,agent,priority,changed,runs,cost,item,waits');
  assert.equal(text(cell('u','cost')),'$0.40+');assert.match(cell('u','cost').title,/from the 2 of its 3 runs that reported one/);assert.equal(text(cell('a','cost')),'–');assert.match(cell('a','cost').title,/No run of it reported a cost/);assert.match(cell('b','cost').title,/not been sent out/);
  assert.equal(text(cell('b','waits')),'2: Fix login page, A task outside this view');assert.equal(text(cell('b','item')),'Shop front');
  p.walk(dlg).find(x=>x._bt==='Up:state').onclick();assert.equal(heads().slice(0,12),'state,title,');assert.equal(p.document.activeElement._bt,'Down:state','the focus stays on something that can be pressed');p.walk(dlg).find(x=>x._bt==='Down:state').onclick();dlg.close();
  await sort('cost');assert.equal(rows().slice(0,1),'u');await sort('cost');await sort('cost');
  // The file: the columns on show, quoted, and no text a spreadsheet would run.
  const csv=p.run('btCsv()').split('\r\n');assert.equal(csv[0],'Title,State,Project,Agent,Priority,Changed,Runs,Cost (US dollars),Item,Waits for,Task id');assert.equal(csv.length,8);assert(csv.some(l=>l.startsWith(`"'=SUM(A1), ""quoted""",`)));assert(csv.find(l=>l.endsWith(',u')).includes(',3,0.4,'));
  // The same filter, and a tick it hides is no longer ticked; Select, a run with Shift, all of them, and a bulk action.
  p.run(`bfSet({q:'login'})`);await settle();assert.equal(rows(),'a');assert.equal(p.nodes['bf-said'].textContent,'1 of 5 tasks');p.run('bfSet({})');
  await press(panel,'Select');const ticks=()=>p.walk(p.nodes['bt-table']).filter(n=>n.type==='checkbox'&&n.id!=='bt-all'),tick=(i,on)=>{const b=ticks()[i];b.checked=on;b.onclick({shiftKey:false});b.onchange()};
  tick(2,true);{const b=ticks()[4];b.checked=true;b.onclick({shiftKey:true});b.onchange()}assert.equal([...p.run('bvSelected')].sort().join(),'a,b,u');assert(p.nodes['bt-all'].indeterminate);
  p.nodes['bt-all'].checked=true;p.nodes['bt-all'].onchange();assert.equal(p.run('bvSelected').size,6);p.nodes['bt-all'].checked=false;p.nodes['bt-all'].onchange();assert.equal(p.run('bvSelected').size,0);
  tick(4,true);p.run('answer=async()=>true');await press(p.nodes['bv-bulk'],'Pause');same(p.run(`calls.filter(c=>c[0]==='board_task_set').pop()[1]`),{id:'a',paused:true});await press(panel,'Select');
  // A named view keeps the layout with the filter, brings it back, and gives back what was there before when it is pressed again.
  p.run(`btSet({c:['title','cost'],g:'project',s:['cost',-1]});name='Money'`);await press(bar(),'Save view');same(JSON.parse(p.run(`account.prefs['aihub.board.views']`)),[{n:'Money',f:'',t:'c=title%2Ccost&s=-cost&g=project'}]);assert(!p.button(bar(),'Save view'));
  p.run(`btSet({c:['title','state'],g:'',s:null})`);assert(p.button(bar(),'Save view'));await press(panel,'List');assert.equal(p.nodes['bt-table'].children.length,0);assert(all('board-card').length,'the cards are back');
  await press(bar(),'Money');assert.equal(panel.dataset.view,'table');assert.equal(heads(),'title,cost');assert.equal(p.button(bar(),'Money').attrs['aria-pressed'],'true');await press(bar(),'Money');assert.equal(panel.dataset.view,'list');await press(panel,'Table');assert.equal(heads(),'title,state');
  same(p.run('bfViewsClean')([{n:'old',f:'me=1'},{n:'bad',f:'',t:7},{n:'odd',f:'',t:'c=__proto__,title&s=constructor&g=toString&w=title.9999'}]),[{n:'old',f:'me=1'},{n:'odd',f:'',t:'c=title&w=title.900'}]);
  // Another device's layout is taken on the first look, but never over one changed here meanwhile.
  p.run(`btAsked=false;account.prefs['aihub.board.table']='c=title%2Cagent'`);await p.run('btLoad()');assert.equal(heads(),'title,agent');
  p.run(`btAsked=false;account.prefs['aihub.board.table']='c=title%2Citem';var slow=btLoad();btSet({c:['title','runs']})`);await p.run('slow');assert.equal(heads(),'title,runs');
  // Many: the first 400 rows, then the rest; quick to draw again.
  p.run(`cols.todo=Array.from({length:900},(_,i)=>T('t'+i))`);await draw();assert.equal(all('bt-row').length,400);assert.match(p.nodes['bt-said'].textContent,/^903 rows, the first 400 shown/);await press(panel,/^Show the other/);assert.equal(all('bt-row').length,903);assert(p.nodes['bt-more'].hidden);
  p.run('var made=0;const mk0=document.createElement;document.createElement=t=>{made++;return mk0(t)}');p.run('btDraw()');assert(p.run('made')<60,'a redraw with nothing new makes no rows again: '+p.run('made'));
  console.log('board table: ok');
})().catch(e=>{console.error(e);process.exit(1)});
