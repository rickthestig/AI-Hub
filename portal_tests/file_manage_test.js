// node portal_tests/file_manage_test.js [<hub address> <project id>] (hub_tests/file_manage_cases.py runs it, alone and against its own local hub)
// Hub 1.299.0: static/js/file-manage.js with the real explorer, file pop-up, address of a file and upload rules on a stand-in page: what an action would do and why not, the
// save it sends, somebody else saving meanwhile, a lost answer, Undo, waiting for a yes, Select, the folder and file you had open, the next file, and where a file came from.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),wait=ms=>new Promise(r=>setTimeout(r,ms||10));
const part=(f,a,b)=>{const s=read(f),i=s.indexOf(a);return s.slice(i,b?s.indexOf(b,i):undefined)};
function hub(files){   // a small hub: revisions, the rule for saves, and what goes wrong on request
  const h={rev:7,files:{...files},calls:[],saves:[],seen:new Map(),before:null,lose:0,access:{may_edit:true,why:'',review:'save',locks:'warn',require_lock:'off',archived:false},home:false,reasons:[],locks:[],mentions:[]};
  const hash=t=>'h:'+t,man=()=>Object.fromEntries(Object.keys(h.files).sort().map(k=>[k,hash(h.files[k])]));h.man=man;
  h.api=async(op,a={})=>{
    h.calls.push([op,a]);await wait(0);
    if(op==='get_project')return {id:'P',name:'Paper',revision:h.rev,manifest:(h.old||{})[a.revision]||man(),upload_limits:{file:1000,save:3000,files:60}};
    if(op==='file_sizes')return {sizes:Object.fromEntries(Object.keys(h.files).map(k=>[k,h.files[k].length])),parts_only:[]};
    if(op==='read_file')return {text:h.files[a.path].startsWith('BIN')?null:h.files[a.path]};
    if(op==='file_edit_access')return {...h.access,revision:h.rev};
    if(op==='check_interference')return {reasons:h.reasons,locks:h.locks};if(op==='deploy_status')return {state:h.home?'live':'no_home',homes:[]};
    if(op==='file_mentions')return {files:h.mentions.map(p=>({path:p,line:3})),count:h.mentions.length,complete:true};
    if(op==='propose_change'){h.saves.push(['propose',a]);return {id:'c'}}if(op==='zip_pick')return {pick:'zz',files:2};
    if(op==='file_history')return h.history||{versions:[],complete:true};
    if(op==='patch_files'){
      if(h.before){const f=h.before;h.before=null;f()}
      const lost=()=>{h.lose--;const e=Error('Could not reach the hub.');e.unreachable=true;throw e};if(h.seen.has(a.event_id)&&h.lose)lost();if(h.seen.has(a.event_id))return {...h.seen.get(a.event_id),duplicate:true};
      if(a.base_revision!==h.rev)throw Error(`Conflict: server revision is ${h.rev}; read the files again`);
      const had=man();(h.old=h.old||{})[h.rev]=had;for(const e of a.edits)if(e.delete){if(!(e.path in h.files))throw Error(e.path+': not in this revision, nothing to delete');delete h.files[e.path]}else h.files[e.path]=e.hash.slice(2);
      h.rev++;h.saves.push([a.summary,a.edits.map(e=>(e.delete?'-':'+')+e.path)]);const r={revision:h.rev,hashes:man()};h.seen.set(a.event_id,r);
      if(h.lose)lost();
      return r;
    }
    return {ok:true};
  };
  return h;
}
async function open(h,o={}){
  const p=page({api:h.api,store:o.store}),{env,el,doc}=p;doc.getElementById=p.$;
  const box=(tag,id,...kids)=>{const n=el(tag);if(id)n.id=id;n.append(...kids);return n};
  const pane=box('section','file-pane',box('div','',box('strong','file-pane-name'),box('small','file-pane-meta')),box('div','file-pane-acts',box('button','file-pane-expand'),box('a','file-pane-download')),box('div','file-pane-body'));
  const heading=el('div',undefined,'panel-heading'),panel=el('article',undefined,'panel'),split=el('div',undefined,'files-split');split.append(box('div','files'),pane);panel.append(heading,split);heading.append(box('a','revision-zip'));
  const dlg=box('dialog','file-dialog');for(const [t,id] of [['h2','file-title'],['p','file-meta'],['div','file-dialog-body'],['button','file-open-project'],['a','download-file'],['button','close-file']])dlg.append(box(t,id));
  doc.body.append(box('div','pane-files',panel),dlg);p.$('file-pane-download').hidden=true;
  env.notes=[];env.notice=(t,bad,x)=>{env.notes.push([t,!!bad,x&&x.action])};env.MutationObserver=class{constructor(f){this.f=f}observe(n){(env.watching=env.watching||[]).push([n,this.f])}};
  env.date=t=>'day '+t;env.skelRows=()=>[];env.emptyState=()=>el('p','No files');env.routeWrites=[];env.routeWrite=how=>env.routeWrites.push(how||'');env.fileManageNoStart=env.dropUploadNoStart=true;env.UNDO_MS=10000;env.confirmHow=[];
  delete env.openFileDialog;delete env.edAccess;delete env.fxLoadProject;
  p.run(`var detailPane='files',projects=[];function showPane(n){detailPane=n}async function edAccess(id){return api('file_edit_access',{project_id:id})}`);
  p.run(part('files.js','function fileMeta(','fileHistoryButton($(')
    .replace("$('file-pane-expand').onclick","$('file-pane-expand')._x").replace("$('close-file').onclick","$('close-file')._x"));
  p.run(`var previewed=[];renderPreview=async(b,f)=>{previewed.push(f.path)};var NARROW=${!!o.narrow};narrowFiles=()=>NARROW`);
  p.run(part('helpers.js','function paneShow(','/* The open project'));p.run(read('drop-upload.js'));p.run(read('file-explorer.js').replace(/\nfxHubInit\(\);fxHomeButton\(\);\s*$/,'\n'));p.run(read('file-link.js'));p.run(part('file-editor.js','function edWarned(','/** What check_interference'));p.run(read('file-manage.js'));
  p.run(`async function openProject(id,rev){const g=await api('get_project',{project_id:id});current={id,name:g.name,revision:g.revision,selected_revision:rev||g.revision,manifest:g.manifest,upload_limits:g.upload_limits,history:[]};currentView='detail';
    $('files').replaceChildren();for(const name of Object.keys(current.manifest).sort()){const b=el('button',name,'file');b.dataset.path=name;b.onclick=run(()=>selectFile(name,b));$('files').append(fmListRow(b,name))}
    resetFilePane(true);await loadFileSizes_();explorerProjectRender();explorerSizesReady()}
    async function loadFileSizes_(){const r=await api('file_sizes',{project_id:current.id,revision:current.selected_revision});fileInfo={sizes:r.sizes,parts:new Set()}}`);
  env.localStorage.setItem('aihub.files.mode',o.mode||'explorer');p.run('fmInit()');
  if(o.go!==false){await p.run("openProject('P')");await p.settle()}
  const P=Object.assign(p,{h,rows:()=>p.run('fxp').node.querySelectorAll('.fm-row').map(r=>r._fm.path),dir:()=>p.run('fxp.state.dir'),q:()=>p.run('fmOpen'),
    row:(path,list)=>(list?p.$('files'):p.run('fxp').node).querySelectorAll('.fm-row').find(r=>r._fm.path===path),
    async menu(path,what,list){const r=P.row(path,list);assert(r,'no row '+path);await r.querySelector('.fm-more').onclick(p.ev('click',{target:r}));const b=r.querySelectorAll('.hc-menu button').find(b=>b.textContent===what);assert(b,'no '+what);b.click();await p.settle();await wait(20);await p.settle()},
    says:()=>P.q()?P.q().dialog.querySelector('.fm-says').textContent:'',type(v){const i=P.q().dialog.querySelector('input');i.value=v;i.dispatch(p.ev('input'))},yes:()=>P.q().dialog.querySelectorAll('.actions button').at(-1),
    async go(){await P.q().dialog.querySelector('form').onsubmit(p.ev('submit'));await wait(30);await p.settle()},last:()=>env.notes.at(-1)});
  return P;
}
const FILES={'README.md':'readme','docs/a.md':'aa','docs/b.md':'bb','docs/api/x.md':'xx','docs/api/y.png':'BINyy','src/app.py':'app'};
async function live(url,id){
  const api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
  const now=async()=>(await api('get_project',{project_id:id,history:false})),names=async()=>Object.keys((await now()).manifest).sort();
  const p=await open({api},{go:false});await p.run(`openProject(${JSON.stringify(id)})`);const all=await names(),act=async(kind,paths,to)=>{const m=await p.run(`openProject(${JSON.stringify(id)})`);p.env.a_=[kind,paths];await p.run("fmStart(a_[0],a_[1],'project')");await wait(300);if(to!==undefined)p.type(to);await p.go();await wait(300);return p.last()};
  let n=await act('rename',['docs/'],'text');assert.equal(n[0],'Renamed docs/ to text/ (2 files).');assert((await names()).includes('text/notes.md'));
  const facts=await api('file_mentions',{project_id:id,names:['docs/']});same(facts.files,[{path:'README.md',line:1}]);
  const h=await api('file_history',{project_id:id,path:'text/notes.md'});assert.equal(h.versions[0].moved_from,'docs/notes.md');await n[2].run();same(await names(),all,'undone');
  n=await act('move',['img.bin','a (1).txt'],'new place');assert.equal(n[0],'Moved 2 files to new place/.');assert((await names()).includes('new place/img.bin'));await n[2].run();
  n=await act('copy',['a (1).txt']);assert((await names()).includes('a (1)-copy.txt'));await n[2].run();n=await act('remove',['docs/','img.bin']);same(await names(),['README.md','a (1).txt']);await n[2].run();same(await names(),all);
  await p.run(`openProject(${JSON.stringify(id)})`);const pick=await api('zip_pick',{project_id:id,revision:(await now()).revision,paths:['docs/']});const z=await fetch(`${url}/api/project/${id}/${(await now()).revision}/zip?pick=${pick.pick}`,{headers:{Authorization:'Bearer web-secret'}});assert.equal(z.status,200);assert.equal(new Uint8Array(await z.arrayBuffer())[0],80);
  p.env.a_=['rename',['img.bin']];await p.run("fmStart(a_[0],a_[1],'project')");await wait(200);p.type('IMG.bin');assert.match(p.says(),/Only capital letters/);assert.equal(p.yes().disabled,true);
  await api('patch_files',{project_id:id,base_revision:(await now()).revision,summary:'meanwhile',edits:[{path:'zz.txt',content:'z'}]});p.type('pic.bin');await p.go();assert.equal(p.last()[0],'Renamed img.bin to pic.bin.');await p.last()[2].run();
  await api('patch_files',{project_id:id,base_revision:(await now()).revision,summary:'tidy',edits:[{path:'zz.txt',delete:true}]});
  await act('rename',['docs/'],'text');await api('patch_files',{project_id:id,base_revision:(await now()).revision,summary:'x',edits:[{path:'text/notes.md',content:'# Notes\n\nmore\n'}]});
  await assert.rejects(p.last()[2].run(),/changed since/);await act('rename',['text/'],'docs');
  await api('patch_files',{project_id:id,base_revision:(await now()).revision,summary:'x',edits:[{path:'docs/notes.md',content:'# Notes\n'}]});await act('rename',['docs/'],'text');await act('rename',['text/'],'docs');
  console.log('files, live: ok');process.exit(0);
}
(async()=>{
if(process.argv[2])return await live(process.argv[2],process.argv[3]);
// ---- what an action would do ----
let p=await open(hub(FILES));const plan=(k,a,to,o)=>{p.env.x_=[k,a,to,{manifest:p.h.man(),sizes:{},...o}];return p.run('fmPlan(...x_)')},why=(...a)=>plan(...a).problem;
same(plan('rename',['docs/'],'text/').edits,[['a.md','aa'],['api/x.md','xx'],['api/y.png','BINyy'],['b.md','bb']].map(([n,t])=>({path:'text/'+n,hash:'h:'+t})).concat(['a.md','api/x.md','api/y.png','b.md'].map(n=>({path:'docs/'+n,delete:true}))));
same(plan('move',['docs/api/','docs/','README.md'],'old/').pairs.map(x=>x[1]),['old/docs/a.md','old/docs/api/x.md','old/docs/api/y.png','old/docs/b.md','old/README.md'],'what is inside a chosen folder goes with it');
{ // New file asks the same rule for its name (hub 1.307.0): said in the question, not after the file is written
  const name=b=>{p.env.x_=[b,p.h.man()];return p.run('fmNameWhy(...x_)')};
  assert.match(name('readme.md'),/README\.md is already there, and only its capital letters differ/);assert.match(name('README.md'),/already there\. Choose another name/);
  assert.match(name('README.md/x.md'),/is a file, so nothing can go inside/);assert.match(name('docs'),/a folder with this name already/);assert.equal(name('docs/new.md'),'');assert.ok(name('.env'));
}
same(plan('move',['docs/a.md','README.md'],'docs/').pairs,[['README.md','docs/README.md']],'one is there already');same(plan('move',['docs/a.md'],'docs/').same,true);
assert.match(why('rename',['docs/a.md'],'docs/b.md'),/already there/);assert.match(why('rename',['docs/a.md'],'docs/A.md'),/Only capital letters/);assert.match(why('rename',['docs/a.md'],'docs/B.md'),/docs\/b\.md is already there, and only its capital/);
assert.match(why('move',['README.md'],'Docs/'),/The folder docs\/ is there already/);assert.match(why('rename',['src/'],'DOCS/'),/The folder docs/);assert.match(why('move',['docs/'],'docs/api/'),/inside itself/);assert.match(why('copy',['docs/'],'docs/more/'),/inside itself/);
assert.match(why('rename',['README.md'],'docs'),/folder with this name/);assert.match(why('move',['docs/a.md'],'README.md/'),/is a file/);assert.match(why('rename',['README.md'],'.env'),/credentials/);assert.match(why('rename',['README.md'],'a:b'),/not one the hub takes/);assert.match(why('rename',['README.md'],'a /b.md'),/space/);
assert.match(why('move',['docs/a.md','x/a.md'],'n/',{manifest:{'docs/a.md':'1','x/a.md':'2'}}),/Two of these files are called a\.md/);assert.match(why('move',['gone.md'],'n/'),/gone\.md is not in the project/);
assert.match(why('move',['docs/a.md'],'n/',{sizes:{'docs/a.md':20},limits:{file:10}}),/larger than/);assert.match(why('copy',['docs/'],'n/',{sizes:{'docs/a.md':20,'docs/b.md':20},limits:{save:30}}),/Together these are 40 B/);assert.match(why('copy',['docs/'],'n/',{limits:{files:8}}),/at most 8/);
const many=Object.fromEntries(Array.from({length:501},(_,i)=>['m/'+i,'h'+i]));assert.match(why('move',['m/'],'n/',{manifest:many}),/501 files, and one save takes 250/);assert.match(why('remove',['m/'],null,{manifest:many}),/takes 500/);
p.env.x_=['docs/a.md',{'docs/a.md':1,'docs/A-copy.md':1}];assert.equal(p.run('fmCopyName(...x_)'),'docs/a-copy-2.md');p.env.x_=['.gitignore',{}];assert.equal(p.run('fmCopyName(...x_)'),'.gitignore-copy');p.env.x_=['docs/',{}];assert.equal(p.run('fmCopyName(...x_)'),'docs-copy');
// ---- rename from a row, with what names it; Undo ----
assert(p.run('fmPanel()').classList.contains('fm-on'));same(p.rows(),['docs/','src/','README.md']);p.h.mentions=['docs/b.md'];p.h.home=true;
await p.menu('README.md','Rename');assert.equal(p.says(),'Type the new name.');assert.equal(p.yes().disabled,true);assert.equal(p.q().dialog.querySelector('input').value,'README.md');
const facts=p.q().dialog.querySelector('.fm-facts').textContent;assert.match(facts,/1 file names README\.md.*docs\/b\.md, line 3.*It is not changed by this/);assert.match(facts,/goes live by itself/);
p.type('x/y.md');assert.match(p.says(),/no \/ in it/);p.type('START.md');assert.equal(p.says(),'It becomes START.md.');await p.go();
same(p.h.saves,[['Renamed README.md to START.md',['+START.md','-README.md']]]);assert.equal(p.q(),null);assert.equal(p.last()[0],'Renamed README.md to START.md.');same(p.rows(),['docs/','src/','START.md']);assert.equal(p.doc.activeElement,p.row('START.md')._fm.b,'the keyboard is on it');
await p.last()[2].run();same(p.h.saves[1],['Undo: Renamed README.md to START.md',['+README.md','-START.md']]);same(Object.entries(p.h.files).sort(),Object.entries(FILES).sort());same(p.rows(),['docs/','src/','README.md']);
// somebody saved something else meanwhile: done on top. One of these files: nothing, and said. An answer lost: saved once.
await p.menu('src/','Move to');same([p.says(),p.yes().disabled],['Choose another folder.',true]);same(p.q().dialog.querySelectorAll('.fm-folder').map(b=>b.textContent),['Top folder','docs/','docs/api/']);
p.q().dialog.querySelectorAll('.fm-folder')[1].onclick();assert.equal(p.says(),'1 file goes to docs/.');p.h.before=()=>{p.h.files['new.txt']='n';p.h.rev++};p.h.lose=1;await p.go();await wait(1700);await p.settle();
same(p.h.saves.at(-1),['Moved src/ to docs/ (1 file)',['+docs/src/app.py','-src/app.py']]);assert.equal(p.h.saves.length,3);assert('new.txt' in p.h.files);assert.equal(p.last()[0],'Moved src/ to docs/ (1 file).');
await p.menu('docs/','Remove');assert.equal(p.doc.activeElement.textContent,'Cancel');assert.match(p.says(),/^5 files in docs\/ leave the project\. Older revisions keep them/);p.h.before=()=>{p.h.files['docs/a.md']='newer';p.h.rev++};await p.go();
assert.match(p.says(),/Nothing was changed: somebody saved docs\/a\.md since/);assert.equal(p.yes().disabled,true);assert.equal(p.h.saves.length,3);assert('docs/b.md' in p.h.files);p.run('fmOpen.shut()');await wait();
// changed before the question even opens: said, and drawn as it is
await p.run("openProject('P')");p.h.files['new.txt']='other';p.h.rev++;await p.menu('new.txt','Remove');assert.equal(p.q(),null);assert.match(p.last()[0],/somebody saved new\.txt since/);assert.equal(p.run('current.revision'),p.h.rev);
await p.menu('new.txt','Remove');await p.go();const undo=p.last()[2];p.h.files['new.txt']='again';p.h.rev++;await assert.rejects(undo.run(),/changed since/);assert.equal(p.h.files['new.txt'],'again');
// a lock that this hub waits for; own locks where a save needs them; no right to save; keys
p.h.access.locks='enforce';p.h.locks=[{}];p.h.reasons=['Kim holds new.txt'];await p.run("openProject('P')");await p.menu('new.txt','Rename');p.type('n.txt');assert.equal(p.yes().disabled,true);assert.match(p.q().dialog.textContent,/this hub waits for them.*Kim holds new\.txt/);p.run('fmOpen.shut()');await wait();
p.h.locks=[];p.h.access.require_lock='on';p.row('new.txt')._fm.b.focus();p.key('F2');await wait(30);await p.settle();p.type('n.txt');p.h.calls.length=0;await p.go();const ops=p.h.calls.map(c=>c[0]).filter(o=>/lock|patch/.test(o));same(ops.slice(0,3),['lock_files','patch_files','unlock_files']);p.h.access.require_lock='off';
p.h.access.may_edit=false;await p.run("openProject('P')");await wait(30);assert(!p.run('fmPanel()').classList.contains('fm-on'));const before=p.h.saves.length;p.row('n.txt')._fm.b.focus();p.key('Delete');await p.settle();assert.equal(p.q(),null);p.h.access.may_edit=true;
// changes that wait for a yes: text goes along, a binary file is refused in words
p.h.access.review='propose';await p.run("openProject('P')");await p.menu('n.txt','Rename');assert.equal(p.yes().textContent,'Send for review');p.type('m.txt');await p.go();same(p.h.saves.at(-1)[1].edits,[{path:'n.txt',delete:true},{path:'m.txt',content:'again'}]);assert.match(p.last()[0],/sent for review/);
await p.menu('docs/','Rename');p.type('texts');await p.go();assert.match(p.says(),/docs\/api\/y\.png is not text/);p.run('fmOpen.shut()');await wait();p.h.access.review='save';assert.equal(p.h.saves.length,before+1);
// no answer twice: nobody claims that nothing happened, and pressing again asks with the same id, so it is done once
p=await open(hub(FILES));await p.menu('README.md','Rename');p.type('START.md');p.h.lose=2;await p.go();await wait(1700);await p.settle();assert.match(p.says(),/may be done or not/);assert.equal(p.yes().disabled,false);assert.equal(p.h.saves.length,1);
await p.go();assert.equal(p.last()[0],'Renamed README.md to START.md.');assert.equal(p.h.saves.length,1);assert('START.md' in p.h.files);
await p.menu('src/','Rename');p.type('docs');assert.match(p.says(),/docs\/ is there already, so the two folders become one\./);p.type('code');assert.doesNotMatch(p.says(),/become one/);p.run('fmOpen.shut()');await wait();await p.menu('docs/','Move to');p.type('src');assert.doesNotMatch(p.says(),/become one/);p.run('fmOpen.shut()');await wait();
// what was typed in the editor and not saved goes along, and comes back with Undo
p.env.slots=new Map();p.run("ed2Who=async()=>'me';ed2Slot=(w,p,f)=>'d|'+f;ed2DraftGet=(w,p,f)=>JSON.parse(localStorage.getItem('d|'+f)||'null');ed2DraftDrop=(w,p,f)=>localStorage.removeItem('d|'+f)");
p.env.localStorage.setItem('d|docs/a.md',JSON.stringify({rev:p.h.rev,text:'typed'}));await p.menu('docs/','Rename');p.type('texts');await p.go();
same([p.run("ed2DraftGet('me','P','docs/a.md')"),p.run("ed2DraftGet('me','P','texts/a.md')")],[null,{rev:p.h.rev,text:'typed'}]);await p.last()[2].run();same([p.run("ed2DraftGet('me','P','docs/a.md')"),p.run("ed2DraftGet('me','P','texts/a.md')")],[{rev:p.h.rev,text:'typed'},null]);
// ---- Select ----
p=await open(hub(FILES));const bar=()=>p.$('files-chosen'),press=async l=>{await p.press(bar(),l);await wait(20);await p.settle()},tick=(x,on=true)=>{const t=p.row(x)._tick;t.checked=on;t.onchange()};
assert.equal(bar().hidden,true);p.$('files-select').click();assert.equal(bar().hidden,false);assert.equal(p.button(bar(),'Move to').disabled,true);
p.row('README.md')._fm.b.onclick();assert.equal(bar()._said.textContent,'1 file chosen, 6 B');assert.equal(p.run('paneFile'),null,'a press ticks, it does not open');p.row('README.md')._fm.b.onclick();assert.match(bar()._said.textContent,/^Tick/);
p.row('docs/')._fm.b.onclick();same(p.rows(),['docs/api/','docs/a.md','docs/b.md']);tick('docs/a.md');p.run("fxp.go('')");p.row('README.md')._fm.b.onclick();assert.equal(bar()._said.textContent,'2 files chosen, 8 B','kept while you go through folders');
tick('docs/');assert.match(bar()._said.textContent,/^5 files/);p.run("fxp.go('docs/')");same([p.row('docs/a.md')._tick.checked,p.row('docs/a.md')._tick.disabled],[true,true]);p.run("fxp.go('')");tick('docs/',false);
tick('src/');await press('Move to');p.type('all');assert.equal(p.says(),'2 files go to all/, a new folder.');await p.go();same(p.h.saves,[['Moved 2 files to all/',['+all/README.md','+all/src/app.py','-README.md','-src/app.py']]]);assert.equal(bar().hidden,true);await p.last()[2].run();same(Object.entries(p.h.files).sort(),Object.entries(FILES).sort());
p.$('files-select').click();await press('All here');assert.match(bar()._said.textContent,/^6 files/);let went='';p.env.HTMLA=0;const click=Object.getPrototypeOf(p.el('a')).click;Object.getPrototypeOf(p.el('a')).click=function(){if(this.tag==='a')went=this.href;else return click.call(this)};
await press('Download as ZIP');assert.equal(went,`api/project/P/${p.h.rev}/zip?pick=zz`);same(p.h.calls.find(c=>c[0]==='zip_pick')[1].paths,['docs/','src/','README.md']);await press('All here');assert.match(bar()._said.textContent,/^Tick/);await press('Done');assert.equal(p.row('README.md')._tick,null);
// the plain list has the same
p=await open(hub(FILES),{mode:'list'});await p.menu('docs/a.md','Make a copy',true);assert.equal(p.says(),'The copy is docs/a-copy.md.');await p.go();same(p.h.saves,[['Copied docs/a.md to docs/a-copy.md',['+docs/a-copy.md']]]);await p.last()[2].run();same(Object.entries(p.h.files).sort(),Object.entries(FILES).sort());
// ---- the folder and the file you had open ----
p.run("fmReturn=null");const store=p.store;p=await open(hub(FILES),{store});p.run("fxp.go('docs/api/')");await p.run("selectFile('docs/api/x.md',null)");
let q=await open(hub(FILES),{store});same([q.dir(),q.run('paneFile&&paneFile.path')],['docs/api/','docs/api/x.md'],'the next time');
q=await open(hub(Object.fromEntries(Object.entries(FILES).filter(([k])=>!k.startsWith('docs/api/')))),{store});same([q.dir(),q.run('paneFile')],['docs/',null],'the nearest one above');
q=await open(hub(FILES),{store,narrow:true});same([q.run('paneFile'),q.$('file-dialog').open||false],[null,false],'no pop-up that nobody asked for');
// ---- the next file in the pop-up ----
p=await open(hub(FILES),{narrow:true});p.run("fxp.go('docs/')");p.row('docs/a.md')._fm.b.onclick();await p.settle();const walk=p.$('file-dialog-walk'),title=()=>p.$('file-title').textContent,w=l=>p.button(walk,l);
same([title(),walk.querySelector('span').textContent,w('Previous').disabled,w('Next').disabled],['docs/a.md','1 of 2',true,false]);p.env.routeWrites.length=0;w('Next').click();await p.settle();same([title(),walk.querySelector('span').textContent,w('Next').disabled,p.env.routeWrites],['docs/b.md','2 of 2',true,['replace']]);
const d=p.$('file-dialog'),key=(k,t)=>{const e=p.ev('keydown',{key:k});(t||p.$('file-dialog-body')).dispatch(e);return e.defaultPrevented};
assert.equal(key('ArrowLeft'),true);assert.equal(title(),'docs/a.md');const table=p.el('table'),input=p.el('input');p.$('file-dialog-body').append(table,input);assert.equal(key('ArrowRight',table),false);assert.equal(key('ArrowRight',input),false);assert.equal(title(),'docs/a.md');
p.$('file-dialog-body')._ww={mode:'ask',gv:{kept:{edit:{text:'make this shorter'}}}};p.answers.push(false);w('Next').click();await wait(20);same([title(),p.asked.at(-1).title],['docs/a.md','Leave the note you are writing?']);p.answers.push(true);w('Next').click();await wait(20);assert.equal(title(),'docs/b.md');p.$('file-dialog-body')._ww=null;w('Previous').click();await p.settle();
// renamed from the pop-up: it shows the file under its new name; removed: it closes
p.env.f_={project_id:'P',revision:p.h.rev,path:'docs/a.md',hash:'h:aa'};await p.run("fmAsk('rename',{id:'P',paths:['docs/a.md'],seen:{'docs/a.md':'h:aa'},place:'file'})");p.type('z.md');await p.go();await wait(120);same([d.open,title()],[true,'docs/z.md']);
await p.run("fmAsk('remove',{id:'P',paths:['docs/z.md'],seen:{'docs/z.md':'h:aa'},place:'file'})");await p.go();await wait(120);assert.equal(d.open,false);assert(!('docs/z.md' in p.h.files));
// ---- where a file came from ----
p.h.history={complete:true,versions:[{revision:9,op:'add',created:1,by:'web',summary:'Moved',moved_from:'old/<b>.md',hash:'h'}]};p.env.f_={project_id:'P',revision:9,path:'docs/b.md',hash:'h'};p.run("showFileHistory($('file-pane-body'),f_)");await wait(30);
const body=p.$('file-pane-body');assert.match(body.textContent,/Moved from old\/<b>\.md/);p.h.calls.length=0;await p.press(body,'old/<b>.md');await wait(30);assert.equal(p.h.calls.find(c=>c[0]==='file_history')[1].path,'old/<b>.md');await p.press(body,'Back to the file');assert.equal(p.run('previewed.at(-1)'),'docs/b.md');
// ---- a picture at its real size ----
const img=p.el('img'),holder=p.el('div');holder.append(img);img.naturalWidth=4000;img.naturalHeight=10;p.env.i_=img;p.run('fmPicture(i_)');img.dispatch(p.ev('load'));img.dispatch(p.ev('click',{clientX:10,clientY:5}));same([img.classList.contains('fm-real'),img.attrs['aria-pressed']],[true,'true']);img.dispatch(p.ev('keydown',{key:'Enter'}));assert.equal(img.classList.contains('fm-real'),false);
console.log('files, like on your own computer: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
