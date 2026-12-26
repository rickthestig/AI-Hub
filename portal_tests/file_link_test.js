// node portal_tests/file_link_test.js [<hub address> <json>] (hub_tests/file_link_cases.py runs it, alone and against its own local hub)
// Hub 1.298.0: a link to one file (static/js/file-link.js) with the real route.js, the real openFileDialog of files.js, the real canvas scripts, copy.js and view-link.js on a
// stand-in page whose history works like a browser's: entries with their own state, go() that lands a moment later, and a dialog that says a moment later that it closed.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const JA=String.fromCodePoint(0x8a08,0x753b),ODD=`docs/${JA} 50% #1 (a/b?)! it's.md`,CANVAS=JSON.stringify({nodes:[{id:'a',type:'text',text:'Draw it',x:0,y:0,width:240,height:80}],edges:[]});
const wait=ms=>new Promise(r=>setTimeout(r,ms||40));
async function open(at,o={}){
  const files=o.files||{'README.md':'# Paper','docs/note.md':'# Note',[ODD]:'odd','Plan.canvas':CANVAS,'broken.canvas':'{'},h={rev:7,files,saved:[],slow:0,down:false};
  const api=async(op,a={})=>{
    if(h.slow)await wait(h.slow);if(h.down){const e=Error('Could not reach the hub. Check your connection, then try again.');e.unreachable=true;throw e}
    if(op==='get_project'){if(a.project_id!=='P')throw Error('No such project');return {id:'P',name:'Paper',revision:h.rev,manifest:Object.fromEntries(Object.keys(files).map(k=>[k,'h'+files[k].length]))}}
    if(op==='file_sizes')return {sizes:{}};if(op==='read_file')return {text:files[a.path]};if(op==='file_versions')return {revision:h.rev,files:Object.fromEntries(a.paths.map(p=>[p,{hash:files[p]===undefined?null:'h'+files[p].length}]))};
    if(op==='patch_files'){files[a.edits[0].path]=a.edits[0].content;return {revision:++h.rev,hashes:{[a.edits[0].path]:'h'+a.edits[0].content.length}}}
    if(op==='list_projects')return [];if(op==='lock_files')return {ok:true};return {};
  };
  const p=page({api:o.api||api}),{env}=p,stack=o.stack||[{hash:at||'',state:null}],on={};let pos=stack.length-1;
  const N=Object.getPrototypeOf(p.el('i'));p.doc.getElementById=p.$;
  N.close=function(){if(!this.open)return;this.open=false;setTimeout(()=>this.dispatch(p.ev('close',{bubbles:false})),0)};
  const fire=t=>{for(const f of on[t]||[])f({})},cut=u=>{const i=u.indexOf('#');return i<0?'':u.slice(i)},copy=s=>JSON.parse(JSON.stringify(s));
  env.addEventListener=(t,f)=>{(on[t]=on[t]||[]).push(f)};
  env.location={origin:'https://hub.test',pathname:'/ai/',search:'',hostname:'hub.test',get hash(){return stack[pos].hash},set hash(x){if(x===stack[pos].hash)return;stack.length=pos+1;stack.push({hash:x,state:null});pos++;setTimeout(()=>{fire('popstate');fire('hashchange')},0)}};
  env.history={get state(){return stack[pos].state},scrollRestoration:'auto',replaceState(s,t,u){stack[pos]={hash:cut(u),state:copy(s)}},pushState(s,t,u){stack.length=pos+1;stack.push({hash:cut(u),state:copy(s)});pos++},
    go(n){setTimeout(()=>{if(pos+n<0||pos+n>=stack.length)return;const was=stack[pos].hash;pos+=n;fire('popstate');if(stack[pos].hash!==was)fire('hashchange')},0)}};
  const dlg=p.el('dialog');dlg.id='file-dialog';for(const [t,id] of [['h2','file-title'],['p','file-meta'],['div','file-dialog-body'],['button','file-open-project'],['a','download-file'],['button','close-file']]){const n=p.el(t);n.id=id;dlg.append(n)}
  const tabs=p.el('div');tabs.id='detail-tabs';for(const k of ['overview','files','history']){const b=p.el('button');b.dataset.pane=k;b.setAttribute('role','tab');tabs.append(b)}p.doc.body.append(dlg,tabs);
  p.run(`var opens=[],viewTabSets={},SETTINGS_TABS=[['general','General']],settingsTabs=null,tabBars=[],detailPane='overview',shown=[],scrollY=0;function scrollTo(){}
    currentView='home';function view(n){currentView=n}function showPane(x){detailPane=x}function renderDetail(){}const words=(m,d)=>[m,d];
    async function openProject(id,rev){opens.push(id);const was=currentView;if(!current||current.id!==id)showPane('overview');view('detail');let g;try{g=await api('get_project',{project_id:id})}catch(e){view(was==='detail'?'projects':was);throw e}
      current={id,name:g.name,revision:g.revision,selected_revision:rev||g.revision,manifest:g.manifest};renderDetail()}
    renderPreview=async(b,f)=>{shown.push(f.path)};fileMeta=f=>'revision '+f.revision;let dialogFile=null;`);
  const f=read('files.js');p.run(f.slice(f.indexOf('async function openFileDialog('),f.indexOf("$('file-pane-expand').onclick")));
  p.run('window.copyNoStart=true;window.viewLinkNoStart=true');for(const n of ['copy.js','view-link.js','route.js','file-link.js'])p.run(read(n));
  await p.run('routeStart()');await wait(60);
  return Object.assign(p,{h,url:()=>env.location.hash,stack:()=>stack.map(e=>e.hash),pos:()=>pos,entries:stack,fd:dlg,file:()=>dlg.open?p.$('file-title').textContent:'',view:()=>p.run('currentView'),
    back:async()=>{env.history.go(-1);await wait()},forward:async()=>{env.history.go(1);await wait(60)},go:async x=>{env.location.hash=x;await wait(70)},show:async(path,rev)=>{env.f_={project_id:'P',revision:rev||h.rev,path,hash:'x'};p.run('openFileDialog(f_)');await wait()},
    large:async(path,x)=>{env.f_={project_id:'P',path};env.o_=x||{look:true};await p.run('cvOpen(f_,o_)');await wait()},shut:async()=>{p.run("shut($('file-dialog'))");await wait()}});
}
const F=x=>'#file/P/'+x,NOTE=F('docs%2Fnote.md');
async function live(url,at){   // the same page asking a real hub: a name with everything in it, a canvas, a file and a project that are not there
  const api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
  const go=async(id,path)=>{const p=await open('#file/'+id+'/'+encodeURIComponent(path),{api});await wait(1500);return p};
  let p=await go(at.project,at.path);same([p.file(),p.view(),p.said],[at.path,'detail',[]]);p=await go(at.project,'Plan.canvas');same([p.e&&p.e.path,p.e&&p.e.edit],['Plan.canvas',false]);
  p=await go(at.project,'gone.md');assert.match(p.said[0],/gone\.md is not in .* any more/);p=await go('0'.repeat(32),'a.md');assert.match(p.said[0],/its project is not here any more/);same([p.url(),p.view()],['','home']);
  console.log('a link to one file, live: ok');process.exit(0);
}
(async()=>{
if(process.argv[2])return await live(process.argv[2],JSON.parse(process.argv[3]));
let p=await open('#projects');
// the address is one part however the file is called, and comes back as the same name
const odd=p.run('fileLinkHash')('P',ODD);assert.equal(odd.split('/').length,3);assert(!/[ ()'?]/.test(odd)&&odd.lastIndexOf('#')===0,odd);assert.equal(decodeURIComponent(odd.split('/')[2]),ODD);
assert.equal(p.run('routePlace')(odd),'file/P/'+ODD);assert.equal(p.run('routePlace')('#file/P/docs/note.md'),p.run('routePlace')(NOTE),'written with plain slashes it is the same place');assert.equal(p.run('fileLinkHash')('P',String.fromCharCode(0xD800)),'','half a character has no address');
// opened from a page: an entry of its own, Back closes, Forward opens over the same page, and nothing is loaded again
await p.show('docs/note.md');same(p.stack(),['#projects',NOTE]);await p.back();same([p.url(),p.file(),p.view()],['#projects','','projects']);
await p.forward();same([p.url(),p.file(),p.view(),p.run('opens.length')],[NOTE,'docs/note.md','projects',0],'Forward: over the page it was opened from');
await p.shut();same([p.url(),p.pos(),p.stack().length],['#projects',0,2],'closing goes back and adds nothing');
await p.show('docs/note.md');await p.show(ODD);same(p.stack(),['#projects',NOTE,odd],'a link in one file to another');await p.back();same([p.url(),p.file()],[NOTE,'docs/note.md'],'Back to the one before');await p.forward();same(p.file(),ODD);await p.shut();same([p.url(),p.pos()],['#projects',0]);
// over a project's own page: it stays as it is
await p.run("openProject('P')");p.run("showPane('files')");await wait();const n=p.run('opens.length');await p.show('README.md');same(p.url(),F('README.md'));await p.back();same([p.url(),p.file(),p.run('opens.length'),p.run('detailPane')],['#project/P/files','',n,'files'],'the project is not loaded again');
// Copy link, and the link to this page
await p.show(ODD);p.$('file-dialog-link').dispatch(p.ev('click'));await wait();assert.equal(p.env.copied,'https://hub.test/ai/'+odd);same([p.run('viewLinkUrl()'),p.run('viewLinkPlace()')],['https://hub.test/ai/'+odd,ODD]);
assert.equal(p.run('viewLinkOpen()'),true,'it opens over a file');same(p.url(),odd);p.run("$('view-link-dialog').close()");await wait();same([p.url(),p.file()],[odd,ODD]);await p.shut();
// an older revision has none, nor a file over another pop-up
await p.show('README.md',3);same([p.url(),p.$('file-dialog-link').hidden],['#project/P/files',true]);await p.shut();const other=p.el('dialog');p.doc.body.append(other);other.showModal();await p.show('README.md');same([p.url(),p.$('file-dialog-link').hidden],['#project/P/files',true]);await p.shut();other.close();await wait();await p.show('README.md');same([p.url(),p.$('file-dialog-link').hidden],[F('README.md'),false]);
// something typed in it: Back stays
p.fd._typed=true;await p.back();same([p.url(),p.file()],[F('README.md'),'README.md']);assert.match(p.said.at(-1),/something you typed/);p.fd._typed=false;await p.shut();
// opened cold: over the project's files, and closing leaves the project
for(const [hash,name] of [[NOTE,'docs/note.md'],[odd,ODD],['#file/P/docs/note.md','docs/note.md']]){
  p=await open(hash);same([p.file(),p.view(),p.run('detailPane'),p.stack().length],[name,'detail','files',1],hash);await p.shut();same([p.stack(),p.file()],[['#project/P/files'],''],'closed')}
// a reload of an entry that was made on another page: over the project, and closing shows that
p=await open('',{stack:[{hash:'#projects',state:{r:1,i:0}},{hash:NOTE,state:{r:1,i:1,pp:'projects',base:'projects',bi:0}}]});same([p.file(),p.view(),p.url()],['docs/note.md','detail',NOTE]);await p.shut();same(p.stack(),['#projects','#project/P/files']);await p.back();same([p.url(),p.view()],['#projects','projects']);
p=await open('',{stack:[{hash:'#projects',state:{r:1,i:0}},{hash:NOTE,state:{r:1,i:1,pp:'projects',base:'projects',bi:0}}]});await p.back();same([p.url(),p.view(),p.file()],['#projects','projects',''],'and Back closes it');
// gone, not yours, no name, a hub that is away
p=await open(F('gone.md'));same([p.url(),p.file(),p.view()],['#project/P/files','','detail']);same(p.said,['! gone.md is not in Paper any more. It was moved, renamed or deleted.']);
p=await open('#file/X/a.md');same([p.url(),p.file(),p.view()],['','','home']);same(p.said,['! This file cannot be opened: its project is not here any more, or you have no access to it.']);
for(const bad of ['#file/P/','#file/P/%E0%A4%A']){p=await open(bad);same([p.url(),p.said],['#project/P/files',['! This address does not name a file.']])}
p=await open('#file');same([p.view(),p.url()],['home','']);p=await open('#file/P/constructor');assert.match(p.said[0],/not in Paper/);
p=await open('#projects');p.h.down=true;await p.go(NOTE);same(p.said,['! Could not reach the hub. Check your connection, then try again.']);same(p.view(),'projects');
// somewhere else while it is on its way: the late answer opens nothing
for(const x of [NOTE,F('Plan.canvas')]){p=await open('#projects');p.h.slow=60;p.env.location.hash=x;await wait(30);p.run("view('memories')");p.env.location.hash='#projects';await wait(400);same([p.file(),p.run('!!cvE'),p.view()],['',false,'projects'],x)}
// a canvas: opens to look at, Edit from there, More has Copy link, Back closes
p=await open(F('Plan.canvas'));let e=p.e;same([!!e,e.edit,p.view(),e.link.hidden],[true,false,'detail',false]);e.go.onclick();await wait();same([e.edit,p.url(),e.link.hidden],[true,F('Plan.canvas'),true]);
const item=p.$('cv-more-menu').children.find(b=>b.textContent==='Copy link');p.env.copied='';await item.onclick();await wait();same([p.env.copied,p.said.at(-1)],['https://hub.test/ai/'+F('Plan.canvas'),'The link is copied.']);
e.dialog.close();await wait();same([p.url(),p.run('!!cvE')],['#project/P/files',false]);
p=await open('#projects');await p.large('Plan.canvas');same(p.stack(),['#projects',F('Plan.canvas')]);await p.back();same([p.url(),p.run('!!cvE'),p.$('cv-dialog')?.open||false],['#projects',false,false]);await p.forward();same([p.url(),p.e.path,p.view()],[F('Plan.canvas'),'Plan.canvas','projects']);
// changed and not saved: neither Back nor an address closes it, and nothing of it is lost
await p.run('cvMode(cvE,true)');e=p.e;p.run('cvAddCard(cvE,{x:400,y:0})');p.$('cv-dialog').querySelector('.cv-write').value='New';p.run('cvWriteEnd(cvE)');const cards=()=>p.e.bd.doc.nodes.length,had=cards();assert.equal(had,2);await p.back();same([p.url(),p.e===e,cards(),p.view()],[F('Plan.canvas'),true,2,'projects']);await p.go(NOTE);same([p.url(),p.e===e,cards(),p.file()],[F('Plan.canvas'),true,2,'']);
await p.run('cvSave(cvE)');await wait();same([p.url(),p.e===e],[F('Plan.canvas'),true]);await p.go(NOTE);same([p.url(),p.run('!!cvE'),p.file()],[NOTE,false,'docs/note.md'],'saved: an address leaves it');
await p.go(F('Plan.canvas'));same([p.file(),p.e.path],['','Plan.canvas'],'and from a file to a canvas');
// a new one has an address from its first save; one that cannot be read asks, and leaves the project
p=await open('#projects');p.env.d_=p.run('cvEmpty()');await p.large('New.canvas',{fresh:p.env.d_});same([p.url(),p.e.fresh],['#projects',true]);p.run('cvAddCard(cvE,{x:0,y:0})');p.$('cv-dialog').querySelector('.cv-write').value='New';p.run('cvWriteEnd(cvE)');await p.run('cvSave(cvE)');await wait();same(p.url(),F('New.canvas'));
p=await open(F('broken.canvas'));assert.equal(p.asked[0].title,'Open it as text?');same([p.url(),p.run('!!cvE')],['#project/P/files',false]);
// a file opened from a card stays part of the canvas
p=await open(F('Plan.canvas'));await p.show('README.md');same([p.url(),p.$('file-dialog-link').hidden],[F('Plan.canvas'),true]);await p.shut();same([p.url(),p.e.path],[F('Plan.canvas'),'Plan.canvas']);
console.log('a link to one file: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
