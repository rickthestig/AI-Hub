// node portal_tests/memory_housekeeping_test.js (hub_tests/memory_housekeeping_cases.py runs it)
// Hub 1.215.0, memory housekeeping (static/js/memory-keep.js, hubstore/memory_keep.py) against small stand-ins: the four sort orders; a
// long list drawn a screen at a time; export as Markdown and JSON and reading both back unchanged, whatever the text holds; a file's
// project found by id or by its one name; Save in the pop-up renames, moves and saves in that order and keeps what worked when a later
// step is refused; a pop-up closed with unsaved changes keeps them and offers "Keep editing"; one action on several memories, with one
// Undo for a batch delete; the import preview replaces nothing that was not ticked.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=__dirname+'/../static/js/';
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);   // values made inside the stand-in page are compared as text

/* ---- a stand-in page ---- */
const ids={};
const deep=n=>[n,...n.kids.filter(k=>k&&typeof k==='object').flatMap(deep)];
function node(tag,text,cls){
  const n={tag,textContent:text===undefined?'':text,className:cls||'',kids:[],attrs:{},dataset:{},value:'',hidden:false,options:[],
    classList:{toggle(){},add(){},remove(){}},
    append(...x){for(const k of x){n.kids.push(k);if(k&&typeof k==='object')k.parentNode=n;if(k&&k.tag==='option')n.options.push(k)}},
    replaceChildren(...x){n.kids=[];n.options=[];n.append(...x)},before(...x){n.placedBefore=x},after(...x){n.placedAfter=x},
    get children(){return n.kids.filter(k=>k&&typeof k==='object')},
    setAttribute(k,v){n.attrs[k]=String(v)},addEventListener(t,f){n['on_'+t]=f},focus(){n.focused=true},
    closest(){return n.parent||null},contains(x){return deep(n).includes(x)},
    querySelector(sel){return n.querySelectorAll(sel)[0]||null},
    querySelectorAll(sel){const [tag,cls]=sel.split('.');return deep(n).slice(1).filter(k=>k.tag===tag&&(!cls||String(k.className).split(' ').includes(cls)))}};
  Object.defineProperty(n,'id',{get(){return n._id},set(v){n._id=v;ids[v]=n}});
  return n;
}
const env={ids,shown:[],calls:[],offers:[],answers:{},shut:[],opened:[],projects:[{id:'p1',name:'Weather'},{id:'p2',name:'Invoices'},{id:'p3',name:'Invoices'}],
  memoryList:[],openMemory:null,currentView:'memories',
  $:id=>ids[id]||null,el:node,document:{createElement:t=>node(t),activeElement:null,body:node('body')},
  notice:(text,error,opts)=>{const t={text,error:!!error,opts};env.shown.push(t);return t},
  api:async(op,args)=>{env.calls.push([op,JSON.parse(JSON.stringify(args))]);const a=env.answers[op];if(a instanceof Error)throw a;return typeof a==='function'?a(args):a},
  run:fn=>async e=>{try{await fn(e)}catch(x){env.notice(x.message,true)}},
  busyHandler:(b,fn)=>async()=>{try{await fn()}catch(x){env.notice(x.message,true)}},
  countNoun:(n,one,many)=>n+' '+(n===1?one:(many||one+'s')),
  memoryArgs:m=>({project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide}),
  undoText:name=>`Deleted "${name}".`,undoOffer:(text,got,after)=>{env.offers.push({text,got,after})},
  memoriesAgain:async()=>{env.reloads=(env.reloads||0)+1},renderMemories:()=>{env.renders=(env.renders||0)+1},
  showMemory:m=>{env.opened.push(m.name)},shut:d=>{env.shutCount=(env.shutCount||0)+1},
  popupMake:(key,title)=>{env.popup=env.popup||{body:node('div')};return env.popup},popupOpen:()=>{env.popupOpened=true},popupClose:()=>{env.popupClosed=true},
  localStorage:{v:{},getItem(k){return k in this.v?this.v[k]:null},setItem(k,x){this.v[k]=String(x)}},
  addEventListener(){},setTimeout,URL,Blob,Date,JSON,Math,Map,Set,Error,String,Array,Object,Promise};
vm.createContext(env);
vm.runInContext(fs.readFileSync(root+'memory-keep.js','utf8'),env);
const run=code=>vm.runInContext(code,env);
const mem=(name,o={})=>({name,body:'Text of '+name,hub_wide:false,project_id:'p1',project_name:'Weather',updated:1000,touched:1000,author:'',...o});

/* ---- 1. sort ---- */
env.list=[mem('beta',{updated:300,touched:900}),mem('Alpha',{updated:100,touched:100}),mem('item10',{updated:200,touched:250}),mem('item9',{updated:200,touched:200,hub_wide:true,project_id:''})];
const names=how=>run(`memoryKeepSort(list,'${how}').map(m=>m.name)`);
same(names('newest'),['beta','item9','item10','Alpha']);
same(names('oldest'),['Alpha','item9','item10','beta']);
same(names('name'),['Alpha','beta','item9','item10'],'by name, capitals aside, numbers as numbers');
same(names('untouched'),['Alpha','item9','item10','beta'],'the longest since it was saved, found or confirmed comes first');
same(names('nonsense'),names('newest'));
assert.equal(run("memoryKeepSortValue('name')"),'name');assert.equal(run("memoryKeepSortValue('x')"),'newest');assert.equal(run('memoryKeepSortValue(null)'),'newest');
assert.equal(env.list[0].name,'beta','sorting leaves the page\'s own list alone');

/* ---- 2. export and reading it back ---- */
const tricky=[mem('build',{body:'Run `make test`.\n\n## Not a heading\n```sh\nmake\n```\n- Scope: hub-wide\nlast line'}),
  mem('pref  with\nline break',{hub_wide:true,project_id:'',project_name:'',author:'laptop',body:'Tabs.\n````\nfour\n````'}),
  mem('in invoices',{project_id:'p2',project_name:'Invoices (2026)',body:'  leading and trailing spaces stay  '})];
env.tricky=tricky;
const md=run('memoryKeepMarkdown(tricky,1700000000)');
assert(md.startsWith('# Memories\n\nExported 2023-11-14T22:13:20.000Z. 3 memories.'));
assert(md.includes('## build\n\n- Scope: project p1 (Weather)\n- Saved: 1970-01-01T00:16:40.000Z'));
assert(md.includes('- Exact name: "pref  with\\nline break"'),'a name a heading cannot carry is kept exactly');
assert(md.includes('- Scope: hub-wide\n- Saved: 1970-01-01T00:16:40.000Z\n- By: laptop'));
env.md=md;
let back=run('memoryKeepParse(md)');
same(back.errors,[]);
same(back.items.map(m=>[m.name,m.body,m.hub_wide,m.project_id,m.project_name]),tricky.map(m=>[m.name,m.body,m.hub_wide,m.project_id,m.project_name]),'Markdown out and in again: the same memories');
const js=run('memoryKeepJson(tricky,1700000000)');env.js=js;
const parsed=JSON.parse(js);assert.equal(parsed.format,'ai-hub-memories');assert.equal(parsed.version,1);assert.equal(parsed.memories.length,3);
back=run('memoryKeepParse(js)');
same(back.items.map(m=>[m.name,m.body,m.hub_wide,m.project_id]),tricky.map(m=>[m.name,m.body,m.hub_wide,m.project_id]),'JSON out and in again');
same(run("memoryKeepParse('[{\"name\":\"a\",\"body\":\"b\"},{\"name\":\"\",\"body\":\"x\"},7]')"),{items:[{name:'a',body:'b',hub_wide:true,project_id:'',project_name:''}],errors:['Entry 2 has no name or no text.','Entry 3 has no name or no text.']});
assert.match(run("memoryKeepParse('{oops').errors[0]"),/not valid JSON/);
assert.match(run("memoryKeepParse('{\"x\":1}').errors[0]"),/no list of memories/);
assert.match(run("memoryKeepParse('just some notes').errors[0]"),/No memories were found/);
same(run("memoryKeepParse('## a\\n\\nno block here\\n## b\\n\\n```\\nnever closed')").errors,['"a" has no text block.','The text of "b" is not closed.']);
same(run("memoryKeepParse('\\uFEFF## a\\r\\n\\r\\n- Scope: project p9 (Old name)\\r\\n\\r\\n```\\r\\nx\\r\\ny\\r\\n```\\r\\n')").items,[{name:'a',body:'x\ny',hub_wide:false,project_id:'p9',project_name:'Old name'}],'a file saved on another system reads the same');
assert.equal(run("memoryKeepFence('a ```` b')"),'`````');assert.equal(run("memoryKeepFence('plain')"),'```');
// a file from another hub: the project is found by id, else by the one project with that name; two with the name are left for the hub to refuse
env.file=[{name:'a',hub_wide:false,project_id:'p1',project_name:'Renamed since'},{name:'b',hub_wide:false,project_id:'gone',project_name:'Weather'},
  {name:'c',hub_wide:false,project_id:'gone',project_name:'Invoices'},{name:'d',hub_wide:true,project_id:'',project_name:''}];
same(run('memoryKeepResolve(file,projects).map(m=>m.project_id)'),['p1','p1','gone','']);

/* ---- 3. small words ---- */
assert.equal(run('memoryKeepCount(0,0)'),'None selected');assert.equal(run('memoryKeepCount(3,0)'),'3 selected');assert.equal(run('memoryKeepCount(3,2)'),'3 selected (2 not shown below)');
assert.equal(run("memoryKeepFailed([])"),'');
assert.equal(run("memoryKeepFailed([{name:'a',why:'A legal hold covers this project'}])"),'"a" was left as it is: A legal hold covers this project.');
assert.match(run("memoryKeepFailed([{name:'a',why:'x'},{name:'b',why:'y'}])"),/^2 were left as they are, the first \("a"\) because: x\.$/);
env.m=mem('build');
same(run("memoryKeepChanges(m,'build','p1',m.body)"),{rename:false,move:false,text:false,any:false});
same(run("memoryKeepChanges(m,'build2','',m.body+'!')"),{rename:true,move:true,text:true,any:true});

(async()=>{
  /* ---- 4. a long list is drawn a screen at a time ---- */
  ids['memory-tools']=node('div');   // the tools row is there already
  env.big=Array.from({length:130},(_,i)=>mem('m'+String(i).padStart(3,'0'),{updated:1000+i}));
  assert.equal(run('memoryKeepPage(big).length'),60);assert.equal(run('MEMORY_KEEP_STEP'),60);
  assert.equal(run('memoryKeepPageList[0].name'),'m129','newest first unless another order is chosen');
  run('memoryKeepLimit+=MEMORY_KEEP_STEP');assert.equal(run('memoryKeepPage(big).length'),120);
  run('memoryKeepLimit+=MEMORY_KEEP_STEP');assert.equal(run('memoryKeepPage(big).length'),130);
  assert.equal(run('memoryKeepShownList.length'),130,'export takes every matching memory, not only the screen drawn');
  run('memoryKeepLimit=MEMORY_KEEP_STEP');
  env.localStorage.setItem('aihub-memory-sort','name');assert.equal(run('memoryKeepSortNow()'),'name','the remembered order is used');
  assert(fs.readFileSync(root+'prefs-sync.js','utf8').includes("'aihub-memory-sort'"),'the sort order follows the account');

  /* ---- 5. the pop-up: rename, move and save in that order ---- */
  for(const id of ['memory-name','memory-where','memory-body','memory-title','memory-keep-note','memory-dialog'])ids[id]=node('div');
  const fields=(name,where,body)=>{ids['memory-name'].value=name;ids['memory-where'].value=where;ids['memory-body'].value=body};
  const m=mem('build');env.memoryList=[m];env.openMemory=m;
  fields(' how-to-build ','',m.body+' Then deploy.');
  env.answers={memory_rename:{renamed:true},memory_move:{moved:true},memory_save:{saved:true}};
  await run('memoryKeepSave()');
  same(env.calls,[['memory_rename',{project_id:'p1',name:'build',hub_wide:false,new_name:'how-to-build'}],
    ['memory_move',{project_id:'p1',name:'how-to-build',hub_wide:false,to_project_id:'',to_hub_wide:true}],
    ['memory_save',{project_id:'',name:'how-to-build',hub_wide:true,body:'Text of build Then deploy.'}]]);
  assert.equal(env.shown[env.shown.length-1].text,'Renamed "build" to "how-to-build". Moved it to the hub-wide memories. Saved its text.');
  assert.equal(env.shutCount,1);assert.equal(env.reloads,1);
  // nothing changed: no call at all, the pop-up just closes
  env.calls.length=0;const same1=mem('same');env.openMemory=same1;fields('same','p1',same1.body);
  await run('memoryKeepSave()');same(env.calls,[]);assert.equal(env.shutCount,2);
  // only the text: one save, the plain message
  const t1=mem('notes');env.openMemory=t1;fields('notes','p1','new text');await run('memoryKeepSave()');
  same(env.calls,[['memory_save',{project_id:'p1',name:'notes',hub_wide:false,body:'new text'}]]);assert.equal(env.shown[env.shown.length-1].text,'Saved notes.');
  // the rename works and the move is refused: the rename is told, the pop-up stays open for the rest, the error is the caller's to show
  env.calls.length=0;const m2=mem('old');env.openMemory=m2;fields('new','p2',m2.body);const shutBefore=env.shutCount;
  env.answers.memory_move=new Error('A memory named "new" already exists in the project Invoices. Pick another name, or delete that one first');
  await assert.rejects(run('memoryKeepSave()'),/already exists in the project Invoices/);
  same(env.calls.map(c=>c[0]),['memory_rename','memory_move']);
  assert.equal(env.shown[env.shown.length-1].text,'Renamed "old" to "new".');assert.equal(env.shutCount,shutBefore,'the pop-up stays open');
  assert.equal(m2.name,'new','the pop-up now speaks of the memory as it is on the hub');assert.equal(ids['memory-title'].textContent,'new');
  await assert.rejects((async()=>{env.openMemory=mem('x');fields('  ','p1','t');await run('memoryKeepSave()')})(),/Give the memory a name/);

  /* ---- 6. closing with unsaved changes loses nothing ---- */
  const m3=mem('rule');env.memoryList=[m3];env.openMemory=m3;env.shown.length=0;
  run('memoryKeepOpen(openMemory)');
  assert.equal(ids['memory-name'].value,'rule');assert.equal(ids['memory-where'].value,'p1');
  same(ids['memory-where'].options.map(o=>o.value),['','p2','p3','p1'],'hub-wide first, then the projects by name');
  ids['memory-body'].value=m3.body;run('memoryKeepClosed()');assert.equal(env.shown.length,0,'nothing changed: nothing to say');
  ids['memory-body'].value='A long rewrite';ids['memory-name'].value='rule-2';run('memoryKeepClosed()');
  const offer=env.shown[0];assert.equal(offer.text,'Your changes to "rule" are not saved yet.');assert.equal(offer.opts.action.label,'Keep editing');
  await offer.opts.action.run();same(env.opened,['rule']);
  ids['memory-body'].value=m3.body;ids['memory-name'].value='';   // showMemory fills the saved text again, then:
  run('memoryKeepOpen(openMemory)');
  assert.equal(ids['memory-body'].value,'A long rewrite');assert.equal(ids['memory-name'].value,'rule-2');assert.equal(ids['memory-keep-note'].hidden,false);
  assert.equal(ids['memory-dialog']._typed,true,'a stray click outside no longer closes it');
  // the memory changed on the hub meanwhile: the hub's text shows, and the old draft is offered (hub 1.305.0; dropped before)
  run('memoryKeepClosed()');m3.body='Changed by an agent';ids['memory-body'].value=m3.body;run('memoryKeepOpen(openMemory)');
  assert.equal(ids['memory-body'].value,'Changed by an agent');assert.equal(ids['memory-keep-note'].hidden,false,'1.305.0: and what was typed is a press away');
  // closing because it was saved or deleted keeps nothing
  env.shown.length=0;ids['memory-body'].value='typed, then deleted';run('memoryKeepForget(openMemory)');run('memoryKeepClosed()');
  assert.equal(env.shown.length,0);run('memoryKeepOpen(openMemory)');assert.equal(ids['memory-body'].value,'typed, then deleted','no draft is put back (the page fills the saved text itself)');

  /* ---- 7. one action on several ---- */
  ids['memory-pick-bar']=null;env.calls.length=0;env.shown.length=0;env.reloads=0;
  const a=mem('a'),b=mem('b',{hub_wide:true,project_id:'',project_name:''}),c=mem('c',{project_id:'p2',project_name:'Invoices'});
  env.memoryList=[a,b,c];
  for(const x of [a,b])run('memoryKeepPicked').add(run('memoryKeepKey')(x));
  same(run('memoryKeepPickedList().map(m=>m.name)'),['a','b']);
  env.answers.memory_batch=args=>({action:args.action,done:[args.items[0]],failed:[{...args.items[1],why:'A legal hold covers this project'}],count:1,undo:args.undo?'memory-77':undefined});
  await run("memoryKeepBatch('delete')");
  same(env.calls,[['memory_batch',{action:'delete',items:[{project_id:'p1',name:'a',hub_wide:false},{project_id:'',name:'b',hub_wide:true}],undo:true}]]);
  assert.equal(env.offers.length,1,'one Undo for the batch');assert.equal(env.offers[0].text,'Deleted "a".');assert.equal(env.offers[0].got.undo,'memory-77');
  assert.equal(env.shown[0].text,'"b" was left as it is: A legal hold covers this project.');assert.equal(env.shown[0].error,true);
  same(run('[...memoryKeepPicked].length'),1,'what was done leaves the selection; what was not stays ticked');assert.equal(env.reloads,1);
  env.answers.memory_batch=args=>({action:args.action,done:args.items,failed:[],count:args.items.length,undo:args.undo?'memory-78':undefined});
  run('memoryKeepPicked').add(run('memoryKeepKey')(c));env.offers.length=0;
  await run("memoryKeepBatch('delete')");assert.equal(env.offers[0].text,'Deleted 2 memories.');
  for(const x of [a,c])run('memoryKeepPicked').add(run('memoryKeepKey')(x));env.calls.length=0;env.shown.length=0;
  await run("memoryKeepBatch('move','p3')");
  same(env.calls[0][1],{action:'move',items:[{project_id:'p1',name:'a',hub_wide:false},{project_id:'p2',name:'c',hub_wide:false}],to_project_id:'p3',to_hub_wide:false});
  assert.equal(env.shown[0].text,'Moved 2 memories to Invoices.');
  run('memoryKeepPicked').add(run('memoryKeepKey')(a));env.calls.length=0;env.shown.length=0;
  await run("memoryKeepBatch('move','')");same(env.calls[0][1].to_hub_wide,true);assert.equal(env.shown[0].text,'Moved 1 memory to the hub-wide memories.');
  run('memoryKeepPicked').add(run('memoryKeepKey')(a));env.calls.length=0;env.shown.length=0;
  await run("memoryKeepBatch('review')");same(env.calls[0][1],{action:'review',items:[{project_id:'p1',name:'a',hub_wide:false}]});assert.equal(env.shown[0].text,'Marked 1 memory as still true.');
  env.calls.length=0;await run("memoryKeepBatch('delete')");same(env.calls,[],'nothing ticked: nothing is sent');

  /* ---- 8. import: a preview first, and nothing replaced that was not ticked ---- */
  env.memoryList=[mem('there',{body:'The text on the hub'})];env.calls.length=0;env.shown.length=0;
  env.answers.memory_import=args=>args.dry_run?{dry_run:true,items:[{name:'fresh',project_id:'',hub_wide:true,outcome:'add'},{name:'there',project_id:'p1',hub_wide:false,outcome:'replace'},
    {name:'equal',project_id:'p1',hub_wide:false,outcome:'same'},{name:'lost',project_id:'gone',hub_wide:false,outcome:'refused',why:'This hub has no such project'}]}
    :{dry_run:false,items:[],counts:{added:1,replaced:args.replace.length,kept:1-args.replace.length}};
  const file=JSON.stringify([{name:'fresh',body:'New fact'},{name:'there',body:'The text in the file',project_id:'gone',project_name:'Weather'},
    {name:'equal',body:'x',project_id:'p1'},{name:'lost',body:'y',project_id:'gone',project_name:'Nowhere'}]);
  env.fileText=file;
  await run("memoryKeepImport(fileText,'memories.json',null)");
  same(env.calls[0][1].dry_run,true);same(env.calls[0][1].items.map(i=>i.project_id),['','p1','p1','gone'],'the project was found by its name');
  assert.equal(env.popupOpened,true);
  const all=n=>[n,...(n.kids||[]).filter(k=>k&&typeof k==='object').flatMap(all)];
  const body=all(env.popup.body),texts=body.map(n=>n.textContent).filter(Boolean);
  assert(texts.includes('Will be added (1)'));assert(texts.includes('Would replace a memory that is there (1)'));assert(texts.includes('Already there with the same text (1)'));assert(texts.includes('Cannot be imported (1)'));
  assert(texts.includes('The text on the hub')&&texts.includes('The text in the file'),'both texts are shown side by side');
  assert(texts.includes('This hub has no such project'));
  const tick=body.find(n=>n.tag==='input'&&n.type==='checkbox'),go=body.find(n=>n.id==='memory-import-go');
  assert.equal(!!tick.checked,false,'replacing is never ticked for you');assert.equal(go.textContent,'Import 1 memory');
  await go.onclick();
  same(env.calls[1][1],{items:[{name:'fresh',body:'New fact',hub_wide:true,project_id:''},{name:'there',body:'The text in the file',hub_wide:false,project_id:'p1'}],replace:[]});
  assert.equal(env.shown[env.shown.length-1].text,'Added 1, left 1 as they are.');assert.equal(env.popupClosed,true);
  // ticked: it is named in replace
  env.calls.length=0;await run("memoryKeepImport(fileText,'memories.json',null)");
  const body2=all(env.popup.body),tick2=body2.find(n=>n.tag==='input'&&n.type==='checkbox'),go2=body2.find(n=>n.id==='memory-import-go');
  tick2.checked=true;tick2.onchange();assert.equal(go2.textContent,'Import 2 memories');await go2.onclick();
  same(env.calls[1][1].replace,[{project_id:'p1',name:'there',hub_wide:false}]);assert.equal(env.shown[env.shown.length-1].text,'Added 1, replaced 1.');
  await assert.rejects(run("memoryKeepImport('not a file of memories','x.md',null)"),/No memories were found/);
  await assert.rejects(run("memoryKeepImport(JSON.stringify(Array.from({length:501},(_,i)=>({name:'n'+i,body:'b'}))),'big.json',null)"),/up to 500/);

  /* ---- 9. the row above the list, the tick boxes and the selection bar ---- */
  for(const id of ['memory-tools','memory-pick-bar','memory-sort','memory-more'])delete ids[id];
  const listBox=node('div');listBox.id='memory-list';ids['memory-filter']=node('input');ids['memory-scope']=node('select');
  run('memoryKeepPicked.clear()');env.localStorage.setItem('aihub-memory-sort','oldest');
  env.big.forEach((x,i)=>{x.updated=5000-i});env.memoryList=env.big;
  const firstPage=run('memoryKeepPage(big)');
  const [tools,pickBar]=listBox.placedBefore;assert.equal(tools.id,'memory-tools');assert.equal(pickBar.id,'memory-pick-bar');assert.equal(pickBar.attrs.role,'group');
  const sortBox=ids['memory-sort'];same(sortBox.options.map(o=>o.value),['newest','oldest','name','untouched']);assert.equal(sortBox.value,'oldest','the remembered order is chosen');
  assert.equal(firstPage[0].name,'m129','oldest first');
  for(const id of ['memory-export-md','memory-export-json','memory-import-open','memory-import-file'])assert(ids[id],id+' is there');
  assert.equal(ids['memory-import-file'].type,'file');assert.equal(ids['memory-import-open'].attrs['aria-haspopup'],'dialog');
  sortBox.value='name';env.renders=0;sortBox.onchange();assert.equal(env.localStorage.getItem('aihub-memory-sort'),'name','a new order is remembered');assert.equal(env.renders,1);
  run('memoryKeepPage(big)');
  const cards=run('memoryKeepPageList').map(x=>{env.x=x;return run("memoryKeepCard(el('button',x.name,'card'),x)")});
  listBox.replaceChildren(...cards);
  const [tickBox,cardBtn]=cards[0].kids;assert.equal(tickBox.type,'checkbox');assert.equal(tickBox.attrs['aria-label'],'Select m000 in Weather');assert.equal(cardBtn.tag,'button','the card stays a button of its own, beside the box');
  run('memoryKeepAfter()');
  const more=listBox.placedAfter[0];assert.equal(more.id,'memory-more');assert.equal(more.kids[0].textContent,'Showing 60 of 130.');assert.equal(more.kids[1].textContent,'Show 60 more');
  const barTexts=()=>ids['memory-pick-bar'].kids.map(k=>k.textContent||k.id);
  same(barTexts(),['Select all shown','None selected']);
  tickBox.checked=true;tickBox.onchange();
  assert.equal(run('memoryKeepPicked.size'),1);
  const bar=ids['memory-pick-bar'].kids;assert.equal(bar[1].textContent,'1 selected');assert.equal(bar[1].attrs['aria-live'],'polite');
  same(bar.map(k=>k.id||k.className),['memory-pick-all','memory-pick-count','memory-pick-review','memory-pick-move','memory-pick-delete','memory-pick-none']);
  same(deep(bar[3]).find(k=>k.tag==='select').options.map(o=>o.textContent),['Move to…','Hub-wide (every project)','Invoices','Invoices','Weather']);
  bar[0].onclick();assert.equal(run('memoryKeepPicked.size'),60,'Select all shown takes the cards drawn, not the 70 further down');
  assert.equal(cards[5].kids[0].checked,true);assert.equal(ids['memory-pick-all'].textContent,'Clear the ones shown');
  env.shown.length=0;const moveBtn=ids['memory-pick-move'];await moveBtn.onclick();assert.equal(env.shown[0].text,'Pick where to move them first.');assert.equal(env.shown[0].error,true);
  ids['memory-pick-none'].onclick();assert.equal(run('memoryKeepPicked.size'),0);assert.equal(cards[5].kids[0].checked,false);assert.equal(ids['memory-pick-all'].focused,true,'focus stays in the bar');
  // a ticked memory that is no longer on the hub leaves the selection
  run('memoryKeepPicked').add('p1\ngone-since');run('memoryKeepAfter()');assert.equal(run('memoryKeepPicked.size'),0);
  // export takes every matching memory in the chosen order
  const saved=[];env.URL={createObjectURL:b=>{saved.push(b);return 'blob:x'},revokeObjectURL(){}};env.document.createElement=t=>{const a=node(t);a.click=()=>{a.clicked=true};a.remove=()=>{};env.lastMade=a;return a};
  env.shown.length=0;run("memoryKeepExport('json')");
  assert.equal(saved.length,1);assert.match(env.lastMade.download,/^memories-\d{4}-\d\d-\d\d\.json$/);assert.equal(env.lastMade.clicked,true);assert.equal(env.shown[0].text,'Exported 130 memories.');
  assert.equal(JSON.parse(await saved[0].text()).memories.length,130);
  run("memoryKeepExport('md')");assert.match(env.lastMade.download,/\.md$/);assert((await saved[1].text()).startsWith('# Memories'));
  run('memoryKeepShownList=[]');assert.throws(()=>run("memoryKeepExport('md')"),/no memories to export/);

  /* ---- 10. the page uses it ---- */
  const page=fs.readFileSync(root+'memories.js','utf8');
  for(const hook of ['memoryKeepPage(shown)','memoryKeepCard(memoryCard(m),m)','memoryKeepAfter()','memoryKeepOpen(m)','memoryKeepSave()','memoryKeepForget(m)'])assert(page.includes(hook),'memories.js calls '+hook);
  assert(/\$\('memory-edit'\)\.onsubmit=busyHandler\(/.test(page),'Save is busy while it runs, so it cannot be pressed twice');
  const html=fs.readFileSync(__dirname+'/../static/index.html','utf8'),srcs=[...html.matchAll(/<script src="([^"]+)"/g)].map(x=>x[1]),at=n=>srcs.indexOf('static/js/'+n);
  assert(at('memory-keep.js')>at('memories.js')&&at('memory-keep.js')>at('undo.js')&&at('memory-keep.js')>at('helpers.js'));
  const code=fs.readFileSync(root+'memory-keep.js','utf8');
  assert(!/innerHTML|confirm\(|alert\(|prompt\(/.test(code.replace(/\/\*[\s\S]*?\*\//g,'')),'no innerHTML and no browser question boxes');
  console.log('Memory housekeeping: sort, a screen at a time, export and import both ways, rename and move in the pop-up, no lost edits, one action on several, a preview before import');
})().catch(e=>{console.error(e);process.exit(1)});
