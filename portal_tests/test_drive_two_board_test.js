// node portal_tests/test_drive_two_board_test.js (hub_tests/test_drive_two_board_cases.py runs it)
// Hub 1.312.6: what the second test drive found in projects, files and the Board, through the real scripts on a stand-in page: a task's page in the Work Log, a newer
// revision that somebody else saved, Contents and links to a heading, a save over a lock, forms and their messages, the sign-in window, tools without anything to choose.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const STATIC=path.join(__dirname,'..','static'),read=f=>fs.readFileSync(path.join(STATIC,f),'utf8'),between=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);const j=s.indexOf(b,i+a.length);assert(j>i,b);return s.slice(i,j)};
const FORM=`var portalMay=()=>true;function bField(l,i){const x=el('label',l);x.append(i);return x}function bSelect(o,v){const s=el('select');for(const [k,t] of o)s.append(new Option(t,k));s.value=v;return s}
 function bCheck(l,c){const i=el('input');i.type='checkbox';i.checked=!!c;const x=el('label',l);x.append(i);return [x,i]}function bButton(t,c,f){const b=el('button',t,c);b.onclick=busyHandler(b,f);return b}function bPre(t){return el('pre',t)}function wlUl(r){const u=el('ul');u.append(...r);return u}`;
/* Calls whose answer is nothing in a browser (append(), focus(), ...), with something asked of that answer: the stand-in pages may be kinder than a browser. */
const NOTHING=/\.(append|prepend|replaceChildren|after|before|replaceWith|remove|scrollIntoView|focus|setAttribute|removeAttribute|addEventListener|forEach)\(/g;
function misused(src){
  const out=[];let m;NOTHING.lastIndex=0;
  while((m=NOTHING.exec(src))){
    let i=NOTHING.lastIndex,deep=1,q='';
    for(;i<src.length&&deep;i++){const c=src[i];if(q){if(c==='\\')i++;else if(c===q)q='';continue}if('\'"`'.includes(c))q=c;else if('([{'.includes(c))deep++;else if(')]}'.includes(c))deep--}
    if(/^\s*(\??\.\s*[a-zA-Z]|\?\.|\[)/.test(src.slice(i,i+40)))out.push(src.slice(0,m.index).split('\n').length+': '+src.slice(m.index,m.index+80));
  }
  return out;
}
(async()=>{
  { // N1: nothing is asked of what append() answers, in any script; then the page itself, on a page whose append() answers nothing
    assert.deepEqual(misused("body.append(el('p')).append(back)").length,1);assert.deepEqual(misused("a.append(b);b.append(c)"),[]);
    for(const f of fs.readdirSync(STATIC,{recursive:true}).filter(f=>f.endsWith('.js')))assert.deepEqual(misused(read(f)),[],f);
    const p=env([],{pre:FORM+'var opened=[];openDialog=d=>{d.open=true;opened.push(d)};workLogOpen=()=>{opened.push("search")}'}),src=read('js/board.js');assert.equal(p.make('div').append(p.make('p')),undefined);
    p.run(between(src,'const WL_OUTCOMES=','async function wlReplayPart('));p.run("var wlReplayPart=async()=>[el('p','replays')];auto=(op,a)=>op==='work_log_task'?work:undefined");
    p.env.work={id:'t',title:'Paint',kind:'task',status:'done',revisions:[5],outcome:{state:'verified',label:'Done and verified',deployment:'live'},attempts:[],deploys:[{state:'live',revision:5,home:'server'}],tasks:[],kinds:['pickup','save','deploy'],
      events:[{at:1,kind:'pickup',text:'Taken: Codex · on desk'},{at:2,kind:'save',text:'Saved revision 5: 1 added'},{at:3,kind:'deploy',text:'Deployed it'},{at:4,kind:'deploy',text:'Revision 5 on server: live'}]};
    await p.run("workLogTask('t')");const d=p.nodes['worklog-dialog'];assert(d.open,'it opens');const back=p.button(d,'Back to the search');assert(back&&back.parentNode.tag==='p');
    const lines=p.walk(d).filter(n=>n.classList.contains('wl-event')).map(n=>p.walk(n).filter(x=>!x.children.length||x.tag==='strong').map(x=>x.textContent).join('').trim());
    assert.deepEqual(lines,['Taken: Codex · on desk','Saved: revision 5: 1 added','Deploy: Deployed it','Deploy: Revision 5 on server: live'],'a word is not said twice');back.onclick();await settle();assert.equal(p.run('opened').at(-1),'search');
  }
  { // N3: somebody else saved: one line, never a redraw; nothing for what this page saved, on an older revision, on another tab, or away
    const p=env([],{ids:{'detail-view':'section','historical-banner':'p'},pre:"var portalMay=()=>true,shown=[],newest=30;async function openProject(...a){shown.push(a)}auto=op=>op==='project_history'?{history:[{revision:newest}]}:undefined"});
    p.load('js/newer-revision.js');p.run("current={id:'P',revision:30,selected_revision:30}");const asks=()=>p.run('calls').length,line=()=>p.document.getElementById('newer-revision'),wait=async ms=>{await p.advance(ms);await settle();await p.advance(3000);await settle()};
    await wait(30000);assert.equal(asks(),1);assert.equal(JSON.stringify(p.run('calls')[0]),'["project_history",{"project_id":"P","before":0,"limit":1}]','the smallest read there is');assert.equal(line(),null);
    p.run('newest=31');await wait(30000);assert.match(p.flat(line()),/^Revision 31 is there\.  \| Show it$/);assert.equal(line().getAttribute('role'),'status');assert.equal(p.run('shown').length,0,'nothing is drawn by itself');
    p.run('newest=32');await wait(30000);assert.match(p.flat(line()),/Revision 32/);assert.equal(p.walk(p.main).filter(n=>n.id==='newer-revision').length,1);
    p.button(line(),'Show it').onclick();await settle();assert.equal(JSON.stringify(p.run('shown')),'[["P"]]');p.run('nrClear()');assert.equal(line(),null);
    // its own save, whose answer is here, or comes a moment after the look
    p.run("newest=33;nrHeard('patch_files',{project_id:'P'},{revision:33})");await wait(30000);assert.equal(line(),null);
    p.run('newest=34');for(const n=asks();asks()===n;)await p.advance(500);await settle();p.run("nrHeard('checkpoint',{project_id:'P'},{revision:34})");await p.advance(3000);await settle();assert.equal(line(),null,'the answer to its own save came a moment later');
    p.run("nrHeard('get_project',{project_id:'P'},{revision:99});nrHeard('patch_files',{project_id:'P',dry_run:true},{revision:99});nrHeard('merge_queue_view',{project_id:'P'},{revision:99});newest=35");await wait(30000);assert.match(p.flat(line()),/35/,'a read and a try are no save');p.run('nrClear()');
    const n=asks();p.document.hidden=true;await wait(90000);assert.equal(asks(),n,'not while the tab is away');p.document.hidden=false;
    p.run('current.selected_revision=20');await wait(30000);p.run("current.selected_revision=30;currentView='home'");await wait(30000);assert.equal(asks(),n,'not on an older revision nor on another page');
    p.run("currentView='detail'");p.fire(p.document,'visibilitychange');await settle();assert.equal(asks(),n+1,'at once when you come back');
    assert(read('js/base.js').includes("nrHeard(op,args,data)")&&between(read('js/detail.js'),'function projectRevisionSaid(){','\n}').includes('nrClear()')&&between(read('js/detail.js'),'function projectPanelsBlank(){','\n}').includes("'newer-revision'"));
  }
  { // N4: a heading goes to the top of the pane and the page stays; Contents marks what stands there; no width yet; a heading that is not there
    const p=env([],{pre:"var RO=[];ResizeObserver=class{constructor(f){this.f=f;RO.push(this)}observe(){}disconnect(){this.off=true}};scrollY=0;requestAnimationFrame=f=>f();localStorage={getItem(){return null},setItem(){}};function getComputedStyle(n){return {overflowY:n.flow||'visible',scrollMarginTop:n.tag==='h2'?'16px':'0px'}}"});
    p.document.removeEventListener=()=>{};p.load('js/read-view.js');p.run(between(read('js/markdown.js'),'function mdScrollTo(','/* ---- The preview: Rendered'));
    const pane=p.make('div'),body=p.make('div'),root=p.make('div'),asked=[];pane.flow='auto';Object.assign(pane,{clientHeight:400,scrollHeight:1500,clientTop:0,scrollTop:0});root.isConnected=true;pane.getBoundingClientRect=()=>({top:100,bottom:500,height:400});p.main.append(pane);pane.append(body);body.append(root);
    for(const n of [pane,body,root,p.main,p.document.body])Object.defineProperty(n,'parentElement',{configurable:true,get:()=>n.parentNode});
    const heads=['To do','Table','Code','End'].map((t,i)=>{const h=p.make('h2'),y=[0,120,900,1400][i];h.textContent=t;h.className='md-h md-h2';h.dataset.anchor=t.toLowerCase().replace(' ','-');h.getBoundingClientRect=()=>({top:100+y-pane.scrollTop,height:30});h.scrollIntoView=o=>asked.push(o.block);Object.defineProperty(h,'parentElement',{get:()=>h.parentNode});root.append(h);return {h,level:1,text:t}});
    let top=0;Object.defineProperty(pane,'scrollTop',{get:()=>top,set:v=>{top=Math.max(0,Math.min(1100,v))}});
    body.clientWidth=0;p.env.b_=body;p.env.r_=root;p.env.h_=heads;p.run('rdContents(b_,r_,h_)');const toc=p.walk(body).find(n=>n.classList.contains('rd-toc')),now=()=>p.walk(toc).filter(n=>n.attrs['aria-current']==='true').map(n=>n.textContent).join(),press=t=>p.button(toc,t).onclick();
    for(const n of p.walk(body))if(!Object.getOwnPropertyDescriptor(n,'parentElement'))Object.defineProperty(n,'parentElement',{configurable:true,get:()=>n.parentNode});
    assert.equal(toc.open,false);body.clientWidth=900;p.run('RO[0].f()');assert.equal(toc.open,true,'open once it has a width');assert.equal(p.run('RO[0].off'),true);assert.equal(now(),'To do','what stands at the top, though Table shows below it');
    const scroll=()=>p.fire(p.document,'scroll',{target:pane});
    press('Code');assert.equal(top,884,'the pane moved: the heading at its top, with its margin');assert.deepEqual(asked,['nearest'],'the page only when it is out of sight');assert.equal(now(),'Code');scroll();assert.equal(now(),'Code');
    press('End');scroll();assert.equal(now(),'End','the end of the text comes before it reaches the top: still what was pressed');top=500;scroll();assert.equal(now(),'Table');top=0;scroll();assert.equal(now(),'To do');
    root.querySelectorAll=()=>heads.map(x=>x.h);root.querySelector=()=>null;p.run("mdScrollTo(r_,'table')");assert.equal(top,104);assert.equal(p.run('toasts').length,0);p.run("mdScrollTo(r_,'gone')");assert.equal(top,104);assert.equal(p.run('toasts').at(-1),'There is no heading called "gone" here.');p.run("mdScrollTo(r_,'top')");assert.equal(p.run('toasts').length,1);
  }
  { // N5: a save over a lock went through: no error, no session, this browser's time
    const p=env([]);p.run(between(read('js/file-editor.js'),'function edWarned(','/** What check_interference'));p.run("fmtTime=t=>new Date(t*1000).toISOString().slice(11,16)+(t>Date.now()/1000-61&&t<Date.now()/1000+86400?'':' wrong day')");
    const said=w=>{p.env.w_=w;return p.run('edWarned({warnings:w_})')};
    assert.equal(said(['Touches a lock held by someone else: README.md is locked by My key, claude, session test-drive-D until 03:56 UTC: rewriting it']),'My key, claude holds a lock on README.md until 03:56: rewriting it.');
    assert.equal(said(['Touches a lock held by someone else: a b.md lines 5-13 (Plan) is locked by Desk until 23:59 UTC','Something else.']),'Desk holds a lock on a b.md lines 5-13 (Plan) until 23:59. Something else.');assert.equal(said([]),'');assert.equal(p.run('edWarned({})'),'');
    for(const f of ['file-editor','canvas-edit','file-manage','find-replace']){assert(read(`js/${f}.js`).includes('edWarned('),f);assert(!/warnings\|\|\[\]\)\.join|!!warned/.test(read(`js/${f}.js`)),f)}
  }
  { // N10: a tool with nothing to choose says what to do, and has no button that can only fail
    const src=read('js/board.js'),p=env([],{pre:FORM}),queue={revision:3,note:'n',on:false,schedule:'',entries:[],tests:[]};let sched=[],fx=[],comps=[{name:'Home',clients:[{id:'k',name:'Desk'}]}],q=queue;
    p.run(between(src,'async function wlMergeQueue(','async function wlRepro('));p.run(between(src,'async function wlFixtures(','async function wlReleaseSet('));p.env.give=op=>op==='merge_queue_view'?q:op==='maint_tests_get'?{schedules:sched}:op==='fixtures_list'?{revision:3,fixtures:fx}:op==='fixture_instances'?{instances:[]}:op==='computers_list'?comps:undefined;p.run('auto=give');
    const out=p.make('div'),draw=async f=>{p.env.o_=out;await p.run(`${f}(o_,'P')`);return p.flat(out)},tags=t=>p.walk(out).filter(n=>n.tag===t);
    assert.match(await draw('wlMergeQueue'),/^No scheduled test is on in this project yet/);assert.equal(tags('button').length+tags('select').length,0);
    q={...queue,on:true};await draw('wlMergeQueue');assert(p.button(out,'Turn off')&&!p.button(out,'Save'),'a queue that is on can still be turned off');q=queue;sched=[{id:'s',state:'on',check_name:'unit'}];await draw('wlMergeQueue');assert(p.button(out,'Turn on')&&tags('select').length===1);
    assert.match(await draw('wlFixtures'),/This project has no fixtures yet\./);assert.equal(tags('button').length+tags('select').length,0);
    fx=[{name:'db',error:'broken'}];assert.match(await draw('wlFixtures'),/db: broken.*None of its fixtures can be used yet/);fx=[{name:'db',version:1,services:[],files:2}];assert.match(await draw('wlFixtures'),/Fixture \|.*Computer \|.*What it is for/);assert(p.button(out,'Make an instance'));
    comps=[];assert.match(await draw('wlFixtures'),/No computer is connected yet/);assert(!p.button(out,'Make an instance'));
  }
  { // N12: what a form said leaves with the form; one that is on its way out already may still say why it failed
    const src=read('js/base.js'),p=env([],{pre:"var noticeBox=()=>$('notice');"+between(src,'const RUN_BUSY_MS','/* ---- Dialogs: animated')+"dismissToast=t=>t.remove();notice=(t,e)=>{const n=el('div',t,'toast'+(e?' error':''));$('notice').append(n);return n}",ids:{notice:'div'}});
    const box=p.nodes.notice,d=p.make('dialog'),form=p.make('form'),go=p.make('button'),errs=()=>box.children.map(n=>n.textContent);box.querySelectorAll=()=>[...box.children];form.append(go);d.append(form);p.main.append(d);d.showModal();
    const fail=t=>{p.env.t_=t;return p.run('run(()=>{throw Error(t_)})')({currentTarget:form,submitter:go,preventDefault(){}})};
    await fail('Fill in goal first.');assert.deepEqual(errs(),['Fill in goal first.']);d.close();assert.deepEqual(errs(),[]);
    d.showModal();d._closing=true;await fail('It was not saved.');d._closing=false;d.close();assert.deepEqual(errs(),['It was not saved.'],'nobody has read this one yet');box.replaceChildren();
    const inline=p.make('form'),add=p.make('button'),cancel=p.make('button');inline.append(add);p.main.append(inline,cancel);p.env.t_='How often? Give a number.';await p.run('run(()=>{throw Error(t_)})')({currentTarget:add,preventDefault(){}});await p.run('run(()=>{})')({currentTarget:cancel,preventDefault(){}});assert.equal(errs().length,1,'the form is still there');
    inline.remove();inline.isConnected=false;await p.run('run(()=>{})')({currentTarget:cancel,preventDefault(){}});assert.deepEqual(errs(),[]);
    const two=p.make('form'),b2=p.make('button');two.append(b2);p.main.append(two);p.env.t_='Pick a recipe first.';await p.run('run(()=>{throw Error(t_)})')({currentTarget:b2,preventDefault(){}});p.run('noticeSettled({})');assert.equal(errs().length,1,'1.312.7: a press elsewhere leaves it while the form is there');
    two.remove();two.isConnected=false;p.run('noticeSettled({})');assert.deepEqual(errs(),[],'a plain Cancel takes it along');assert.match(src,/addEventListener\('click',\(\)=>setTimeout\(\(\)=>noticeSettled\(\{\}\),0\)\)/);
  }
  { // N12: the sign-in window says it; no red message says it again. A cancelled task is held by nothing. The Board's line does not say nothing is open beside what is held
    const p=env([],{pre:"stepUp=null"});p.load('js/reauth.js');const quiet=t=>{p.env.t_=t;return p.run('reauthQuiet(t_)')};assert.equal(quiet('Confirm it is you (sign in again), then try that again.'),false);
    p.run("stepUp('')");for(const t of ['Confirm it is you (sign in again), then try that again.','Confirm it is you, then try again.','Sign in to continue, then retry.'])assert.equal(quiet(t),true,t);assert.equal(quiet('Not saved: the disk is full.'),false);
    const b=env([],{pre:"boardTasks=new Map();var BOARD_PRIORITY=[],boardSettingsState=null;"+FORM});b.load('js/board-views.js');b.env.t_={id:'x',kind:'task',status:'cancelled',paused:true,waits_person:true,updated:1,stopped:'Automation is paused for this project'};
    b.run("bvHeld=()=>({why:'Its project is paused.'})");assert.match(b.flat(b.run("bvSummary(t_,el('div'))")),/What is blocking it \| Nothing is blocking it\./);b.env.t_={...b.env.t_,status:'todo',waits_person:false};assert.match(b.flat(b.run("bvSummary(t_,el('div'))")),/It is paused\./);
    const say=between(read('js/board.js'),"$('board-summary').textContent=","    if(typeof lookMostBoard"),line=o=>{const w={open:0,broken:0,waits:0,you:0,c:{underway:0},...o};return Function('$',...Object.keys(w),say+';return $().textContent')((n=>()=>n)({}),...Object.values(w))};
    assert.equal(line({}),'Nothing open');assert.equal(line({waits:1}),'1 held by its project');assert.equal(line({open:2,waits:1}),'2 open · 1 held by its project');
  }
  { // N6: words that are looked for: a short one is marked as a word of its own, unless it is all that was typed
    const p=env([]);p.env.NodeFilter={SHOW_TEXT:4};p.run(between(read('js/files.js'),'function markWords(','function previewInfo('));const marks=(text,words)=>{const re=[];const real=RegExp;p.env.RegExp=function(...a){const r=new real(...a);re.push(r);return r};p.document.createTreeWalker=()=>({nextNode:()=>null});p.env.w_=words;p.run('markWords({},w_)');return text.match(re[0])||[]};
    assert.deepEqual([...marks('Version on a page, On top',['sample','on'])],['on','On']);assert.deepEqual([...marks('Version',['on'])],['on']);assert.deepEqual([...marks('a+b (c)',['(c)','a+b'])],['a+b','(c)']);
  }
  { // N11: whose a new routine is, where it is added
    const p=env([],{pre:FORM+"Intl={DateTimeFormat:()=>({resolvedOptions:()=>({timeZone:'UTC'})})};"});p.document.querySelectorAll=()=>[];p.env.$prompt=0;
    const src=read('js/routines.js');p.run(between(src,'const ROUTINE_DAYS=','\n')+'\n'+between(src,'const ROUTINE_SETS=','\n'));p.run("var kindOf=el('select');kindOf.append(new Option('None',''),new Option('Tests','tests'));kindOf.value='';function recipeFields(){return {box:el('details'),kind:kindOf,get:()=>null}}function routineTargets(){return el('select')}");
    p.run(between(src,'function routineField(','function routineTargets('));p.run(between(src,'function routineForm(','function routineRunLine('));
    const form=p.run("routineForm(null,()=>{},'P')"),whose=()=>p.walk(form).find(n=>n.classList.contains('routine-whose'));assert.match(whose().textContent,/whole hub, not to this project: pausing the project does not hold it/);assert(p.button(form,'Add routine for the whole hub'));
    p.run("kindOf.value='tests'");p.fire(p.run('kindOf'),'change');assert(p.button(form,'Add routine'));assert.match(whose().textContent,/the project chosen above/);assert.equal(p.walk(p.run('routineForm(null,()=>{})')).some(n=>n.classList.contains('routine-whose')),false,'outside a project nothing is new');
  }
  console.log('test drive two, projects and board: ok');
})().catch(e=>{console.error(e);process.exitCode=1});
