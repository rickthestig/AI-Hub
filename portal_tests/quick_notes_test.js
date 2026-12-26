// node portal_tests/quick_notes_test.js (hub_tests/quick_notes_cases.py runs it)
// Hub 1.292.0, static/js/quick-notes.js and static/sw.js on a stand-in page with a small hub of its own: keeping, drafts, lost and late answers, a second press, links, what a
// note becomes, Undo, what was shared to the installed app, the ways in, and a person's own page.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {env}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),STATIC=path.join(__dirname,'..','static'),read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');
const cut=(s,from,to)=>{const i=s.indexOf(from);assert(i>=0,from);return s.slice(i,s.indexOf(to,i))};
const MENUS=(v=>cut(v,'function moreMenu(','/* ---- Status pills')+cut(v,'function rowMore(','function pill('))(read('js/views.js'));
class Reader{readAsDataURL(f){f.arrayBuffer().then(b=>{this.result=`data:${f.type||'application/octet-stream'};base64,`+Buffer.from(b).toString('base64');this.onload()})}}
/* Cache storage, as far as sw.js and the page use it. */
function cacheBox(){const all=new Map(),one=m=>({put:async(k,r)=>{m.set(String(k.url||k),r)},match:async k=>{const r=m.get(String(k.url||k));return r&&r.clone()},delete:async k=>m.delete(String(k.url||k)),keys:async()=>[...m.keys()].map(url=>({url}))});
  return {has:async n=>all.has(n),open:async n=>{if(!all.has(n))all.set(n,new Map());return one(all.get(n))},all}}
function hub(start=[]){   // a hub that keeps notes and nothing else
  const h={notes:start,files:new Map(),bin:new Map(),n:0,lose:0,fail:'',log:[]};
  const view=n=>JSON.parse(JSON.stringify(n)),find=id=>{const n=h.notes.find(x=>x.id===id);if(!n)throw Error('That note is not here any more');return n};
  h.add=(text,o={})=>{const n={id:'qn_'+(++h.n),text,project:'',project_name:'',pinned:false,state:'open',made:1766300000+h.n,updated:1,files:[],became:null,...o};h.notes.push(n);return n};
  h.ops={
    quick_notes_list:({q='',limit=50,done=0})=>{const w=q.toLowerCase().split(/\s+/).filter(Boolean),open=h.notes.filter(n=>n.state==='open'),order=l=>l.sort((a,b)=>(b.pinned?1:0)-(a.pinned?1:0)||b.made-a.made),put=h.notes.filter(n=>n.state==='sorted');
      const rows=order(w.length?h.notes.filter(n=>w.every(x=>n.text.toLowerCase().includes(x))):open);return {notes:rows.slice(0,limit).map(view),sorted:put.slice(0,w.length?0:done).map(view),found:rows.length,total:open.length,sorted_total:put.length}},
    quick_note_add:({text,project_id='',files=[],once})=>{let n=h.notes.find(x=>x.once&&x.once===once);if(n)n.text=text;else n=h.add(text,{once,project:project_id,project_name:project_id?'Thesis':''});n.files=files.map(id=>h.files.get(id));return view(n)},
    quick_note_set:({id,...a})=>{const n=find(id);if('text' in a)n.text=a.text;if('pinned' in a)n.pinned=a.pinned;if('project_id' in a){n.project=a.project_id;n.project_name=a.project_id?'Thesis':''}if(a.files)n.files=a.files.map(x=>h.files.get(x));return view(n)},
    quick_note_sorted:({id,kind,ref_text,name_text,project_id,keep})=>{const n=find(id);n.became={kind,ref:ref_text,name:name_text,project:project_id,project_name:project_id?'Thesis':''};n.state=keep?'open':'sorted';return view(n)},
    quick_note_back:({id})=>{const n=find(id);n.state='open';return view(n)},
    quick_note_remove:({id})=>{const n=find(id);h.notes=h.notes.filter(x=>x!==n);h.bin.set('u'+id,n);return {id,removed:true,undo:'u'+id}},
    undo_restore:({id})=>{h.notes.push(h.bin.get(id));return {names:['a quick note'],left:[]}},
    quick_note_file_put:({name_text,base64_data})=>{const f={id:'af_'+(++h.n),name:name_text,size:Buffer.from(base64_data,'base64').length,mime:/\.png$/.test(name_text)?'image/png':'',data:base64_data};h.files.set(f.id,f);return f},
    quick_note_file_drop:()=>({removed:true}),quick_note_file:({id})=>h.files.get(id),quick_note_files_out:({id})=>({files:find(id).files.map(f=>({...f,id:f.id+'c'}))}),
    list_projects:()=>[{id:'p1',name:'Thesis'}],board_settings:()=>({})};
  h.auto=(op,a)=>{const name=op.replace(/^me_/,'');h.log.push([op,a]);if(h.hold===op)return undefined;if(h.fail)throw Error(h.fail);if(!h.ops[name])throw Error('Unknown operation '+op);const r=h.ops[name](a||{});if(h.lose&&/_(add|set)$/.test(name)){h.lose--;throw Error('Could not reach the hub. Check your connection, then try again.')}return JSON.parse(JSON.stringify(r))};
  return h;
}
function make({h=hub(),own=false,caches=cacheBox(),local=null,pre='',at='/ai/'}={}){
  const p=env([],{now:1766400000000,ids:own?{'me-notice':'div','me-signout':'button'}:{}});p.h=h;p.caches=caches;if(own)p.body.className='me-page';
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(x=>x.tag!=='#text'&&x.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  const mk=p.document.createElement;p.document.createElement=t=>{const x=mk(t);if(t==='select')Object.defineProperty(x,'options',{configurable:true,get(){return x.children}});return x};
  Object.assign(p.env,{crypto:globalThis.crypto,File,Blob,FileReader:Reader,caches,Response,h,Object,Array});if(local)p.env.localStorage=local;
  p.env.location.pathname=at;p.env.location.href='https://hub.example'+at;
  p.env.auto=(op,a)=>h.auto(op,a);p.env.said=[];p.env.opened=[];p.env.registered=[];
  p.run(`notice=(t,e,o)=>{toasts.push(t);said.push([t,!!e,o||null])};askForm=async o=>{asked.push(o);return answer(o)};routeWrite=()=>{};bProjects=()=>[['p1','Thesis'],['p2','Other']];openSearchHit=(k,x)=>{opened.push([k,x])};boardSettingsState={};
    boardAdd=o=>{opened.push(['board',o.given])};pplGive=async o=>{opened.push(['person',o])};popupOpen=k=>{opened.push(['popup',k])};edAccess=async()=>({may_edit:true,review:'save',edit_max:1000});edSession=()=>'s';portalMay=()=>true;`+pre);
  p.run(MENUS);p.load('js/request-files.js');p.load('js/quick-notes.js');
  p.tick=async(ms=0)=>{for(let i=0;i<12;i++){await new Promise(r=>setImmediate(r));await p.advance(i===3?ms:1)}};
  p.open=async o=>{p.env.o=o||{};p.run('qnOpen(o)');await p.tick(5)};
  p.d=()=>p.nodes['qn-dialog'];p.box=()=>p.nodes['qn-text'];p.type=t=>{p.box().value=t;p.fire(p.box(),'input')};p.keep=async()=>{p.nodes['qn-keep'];p.run('qnState.ui.form').onsubmit({preventDefault(){}});await p.tick(5)};
  p.rows=()=>p.nodes['qn-list'].children;p.words=()=>p.rows().map(r=>p.all(r,'qn-words').map(x=>p.text(x)).join(''));p.all=(r,c)=>p.walk(r).filter(x=>x.classList&&x.classList.contains(c));p.seen=n=>p.walk(n).filter(x=>!x.children.length).map(x=>x.textContent).join('');
  p.press=async(root,label)=>{const b=p.button(root,label);assert(b,label+': '+p.flat(root));b.onclick();await p.tick(5)};p.sent=op=>h.log.filter(c=>c[0]===op).map(c=>c[1]);p.last=()=>p.env.said.at(-1);
  p.files=async fs=>{p.env.fs=fs;p.run('qnState.box.add(fs)');await p.tick(5)};
  return p;
}
(async()=>{
  /* ---- 1. kept with a press; the form is ready for the next one; Ctrl+Enter; an empty one is not sent ---- */
  let p=make();await p.open();assert(p.d().open);assert.equal(p.document.activeElement,p.box());assert.match(p.flat(p.d()),/Nothing kept yet\. Write above, or drop a picture here\./);
  await p.keep();assert.equal(p.sent('quick_note_add').length,0);assert.match(p.last()[0],/Write something/);
  p.type('Ask Sam about https://example.com/a(b).');await p.keep();same(p.words(),['Ask Sam about https://example.com/a(b).']);assert.equal(p.box().value,'');assert.equal(p.last()[0],'Kept.');assert.equal(p.document.activeElement,p.box());
  let a=p.walk(p.rows()[0]).find(x=>x.tag==='a');assert.equal(a.textContent,'https://example.com/a(b');assert.equal(a.rel,'noopener noreferrer');
  p.type('Second');let e={ctrlKey:true,key:'Enter'};p.fire(p.box(),'keydown',e);p.fire(p.box(),'keydown',e);await p.tick(5);same(p.words(),['Second','Ask Sam about https://example.com/a(b).']);assert.equal(p.sent('quick_note_add').length,2,'pressed twice, kept once');
  // only http and https become links; markup stays text
  p.type('javascript:alert(1) <b>x</b> https:// ftp://a.b');await p.keep();assert.equal(p.walk(p.rows()[0]).filter(x=>x.tag==='a').length,0);assert.match(p.words()[0],/<b>x<\/b>/);

  /* ---- 2. a draft outlives the pop-up and the page; a lost answer and a second press keep one note ---- */
  p.type('half a thou');p.run('qnClose()');await p.tick();let q=make({h:p.h,local:p.local});await q.open();assert.equal(q.box().value,'half a thou');
  q.h.lose=1;q.type('half a thought');await q.keep();assert.equal(q.last()[1],true);assert.match(q.last()[0],/Your note is still here/);assert.equal(q.box().value,'half a thought');const n=q.h.notes.length;
  await q.keep();assert.equal(q.h.notes.length,n,'one note, not two');assert.equal(q.box().value,'');assert.equal(q.words()[0],'half a thought');assert.equal(q.local.length,0,'nothing left in the browser');
  // refused: what the hub says, and the words stay
  q.h.fail='You have 2000 notes, which is the most: delete some first';q.type('one more');await q.keep();assert.match(q.last()[0],/2000 notes/);assert.equal(q.box().value,'one more');q.h.fail='';

  /* ---- 3. a slow list never comes over a newer one ---- */
  p=make();p.h.add('One');p.h.hold='quick_notes_list';await p.open();const list=()=>p.run('held').quick_notes_list,L=(...w)=>({notes:w.map((t,i)=>({...p.h.notes[0],id:'x'+i,text:t})),sorted:[],found:w.length,total:w.length,sorted_total:0});
  p.run('qnLoad()');await p.tick();assert.equal(list().length,2);list()[1].y(L('newer'));await p.tick();list()[0].y(L('older'));await p.tick();same(p.words(),['newer']);
  p.run('qnLoad()');await p.tick();list()[2].n(Error('No connection'));await p.tick();same(p.words(),['newer']);assert.match(p.flat(p.nodes['qn-count']),/This may be old: No connection/);p.h.hold='';await p.press(p.nodes['qn-count'],'Try again');same(p.words(),['One']);

  /* ---- 4. pin, change, delete with Undo, the filter, long ones ---- */
  p=make();for(let i=1;i<=11;i++)p.h.add('Note '+i);await p.open();assert.equal(p.nodes['qn-find'].hidden,false);assert.equal(p.words()[0],'Note 11');
  await p.press(p.rows()[2],'Pin');assert.equal(p.words()[0],'Note 9');assert.match(p.flat(p.rows()[0]),/Pinned/);
  p.nodes['qn-find'].value='note 1';p.fire(p.nodes['qn-find'],'input');await p.tick(300);same(p.words(),['Note 11','Note 10','Note 1']);assert.match(p.flat(p.nodes['qn-count']),/3 notes found/);
  await p.press(p.rows()[2],'Edit');assert.equal(p.box().value,'Note 1');assert.match(p.flat(p.nodes['qn-from']),/You are changing a note/);p.type('Note 1 changed');p.run('qnClose()');await p.tick();await p.open();assert.equal(p.box().value,'','your own words, not the note');
  const row=()=>p.rows().find(r=>/Note 1( |$)/.test(p.seen(p.all(r,'qn-words')[0])));await p.press(row(),'Edit');assert.equal(p.box().value,'Note 1 changed');await p.keep();assert.equal(p.sent('quick_note_set').at(-1).text,'Note 1 changed');assert.equal(p.last()[0],'Saved.');
  let del=row();await p.press(del,'Delete');assert.equal(p.h.notes.length,10);assert(!row());const back=p.last()[2];assert.equal(back.action.label,'Undo');await back.action.run();await p.tick();assert(row());
  p.h.add('x '.repeat(400)+'END');await p.open();p.run('qnLoad()');await p.tick();assert.doesNotMatch(p.words()[1],/END/);await p.press(p.rows()[1],'Show all');assert.match(p.words()[1],/END/);

  /* ---- 5. files: too large is said at once, one that is on its way is waited for ---- */
  p=make();await p.open();await p.files([new File([Buffer.alloc(10)],'a.png',{type:'image/png'})]);p.type('With a picture');await p.keep();same(p.sent('quick_note_add')[0].files.length,1);assert.equal(p.h.notes[0].files[0].name,'a.png');assert.equal(p.all(p.rows()[0],'rf-thumb').length,1);
  const big=new File([Buffer.alloc(1)],'b.mov');Object.defineProperty(big,'size',{value:48*1024*1024});await p.files([big]);assert.match(p.flat(p.d()),/Not added: it is 48\.0 MB/);

  /* ---- 6. sorting only fills in; the note says what it became ---- */
  p=make();const pic={id:'af_9',name:'a.png',size:3,mime:'image/png',data:'AAAA'};p.h.files.set('af_9',pic);p.h.add('Paint the fence\nGreen, before May',{project:'p1',project_name:'Thesis',files:[pic]});await p.open();
  same(p.walk(p.rows()[0]).find(x=>x.id==='qn-sort-qn_1-menu').children.map(b=>b.textContent),['Give to an agent','Task for a person','Add to a project file']);
  await p.press(p.rows()[0],'Give to an agent');let g=p.env.opened.at(-1)[1];same([g.title,g.detail,g.project,g.files.length],['Paint the fence','Paint the fence\nGreen, before May','p1',1]);assert.equal(p.h.notes[0].state,'open','nothing yet');
  g.send({title:g.title,project_id:'p1'}).catch(()=>{});await g.done({id:'bt_1',title:'Paint the fence'});await p.tick();assert.equal(p.rows().length,0);assert.equal(p.nodes['qn-sorted'].hidden,false);assert.match(p.flat(p.d()),/All sorted/);
  p.nodes['qn-sorted'].open=true;p.fire(p.nodes['qn-sorted'],'toggle');await p.tick(5);assert.match(p.flat(p.nodes['qn-sorted']).replace(/ \| /g,' '),/Became a task: +Paint the fence +in Thesis/);
  await p.press(p.nodes['qn-sorted'],'Paint the fence');assert.equal(p.env.location.hash,'#board/task/bt_1');await p.press(p.nodes['qn-sorted'],'Put back');assert.equal(p.rows().length,1);
  await p.press(p.rows()[0],'Task for a person');g=p.env.opened.at(-1)[1];same([g.words,g.project],['Paint the fence','p1']);await g.made({id:'pt_1',words:'Paint the fence',project:''});await p.tick();
  assert.equal(p.rows().length,1,'its picture could not go along');assert.match(p.flat(p.rows()[0]).replace(/ \| /g,' '),/Became a task for a person: +Paint the fence *\. Its files could not go along, so the note is still here/);

  /* ---- 7. into a project file: made, added to, sent for review, there already ---- */
  p=make();let made=new Date(1766300001*1000),day=[made.getFullYear(),String(made.getMonth()+1).padStart(2,'0'),String(made.getDate()).padStart(2,'0')].join('-');p.h.add('Line one\nline two');let files={},saves=[],rev=4;
  Object.assign(p.h.ops,{get_project:()=>({revision:rev,manifest:files}),read_file:({path:f})=>({text:files[f],size:files[f].length}),patch_files:a=>{saves.push(a);for(const x of a.edits)files[x.path]=x.content;return {revision:++rev}},propose_change:a=>{saves.push(a);return {id:'cp'}}});
  p.env.answer=async o=>({project:'p1',path:o.fields[1].value});await p.open();await p.press(p.rows()[0],'Add to a project file');
  assert.equal(files['notes/quick-notes.md'],`# Quick notes\n\n- ${day}: Line one\n  line two\n`);assert.equal(saves[0].base_revision,4);assert.equal(saves[0].merge,true);assert.equal(p.h.notes[0].state,'sorted');assert.match(p.last()[0],/Added to notes\/quick-notes\.md, revision 5/);
  p.h.notes[0].state='open';p.run('qnLoad()');await p.tick(5);await p.press(p.rows()[0],'Add to a project file');assert.equal(saves.length,1);assert.match(p.last()[0],/already/);
  p.h.add('Third');p.run('qnLoad();edAccess=async()=>({may_edit:true,review:"propose",edit_max:1000})');files['a.txt']='x\r\ny';p.env.answer=async()=>({project:'p1',path:'a.txt'});await p.tick(5);await p.press(p.rows()[0],'Add to a project file');assert.equal(saves[1].edits[0].content,'x\r\ny\r\nThird\r\n');assert.equal(p.h.notes[1].became.kind,'proposal');
  p.h.add('y');p.run('qnLoad()');files['a.txt']='x\ndaily\n';await p.tick(5);await p.press(p.rows()[0],'Add to a project file');assert.equal(saves.length,3,'the end of another line is not this note');
  p.h.add('Fourth');p.run('qnLoad();edAccess=async()=>({may_edit:false,why:"Only maintainers save here"})');await p.tick(5);await p.press(p.rows()[0],'Add to a project file');assert.equal(p.last()[0],'Only maintainers save here');assert.equal(p.h.notes[3].state,'open');

  /* ---- 8. shared to the installed app: the worker puts it aside, the page shows one after the other ---- */
  const caches=cacheBox(),heard={},sw={registration:{scope:'https://hub.example/ai/'},addEventListener:(t,f)=>{heard[t]=f},skipWaiting(){},clients:{claim(){}}};
  vm.runInNewContext(read('sw.js'),{self:sw,caches,Response,crypto:globalThis.crypto,Date,JSON,Array});
  const share=async(o,files=[],url='https://hub.example/ai/share-note',method='POST')=>{let r=null;const f=new FormData();for(const [k,v] of Object.entries(o))f.set(k,v);for(const x of files)f.append('files',x);heard.fetch({request:{method,url,formData:async()=>f},respondWith:x=>{r=x}});return r&&await r};
  for(const [u,m] of [['https://hub.example/ai/api/rpc','POST'],['https://hub.example/ai/share-note','GET'],['https://hub.example/ai/share-note/x','POST'],['https://hub.example/share-note','POST']])assert.equal(await share({},[],u,m),null,'it answers nothing else: '+u);
  let r=await share({title:'A page',text:'A page https://example.com/x',url:''},[new File(['PNG'],'shot.png',{type:'image/png'}),big]);assert.equal(r.status,303);assert.equal(r.headers.get('location'),'https://hub.example/ai/#notes/shared');
  await new Promise(r=>setTimeout(r,5));await share({text:'Second share'});
  p=make({caches});p.type&&await p.open({from:'shared'});assert.equal(p.box().value,'A page https://example.com/x');assert.match(p.flat(p.nodes['qn-from']),/Shared to you\. Press Keep to keep it\. 1 more waits after it\./);assert.match(p.flat(p.nodes['qn-from']),/b\.mov \(48\.0 MB\) is not here: larger than the 10 MB/);
  p.type('A page, edited');q=make({caches,h:p.h,local:p.local});await q.open({from:'shared'});assert.equal(q.box().value,'A page, edited','signed in again, or the page was loaded again');
  await q.keep();assert.equal(q.h.notes[0].text,'A page, edited');assert.equal(q.h.notes[0].files[0].name,'shot.png');assert.equal(q.box().value,'Second share');await q.press(q.nodes['qn-from'],'Drop it');assert.equal(q.box().value,'');assert.equal(q.h.notes.length,1);
  same((await caches.open('aihub-shared-notes').then(b=>b.keys())).length,0,'nothing stays on the device');
  heard.fetch({request:{method:'POST',url:'https://hub.example/ai/share-note',formData:async()=>{throw Error('cut off')}},respondWith:x=>{r=x}});assert.equal((await r).headers.get('location'),'https://hub.example/ai/#notes/lost');
  p=make();await p.open({from:'missed'});assert.match(p.last()[0],/share it once more/);

  /* ---- 9. the ways in: Jump to, addresses, the installed app's worker ---- */
  p=make({pre:"routeHash=()=>'#home';went=[];routeGo=async h=>{went.push(h);return true};navigator.serviceWorker={register:(...a)=>{registered.push(a)}};matchMedia=()=>({matches:true});"});
  assert.equal(p.env.registered[0][0],'sw.js');same(p.run('jumpToExtras.map(f=>f()[0].label)'),['Quick notes']);same(p.run("jumpToLast[0]('Buy milk',0).map(x=>x.label)"),['Keep as a note: Buy milk']);assert.equal(p.run("jumpToLast[0]('Board',9).length"),0);
  assert.equal(p.run('routeHash()'),'#home');p.run("routeGo('#notes')");await p.tick(5);assert(p.d().open);assert.equal(p.run('routeHash()'),'#notes');p.run("routeGo('#board')");assert.equal(p.run('went.join()'),'#board');
  p.run('qnClose()');p.run("jumpToLast[0]('Buy milk',0)[0].run()");await p.tick(5);assert.equal(p.h.notes[0].text,'Buy milk');assert(!p.d().open);assert.equal(p.last()[2].action.label,'Open');
  p.h.fail='Could not reach the hub';p.run("qnQuick('Buy bread')");await p.tick(5);assert(p.d().open);assert.equal(p.box().value,'Buy bread');p.h.fail='';
  same(await p.run("qnJump('milk')").then(x=>x.map(y=>y.label)),['Buy milk']);p.run("portalMay=op=>!/^quick_note/.test(op)");same(await p.run("qnJump('milk')"),[]);assert.equal(p.run('jumpToExtras[0]().length'),0);

  // the widget: drawn by home.js's own pieces, the newest five, each opens its note; empty says what to do
  const home=read('js/home.js');p=make({pre:'var HOME_DRAW={},HOME_SOURCES=[["notes","quick_notes_list","Quick notes"]];countNoun=(n,w)=>n+" "+w;'+cut(home,'function homeButton(','/* What a panel says beside')+cut(home,'function homeSays(','\n}')+'}'});
  for(let i=1;i<=6;i++)p.h.add('Widget note '+i);const card=()=>{p.env.c={d:{notes:p.h.ops.quick_notes_list({limit:5})},failed:()=>false,reading:()=>false};return p.run("HOME_DRAW['home-notes'](c)")};let w=card();
  assert.equal(p.all(w,'home-row').length,5);assert.match(p.flat(w),/^Quick notes.*6.*Open.*Widget note 6/);p.all(w,'home-row')[0].onclick();await p.tick(5);assert(p.d().open);assert.equal(p.document.activeElement.dataset.id,'qn_6');p.h.notes=[];assert.match(p.flat(card()),/Nothing waits to be sorted/);

  /* ---- 9b. nothing is lost (the review of 1.292.0) ---- */
  const two=[1,2].map(i=>({id:'af_n'+i,name:i+'.png',size:3,mime:'image/png',data:'AAAA'}));p=make();for(const f of two)p.h.files.set(f.id,f);p.h.add('With files',{project:'gone',project_name:'Old',files:two});await p.open();await p.press(p.rows()[0],'Edit');p.type('With files, changed');p.run('qnClose()');await p.tick();
  let k=[...Array(p.local.length).keys()].map(i=>p.local.key(i)).find(x=>/notes\.drafts/.test(x)),old=JSON.parse(p.local.getItem(k));for(const d of Object.values(old))d.at-=30*3600000;p.local.setItem(k,JSON.stringify(old));
  await p.open();await p.press(p.rows()[0],'Edit');assert.equal(p.box().value,'With files, changed');await p.keep();same(p.sent('quick_note_set').at(-1),{id:p.h.notes[0].id,text:'With files, changed'},'an old draft takes no file out, and only what was changed is sent');assert.equal(p.h.notes[0].files.length,2);assert.equal(p.h.notes[0].project,'gone');
  await p.press(p.rows()[0],'Edit');p.walk(p.run('qnState.box.node')).find(x=>x.attrs&&x.attrs['aria-label']==='Remove 1.png'||x.getAttribute&&x.getAttribute('aria-label')==='Remove 1.png').onclick();await p.tick(5);p.run('qnClose()');await p.tick();await p.open();await p.press(p.rows()[0],'Edit');await p.keep();same(p.h.notes[0].files.map(f=>f.name),['2.png'],'one taken out stays out');
  // a share of three files whose second did not get through: the rest comes after a reload, and it leaves the device only when all is there or you say so
  const again=cacheBox(),c2={};vm.runInNewContext(read('sw.js'),{self:{...sw,addEventListener:(t,f)=>{c2[t]=f}},caches:again,Response,crypto:globalThis.crypto,Date,JSON,Array});const f3=new FormData();for(const i of [1,2,3])f3.append('files',new File(['x'+i],i+'.txt'));f3.set('text','Three');
  let got=null;c2.fetch({request:{method:'POST',url:'https://hub.example/ai/share-note',formData:async()=>f3},respondWith:x=>{got=x}});await got;p=make({caches:again});const up=p.h.ops.quick_note_file_put;p.h.ops.quick_note_file_put=a=>{if(a.name_text!=='1.txt')throw Error('Could not reach the hub.');return up(a)};
  await p.open({from:'shared'});await p.tick(5);await p.keep();assert.equal(p.h.notes.length,0);assert.match(p.last()[0],/2\.txt, 3\.txt could not be added/);q=make({caches:again,h:p.h,local:p.local});p.h.ops.quick_note_file_put=up;await q.open();await q.tick(5);await q.keep();same(q.h.notes[0].files.map(f=>f.name),['1.txt','2.txt','3.txt']);assert.equal((await (await again.open('aihub-shared-notes')).keys()).length,0);
  // typed before the page knows who you are; words that come while something shared waits; a browser that stores nothing
  p=make({own:true,pre:"me={user:'u1',name:'Maya',projects:[]};"});p.h.hold='list_projects';p.run('qnOpen()');await p.tick();p.box().value='Quick thou';p.fire(p.box(),'input');p.h.hold='';p.run('held').list_projects[0].y([]);await p.tick(5);assert.equal(p.box().value,'Quick thou');
  p=make({caches:again});await again.open('aihub-shared-notes').then(b=>b.put('https://hub.example/ai/share-note/s1',new Response(JSON.stringify({id:'s1',at:1,title:'',text:'y'.repeat(8100),url:'',files:[],left:[]}))));await p.open({text:'Buy bread'});assert.match(p.flat(p.nodes['qn-from']),/longer than the 8000 characters/);await p.press(p.nodes['qn-from'],'Drop it');assert.equal(p.box().value,'Buy bread');
  p=make();p.local.setItem=()=>{throw Error('full')};await p.open();p.type('Not stored');p.run('qnClose()');await p.tick();await p.open();assert.equal(p.box().value,'Not stored');await p.keep();assert.equal(p.box().value,'');assert.equal(p.h.notes.length,1);

  /* ---- 10. a person's own page: its own calls, plain buttons, messages in the pop-up ---- */
  p=make({own:true,pre:"me={user:'u1',name:'Maya',projects:[]};"});assert(p.nodes['me-notes-open']);p.nodes['me-notes-open'].onclick();await p.tick(5);p.type('Mine');await p.keep();assert.equal(p.sent('me_quick_note_add').length,1);assert(p.h.log.every(c=>/^me_|^list_projects$/.test(c[0])),JSON.stringify(p.h.log));
  assert.equal(p.nodes['qn-said'].textContent||p.flat(p.nodes['qn-said']),'Kept.');assert(!p.button(p.rows()[0],'Sort'));await p.press(p.rows()[0],'Delete');assert.equal(p.h.notes.length,0);await p.press(p.nodes['qn-said'],'Undo');assert.equal(p.h.notes.length,1);assert.equal(p.sent('me_undo_restore').length,1);
  console.log('Quick notes: keeping, drafts, late and lost answers, sorting, Undo, sharing, the ways in and the own page');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
