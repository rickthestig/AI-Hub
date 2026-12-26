// node portal_tests/board_arrange_test.js (hub_tests/board_arrange_cases.py runs it)
// Hub 1.239.0: To do in the order the hub hands out, and moving cards (static/js/board-arrange.js) with the real board.js and board-views.js: the
// sums, the marks, the keys, the menu, dragging inside a column and to another one, folds by item, Undo, Escape, and a board that is not
// redrawn under a held card. A real browser drags one in portal_tests/layout_check.py.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=1400;innerHeight=900;scrollBy=()=>{}');p.run('var frames=[];requestAnimationFrame=f=>{frames.push(f);return 1};cancelAnimationFrame=()=>{frames=[]}');
  for(const f of ['access-keys','board','board-views','board-edit','board-arrange','task-panel'])p.load('js/'+f+'.js');
  let at=p.body;Object.defineProperty(p.document,'activeElement',{get(){return p.html.contains(at)?at:p.body},set(n){at=n}});
  // ---- the sums ----
  const rows=[['a','x'],['b','y'],['c','x'],['d','x','g'],['e','x','g'],['f','']].map(([id,product,group])=>({id,product,group}));
  const lists=p.run('baLists')(rows,['a','b','c','d','e','f']);
  same(lists.map(l=>[l.item,l.units.map(u=>u.ids.join('+')).join()]),[['x','a,c,d+e'],['y','b'],['','f']]);
  same(p.run('baLists')(rows,['b']).map(l=>l.item),['y'],'what is not in line has no place');
  const where=p.run('baWhere'),u=lists[0].units;
  same([where(u,0,0),where(u,0,1),where(u,0,2),where(u,0,9),where(u,2,0),where(u,2,1)],[null,{ids:['a'],after:'c'},{ids:['a'],after:'e'},{ids:['a'],after:'e'},{ids:['d','e'],before:'a'},{ids:['d','e'],after:'a'}]);
  same([p.run('baWhereItem')(lists,1,0),p.run('baWhereItem')(lists,0,1),p.run('baWhereItem')(lists,0,2),p.run('baWhereItem')(lists,2,2)],[{ids:['b'],before:'a'},{ids:['a','c','d','e'],before:'f'},{ids:['a','c','d','e'],last:true},null]);
  // ---- a board ----
  p.run(`var cols={todo:[],underway:[],review:[],needs_you:[]},items=[],queue={order:[],next:'',runs_ahead:0,placed:{}},fail='';
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',updated:1,created_by_label:'me',handoff:'',...more});
   auto=(op,a)=>{if(op==='board_list')return {items,columns:cols,counts:Object.fromEntries(Object.entries(cols).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]},queue:JSON.parse(JSON.stringify(queue))};
     if(op==='board_task_place'){if(fail){const m=fail;fail='';throw Error(m)}if(a.undo||a.reset)queue={...queue,order:['a','b','c'],placed:{}};else{const l=queue.order.filter(x=>!a.ids.includes(x)),k=a.first?0:a.last?l.length:a.before?l.indexOf(a.before):l.indexOf(a.after)+1;l.splice(k,0,...a.ids);queue={...queue,order:l,next:l[0],placed:{...queue.placed,...Object.fromEntries(a.ids.map(x=>[x,{by:'you',at:1}]))}}}return {...queue,undo:{was:1}}}
     if(op==='board_task_set')return {};if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown')return {};throw Error('Unknown operation')}`);
  p.run(`var undo=null;notice=(t,e,o)=>{toasts.push(t);if(o&&o.action)undo=o.action.run;return null}`);
  p.run(`boardAgentsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};
  const col=k=>p.walk(p.nodes['board-cols']).find(n=>n.dataset&&n.dataset.col===k),cards=k=>p.walk(col(k)).filter(n=>n.classList.contains('board-card')),ids=k=>cards(k).map(n=>n.dataset.id).join();
  const wrap=id=>p.walk(p.nodes['board-panel']).find(n=>n.classList.contains('board-card-wrap')&&n.dataset.id===id),grip=id=>p.walk(wrap(id)).find(n=>n.classList.contains('ba-grip'));
  const said=()=>p.nodes['ba-said'].textContent,places=()=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='board_task_place').map(c=>c[1]))`)),last=()=>places().pop();
  const key=async(n,k)=>{const e=p.fire(n,'keydown',{key:k});await p.advance(1);await settle();return e};
  p.run(`cols.todo=[T('a'),T('b',{priority:1}),T('c'),T('y',{needs_yes:true})];queue={order:['c','a','b'],next:'a',runs_ahead:0,placed:{}}`);
  await draw();
  // The hub's order, not the order of the answer; what waits for a yes comes last. Next, and a priority, show as words.
  assert.equal(ids('todo'),'c,a,b,y');assert.match(p.flat(wrap('a')),/\bNext\b/);assert.doesNotMatch(p.flat(wrap('c')),/Next/);assert.match(p.flat(wrap('b')),/Priority: First/);assert.match(p.walk(wrap('a')).find(n=>n.classList.contains('board-card')).attrs['aria-label'],/Next/);
  assert(!p.nodes['ba-own']||!p.html.contains(p.nodes['ba-own']),'nothing placed: no word about it');
  // Keys: one place up; the card is drawn there at once, says so, and offers Undo; at the end it says that and asks nothing.
  p.document.activeElement=grip('a');const e=await key(grip('a'),'ArrowUp');assert(e.defaultPrevented);same(last(),{ids:['a'],before:'c'});assert.equal(ids('todo'),'a,c,b,y');
  assert(at===grip('a'),'focus goes with the card');assert.match(said(),/Task a.* goes before .*Task c.*1 of 3 in line/);assert.match(p.flat(wrap('a')),/Placed by you/);assert.match(p.flat('ba-own'),/Your order: 1 task/);
  const n=places().length;await key(grip('a'),'ArrowUp');assert.equal(places().length,n);assert.match(said(),/Already the first/);
  await p.run('undo()');await settle();same(last(),{undo:{was:1}});assert.equal(ids('todo'),'a,b,c,y');
  await key(grip('y'),'ArrowUp');assert.match(said(),/waits for your yes/);
  await key(grip('a'),'ArrowRight');assert.match(p.run('toasts').at(-1),/Underway: The hub hands it to an agent by itself/);
  // The hub refuses (it went out meanwhile): its words, and the board is read again.
  const reads=()=>p.run(`calls.filter(c=>c[0]==='board_list').length`);let r=reads();p.run(`fail='The task next to that place has gone out meanwhile: look again'`);await key(grip('a'),'ArrowDown');await p.advance(100);assert.match(p.run('toasts.join()'),/gone out meanwhile/);assert.equal(reads(),r+1);
  // The menu: priority, places, and only the moves the hub has.
  const menu=()=>p.walk(p.body).find(x=>x.classList.contains('ba-menu')&&p.body.contains(x)),press=async label=>{const b=p.button(menu(),label);assert(b,'the menu has '+label);await b.onclick({preventDefault(){}});await p.advance(1);await settle()};
  grip('b').onclick();assert.equal(grip('b').attrs['aria-expanded'],'true');assert.match(p.flat(menu()),/Priority \| First \| Normal \| Later \| In line: 2 of 3 \| First of all \| Up one \| Down one \| Last of all$/);
  assert.equal(p.button(menu(),'First').attrs['aria-checked'],'true');await press('Later');assert(!menu());same(JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='board_task_set').pop()[1])`)),{id:'b',priority:3,was:{priority:1}});
  grip('b').onclick();await press('First of all');same(last(),{ids:['b'],first:true});grip('b').onclick();await press("Back to the hub's own order");same(last(),{ids:['b'],reset:true});
  grip('b').onclick();p.fire(menu(),'keydown',{key:'Escape'});assert(!menu());
  // ---- dragging: each column 200 wide, each card 100 tall ----
  const place=()=>{['todo','underway','review','needs_you'].forEach((k,i)=>{const c=col(k),box=(n,top,h)=>{n.getBoundingClientRect=()=>({left:i*200,right:i*200+190,top,bottom:top+h,height:h,width:190})};box(c,0,800);const l=p.walk(c).find(x=>x.classList.contains('board-list'));box(l,0,800);l.scrollHeight=l.clientHeight=800;
    let y=0;for(const n of l.children){if(n.classList.contains('board-fold')){const s=y;y+=30;for(const m of n.children.slice(1)){box(m,y,100);y+=100}box(n,s,y-s)}else{box(n,y,100);y+=100}}})};
  const drag=(g,...to)=>{place();p.fire(g,'pointerdown',{pointerId:1,button:0,isPrimary:true,clientX:10,clientY:10,currentTarget:g});for(const [x,y] of to){p.fire(p.env,'pointermove',{pointerId:1,clientX:x,clientY:y,cancelable:true});p.run('frames.splice(0).forEach(f=>f())')}};
  const drop=async(x,y)=>{p.fire(p.env,'pointerup',{pointerId:1,clientX:x,clientY:y});await p.advance(100);await settle()},ghost=()=>p.walk(p.body).filter(x=>x.classList.contains('ba-ghost')&&p.body.contains(x)),mark=()=>p.walk(col('todo')).find(x=>x.classList.contains('ba-landing'));
  p.run(`cols={todo:[T('a'),T('b'),T('c')],underway:[T('u',{status:'underway',handoff:'h'})],review:[T('r',{status:'review',handoff:'h2',stage:'review'})],needs_you:[T('n',{status:'needs_you',result:'An answer'}),T('q',{status:'needs_you'})]};queue={order:['a','b','c'],next:'a',runs_ahead:0,placed:{}}`);await draw();
  let count=places().length;
  drag(grip('a'),[12,12]);assert.equal(ghost().length,0,'a small tremble is a press, not a drag');await drop(12,12);assert.equal(places().length,count);
  drag(grip('a'),[20,40],[20,170]);assert.equal(ghost().length,1);assert.match(p.flat(ghost()[0]),/Task a \| After "Task b"/);assert(mark().nextSibling===wrap('c'),'the line is where it lands');
  r=reads();await p.run('boardRefresh()');assert.equal(reads(),r,'no redraw under a held card');
  await drop(20,170);same(last(),{ids:['a'],after:'b'});assert.equal(ids('todo'),'b,a,c');assert.equal(ghost().length,0);assert(!mark());
  drag(grip('c'),[20,250],[20,5]);await drop(20,5);same(last(),{ids:['c'],before:'b'});
  count=places().length;drag(grip('c'),[20,30],[20,20]);assert.match(p.flat(ghost()[0]),/Where it is now/);await drop(20,20);assert.equal(places().length,count,'dropped where it was: nothing asked');
  drag(grip('c'),[20,170]);p.fire(p.env,'keydown',{key:'Escape'});await p.advance(100);await settle();assert.equal(ghost().length,0);assert(!mark());await drop(20,170);assert.equal(places().length,count,'Escape puts it back');
  // Another column: the hub's own move with its question, or why not.
  const sets=()=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='board_task_set').map(c=>c[1]))`));
  drag(grip('u'),[250,50],[450,50]);assert.match(p.flat(ghost()[0]),/Let go: Move to review/);assert(col('review').classList.contains('ba-can'));await drop(450,50);assert.equal(p.run('asked.pop().yes'),'Move to review');same(sets().pop(),{id:'u',to_review:true});assert(!col('review').classList.contains('ba-can'));
  drag(grip('u'),[50,50]);assert.match(p.flat(ghost()[0]),/Stop it and send it again/);await drop(50,50);assert.equal(p.run('asked.pop().yes'),'Stop and send again');same(sets().pop(),{id:'u',restart:true});
  drag(grip('n'),[450,50]);await drop(450,50);same(sets().pop(),{id:'n',status:'review'});drag(grip('n'),[50,50]);await drop(50,50);same(sets().pop(),{id:'n',status:'todo'});
  count=sets().length;for(const [id,x,why] of [['a',250,/hands it to an agent by itself/],['a',450,/no finished work to review/],['a',650,/when they wait for you/],['r',50,/being reviewed/],['q',450,/no finished work/],['r',450,/Only To do has an order/]]){
    drag(grip(id),[300,300],[x,50]);assert.match(p.flat(ghost()[0]),why);await drop(x,50)}
  assert.equal(sets().length,count,'and nothing was sent');
  // Folds: the order inside and between them; a card moves inside its item, its heading moves the item.
  p.run(`items=[T('x',{kind:'product',status:'underway',title:'Item X',parts:{todo:2}}),T('z',{kind:'product',status:'underway',title:'Item Z',parts:{todo:2}})];
   cols={todo:[T('x1',{product:'x'}),T('x2',{product:'x'}),T('z1',{product:'z'}),T('z2',{product:'z'})],underway:[],review:[],needs_you:[]};queue={order:['z1','x2','z2','x1'],next:'z1',runs_ahead:2,placed:{}}`);await draw();
  const folds=()=>p.walk(col('todo')).filter(n=>n.classList.contains('board-fold')),fg=i=>p.walk(folds()[i]).find(n=>n.classList.contains('ba-fold-grip'));
  assert.equal(ids('todo'),'z1,z2,x2,x1');same(folds().map(f=>p.walk(f).find(n=>n.classList.contains('board-fold-name')).textContent),['Item Z','Item X']);
  const no=p.fire(fg(0),'click');assert(no.defaultPrevented,'a press on it does not fold');assert.match(p.flat(menu()),/2 waiting tasks, moved together \| First of all \| Up one \| Down one \| Last of all/);p.fire(menu(),'keydown',{key:'Escape'});
  await key(fg(1),'ArrowUp');same(last(),{ids:['x2','x1'],before:'z1'});assert.equal(ids('todo'),'x2,x1,z1,z2');
  drag(grip('x2'),[20,60],[20,300]);assert.match(p.flat(ghost()[0]),/It moves inside Item X/);count=places().length;await drop(20,300);assert.equal(places().length,count);
  drag(grip('x2'),[20,60],[20,215]);await drop(20,215);same(last(),{ids:['x2'],after:'x1'});
  drag(fg(0),[20,60],[20,600]);assert.match(p.flat(ghost()[0]),/Item X \| After "Item Z"/);await drop(20,600);same(last(),{ids:['x1','x2'],last:true});
  // An item in the strip above: its priority, with its waiting tasks ticked; no dragging.
  grip('x').onclick();assert.match(p.flat(menu()),/^Priority \| First \| Normal \| Later \| Also its 2 waiting tasks$/);await press('First');same(sets().pop(),{id:'x',priority:1,was:{priority:2},with_tasks:true});
  await p.run('undo()');await settle();same(sets().slice(-3),[{id:'x',priority:2},{id:'x1',priority:2},{id:'x2',priority:2}]);
  // An item whose tasks all wait for a yes says why it does not move; with a filter on, the whole item moves, what it hides too.
  p.run(`items.push(T('v',{kind:'product',status:'underway',title:'Item V',parts:{todo:1}}));cols.todo.push(T('v1',{product:'v',needs_yes:true}));queue={order:['z1','x2','z2','x1'],next:'z1',runs_ahead:0,placed:{}}`);await draw();
  p.fire(fg(2),'click');assert(!menu());assert.match(p.run('toasts.pop()'),/wait for your yes/);await key(fg(2),'ArrowUp');assert.match(said(),/wait for your yes/);
  p.run(`bfOn=()=>true;bfFits=t=>t.id!=='x1'&&t.id!=='z1'`);await draw();assert.equal(ids('todo'),'x2,z2,v1');p.fire(fg(0),'click');assert.match(p.flat(menu()),/2 waiting tasks, moved together \(1 not on show\)/);p.fire(menu(),'keydown',{key:'Escape'});
  await key(fg(1),'ArrowUp');same(last(),{ids:['z1','z2'],before:'x2'});p.run('bfOn=()=>false;items.pop();cols.todo.pop()');
  // Task groups, in the hub's order: a group at its first task, a task between two groups where it stands, one sent back on its own by itself.
  p.run(`items=[T('x',{kind:'product',status:'underway',title:'Item X',parts:{todo:5}})];cols.todo=['g1','a','g2','b','g3'].map(i=>T(i,{product:'x',...(i[0]==='g'?{group:'G',stage:i==='g3'?'fix':''}:{})}));queue={order:['g1','g2','a','g3','b'],next:'g1',runs_ahead:0,goes_with:{g2:'g1'},placed:{}}`);await draw();
  assert.equal(ids('todo'),'g1,g2,a,g3,b');assert.equal(p.walk(col('todo')).filter(n=>n.classList.contains('board-group')).length,1);
  await key(grip('a'),'ArrowUp');same(last(),{ids:['a'],before:'g1'});await key(grip('g2'),'ArrowUp');same(last(),{ids:['g1','g2'],before:'a'});
  await key(grip('g3'),'ArrowUp');same(last(),{ids:['g3'],after:'g2'});
  // Runs of repeating jobs stand in the hub's line, not in the column: they are not counted.
  p.run(`items=[];cols.todo=['a','b','c','d'].map(x=>T(x));queue={order:['run1','a','b','run2','c','d'],next:'a',runs_ahead:1,placed:{}}`);await draw();grip('b').onclick();assert.match(p.flat(menu()),/In line: 2 of 4/);p.fire(menu(),'keydown',{key:'Escape'});
  // ---- what comes while something else is on its way ----
  p.run(`queue={order:['a','b','c','d'],next:'a',runs_ahead:0,placed:{}};var hold='',late=[],real=auto;auto=(op,a)=>op===hold?undefined:real(op,a)`);await draw();
  const answer=async()=>{p.run(`hold='';while(held['board_task_place']?.length){const h=held['board_task_place'].shift();h.y(real('board_task_place',h.a))}`);await p.advance(100);await settle()};
  // A second move while the first is on its way goes after it, and two presses are two places.
  count=places().length;p.run(`hold='board_task_place'`);p.fire(grip('d'),'keydown',{key:'ArrowUp'});p.fire(grip('d'),'keydown',{key:'ArrowUp'});await settle();assert.equal(places().length,count+1);await answer();assert.equal(places().length,count+2);assert.equal(ids('todo'),'a,d,b,c');
  // The answer comes while another card is held: drawn when that one is let go.
  p.run(`hold='board_task_place'`);p.fire(grip('d'),'keydown',{key:'ArrowDown'});await settle();drag(grip('a'),[20,120],[20,260]);await answer();assert.equal(ids('todo'),'a,d,b,c');assert.equal(ghost().length,1);await drop(20,260);same(last(),{ids:['a'],after:'b'});assert.equal(ids('todo'),'b,a,d,c');
  // A look at the board asked for before a move and answered after it does not put the old order back.
  p.run(`hold='board_list';var old=JSON.parse(JSON.stringify(real('board_list',{})));boardRefresh()`);await settle();p.run(`hold=''`);await key(grip('c'),'ArrowUp');assert.equal(ids('todo'),'b,a,c,d');p.run(`held['board_list'].shift().y(old)`);await p.advance(100);await settle();assert.equal(ids('todo'),'b,a,c,d');
  // Pressed for longer than two seconds: the board waits, so the card is still there to be dragged.
  place();const g=grip('a');p.fire(g,'pointerdown',{pointerId:1,button:0,isPrimary:true,clientX:10,clientY:110,currentTarget:g});p.run(`boardPressAt=0;cols.todo=['a','b','c','d'].map(x=>T(x,x==='a'?{note:'Waits: no agent'}:{}));boardRefresh()`);await p.advance(3000);await settle();assert(p.html.contains(g));
  p.fire(p.env,'pointermove',{pointerId:1,clientX:20,clientY:20,cancelable:true});p.run('frames.splice(0).forEach(f=>f())');assert.equal(ghost().length,1);await drop(20,20);same(last(),{ids:['a'],before:'b'});
  // Somebody who may not change the board gets no ⠿.
  p.run('boardCard=boardCard;portalMay=op=>op!=="board_task_place"');await draw();assert(!p.walk(wrap('a')).some(n=>n.classList.contains('ba-grip')));
  console.log('board arrange: ok');
})().catch(e=>{console.error(e);process.exit(1)});
