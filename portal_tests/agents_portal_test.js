// node portal_tests/agents_portal_test.js (hub_tests/agents_portal_cases.py runs it)
// Hub 1.323.0: what running real agents from the Board showed in the portal: a running task's page (watch and steer first, its settings in a fold, a folder that waits for a yes on top,
// a summary that keeps up, a project made after the page), a container worker's result, an empty live view, colour codes, a tab in the background, Agents now.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),ESC=String.fromCharCode(27);
const board=(more='')=>{
  const p=env([],{pre:"currentView='board';window=globalThis;var prefGet=(k,d)=>d,prefSet=()=>{},routeWrite=()=>{};"+more,ids:{'board-view':'section','board-tab':'button'}});
  for(const f of ['markdown','board','board_live','blockers','cost-stop','thinking','board-views','board-filter','task-panel'])p.load('js/'+f+'.js');
  p.run(`matchMedia=()=>({matches:true,addEventListener(){}});var portalMay=()=>true,given={},list={};auto=(op,a)=>op==='board_task_get'?JSON.parse(JSON.stringify(given[a.id])):op==='board_list'?JSON.parse(JSON.stringify(list)):op==='list_projects'?named:op==='board_previews'?[]:undefined;var named=[]`);
  const t=(id,o={})=>({id,title:'Task '+id,status:'todo',stage:'',kind:'task',created_by_label:'me',detail:'Do it',handoff:'',group:'',folders:[],depends:[],updated:p.now()/1000,note:'',thinking:null,cost:null,skip_review:{choice:''},acceptance:null,...o});
  const give=o=>{p.env.o_=o;p.run('given[o_.id]=o_');return o},open=async o=>{give(o);p.run(`boardTasks.set(o_.id,o_)`);await p.run('boardOpen(o_.id)');await settle();return p.nodes['board-task-body']};
  const heads=()=>p.walk(p.nodes['board-task-body']).filter(n=>n.tag==='h3'||n.tag==='summary').map(n=>n.textContent||(n.children[0]||{}).textContent);
  return {p,t,give,open,heads,body:()=>p.nodes['board-task-body'],fold:()=>p.walk(p.nodes['board-task-body']).find(n=>n.classList.contains('board-own'))};
};
(async()=>{
  { // colour codes: taken out of texts, lists and objects; what looks like one but is none stays
    const p=env([]),clean=x=>{p.env.x_=x;return p.run('termPlain(x_)')};
    assert.equal(clean(`${ESC}[0m> build ${ESC}[91m${ESC}[1mError: ${ESC}[0mMissing`),'> build Error: Missing');assert.equal(clean(`${ESC}]0;title${String.fromCharCode(7)}a${ESC}(Bb${ESC}`),'ab');assert.equal(clean('a[0m] [1] ok'),'a[0m] [1] ok');
    assert.equal(JSON.stringify(clean({a:[`${ESC}[1mx`,{b:`y${ESC}[0m`}],n:1,z:null})),'{"a":["x",{"b":"y"}],"n":1,"z":null}');assert.equal(clean(null),null);
  }
  { // a running task: what the agent prints comes before what was asked for; its settings in one fold
    const {p,t,open,heads,fold,give}=board(),live={status:'underway',stage:'work',handoff:'h',live:{out:true},pickup:{phase:'running',taken_by:'k',computer:'desk',since:1,heartbeat:p_now()}};function p_now(){return Date.now()/1000}
    await open(t('a',live));let h=heads();assert(h.indexOf('Watch and steer')>=0&&h.indexOf('Watch and steer')<h.indexOf('What to do'),h.join());assert.equal(h.filter(x=>x==='Watch and steer').length,1);
    assert(h.indexOf('Watch and steer')>h.indexOf('What you can do'),'under what happened');
    assert(fold()&&!fold().open,'nothing is set: closed');const inside=p.walk(fold()).filter(n=>n.tag==='h3').map(n=>n.textContent);assert(inside.includes('Skip review')&&inside.includes('Folders outside its own'),inside.join());
    fold().open=true;await p.run("boardOpen('a',{again:true})");await settle();assert(fold().open,'drawn again it stays as it was left');fold().open=false;await p.run("boardOpen('a',{again:true})");await settle();assert(!fold().open);
    for(const set of [{group:'g'},{skip_review:{choice:'skip'}},{thinking:{own:'low'}},{folders:[{id:'f',path:'/x',access:'read',state:'allowed'}]}]){await open(t('n'+JSON.stringify(set).length,{...live,...set}));assert(fold().open,JSON.stringify(set))}
    // closed by hand, then something more is set: it opens again
    await open(t('b',{...live,group:'g'}));fold().open=false;await p.run("boardOpen('b',{again:true})");await settle();assert(!fold().open);give(t('b',{...live,group:'g',skip_review:{choice:'skip'}}));await p.run("boardOpen('b',{again:true})");await settle();assert(fold().open);
    // the panel still knows which part of the fold a box stands in
    const g=p.walk(fold()).find(n=>n.tag==='input'&&n.placeholder==='none');p.env.g_=g;assert.equal(p.run('tpPart(g_)'),'Task group');
  }
  { // a folder that waits: its answer stands first, and every place says that it waits for you
    const {p,t,open,heads,body}=board(),ask={id:'f1',path:'/srv/data',access:'write',state:'needs_ok',reason:'fixtures'},w=t('w',{folders:[ask,{id:'f2',path:'/logs',access:'read',state:'allowed'}],pickup:{phase:'waiting',since:1}});
    await open(w);const h=heads();assert(h.indexOf('Needs your OK on a folder')>=0&&h.indexOf('Needs your OK on a folder')<h.indexOf('What to do'),h.join());
    const b=p.walk(body()).filter(n=>n.tag==='button').map(n=>n.textContent);assert.equal(b.filter(x=>x==='Allow').length,1);assert.equal(b.filter(x=>x==='Decline').length,1);
    const said=p.flat(body());assert.match(said,/It waits for your OK on a folder outside its own\. Press Allow or Decline/);assert.doesNotMatch(said,/Nothing is blocking it|Queued|It waits its turn/);
    p.env.w_=w;assert.equal(p.run('bvStatus(w_).text'),'Needs your OK on a folder');assert.equal(p.run('bvStatus(w_).kind'),'warn');assert.equal(p.run('bfNeedsMe(w_)'),true);assert.equal(p.run("uxBlocker(w_).kind"),'approval');
    p.button(body(),'Allow').onclick();await settle();assert.equal(JSON.stringify(p.run("calls.filter(c=>c[0]==='approval_approve')")),'[["approval_approve",{"id":"folder:f1"}]]');
    await open(t('k',{product:'item',folders:[{...ask,from_item:true}]}));assert(p.button(body(),'Open its item to answer')&&!p.button(body(),'Allow'),'what the item asked for is answered there');
    p.env.w_=t('d',{status:'done',folders:[ask]});assert.equal(p.run('boardFolderAsked(w_)'),false);p.env.w_={...w,folder_ask:false};assert.equal(p.run('boardFolderAsked(w_)'),false,'the hub knows better');p.env.w_=t('k',{folders:[{...ask,from_item:true}]});assert.equal(p.run('boardFolderAsked(w_,true)'),false,'one ask counts once');
    // the line over the columns counts it
    p.env.w_=w;p.run("list={items:[],columns:{todo:[w_],underway:[],review:[],needs_you:[]},counts:{todo:1,underway:0,review:0,needs_you:0},item_counts:{},completed_total:0}");
    p.run("boardRunsDraw=boardDependenciesDraw=boardInsights=()=>{};boardDoneDraw=boardRoster=boardSettings=boardResults=async()=>{}");await p.run('boardRefresh()');await settle();assert.match(p.nodes['board-summary'].textContent,/1 needs you/);
  }
  { // sent is not running; and an open task keeps up with the board, without anybody's typing being lost
    const {p,t,open,give,body}=board();p.run("boardRunsDraw=boardDependenciesDraw=boardInsights=()=>{};boardDoneDraw=boardRoster=boardSettings=boardResults=async()=>{}");
    const sent=t('s',{status:'underway',stage:'work',handoff:'h',pickup:{phase:'dispatched',since:p.now()/1000}}),board_=async o=>{p.env.w_=o;p.run("list={items:[],columns:{todo:[],underway:w_.status==='underway'?[w_]:[],review:w_.status==='review'?[w_]:[],needs_you:[]},counts:{todo:0,underway:1,review:0,needs_you:0},item_counts:{},completed_total:0}");await p.run('boardRefresh()');await settle()};
    await open(sent);let said=p.flat(body());assert.match(said,/Sent, not taken yet/);assert.match(said,/No computer has taken it yet/);assert.doesNotMatch(said,/Running/);
    const runs={...sent,pickup:{phase:'running',taken_by:'k',computer:'desk',since:p.now()/1000,heartbeat:p.now()/1000}},reads=()=>p.run("calls.filter(c=>c[0]==='board_task_get').length"),n=reads();
    await board_(runs);said=p.flat(body());assert.match(said,/Running on desk/);assert.doesNotMatch(said,/No computer has taken it yet|Start or wake/);assert.equal(reads(),n,'the summary needs no read of its own');
    const kept=p.walk(body()).find(x=>x.classList.contains('bv-summary'));await board_(runs);assert.equal(p.walk(body()).find(x=>x.classList.contains('bv-summary')),kept,'the same words: the same nodes');
    const review={...runs,status:'review',stage:'review',handoff:'h2'};give(review);const box=p.nodes['board-reply-text']||p.walk(body()).find(x=>x.tag==='input');assert(box);box.tagName='INPUT';p.document.activeElement=box;
    await board_(review);await p.advance(1000);await settle();assert.equal(reads(),n,'not while somebody types in it');
    p.document.activeElement=p.document.body;await board_(review);await p.advance(1000);await settle();assert.equal(reads(),n+1,'the work moved on: the whole task is read again');assert.equal(p.document.activeElement,p.document.body,'and the focus stays where it was');
    await board_(review);await p.advance(1000);await settle();assert.equal(reads(),n+1,'once');
    // the read fails: what stands there stays
    const next={...review,status:'underway',handoff:'h3',stage:'fix'};p.run("given.s=null;var was_=auto;auto=(op,a)=>{if(op==='board_task_get')throw Error('away');return was_(op,a)}");await board_(next);await p.advance(1000);await settle();assert.doesNotMatch(p.flat(body()),/could not load/);
  }
  { // a project made after the page was loaded has its name, after one more read of the list; an id nobody knows is asked for once
    const {p,t,open}=board();p.run("projects=[{id:'old',name:'Old',archived:true}];named=[{id:'old',name:'Old',archived:true},{id:'new-1',name:'Brand new'}]");const reads=()=>p.run("calls.filter(c=>c[0]==='list_projects').length"),meta=()=>p.flat('board-task-meta');
    await open(t('o',{project:'old'}));assert.match(meta(),/project Old/,'an archived one too');assert.equal(reads(),0);
    await open(t('p',{project:'new-1'}));assert.match(meta(),/project Brand new/);assert.doesNotMatch(meta(),/new-1/);assert.equal(reads(),1);p.env.w_=t('p',{project:'new-1'});assert.equal(p.run('bvProject(w_)'),'Brand new');
    await open(t('q',{project:'gone'}));await open(t('q',{project:'gone'}));assert.match(meta(),/project gone/);assert.equal(reads(),2);
  }
  { // a container worker's result: its last words first, the rest in folds, as Markdown; anything else whole
    const {p,t,open,body}=board(),part=x=>{p.env.x_=x;return JSON.parse(JSON.stringify(p.run('boardResultRead(x_)')))};
    const report='Changed paths (against /task/source at revision 1):\n- app.js\n\n## Tests\n\n'+'node test.js passes. '.repeat(30),end='**Done.** The total adds up now, and the test that was missing is there: see app.test.js.';
    const head='Staged change:a65cfcd8c9ec for approval.\nOpenCode worker_6570 from revision 1\n',by='OpenCode deeprelay/deepseek-v4.1-flash | source revision 1\n',rev='Independent review (advisory)\nOpenCode claude/sonnet | source revision 1\nWorker report (unverified)\nLooks right.\n';
    const full=head+rev+by+'Worker report (unverified)\n'+report+'\n\n'+end,r=part(full);
    assert.deepEqual([r.change,r.by,r.revision,r.said,r.report,r.notes,r.left],['change:a65cfcd8c9ec','deeprelay/deepseek-v4.1-flash','1',end,report.trim(),[],'']);assert.match(r.review,/^OpenCode claude\/sonnet.*\n.*\nLooks right\.$/);
    await open(t('r',{status:'done',result:full,take_out:{saved:true,out:null}}));let said=p.flat(body());assert.doesNotMatch(said,/for approval|worker_6570|not in the project yet/);assert(said.indexOf('The total adds up now')<said.indexOf('Independent review')&&said.indexOf('Independent review')<said.indexOf("Worker's report"));assert(p.walk(body()).some(n=>n.tag==='strong'&&n.textContent==='Done.'||n.tag==='strong'&&p.flat(n)==='Done.'),'drawn as Markdown');
    await open(t('r2',{status:'review',result:full,take_out:{saved:false,out:null}}));assert.match(p.flat(body()),/Its change is not in the project yet \(change:a65cfcd8c9ec\)/);
    assert.equal(part(by+'All done').said,'All done');assert.deepEqual(part(by+'Fell back from a (out) to b.\nAll done').notes,['Fell back from a (out) to b.']);assert.equal(part(head+by+'Worker report (unverified)\nShort.\n\nDone.').said,'Short.\n\nDone.','a short one needs no fold');
    assert.deepEqual(part(head+'Independent review (advisory) skipped: a person moved the task to review before it ran.\n'+by+'ok\n\n(Moved to review early: the worker had not written its patch yet.)').notes,['Independent review (advisory) skipped: a person moved the task to review before it ran.','(Moved to review early: the worker had not written its patch yet.)']);
    assert.match(part(head+rev.trim()+'\nLeft out because another task changed the same lines while this one ran: README.md. What\n+x\n'+by+'ok').left,/README\.md[^]*\+x$/);
    const list='Intro.\n\n'+'Long words. '.repeat(50)+'\n\nWhat I did:\n\n- one thing that is described at some length here\n- another thing that is described at some length here';assert(part(by+'Worker report (unverified)\n'+list).said.startsWith('What I did:'),'a list keeps the line over it');
    const code='A. '.repeat(200)+'\n\nRun it like this, and look at the numbers it prints for each of the orders in the list:\n\n```\na\n\nb\n```';assert(part(by+'Worker report (unverified)\n'+code).said.startsWith('Run it like this'),'code is not cut in two');
    for(const odd of ['Just words with **bold**',head+'no header',head+rev+by+'x\n'+by+'y',head+by+'x\n'+by+'y','Staged change:x for approval.\nsomething else\n'+by+'z','x\n'+by+'y',by,''])assert.equal(part(odd),null,odd);
    await open(t('r3',{status:'done',result:head+by+'a\n'+by+'b'}));assert.match(p.flat(body()),/Staged change/,'not recognised: whole');
  }
  { // the live view: words while nothing is printed; a colour code cut in two; what was printed shows
    const p=env([],{pre:"function bArea(){return el('textarea')}function bButton(t,c,f){const b=el('button',t,c);b.onclick=f;return b}var dlg=el('dialog');dlg.id='board-task-dialog';dlg.open=true;document.body.append(dlg);var now_={state:'running',steerable:true,text:'',total:0,steers:[],handoff:'h'};auto=()=>now_"});p.load('js/board_live.js');
    p.run("dlg.append(...boardLivePart({id:'t'}))");const box=p.document.getElementById('board-task-dialog'),out=()=>p.walk(box).find(n=>n.classList.contains('board-live-out')),none=()=>p.walk(box).find(n=>n.classList.contains('board-live-none')),look=async o=>{Object.assign(p.env.now_,o);await p.advance(2000);await settle()};
    assert(out().hidden&&none().hidden,'nothing is said before the hub answered');await p.advance(0);await settle();assert(out().hidden);assert.equal(none().hidden,false);assert.equal(none().textContent,'Nothing printed yet. Some agents only print when they finish.');
    await look({text:`${ESC}[1mBuilding${ESC}[3`});assert.equal(out().textContent,'Building');assert(!out().hidden&&none().hidden);await look({text:'1m red'});assert.equal(out().textContent,'Building red');
  }
  { // a board opened in a tab in the background has not asked yet: Loading, until its first read is back
    const {p}=board("var said=[],viewTabSets={board:{waiting:on=>said.push(on)}};");p.document.hidden=true;await p.run('boardRefresh()');assert.equal(JSON.stringify(p.run('said')),'[true]');assert.equal(p.run("calls.some(c=>c[0]==='board_list')"),false);
    p.run("boardAsked=true;said=[]");await p.run('boardRefresh()');assert.equal(p.run('said').length,0);assert.match(read('js/settings-page.js'),/\|\|'tasks'\)\?\.waiting\(true\)/);
  }
  { // password managers leave the key box alone
    const {p}=board(),k=p.run("bInput('','',10,'password')");assert.equal(JSON.stringify([k.autocomplete,k.dataset]),'["new-password",{"1pIgnore":"true","lpignore":"true","bwignore":"true"}]');assert.equal(JSON.stringify(p.run("bInput('')").dataset),'{}');
  }
  { // Agents now: work the board has out opens its task, and has no Reply
    const p=env([],{pre:"var opened=[],boardOpen=async id=>{opened.push(id)},talkNew=()=>{},portalMay=()=>true;document.addEventListener=()=>{};"});p.run('addEventListener=()=>{}');p.load('js/agents-now.js');
    const acts=r=>{p.env.r_={client:'k',agent:'claude',session:'s',task:'Fix it',result:'x',...r};return p.run('nowActions(r_)')},row=acts({board:'bt_1',run:true});assert.equal(row.map(b=>b.textContent).join(),'Open the task');assert.equal(row[0].getAttribute('aria-label'),'Open the task: Fix it');
    row[0].onclick();await settle();assert.equal(JSON.stringify(p.run('opened')),'["bt_1"]');assert.equal(acts({}).map(b=>b.textContent).join(),'Reply');p.run('portalMay=()=>false');assert.equal(acts({board:'bt_1'}).length,0);
  }
  console.log('agents, the portal side: ok');
})().catch(e=>{console.error(e);process.exitCode=1});
