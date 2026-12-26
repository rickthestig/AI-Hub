// node portal_tests/drop_upload_test.js (hub_tests/drop_upload_cases.py runs it; with --paths it prints its verdict on paths given as JSON)
// Hub 1.219.0 (audit Q-34; static/js/drop-upload.js) against the small stand-in page: the preview's logic (new or replaces, the hub's
// limits, where a file lands, paths that are refused), names for pasted files, walking a dropped folder, and the whole pop-up from the
// Upload files button, a drop and a paste to the one save, with a file that fails, identical contents and a project that changed meanwhile.
const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const standIn=require('./stand_in_dom.js');
const src=fs.readFileSync(__dirname+'/../static/js/drop-upload.js','utf8');
const fmtBytes=n=>{if(typeof n!=='number'||!isFinite(n))return '—';const u=['B','KiB','MiB','GiB','TiB'];let i=0;while(n>=1024&&i<u.length-1){n/=1024;i++}return (i===0?String(n):n.toFixed(n>=100?0:1))+' '+u[i]};
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const tick=()=>new Promise(r=>setTimeout(r,0));
const sha=text=>crypto.createHash('sha256').update(text).digest('hex');
const file=(name,text,over={})=>({name,size:Buffer.byteLength(text),type:'',arrayBuffer:async()=>Buffer.from(text),...over});

if(process.argv[2]==='--paths'){   // for hub_tests/drop_upload_cases.py: is each path taken (true) or refused (false), by the portal's copy of the rule
  const env={window:{dropUploadNoStart:true}};vm.createContext(env);vm.runInContext(src,env);
  env.paths=JSON.parse(fs.readFileSync(0,'utf8'));
  console.log(JSON.stringify(vm.runInContext('paths.map(p=>duPathProblem(p)===\'\')',env)));
  process.exit(0);
}

function page(over={}){
  const {nodes,mk,text}=standIn();
  const body=mk('body'),pane=mk('div');pane.id='pane-files';pane.hidden=false;
  const panel=mk('article',undefined,'panel'),heading=mk('div',undefined,'panel-heading'),split=mk('div',undefined,'files-split'),upload=mk('input');
  upload.id='upload';heading.append(upload);panel.append(heading,split);pane.append(panel);body.append(pane);
  const calls=[],puts=[],said=[],log=[];
  const env={document:{body,createElement:t=>mk(t),getElementById:id=>nodes[id]||null,querySelector:()=>null,addEventListener(){}},
    $:id=>nodes[id]||null,el:(t,x,c)=>mk(t,x,c),fmtBytes,currentView:'detail',
    current:{id:'quartz-1a2b3c',name:'Quartz',revision:7,selected_revision:7,manifest:{'README.md':sha('old readme'),'docs/guide.md':sha('guide'),'docs/api/index.md':sha('api')},
      history:[{revision:7,created:1000},{revision:5,created:500}],upload_limits:{file:1000,save:1500,files:6}},
    fileInfo:{sizes:{'README.md':10,'docs/guide.md':5,'docs/api/index.md':3}},
    FX_PROJECT_KEY:'aihub.files.mode',fxMode:'explorer',fxGet:()=>env.fxMode,fxp:{state:{tree:{},dir:'docs/'}},
    ago:t=>'at '+t,sha256:async bytes=>sha(Buffer.from(bytes)),
    fetch:async(url,o)=>{puts.push([url,o.method,Buffer.from(o.body).toString()]);if(env.putFails&&env.putFails(url))return {ok:false,status:413,json:async()=>({error:'Limit: 1 MiB per file'})};return {ok:true,status:200,json:async()=>({})}},
    api:async(op,args)=>{calls.push([op,args]);if(op==='file_versions')return {files:{'README.md':{changed:5},'docs/guide.md':{changed:7}}};
      if(op==='checkpoint'){if(env.saveFails)throw env.saveFails;return {revision:env.current.revision+1}}return {}},
    notice:(t,bad)=>said.push([t,!!bad]),openDialog:x=>{x.open=true},shut:x=>{x.open=false},
    openProject:async id=>{log.push('open:'+id);if(env.afterOpen)env.afterOpen()},renderDetail:()=>{log.push('detail')},
    Promise,setTimeout,clearTimeout,Date,Buffer,...over};
  env.window=env;vm.createContext(env);vm.runInContext(src,env);
  return {env,nodes,text,calls,puts,said,log,pane,panel,run:code=>vm.runInContext(code,env)};
}

(async()=>{
const P=page(),{env,run}=P;
/* ---- 1. Paths the hub takes and paths it refuses, said before anything is sent ---- */
{
  const why=p=>{env.p=p;return run('duPathProblem(p)')};
  for(const ok of ['a.txt','docs/a.txt','docs/api/v2/index.md','.github/workflows/ci.yml','my file (1).txt','environment.md','keys/readme.md','a~1.txt'])assert.equal(why(ok),'',ok);
  for(const bad of ['','/abs/a.txt','a//b.txt','a/./b','a/../b','..','docs/..','a\\b.txt','C:/a.txt','a:b','x'.repeat(501),'a/ /b','a/.../b'])assert.match(why(bad),/not one the hub takes/,JSON.stringify(bad));
  for(const bad of ['.git/config','a/.GIT/x','node_modules/x/index.js','.aihub/state.json','.ssh/known_hosts','a/.git./x','GIT~1/config','NODE_M~1/x'])assert.match(why(bad),/private and generated folders/,bad);
  for(const bad of ['.env','.env.local','a/.ENV','id_rsa','keys/id_ed25519','credentials.json','server.pem','tls/site.key','site.KEY.'])assert.match(why(bad),/look like credentials/,bad);
}
/* ---- 2. The folder to upload into, and where a file lands in it ---- */
{
  const folder=t=>{env.t=t;return run('duFolder(t)')},join=(f,r)=>{env.f=f;env.r=r;return run('duJoin(f,r)')};
  for(const top of ['','   ','.','/'.repeat(0)])same(folder(top),{folder:'',error:''},'the top folder: '+JSON.stringify(top));
  same(folder('docs'),{folder:'docs/',error:''});same(folder(' docs/ '),{folder:'docs/',error:''});
  same(folder('docs\\api'),{folder:'docs/api/',error:''},'a \\ is read as a separator');
  same(folder('./docs//api///'),{folder:'docs/api/',error:''},'doubled separators and a leading ./ are tidied');
  for(const out of ['/docs','\\docs','C:\\work','c:/work','..','../other','docs/../../x','docs\\..\\x']){const g=folder(out);assert.equal(g.folder,'');assert.match(g.error,/points outside the project/,out)}
  assert.match(folder('.git').error,/private and generated/);assert.match(folder('notes:old').error,/not one the hub takes/);
  same(join('docs/','a.txt'),{path:'docs/a.txt',error:''});same(join('','a.txt'),{path:'a.txt',error:''});
  same(join('docs/','site\\css\\main.css'),{path:'docs/site/css/main.css',error:''},'a folder dropped on Windows keeps its relative path');
  same(join('docs/','./a.txt'),{path:'docs/a.txt',error:''});
  for(const out of ['../a.txt','/etc/hosts','C:\\a.txt','x/../../a.txt'])assert.match(join('docs/',out).error,/points outside the project/,out);
  assert.match(join('docs/','.env').error,/credentials/);assert.match(join('docs/','node_modules/a.js').error,/private and generated/);
}
/* ---- 3. The preview: new, replaces, refused, the totals and the hub's limits ---- */
{
  const manifest={'README.md':'h1','docs/guide.md':'h2','src/app/main.py':'h3'},sizes={'README.md':2048,'docs/guide.md':10};
  const plan=(items,o={})=>{env.items=items;env.o={manifest,sizes,limits:{file:1000,save:1500,files:6},...o};return run('duPlan(items,o)')};
  let p=plan([{rel:'notes.txt',size:10},{rel:'README.md',size:20},{rel:'big.bin',size:1001},{rel:'.env',size:5}]);
  same(p.rows.map(r=>[r.path,r.state]),[['big.bin','refused'],['.env','refused'],['README.md','replaces'],['notes.txt','new']],'refused first, then replacements, then new');
  assert.equal(p.rows[0].why,'Over the hub\'s limit of 1000 B for one file.');assert.match(p.rows[1].why,/credentials/);
  same(p.rows[2].old,{hash:'h1',size:2048},'the file it would replace, with its size');
  same(p.counts,{all:4,take:2,new:1,replaces:1,refused:2,off:0});assert.equal(p.bytes,30);assert.equal(p.ok,true);same(p.problems,[]);
  same(p.rows.map(r=>r.take),[false,false,true,true],'a refused file is never sent');
  // The folder changes what is new and what is replaced.
  p=plan([{rel:'guide.md',size:1},{rel:'README.md',size:1}],{folder:'docs/'});
  same(p.rows.map(r=>[r.path,r.state]),[['docs/guide.md','replaces'],['docs/README.md','new']]);
  // A dropped folder keeps its relative paths under the target folder.
  p=plan([{rel:'site/index.html',size:1},{rel:'site/css/main.css',size:1}],{folder:'docs/'});
  same(p.rows.map(r=>r.path),['docs/site/index.html','docs/site/css/main.css']);
  // Unticked files are left out of the totals and are not sent.
  p=plan([{rel:'a.txt',size:10},{rel:'b.txt',size:20}],{off:new Set(['b.txt'])});
  same([p.counts.take,p.counts.off,p.bytes],[1,1,10]);same(p.rows.map(r=>r.take),[true,false]);
  p=plan([{rel:'a.txt',size:10}],{off:new Set(['a.txt'])});assert.equal(p.ok,false,'nothing ticked, nothing to upload');
  // Together over the limit for one save: said, and Upload stays off until enough is unticked.
  p=plan([{rel:'a.bin',size:900},{rel:'b.bin',size:900}]);
  assert.equal(p.ok,false);assert.match(p.problems[0],/Together the ticked files are 1\.8 KiB\. The hub takes at most 1\.5 KiB in one save/);
  p=plan([{rel:'a.bin',size:900},{rel:'b.bin',size:900}],{off:new Set(['b.bin'])});assert.equal(p.ok,true);
  // Too many files for one project: only new files count.
  p=plan([{rel:'a',size:1},{rel:'b',size:1},{rel:'c',size:1},{rel:'d',size:1},{rel:'README.md',size:1}]);
  assert.equal(p.ok,false);assert.match(p.problems[0],/at most 6 files, and this would make 7/);
  assert.equal(plan([{rel:'a',size:1},{rel:'b',size:1},{rel:'c',size:1},{rel:'README.md',size:1}]).ok,true);
  // Two picked files on one path; a file where a folder is; a folder where a file is.
  p=plan([{rel:'a.txt',size:1},{rel:'a.txt',size:2},{rel:'docs',size:1},{rel:'README.md/x.txt',size:1},{rel:'src/app',size:1}]);
  same(p.rows.map(r=>[r.rel,r.state,r.why.split(/[,.]/)[0]]),[['a.txt','refused','Another file in this list lands on the same path'],['docs','refused','A folder with this name is already here'],
    ['README.md/x.txt','refused','Part of this path is a file in the project'],['src/app','refused','A folder with this name is already here'],['a.txt','new','']]);
  // A project the owner exempted from the size limits: no hub limit, but a browser's own.
  p=plan([{rel:'big.bin',size:400*1024*1024},{rel:'huge.bin',size:600*1024*1024}],{limits:{file:null,save:null,files:5000}});
  same(p.rows.map(r=>[r.rel,r.state]),[['huge.bin','refused'],['big.bin','new']]);assert.match(p.rows[0].why,/Too large to send from a browser \(over 512 MiB\)/);assert.equal(p.ok,true);
  // A hub that does not say its limits gets the defaults the hub ships with.
  p=plan([{rel:'x.bin',size:21*1024*1024}],{limits:undefined});assert.equal(p.rows[0].why,'Over the hub\'s limit of 20.0 MiB for one file.');
  // The lines people read.
  env.p=plan([{rel:'notes.txt',size:10},{rel:'README.md',size:20},{rel:'.env',size:5},{rel:'x.txt',size:1}],{off:new Set(['x.txt'])});
  assert.equal(run("duSays(p,'docs/')"),'2 files, 30 B, into docs/: 1 new, 1 replaces a file that is there. Left out: 1 refused, 1 unticked.');
  assert.equal(run("duSays(p,'')").split(':')[0],'2 files, 30 B, into the top folder');
  env.p=plan([{rel:'.env',size:5}]);assert.equal(run("duSays(p,'')"),'Nothing is ticked to upload. Left out: 1 refused.');
  const sum=(rows,f)=>{env.rows=rows;env.f=f;return run('duSummary(rows,f)')};
  assert.equal(sum([{path:'docs/a'},{path:'docs/b'},{path:'docs/c'},{path:'docs/d'}],'docs/'),'Uploaded 4 files to docs/');
  assert.equal(sum([{path:'notes.txt'}],''),'Uploaded notes.txt to the top folder');
  assert.equal(sum([{path:'a',state:'replaces'},{path:'b'},{path:'c',state:'replaces'}],'docs/'),'Uploaded 3 files to docs/ (2 replaced)');
  assert.equal(sum([{path:'docs/guide.md',state:'replaces'}],'docs/'),'Uploaded guide.md to docs/ (replaced)');
  same(run("duFolders({'a.txt':1,'docs/a.md':1,'docs/api/v2/x.md':1,'src/main.py':1})"),['docs/','docs/api/','docs/api/v2/','src/']);
}
/* ---- 4. A name for a pasted file ---- */
{
  const when=new Date(2026,11,21,14,30,5),name=(f,taken=[])=>{env.f=f;env.w=when;env.taken=taken;return run('duPasteName(f,w,taken)')};
  assert.equal(name({name:'image.png',type:'image/png'}),'screenshot-2026-12-21-143005.png','every pasted picture is called image.png by the browser');
  assert.equal(name({name:'',type:'image/jpeg'}),'screenshot-2026-12-21-143005.jpg');
  assert.equal(name({name:'',type:'text/plain'}),'pasted-2026-12-21-143005.txt');assert.equal(name({name:'',type:''}),'pasted-2026-12-21-143005.bin');
  assert.equal(name({name:'Quarterly plan.pdf',type:'application/pdf'}),'Quarterly plan.pdf','a file copied from a folder keeps its own name');
  assert.equal(name({name:'image.png',type:'image/png'},['screenshot-2026-12-21-143005.png']),'screenshot-2026-12-21-143005-2.png');
  assert.equal(name({name:'a.txt',type:''},['a.txt','a-2.txt']),'a-3.txt');
}
/* ---- 5. Walking what was dropped: folders keep their relative paths; private folders are never walked ---- */
{
  const f=(name,size=1)=>({isFile:true,isDirectory:false,name,file:(yes)=>yes({name,size})});
  const dir=(name,kids,batch=2)=>({isFile:false,isDirectory:true,name,createReader(){let i=0;return {readEntries(yes){const out=kids.slice(i,i+batch);i+=batch;yes(out)}}}});
  let walked=0;const heavy={isFile:false,isDirectory:true,name:'node_modules',createReader(){walked++;return {readEntries:y=>y([])}}};
  env.list=[{entry:dir('site',[f('index.html',5),dir('css',[f('a.css'),f('b.css'),f('c.css')]),heavy,dir('.git',[f('config')]),f('z.txt')])},{file:{name:'loose.txt',size:3}},
    {entry:{isFile:true,isDirectory:false,name:'gone.txt',file:(yes,no)=>no(new Error('gone'))}}];
  const got=await run('duWalk(list)');
  same(got.items.map(i=>[i.rel,i.size]),[['site/index.html',5],['site/css/a.css',1],['site/css/b.css',1],['site/css/c.css',1],['site/z.txt',1],['loose.txt',3],['gone.txt',0]]);
  same(got.left,['site/node_modules/','site/.git/']);assert.equal(walked,0,'node_modules is not opened at all');assert.equal(got.more,false);
  assert.match(got.items[6].unreadable,/could not read this file/);
  env.list=[{entry:dir('many',Array.from({length:5200},(_,i)=>f('f'+i)),100)}];
  const many=await run('duWalk(list)');assert.equal(many.items.length,5000);assert.equal(many.more,true,'a huge folder is cut and says so');
  // What a drop holds is read inside the event: entries where the browser has them, plain files where it does not.
  const e1={},e2={name:'plain.txt',size:1};
  env.dt={items:[{kind:'string'},{kind:'file',webkitGetAsEntry:()=>e1},{kind:'file',getAsFile:()=>e2}],files:[]};
  const d=run('duDropped(dt)');assert.equal(d.length,2);assert.equal(d[0].entry,e1);assert.equal(d[1].file,e2);
  env.dt={files:[e2]};assert.equal(run('duDropped(dt)')[0].file,e2);
}
/* ---- 6. The Upload files button: always the preview first, into the folder open in the explorer ---- */
{
  const {env,nodes,calls,puts,said,log,run,text,panel}=page();
  const hint=nodes['du-hint'];
  assert.ok(hint&&panel.classList.contains('du-host'));assert.equal(panel.children[1],hint,'the hint sits under the heading, not in its row of buttons');
  env.renderDetail();assert.equal(hint.hidden,false);assert.ok(log.includes('detail'));
  const picked=[file('guide.md','new guide'),file('notes.txt','some notes')];
  env.picked=picked;run("duPicked(picked,'button')");await tick();
  const b=run('duBox'),s=run('duNow');
  assert.equal(b.d.open,true);assert.equal(b.d.attrs['aria-labelledby'],'du-title');assert.equal(b.d.attrs['aria-describedby'],'du-says');
  assert.equal(b.title.textContent,'Upload to Quartz');assert.equal(b.folder.value,'docs/','the folder open in the file explorer');
  same(b.folders.children.map(o=>o.value),['docs/','docs/api/'],'the folders the project has are offered');
  assert.equal(puts.length,0,'nothing is sent before Upload');assert.equal(calls.filter(c=>c[0]==='checkpoint').length,0);
  assert.equal(b.says.textContent,'2 files, 19 B, into docs/: 1 new, 1 replaces a file that is there.');
  const rows=()=>b.list.children.map(li=>text(li).replace(/\s+/g,' ').trim());
  assert.match(rows()[0],/^docs\/guide\.md 9 B Replaces guide\.md \(5 B, last changed at 1000\)\.$/,'the replaced file: its size and when it last changed');
  assert.match(rows()[1],/^docs\/notes\.txt 10 B New\.$/);
  same(calls[0],['file_versions',{project_id:'quartz-1a2b3c',paths:['docs/guide.md']}]);
  assert.equal(b.go.textContent,'Upload 2 files');assert.equal(b.go.disabled,false);assert.equal(b.go.focused,true,'Enter uploads, Escape cancels');
  // Change the folder: what is new and what is replaced is worked out again; a folder outside the project is refused in the pop-up.
  b.folder.value='';b.folder.oninput();
  assert.equal(b.says.textContent,'2 files, 19 B, into the top folder: 2 new.');
  b.folder.value='../elsewhere';b.folder.oninput();
  assert.equal(b.folderMsg.hidden,false);assert.match(b.folderMsg.textContent,/points outside the project/);assert.equal(b.go.disabled,true);assert.equal(b.folder.attrs['aria-invalid'],'true');
  assert.equal(await b.form.onsubmit({preventDefault(){}}),false);assert.equal(puts.length,0);
  b.folder.value='docs';b.folder.oninput();assert.equal(b.folderMsg.hidden,true);assert.equal(b.go.disabled,false);
  // Untick a file: it is left out, and the keyboard stays on its box.
  const li=b.list.children[1],box=li._box;box.checked=false;box.onchange();
  assert.equal(b.says.textContent,'1 file, 9 B, into docs/: 1 replaces a file that is there. Left out: 1 unticked.');assert.equal(b.go.textContent,'Upload 1 file');
  assert.equal(b.list.children[1]._box.focused,true);
  b.list.children[1]._box.checked=true;b.list.children[1]._box.onchange();
  // Upload: each file to /api/blob/<sha256> for this project, then ONE save that names them by hash.
  assert.equal(await b.form.onsubmit({preventDefault(){}}),true);await tick();
  same(puts.map(p=>[p[0],p[1],p[2]]),[['api/blob/'+sha('new guide')+'?project=quartz-1a2b3c','PUT','new guide'],['api/blob/'+sha('some notes')+'?project=quartz-1a2b3c','PUT','some notes']]);
  const saves=calls.filter(c=>c[0]==='checkpoint');assert.equal(saves.length,1,'one revision');
  same(saves[0][1],{project_id:'quartz-1a2b3c',base_revision:7,summary:'Uploaded 2 files to docs/ (1 replaced)',hashes:{'docs/guide.md':sha('new guide'),'docs/notes.txt':sha('some notes')},device:'Web browser'});
  assert.equal(b.d.open,false,'everything was saved, so the pop-up closes');same(said[said.length-1],['Uploaded 2 files to docs/ (1 replaced) as revision 8.',false]);
  assert.ok(log.includes('open:quartz-1a2b3c'),'the project is drawn again with the new files');
}
/* ---- 7. A file that fails: nothing is saved, the reason is on its row, and Try again sends only what is missing ---- */
{
  const {env,calls,puts,said,run,text}=page();
  env.picked=[file('a.txt','aaa'),file('b.txt','bbb'),file('c.txt','ccc')];env.fxMode='list';
  run("duPicked(picked,'button')");const b=run('duBox');
  assert.equal(b.folder.value,'','the plain list has no folder open: the top folder');
  env.putFails=url=>url.includes(sha('bbb'));
  assert.equal(await b.form.onsubmit({preventDefault(){}}),false);
  assert.equal(puts.length,2,'it stops at the file that failed');assert.equal(calls.filter(c=>c[0]==='checkpoint').length,0,'no half-saved revision');
  assert.equal(b.d.open,true);assert.match(b.status.textContent,/^Nothing was saved, because one file failed: Limit: 1 MiB per file/);
  const rows=b.list.children.map(li=>text(li).replace(/\s+/g,' ').trim());
  assert.match(rows[0],/a\.txt 3 B Sent\./);assert.match(rows[1],/b\.txt 3 B Failed\. Limit: 1 MiB per file/);assert.match(rows[2],/c\.txt 3 B New\./);
  assert.ok(b.list.children[1].classList.contains('du-failed'));assert.equal(b.go.textContent,'Try again');assert.equal(b.bar.hidden,true);
  env.putFails=null;puts.length=0;
  assert.equal(await b.form.onsubmit({preventDefault(){}}),true);await tick();
  same(puts.map(p=>p[2]),['bbb','ccc'],'a.txt was sent already and is not sent twice');
  same(Object.keys(calls.filter(c=>c[0]==='checkpoint')[0][1].hashes),['a.txt','b.txt','c.txt']);
  same(said[said.length-1],['Uploaded 3 files to the top folder as revision 8.',false]);
  // Stop while sending: the file under way finishes, nothing is saved.
  const Q=page();Q.env.picked=[file('a.txt','aaa'),file('b.txt','bbb')];Q.env.fxMode='list';Q.run("duPicked(picked,'button')");const qb=Q.run('duBox');
  Q.env.putFails=()=>{qb.cancel.onclick();return false};
  assert.equal(await qb.form.onsubmit({preventDefault(){}}),false);
  assert.equal(Q.puts.length,1);assert.equal(Q.calls.filter(c=>c[0]==='checkpoint').length,0);assert.equal(qb.status.textContent,'Stopped. Nothing was saved.');assert.equal(qb.d.open,true);
  qb.cancel.onclick();assert.equal(qb.d.open,false);
  // The hub refuses the save itself (a secret check, a lock): its words, nothing saved.
  const R=page();R.env.picked=[file('a.txt','aaa')];R.env.fxMode='list';R.run("duPicked(picked,'button')");const rb=R.run('duBox');
  R.env.saveFails=new Error('Locked: docs is locked by another person');
  assert.equal(await rb.form.onsubmit({preventDefault(){}}),false);
  assert.equal(rb.status.textContent,'Nothing was saved. Locked: docs is locked by another person');assert.equal(rb.d.open,true);
}
/* ---- 8. Identical contents are left alone; a project that changed meanwhile shows the list again before anything replaces a file ---- */
{
  const {env,calls,puts,said,run,text}=page();
  env.picked=[file('README.md','old readme'),file('new.txt','fresh')];env.fxMode='list';
  run("duPicked(picked,'button')");const b=run('duBox');
  assert.equal(await b.form.onsubmit({preventDefault(){}}),true);await tick();
  same(puts.map(p=>p[2]),['fresh'],'the file with the same contents is not sent');
  same(Object.keys(calls.filter(c=>c[0]==='checkpoint')[0][1].hashes),['new.txt']);
  assert.equal(b.d.open,true,'something was left out, so the pop-up stays to be read');assert.equal(b.go.textContent,'Close');assert.equal(b.cancel.hidden,true);
  const rows=b.list.children.map(li=>text(li).replace(/\s+/g,' ').trim());
  assert.match(rows[0],/README\.md 10 B Left as it is\. The file that is there has the same contents\./);assert.match(rows[1],/new\.txt 5 B Saved\. New in revision 8\./);
  assert.match(b.status.textContent,/^Uploaded new\.txt to the top folder as revision 8\. 1 left out\./);
  await b.form.onsubmit({preventDefault(){}});assert.equal(b.d.open,false,'Close closes it');
  // Only identical files: nothing is saved at all.
  const S=page();S.env.picked=[file('README.md','old readme')];S.env.fxMode='list';S.run("duPicked(picked,'button')");const sb=S.run('duBox');
  await sb.form.onsubmit({preventDefault(){}});
  assert.equal(S.calls.filter(c=>c[0]==='checkpoint').length,0);assert.match(sb.status.textContent,/already in the project with the same contents/);
  // Someone saved while the list was open: the hub refuses the stale save; the list is checked again and now says "replaces".
  const C=page();C.env.picked=[file('fresh.txt','mine')];C.env.fxMode='list';C.run("duPicked(picked,'button')");const cb=C.run('duBox');
  assert.match(text(cb.list.children[0]),/New\./);
  C.env.saveFails=new Error('Conflict: server revision is 8; pull and reconcile before saving');
  C.env.afterOpen=()=>{C.env.current={...C.env.current,revision:8,selected_revision:8,manifest:{...C.env.current.manifest,'fresh.txt':sha('theirs')}}};
  assert.equal(await cb.form.onsubmit({preventDefault(){}}),false);
  assert.equal(cb.d.open,true);assert.match(cb.status.textContent,/the project changed while this list was open/);
  assert.match(text(cb.list.children[0]).replace(/\s+/g,' '),/fresh\.txt 4 B Replaces fresh\.txt/,'the replacement is shown before it can happen');
  C.env.saveFails=null;C.env.afterOpen=null;C.puts.length=0;
  assert.equal(await cb.form.onsubmit({preventDefault(){}}),true);
  assert.equal(C.puts.length,0,'already sent');assert.equal(C.calls.filter(c=>c[0]==='checkpoint').pop()[1].base_revision,8);
}
/* ---- 9. Dropping and pasting ---- */
{
  const {env,nodes,said,run,puts}=page();
  const zone=run('duZone'),live=nodes['du-said'];
  assert.equal(zone.hidden,true);assert.equal(zone.attrs['aria-hidden'],'true');assert.equal(live.attrs['aria-live'],'polite');
  const drag=(types=['Files'])=>({prevented:0,preventDefault(){this.prevented++},dataTransfer:{types,items:[],files:[]}});
  let e=drag(['text/plain']);env.e=e;run('duDragEnter(e)');assert.equal(zone.hidden,true,'dragging text is not ours');assert.equal(e.prevented,0);
  e=drag();env.e=e;run('duDragEnter(e)');
  assert.equal(zone.hidden,false);assert.equal(e.prevented,1);assert.equal(zone.children[0].textContent,'Drop to upload into docs/');
  assert.equal(live.textContent,'Drop the files to upload them into docs/. A list is shown before anything is sent.','said once, politely');
  run('duDragEnter(e)');run('duDragLeave(e)');assert.equal(zone.hidden,false,'moving over a child does not flicker it away');
  run('duDragLeave(e)');assert.equal(zone.hidden,true);assert.equal(live.textContent,'');
  env.e=drag();run('duDragOver(e)');assert.equal(env.e.dataTransfer.dropEffect,'copy');
  // A drop: the list first, nothing sent.
  e=drag();e.dataTransfer.items=[{kind:'file',getAsFile:()=>file('dropped.txt','d')}];env.e=e;
  run('duDragEnter(e)');const plan=await run('duDrop(e)');
  assert.equal(zone.hidden,true);assert.equal(plan.rows[0].path,'docs/dropped.txt');assert.equal(run('duBox').d.open,true);assert.equal(puts.length,0);
  run('duClose()');
  // 1.299.0: a drop anywhere never makes the browser leave the portal: on a project's page the list opens, elsewhere a line says where files go; what another place took is left alone.
  e=drag();env.e=e;run('duDocOver(e)');assert.equal(e.dataTransfer.dropEffect,'copy');assert.match(run('duAny').textContent,/^Drop to upload into .*docs\//);assert.equal(run('duAny').hidden,false);
  e=drag();e.dataTransfer.items=[{kind:'file',getAsFile:()=>file('missed.txt','m')}];env.e=e;const missed=await run('duDocDrop(e)');assert.equal(e.prevented,2);assert.equal(missed.rows[0].path,'docs/missed.txt');assert.equal(run('duAny').hidden,true);run('duClose()');
  e=drag();e.defaultPrevented=true;env.e=e;const n=said.length;run('duDocDrop(e)');assert.equal(e.prevented,0);assert.equal(said.length,n);
  e=drag();e.target={matches:()=>true};env.e=e;run('duDocOver(e)');run('duDocDrop(e)');assert.equal(e.prevented,0,'a field for files takes its own');
  e=drag(['text/plain']);env.e=e;run('duDocOver(e)');assert.equal(e.prevented,0);
  env.currentView='home';e=drag();env.e=e;run('duDocOver(e)');assert.equal(e.dataTransfer.dropEffect,'none');run('duDocDrop(e)');assert.equal(e.prevented,2);assert.match(said[said.length-1][0],/open a project first/);assert.equal(run('duBox').d.open,false);env.currentView='detail';
  // An older revision: no upload, said plainly, from the zone and from a drop.
  env.current.selected_revision=3;
  env.e=drag();run('duDragEnter(e)');assert.equal(zone.children[0].textContent,'Uploading is off for an older revision');assert.ok(zone.classList.contains('du-no'));
  assert.equal(await run('duDrop(e)'),null);assert.match(said[said.length-1][0],/older revision/);assert.equal(run('duBox').d.open,false);
  run('duHint()');assert.equal(nodes['du-hint'].hidden,true);
  env.current.selected_revision=7;
  // Paste: files only, on the Files tab only, never while typing in a field.
  const paste=(files,target)=>({prevented:0,preventDefault(){this.prevented++},target:target||{closest:()=>null},clipboardData:{files}});
  const shot=file('image.png','png-bytes',{type:'image/png'});
  e=paste([shot],{closest:sel=>sel.includes('input')?{}:null});env.e=e;assert.equal(run('duPaste(e)'),null);assert.equal(e.prevented,0,'a paste into a text field is left alone');
  e=paste([]);env.e=e;assert.equal(run('duPaste(e)'),null,'pasted text is not ours');assert.equal(e.prevented,0);
  env.currentView='board';e=paste([shot]);env.e=e;assert.equal(run('duPaste(e)'),null);env.currentView='detail';
  nodes['pane-files'].hidden=true;assert.equal(run('duPaste(e)'),null,'another tab of the project');nodes['pane-files'].hidden=false;
  e=paste([shot,file('image.png','second',{type:'image/png'})]);env.e=e;const got=run('duPaste(e)');
  assert.equal(e.prevented,1);assert.equal(got.rows.length,2);
  assert.match(got.rows[0].path,/^docs\/screenshot-\d{4}-\d\d-\d\d-\d{6}\.png$/);assert.match(got.rows[1].path,/^docs\/screenshot-\d{4}-\d\d-\d\d-\d{6}-2\.png$/);
  assert.equal(run('duBox').d.open,true);assert.equal(puts.length,0);
  // Escape while nothing is being sent closes it.
  const ev={prevented:0,preventDefault(){this.prevented++}};run('duBox').d.oncancel(ev);assert.equal(ev.prevented,1);assert.equal(run('duBox').d.open,false);
}
/* ---- 10. A page without the Files tab does nothing and throws nothing ---- */
{
  const {nodes,mk}=standIn();const body=mk('body');
  const env={document:{body,createElement:t=>mk(t),getElementById:id=>nodes[id]||null,addEventListener(){throw new Error('not here')}},$:id=>nodes[id]||null,el:(t,x,c)=>mk(t,x,c)};
  env.window=env;vm.createContext(env);vm.runInContext(src,env);assert.equal(body.children.length,0);
}
console.log('drop_upload_test: ok');
})().catch(e=>{console.error(e);process.exit(1)});
