// node portal_tests/board_bulk_test.js (hub_tests/board_arrange_cases.py runs it)
// Hub 1.239.0: Select on the board does more (static/js/board-views.js): Set priority, Back to To do, Review again and Cancel, each with what changes,
// what is left out and why, and how many runs start or stop; Select all in a column; a run of cards with Shift; a failed one stays ticked.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=1400');for(const f of ['access-keys','board','board-views','board-edit','board-arrange','task-panel'])p.load('js/'+f+'.js');
  p.run(`var cols={},items=[],bad='',chosen='1';askChoice=async o=>{asked.push(o);return chosen};
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',updated:1,created_by_label:'me',handoff:'',...more});
   auto=(op,a)=>{if(op==='board_list')return {items,columns:cols,counts:Object.fromEntries(Object.entries(cols).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]}};
     if(op==='board_task_set'){if(a.id===bad)throw Error('Busy');return {}}if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown')return {};throw Error('Unknown operation')};
   boardAgentsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  p.run(`items=[T('x',{kind:'product',status:'underway',title:'Item X',parts:{underway:1,needs_you:2}})];
   cols={todo:[T('a'),T('b',{priority:1}),T('c'),T('d')],underway:[T('u',{status:'underway',handoff:'h',product:'x'}),T('v',{status:'underway',handoff:'h'})],review:[],needs_you:[T('n',{status:'needs_you',result:'Done',product:'x'}),T('m',{status:'needs_you',result:'Done',product:'x'}),T('q',{status:'needs_you'}),T('w',{status:'needs_you',paused:true})]}`);
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};await draw();
  const panel=p.nodes['board-panel'],bar=()=>p.nodes['bv-bulk'],box=id=>p.walk(p.walk(panel).find(n=>n.classList.contains('board-card-wrap')&&n.dataset.id===id)).find(n=>n.tag==='input');
  const tick=(id,shift)=>{const b=box(id);b.checked=!b.checked;b.onclick&&b.onclick({shiftKey:!!shift});b.onchange()},picked=()=>[...p.run('bvSelected')].sort().join();
  const go=async label=>{const b=p.button(bar(),label);assert(b,label);await b.onclick({preventDefault(){}});await p.advance(1);await settle()},sets=()=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='board_task_set').map(c=>c[1]))`));
  const all=k=>p.walk(p.walk(panel).find(n=>n.dataset&&n.dataset.col===k)).find(n=>n.classList.contains('bv-all')),only=(...ids)=>{p.run('bvSelected.clear()');for(const i of ids)p.run(`bvSelected.add('${i}')`);p.run('bvTicks();bvBulkBar()')};
  assert(!all('todo'),'not while nothing is being selected');p.button(panel,'Select').onclick();assert.equal(all('todo').textContent,'Select all');assert.equal(all('todo').attrs['aria-label'],'Select all in To do');assert(!all('review'),'nor beside an empty column');
  // Shift: from the box pressed last to this one, as this one is now.
  tick('a');tick('c',true);assert.equal(picked(),'a,b,c');tick('b',true);assert.equal(picked(),'a','from c back to b, both off');
  // A whole column, and off again.
  all('todo').onclick();assert.equal(picked(),'a,b,c,d');assert.equal(all('todo').textContent,'Select none');assert(box('d').checked);all('todo').onclick();assert.equal(picked(),'');
  // Set priority: asks which, leaves out what has it, an item takes its waiting tasks along; the one that fails stays ticked.
  only('a','b','x');p.run(`bad='a'`);await go('Set priority');same(sets(),[{id:'a',priority:1},{id:'x',priority:1,with_tasks:true}]);const q=p.run('asked.pop()');assert.match(q.text,/^Give 2 tasks the priority First\? An item's waiting tasks get it too\./);assert.match(q.text,/Left out: Task b \(has that priority already\)/);assert.equal(picked(),'a,b');p.run(`bad=''`);
  p.run('chosen=null');const n=sets().length;await go('Set priority');assert.equal(sets().length,n,'no answer, nothing sent');p.run('asked.length=0');
  // Back to To do and Review again: how many runs start.
  only('a','q','w','v');await go('Back to To do');let t=p.run('asked.pop().text');assert.match(t,/^Put 2 tasks back in To do\? That starts 1 new run, as agents are free\./);assert.match(t,/Task a \(already in To do\)/);assert.match(t,/Task v \(an agent or a reviewer has it: cancel it first\)/);same(sets().slice(-2),[{id:'q',status:'todo',was:{status:'needs_you'}},{id:'w',status:'todo',was:{status:'needs_you'}}],'one that moved on while the question was open is left alone by the hub');
  only('n','m','q','a');await go('Review again');t=p.run('asked.pop().text');assert.match(t,/^Send 2 tasks back for review\? That starts 1 new review\./,'one review for the two tasks of one item');assert.match(t,/Task q \(it has no answer to review\)/);
  p.run(`boardSettingsState={review:'worker'}`);only('n','m');await go('Review again');assert.match(p.run('asked.pop().text'),/That starts 2 new reviews/);p.run('boardSettingsState=null');
  // Cancel: how many running tasks stop, those of an item too; a ticked task of a ticked item goes with it.
  only('x','n','v','a');await go('Cancel tasks');const c=p.run('asked.pop()');assert.match(c.text,/^Cancel 3 tasks\? 3 tasks of the chosen items go too\. 2 running tasks stop now, and what they did so far is not kept\./);assert.match(c.text,/Task n \(goes with its item\)/);
  assert(c.danger);same([c.yes,c.no],['Cancel them','Keep them']);same(sets().slice(-3),[{id:'x',status:'cancelled'},{id:'v',status:'cancelled'},{id:'a',status:'cancelled'}]);assert.equal(picked(),'');
  only('a');await go('Cancel tasks');assert.match(p.run('asked.pop().text'),/^Cancel 1 task\? It is not running now\./);
  for(const no of ['Mark done','Remove','Approve'])assert(!p.button(bar(),no),'no bulk '+no);
  console.log('board bulk: ok');
})().catch(e=>{console.error(e);process.exit(1)});
