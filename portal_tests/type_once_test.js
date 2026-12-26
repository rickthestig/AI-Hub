// node portal_tests/type_once_test.js (hub_tests/my_words_cases.py runs it)
// Hub 1.305.0, static/js/drafts.js, my-words.js and use-again.js on a stand-in page: the list on /, what must never open it, keeping, blanks, drafts through a reload, whose they
// are, Use again, the project beside Add, the tab a project opens on and the mark on Overview.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env}=require('./portal_data_env.js'),read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const cut=(s,from,to)=>{const i=s.indexOf(from);assert(i>=0,from);return s.slice(i,s.indexOf(to,i))};
function hub(){
  const h={words:[],n:0,log:[],fail:''};
  h.add=(name,text,o={})=>{const w={id:'mw_'+(++h.n),name,text,used:null,updated:1,...o};h.words.push(w);return w};
  h.ops={my_words_list:()=>({words:h.words.map(w=>({...w})),most:300}),
    my_words_save:({name_text,words_text,id})=>{if(h.words.some(w=>w.id!==id&&w.name.toLowerCase()===name_text.toLowerCase()))throw Error('You have words named "'+name_text+'" already: choose another name');
      let w=h.words.find(x=>x.id===id);if(w)Object.assign(w,{name:name_text,text:words_text});else w=h.add(name_text,words_text);return {...w}},
    my_words_used:({id})=>({id,used:true}),my_words_remove:({id})=>{h.words=h.words.filter(w=>w.id!==id);return {id,removed:true,undo:'u1'}},
    routines_list:()=>({routines:h.routines||[]}),request_files_again:({files})=>({files:files.filter(f=>f!=='gone').map(f=>({id:f+'c',name:f+'.txt',size:3,mime:''})),gone:files.filter(f=>f==='gone').length}),
    prompt_handoff_read:({id})=>({id,prompt:'The whole text'}),board_settings:()=>({}),board_task_add:a=>({id:'t9',title:a.title}),talk_file_drop:()=>({removed:true})};
  h.auto=(op,a)=>{h.log.push([op,a]);if(h.hold===op)return undefined;if(h.fail)throw Error(h.fail);const f=h.ops[op.replace(/^me_/,'')];if(!f)throw Error('Unknown operation '+op);return JSON.parse(JSON.stringify(f(a||{})))};
  h.sent=op=>h.log.filter(c=>c[0]===op).map(c=>c[1]);return h;
}
function make({h=hub(),local=null,who={hub_account:true},pre='',own=false,ids={},files=[]}={}){
  const p=env([],{now:1766400000000,ids});p.h=h;if(local)p.env.localStorage=local;if(own)p.body.className='me-page';
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(x=>x.tag!=='#text'&&x.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  const mk=p.document.createElement;p.document.createElement=t=>{const x=mk(t);
    if(t==='select'){Object.defineProperty(x,'options',{configurable:true,get(){return x.children}});Object.defineProperty(x,'selectedIndex',{get(){return Math.max(0,x.children.findIndex(o=>o.value===x.value))}})}
    if(t==='textarea'||t==='input'){let v='';Object.defineProperty(x,'value',{get(){return v},set(s){v=String(s);x.selectionStart=x.selectionEnd=v.length}});x.value='';x.setSelectionRange=(a,b)=>{x.selectionStart=a;x.selectionEnd=b};x.maxLength=-1;x.type=t==='input'?'text':'textarea'}
    const send=x.dispatchEvent;x.dispatchEvent=e=>{send(e);if(e.bubbles)p.fire(p.document,e.type,{...e,target:x})};return x};
  Object.assign(p.env,{h,Object,Array,Event:class{constructor(type,o={}){this.type=type;Object.assign(this,o)}},innerWidth:1200,innerHeight:800,who});p.env.auto=(op,a)=>h.auto(op,a);
  p.run(`said=[];notice=(t,e,o)=>{toasts.push(t);said.push([t,!!e])};askForm=async o=>{asked.push(o);return answer(o)};portalWhoData=null;portalMay=()=>true;boardSettingsState={};
    portalWho=async()=>{portalWhoData=who;return who};`);

  p.load('js/prefs.js');p.run(pre);for(const f of ['js/bring-in-read.js','js/prompt-blanks.js','js/drafts.js','js/my-words.js','js/use-again.js',...files])p.load(f);
  p.tick=async(ms=0)=>{for(let i=0;i<8;i++){await new Promise(r=>setImmediate(r));await p.advance(i===3?ms:1)}};
  p.area=(cls='talk-box')=>{const f=p.document.createElement('form'),t=p.document.createElement('textarea');f.className=cls;f.append(t);p.main.append(f);p.document.activeElement=t;return t};
  p.input=(t,type='insertText')=>{p.fire(t,'input',{inputType:type});p.fire(p.document,'input',{target:t,inputType:type})};
  p.type=(t,s)=>{for(const c of s){const a=t.selectionStart;t.value=t.value.slice(0,a)+c+t.value.slice(t.selectionEnd);t.setSelectionRange(a+1,a+1);p.input(t)}};
  p.key=(t,key,o={})=>{const e={type:'keydown',key,target:t,defaultPrevented:false,preventDefault(){e.defaultPrevented=true},stopImmediatePropagation(){e.stopped=true},stopPropagation(){},...o};p.fire(p.document,'keydown',e);return e};
  p.list=()=>p.document.querySelector('.wd-list');p.names=()=>p.list()?p.walk(p.list()).filter(x=>x.tag==='strong').map(x=>x.textContent):null;
  p.click=x=>p.fire(x,'click');return p;
}
(async()=>{
  /* ---- the list ---- */
  let h=hub();h.add('Read first','Read the start page first.');h.add('Tests too','Run the tests, and say what you did not check.');h.add('Home visit','Water the plants');h.routines=[{id:'r1',name:'Nightly tests',prompt:'Run all tests'},{id:'r2',name:'A recipe',prompt:'',recipe:{}}];
  let p=make({h}),t=p.area();p.type(t,'/');await p.tick();same(p.names(),['Read first','Tests too','Home visit','Nightly tests']);
  p.type(t,'te');same(p.names(),['Tests too','Nightly tests'],'a word of the name, the ones that begin with it first');let e=p.key(t,'Enter');assert(e.defaultPrevented&&e.stopped,'Enter does not reach Send');await p.tick();
  assert.equal(t.value,'Run the tests, and say what you did not check.');assert.equal(p.list(),null);same(h.sent('my_words_used').map(a=>a.id),['mw_2']);
  p.type(t,' /ni');e=p.key(t,'ArrowDown');p.key(t,'Enter');await p.tick();assert.equal(t.value,'Run the tests, and say what you did not check. Run all tests','a saved prompt, after a space');assert.equal(h.sent('my_words_used').length,1,'only your own words count');
  /* ---- what must never be disturbed ---- */
  t=p.area();p.type(t,'/home');same(p.names(),['Home visit']);e=p.key(t,'Enter');assert(!e.defaultPrevented,'a usual folder: Enter is Enter');assert.equal(p.list(),null);assert.equal(t.value,'/home');
  t.value='';p.type(t,'/home/eg');assert.equal(p.list(),null);t.value='';p.type(t,'12/25');assert.equal(p.list(),null);t.value='';p.type(t,'and/or');assert.equal(p.list(),null);t.value='';p.type(t,'a / b');assert.equal(p.list(),null);
  t.value='';p.type(t,'/zzz');assert.equal(p.list(),null);e=p.key(t,'Enter');assert(!e.defaultPrevented,'nothing fits: nothing is held');t.setSelectionRange(1,4);
  t.value='/te';p.input(t,'insertFromPaste');assert.equal(p.list(),null,'a paste opens nothing');t.value='see /';t.setSelectionRange(5,5);p.input(t,'insertFromPaste');assert.equal(p.list(),null);t.value='x';t.value='/';t.setSelectionRange(1,1);p.input(t,'deleteContentBackward');assert.equal(p.list(),null);
  t.value='';p.type(t,'/te');e=p.key(t,'Escape');assert(e.defaultPrevented);assert.equal(t.value,'/te','Escape leaves the /');assert.equal(p.list(),null);p.type(t,'s');assert.equal(p.list(),null,'and stays closed');
  const c={type:'cancel',target:p.body,preventDefault(){c.no=true},stopImmediatePropagation(){}};p.fire(p.document,'cancel',c);assert(c.no,'that Escape closes no pop-up');await p.advance(400);const c2={type:'cancel',target:p.body,preventDefault(){c2.no=true},stopImmediatePropagation(){}};p.fire(p.document,'cancel',c2);assert(!c2.no);
  const other=p.area('some-form');p.type(other,'/te');assert.equal(p.list(),null,'only the boxes that are named');t.value='';p.type(t,'/te');e=p.key(t,'Enter',{shiftKey:true});assert(!e.defaultPrevented);
  t.value='';p.type(t,'/x');assert.equal(p.list(),null);t.value='/';t.setSelectionRange(1,1);p.input(t,'deleteContentBackward');assert(p.list(),'one letter back: the names are there again');p.run('wdClose()');
  /* ---- too long, and gone meanwhile ---- */
  t.value='';t.maxLength=10;p.type(t,'/te');p.key(t,'Enter');await p.tick();assert.equal(t.value,'/te');assert.match(p.env.said.at(-1)[0],/36 characters longer than this box takes/);t.maxLength=-1;
  /* ---- blanks ---- */
  h.add('Fix it','Fix {{what}} in {{file}}.',{last:{file:'a.py'}});p.run('wdMine.at=0;asks=[];pbAsk=async o=>{asks.push(o);return o.words&&{values:{what:"it",file:"a.py"},words:new Map([["what","it"],["file","a.py"]])}}');t.value='';p.type(t,'/fix');await p.tick();p.key(t,'Enter');await p.tick();
  assert.equal(t.value,'Fix it in a.py.');same(p.run('asks[0].fields'),[{name:'what',kind:'text'},{name:'file',kind:'text'}]);same(h.sent('my_words_used').at(-1),{id:'mw_4',values_text:{what:'it',file:'a.py'}});
  p.run('pbAsk=async()=>null');t.value='';p.type(t,'/fix');p.key(t,'Enter');await p.tick();assert.equal(t.value,'/fix','closed without an answer: the / stays');
  /* ---- keeping, from the box and from a selection ---- */
  t.value='';p.type(t,'Make no new files. /');await p.tick();const act=l=>p.walk(p.list()).find(x=>x.classList&&x.classList.contains('wd-act')&&p.flat(x).includes(l));assert(act('Keep what is in this box'));let tries=0;p.env.answer=o=>tries++?{name:'No files',text:o.fields[1].value}:{name:'Read first',text:o.fields[1].value};
  p.click(act('Keep what is in this box'));await p.tick();assert.equal(t.value,'Make no new files. ');assert.equal(p.env.asked.at(-1).text,'You have words named "Read first" already: choose another name','what was typed comes back with the reason');assert.equal(h.words.at(-1).text,'Make no new files.');assert.match(p.env.said.at(-1)[0],/Kept "No files"/);
  t.value='One two three';t.setSelectionRange(4,7);p.fire(p.document,'beforeinput',{target:t,data:'/'});t.value='One / three';t.setSelectionRange(5,5);p.input(t);await p.tick();p.env.answer=()=>null;p.click(act('Keep the text you had selected'));await p.tick();assert.equal(t.value,'One two three','the selection is back');assert.equal(p.env.asked.at(-1).fields[1].value,'two');
  /* ---- the hub does not answer, or late ---- */
  let h2=hub();h2.fail='no answer';p=make({h:h2});t=p.area();p.type(t,'/');await p.tick();assert.match(p.flat(p.list()),/could not be read/);e=p.key(t,'Enter');assert(!e.defaultPrevented);
  h2=hub();p=make({h:h2});t=p.area();p.type(t,'/');await p.tick();assert.match(p.flat(p.list()),/Nothing kept yet/);assert(!p.key(t,'Enter').defaultPrevented,'nothing kept: Enter sends as it did');
  h2=hub();h2.add('Old','x');h2.hold='my_words_list';p=make({h:h2});t=p.area();p.type(t,'/');await p.tick();assert.match(p.flat(p.list()),/Reading/);h2.hold='';p.run('wdAgain()');await p.tick();p.run('held.my_words_list[0].y({words:[],most:300})');await p.tick();same(p.run('wdMine.words.map(w=>w.name)'),['Old'],'a late answer is not drawn over a newer one');
  /* ---- a person's own page ---- */
  h2=hub();h2.add('Mine','My text');p=make({h:h2,own:true});t=p.area();p.type(t,'/mi');await p.tick();p.key(t,'Enter');await p.tick();assert.equal(t.value,'My text');assert(h2.log.every(c=>c[0].startsWith('me_')));

  /* ---- drafts through a reload ---- */
  const forms=q=>{const a=q.document.createElement('textarea'),b=q.document.createElement('input'),s=q.document.createElement('select'),f=q.document.createElement('form');f.append(a,b,s);q.main.append(f);q.env.F={a,b,s,f};q.run("s1=F.s;s1.append(new Option('One','1'),new Option('Two','2'));s1.value='1'");return q.env.F};
  const keep=(q,o='')=>q.run(`K=wdDraft({key:'k',fields:{text:F.a,name:F.b,pick:F.s},into:F.f${o}})`);
  p=make();await p.run('portalWho()');let F=forms(p);keep(p);F.a.value='Long words';p.fire(F.a,'input',{});F.s.value='2';p.fire(F.s,'change',{});
  let q=make({local:p.local});F=forms(q);keep(q);assert.equal(F.a.value,'','not before the hub said who you are');await q.run('wdReady()');await q.tick();assert.equal(F.a.value,'Long words');assert.equal(F.s.value,'2');assert.match(q.flat(F.f),/What you typed before is back/);
  q.button(F.f,'Start fresh').onclick();same([F.a.value,F.s.value],['','1']);assert.equal([...q.local._m.keys()].filter(k=>k.startsWith('aihub.draft')).length+[...p.local._m.keys()].filter(k=>k.startsWith('aihub.draft')).length,0,'gone');
  p=make();await p.run('portalWho()');F=forms(p);keep(p);F.a.value='Mine';p.fire(F.a,'input',{});q=make({local:p.local,who:{user:'u2'}});await q.run('portalWho()');F=forms(q);keep(q);assert.equal(F.a.value,'','another account finds nothing');
  q=make({local:p.local});await q.run('portalWho()');F=forms(q);keep(q);assert.equal(F.a.value,'Mine');q.run('K.sent()');q=make({local:p.local});await q.run('portalWho()');F=forms(q);keep(q);assert.equal(F.a.value,'','sent: gone');
  F.s.value='2';q.fire(F.s,'change',{});assert.equal(q.run("wdDraftGet('k')"),null,'a menu alone is no draft');F.a.value='password = hunter2-hunter2-hunter2';q.fire(F.a,'input',{});assert(![...p.local._m.values()].some(v=>v.includes('hunter2')),'what looks like a password is not written down');assert.equal(q.run("wdDraftGet('k').now.text"),'password = hunter2-hunter2-hunter2','but stays for this visit');
  F.a.value='Kept';q.fire(F.a,'input',{});q=make({local:p.local});q.setNow(q.now()+31*86400000);await q.run('portalWho()');F=forms(q);keep(q);assert.equal(F.a.value,'','30 days');
  p=make();await p.run('portalWho()');for(let i=0;i<90;i++){p.run(`wdTidied='';wdDraftPut('n${i}',{x:'${i}'})`);p.setNow(p.now()+1000)}assert([...p.local._m.keys()].filter(k=>k.startsWith('aihub.draft')).length<=80);assert.equal(p.run("wdDraftGet('n89').x"),'89');
  p.env.localStorage={get length(){return 0},key:()=>null,getItem:()=>null,setItem(){throw Error('full')},removeItem(){}};p.run("wdDraftPut('full',{x:'1'})");assert.equal(p.run("wdDraftGet('full').x"),'1','a full browser: for this visit');
  p=make();await p.run('portalWho()');p.run("S=wdStore('reply');S.set('t1','Again, please')");assert.equal(p.run("S.get('t1')"),'Again, please');assert.equal(p.run("S.get('t2')"),undefined);p.run("S.delete('t1')");assert.equal(p.run("S.get('t1')"),undefined);
  p=make();await p.run('portalWho()');F=forms(p);F.a.value='As kept';keep(p,',old:true');F.a.value='Changed';p.fire(F.a,'input',{});q=make({local:p.local});await q.run('portalWho()');F=forms(q);F.a.value='Changed by somebody';keep(q,',old:true');assert.match(q.flat(F.f),/It changed on the hub since: saving puts yours in its place/);

  // an edit goes on top of what the hub has now: what somebody else changed and you did not touch is not taken back
  p=make();await p.run('portalWho()');F=forms(p);F.a.value='Words';F.b.value='Name';keep(p,',old:true');F.a.value='My words';p.fire(F.a,'input',{});q=make({local:p.local});await q.run('portalWho()');F=forms(q);F.a.value='Words';F.b.value='A new name';F.s.value='2';keep(q,',old:true');same([F.a.value,F.b.value,F.s.value],['My words','A new name','2']);assert.match(q.flat(F.f),/on top of what changed on the hub since/);
  // a choice that is not in the list stays itself and is never sent as another one
  p=make();await p.run('portalWho()');F=forms(p);p.run("s1.append(new Option('Three','3'))");keep(p);F.a.value='For three';F.s.value='3';p.fire(F.a,'input',{});q=make({local:p.local});await q.run('portalWho()');F=forms(q);keep(q);assert.equal(F.s.value,'3','not the first one');assert.match(q.flat(F.s),/not in the list now/);
  q.run("s1.replaceChildren(new Option('One','1'));wdWant(s1)");assert.equal(F.s.value,'3','still not there');q.run("s1.replaceChildren(new Option('One','1'),new Option('Three','3'));wdWant(s1)");same([F.s.value,F.s.children.length,F.s.dataset.want],['3',2,undefined]);

  /* ---- the project a new task starts with, and beside Add ---- */
  p=make({pre:"currentView='board';bfNow={};"});await p.run('portalWho()');assert.equal(p.run('wdProject()'),'');p.run("wdProjectUsed('p2')");assert.equal(p.run('wdProject()'),'p2');p.run("bfNow={project:'p1'}");assert.equal(p.run('wdProject()'),'p1');p.run("bfNow={project:'(none)'}");assert.equal(p.run('wdProject()'),'');p.run("currentView='detail';current={id:'p3'}");assert.equal(p.run('wdProject()'),'p3');
  p.run("P=el('select');P.append(new Option('No project',''),new Option('Thesis','p1'));P.value='p1';G=wdGoes(P)");assert.match(p.flat(p.run('G.node')),/In.*Thesis/);p.run("P.value='';G.draw()");assert.match(p.run('G.node.textContent'),/In no project/);
  /* ---- the tab a project opens on ---- */
  p=make({ids:{'tab-files':'button','tab-overview':'button'},pre:"window=globalThis;openProject=id=>wdPane(id);"});await p.run('portalWho()');p.nodes['tab-files'].dataset.pane='files';p.run("current={id:'p1'};wdPaneUsed('files')");assert.equal(p.run("wdPane('p1')"),'files');assert.equal(p.run("wdPane('p2')"),'overview');assert.equal(p.run("wdPane('p1',3)"),'overview','an older revision');
  assert.equal(p.run("wdOverview('p1')"),'overview');assert.equal(p.run("wdPane('p1')"),'files');p.nodes['tab-files'].hidden=true;assert.equal(p.run("wdPane('p1')"),'overview','a tab that is not there');p.nodes['tab-files'].hidden=false;p.run("wdPaneUsed('overview')");assert.equal(p.run("wdPane('p1')"),'overview');
  /* ---- the mark ---- */
  p.run("W=el('div');W.id='board-work-panel';W.dataset.needs='0';document.body.append(W);wdLookDraw()");const mark=()=>p.nodes['tab-overview'].querySelector('.wd-look');assert.equal(mark(),null);p.run("W.dataset.needs='2';wdLookDraw()");assert.match(p.flat(mark()),/needs a look/);p.run('W.hidden=true;wdLookDraw()');assert.equal(mark(),null);
  /* ---- Use again ---- */
  h=hub();p=make({h,pre:"added=[];boardAdd=o=>added.push(o.given);boardRefresh=async()=>{};currentView='board'"});await p.run("wdTaskAgain({id:'t1',title:'Paint',detail:'Blue',project:'p1',priority:1,files:[{id:'f1'},{id:'gone'}]})");let g=p.run('added[0]');same([g.title,g.detail,g.project,g.priority,g.keep,g.files.map(f=>f.id)],['Paint','Blue','p1',1,'again:t1',['f1c']]);assert.match(g.note,/1 file of it could not come along: add it again/);
  p=make({h,ids:{'prompt-to':'select'}});await p.run('portalWho()');F=forms(p);p.run(`$('prompt-to').append(new Option('Connector: Claude','Connector: Claude'));K=wdDraft({key:'quick',fields:{text:F.a,agent:F.b,to:F.s},into:F.f});wdPrompt={keep:K,form:F.f,text:F.a,files:null}`);F.f.scrollIntoView=()=>{};
  await p.run("wdQuickAgain({id:'h1',prompt:'The wh',prompt_length:14,to_device:'2',agent:'codex'})");same([F.a.value,F.s.value,F.b.value],['The whole text','2','codex']);assert.equal(p.run("wdSentTo({to_device:'label:connector: claude'})"),'Connector: Claude');assert.equal(p.run("wdSentTo({to_device:'route'})"),'auto');assert.equal(p.run("wdNeeds({route:{needs:['gpu','linux']}})"),'gpu, linux','the tags go along');assert.equal(p.run("wdSentTo({to_device:'label:gone'})"),'label:gone','an app that is gone is not anybody');
  F.a.value='Something else';p.env.answer=async()=>false;await p.run("wdQuickAgain({id:'h1',prompt:'x',to_device:''})");assert.equal(F.a.value,'Something else','a no keeps what is there');
  console.log('type once ok');
})().catch(e=>{console.error(e);process.exit(1)});
