// node portal_tests/find_test.js [<hub address> <json>] (hub_tests/find_files_cases.py runs it, alone and against its own local hub)
// Hub 1.300.0: files by name and Recently opened in the real Jump to, the filters and the memory of the hub's search with the real runSearch, and In the files with Replace in the real
// file explorer, on the stand-in page of canvas_page.js. Alone it answers for the hub itself, so that answers can be late, lost, refused or stale; with an address it asks that hub.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),wait=ms=>new Promise(r=>setTimeout(r,ms||30));
async function open(api,{store=new Map(),may=()=>true,narrow=false}={}){
  const calls=[],h={slow:{},fail:{},lost:{}};
  const p=page({may,store,api:async(op,a={})=>{
    a=JSON.parse(JSON.stringify(a));calls.push([op,a]);if(h.slow[op])await wait(h.slow[op]);if(h.fail[op])throw Error(h.fail[op]);
    if(h.lost[op]>0){h.lost[op]--;await api(op,a);const e=Error('Could not reach the hub.');e.unreachable=true;throw e}
    return api(op,a);
  }}),{env}=p;
  const N=Object.getPrototypeOf(p.el('i')),q0=N.querySelectorAll;p.doc.getElementById=p.$;env.Option=function(t,v){const o=p.el('option',t);o.value=v;return o};
  env.MutationObserver=class{constructor(f){this.f=f}observe(n){const was=n.replaceChildren;n.replaceChildren=(...x)=>{was.apply(n,x);setTimeout(this.f,0)}}};
  env.URLSearchParams=URLSearchParams;env.Intl=Intl;env.HTMLElement=N;env.matchMedia=()=>({matches:narrow});env.reveal=()=>{};env.skelRows=()=>[];env.emptyState=(i,t,x)=>p.el('p',t+' '+x,'empty');env.runBusy=null;
  env.prefGet=(k,f)=>store.has(k+'|me')?JSON.parse(store.get(k+'|me')):f;env.prefSet=(k,v)=>{store.set(k+'|me',JSON.stringify(v))};env.portalWhoData={hub_account:true};env.anim=()=>{};
  const kept={};env.bfAccount=async c=>{if(c)Object.assign(kept,c);return kept};env.kept=kept;const notes=[];env.notice=(t,bad,o)=>{p.said.push((bad?'! ':'')+t);notes.push(o)};
  // the page's own markup for what these scripts use
  const make=(t,id,cls)=>{const n=p.el(t,undefined,cls);n.id=id;return n},bar=p.el('div',undefined,'toolbar'),row=p.el('div',undefined,'search-row'),kind=make('select','search-kind'),old=make('input','search-history');
  old.type='checkbox';old.checked=false;kind.value='search_everything';const oldRow=make('label','search-history-row');oldRow.append(old);row.append(make('input','search'),kind,make('button','search-button'));bar.append(row,oldRow);
  const files=p.el('div',undefined,'panel'),split=p.el('div',undefined,'files-split'),pane=make('div','pane-files');files.append(p.el('div',undefined,'panel-heading'));split.append(make('div','files'));files.append(split);pane.append(files);
  const dlg=make('dialog','file-dialog');dlg.append(make('div','file-dialog-body'));p.doc.body.append(bar,make('div','search-results'),make('button','projects-tab'),pane,make('div','file-pane-body'),make('b','file-pane-name'),make('b','file-pane-meta'),dlg,make('button','trim'));
  p.run(`var opens=[],detailPane='files',SETTINGS_TABS=[['general','General']],viewTabSets={},settingsTabs=null,tabBars=[],scrollY=0,narrowNow=${narrow};var refresh=async()=>{},showArchived=false;
    var view=n=>{currentView=n};var showPane=n=>{detailPane=n};function narrowFiles(){return narrowNow}var reveal=()=>{};function scrollTo(){}
    async function selectFile(path){opens.push(['pane',path]);const r=await api('read_file',{project_id:current.id,path});const b=$(narrowNow?'file-dialog-body':'file-pane-body');b.replaceChildren(el('pre',r.text));wwText(b,{project_id:current.id,path,revision:current.revision},r.text,[])}
    openFileDialog=async f=>{opens.push(['dialog',f.path]);const r=await api('read_file',{project_id:f.project_id,path:f.path});$('file-dialog').showModal();$('file-dialog-body').replaceChildren(el('pre',r.text));wwText($('file-dialog-body'),f,r.text,[])};
    openProject=async id=>{const same=current&&current.id===id,g=await api('get_project',{project_id:id});currentView='detail';current={id,name:g.name,revision:g.revision,selected_revision:g.revision,manifest:g.manifest};if(!same)opens.push(['project',id]);explorerProjectRender()};
    async function projectReload(id){if(current&&current.id===id&&currentView==='detail')await openProject(id)}function renderPreview(){}function helpOpen(){}`);
  const cut=(f,a,b)=>{const s=read(f);return s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)))};
  p.run(cut('js/files.js','function searchWords(','function previewInfo('));p.run('markWords=(n,w)=>{marked.push(w.join("|"));return null};var marked=[]');
  p.run(cut('js/who-wrote.js','const WW_LINES_MAX','async function wwShow(')+cut('js/who-wrote.js','function wwMove(','function wwWhere('));p.run("wwLines=(f,t)=>({all:t.replace(/\\n$/,'').split('\\n').map((x,i)=>{const n=el('span',x,'ww-line');n.dataset.line=String(i+1);return n})})");
  p.run(read('js/search-all.js'));p.run(cut('js/projects.js','let searchSeq=0','/* ---- Keyboard shortcuts'));p.run(read('js/file-explorer.js'));
  p.run(cut('js/route.js','function routePlace(','function routeOver('));p.run(cut('js/file-editor.js','function edWarned(','/** What check_interference'));
  for(const f of ['js/find-names.js','js/search-narrow.js','js/find-replace.js'])p.run(read(f));p.run(read('js/word-match.js')+read('ui/command-palette.js'));
  p.run("var written=[];function routeWrite(){location.hash=fdHash()||'#'+currentView;written.push(location.hash)}");
  const $=p.$,U=env.AIHubUI;
  const jump=async(q,ms)=>{const d=$('cmdk');if(d&&d.open)d.close();U.openCommandPalette();const i=$('cmdk').querySelector('.cmdk-input');if(q){i.value=q;i.oninput()}await wait(ms??140);return lines()};
  const lines=()=>{const out=[];let g='';for(const n of $('cmdk').querySelector('.cmdk-list').children){if(n.className.includes('cmdk-group'))g=n.textContent;else if(n.className.includes('cmdk-item'))out.push([g,n.children[0].textContent,n.children[1].textContent])}return out};
  const enter=async()=>{$('cmdk').querySelector('.cmdk-input').onkeydown({key:'Enter',preventDefault(){}});await wait(60)};
  const type=async(n,v,ms)=>{n.focus();n.value=v;if(n.oninput)n.oninput();n.dispatch(p.ev('input',{oninput:0}));await wait(ms||450)};
  return Object.assign(p,{h,calls,notes,jump,lines,enter,type,opens:()=>JSON.parse(p.run('JSON.stringify(opens)')),got:op=>calls.filter(c=>c[0]===op).map(c=>c[1]),click:async(n,ms)=>{assert(n&&!n.hidden,'there to press');n.focus();n.click();await wait(ms)},
    F:()=>$('pane-files').querySelector('.fx'),find:s=>$('pane-files').querySelector(s),all:s=>$('pane-files').querySelectorAll(s),text:s=>$('pane-files').querySelector(s).textContent});
}
/* A small hub: one project with files, and the operations these scripts ask. */
function hub(files,more={}){
  const h={rev:3,files:{...files},saves:[],proposed:[],events:new Map()};
  const place=(text,q)=>{const out=[];let n=0;text.split('\n').forEach((l,i)=>{const parts=l.split(q);if(parts.length<2)return;const p=[];parts.forEach((x,j)=>{if(j)p.push(q);p.push(x)});out.push({line:i+1,n,parts:p,hub:l.includes('HUB')});n+=parts.length-1});return [out,n]};
  const ops={
    get_project:()=>({id:'P',name:'Paper',revision:h.rev,manifest:Object.fromEntries(Object.keys(h.files).map(k=>[k,'h']))}),file_sizes:()=>({sizes:{}}),read_file:a=>({text:h.files[a.path]}),
    file_names:a=>({files:Object.keys(h.files).filter(f=>f.includes(a.query)).map(f=>({project:'P',name:'Paper',path:f,revision:h.rev,loose:false}))}),
    recent_check:a=>({items:a.items.map((x,i)=>({i,label:x.kind==='project'?'Paper':x.kind==='file'?x.path:'Named by the hub',project:'P',project_name:'Paper',gone:x.kind==='file'&&!h.files[x.path]})).filter(x=>!x.gone)}),
    text_find(a){const out=[];let places=0;for(const f of Object.keys(h.files).sort()){const [lines,n]=place(h.files[f],a.text);if(n){places+=n;out.push({path:f,places:n,locked:f.includes('held')?'Laptop':'',lines})}}return {revision:h.rev,latest:h.rev,files:out,places,looked:4,of:4,skipped:{binary:1,private:0,large:0},skipped_names:{binary:['x.png'],private:[],large:[]},full:h.full||''}},
    text_replace_plan(a){if(a.revision!==h.rev)throw Error('The project moved on: it is at revision '+h.rev+' now');let places=0;const edits=[],back=[];for(const [f,ns] of Object.entries(a.picks)){let n=0;const old=h.files[f],now=old.split(a.text).map((x,i,l)=>i<l.length-1?x+((ns===null||ns.includes(n++))?(places++,a.new_text):a.text):x).join('');edits.push({path:f,content:now});back.push({path:f,content:old})}return {base_revision:h.rev,places,files:edits.length,edits,back,left:h.left||[]}},
    check_interference:()=>h.ci||{verdict:'clear',reasons:[]},propose_change(a){h.proposed.push(a);return {id:'x'}},
    patch_files(a){if(a.dry_run)return {dry_run:true};if(h.events.has(a.event_id))return {revision:h.events.get(a.event_id),duplicate:true};if(!a.merge&&a.base_revision!==h.rev)throw Error('Conflict: server revision is '+h.rev+'; read the files again at that revision and redo the edits');for(const e of a.edits)h.files[e.path]=e.content;h.events.set(a.event_id,++h.rev);h.saves.push(a);return {revision:h.rev}},
    search_everything:a=>({ranked:[],groups:{},counts:{}}),search_narrow:a=>({ranked:[{kind:'files',score:1,hit:{project:'P',name:'Paper',path:'a.py',revision:h.rev,line:2,snippet:'port = 80'}}],counts:{files:1},files:{looked:3,of:9,full:'time'},files_most:200}),search_files:()=>[],search_similar:()=>({hits:[]}),...more};
  return Object.assign(async(op,a)=>{if(!ops[op])throw Error('Unknown operation: '+op);return ops[op](a||{})},{h});
}
const FILES={'a.py':'# app\nport = 80\nprint(port)\n','docs/b.md':'port and port\nHUB port\n','held.md':'port\n'};
async function live(url,at){
  const api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
  const p=await open(api),slow=400;p.env.projects=await api('list_projects');
  let l=await p.jump('setup',slow);const at_=l.findIndex(x=>x[0]==='Files'&&x[1]==='setup.md'&&x[2].includes('Shop '+at.tag));assert(at_>=0,JSON.stringify(l.slice(0,5)));
  await p.run(`openProject('${at.project}')`);await wait(slow);l=await p.jump('app.py:2',slow);same(l[0].slice(0,2),['Files','app.py:2']);await p.enter();await wait(slow);same(p.opens().at(-1),['dialog','src/app.py']);assert.match(p.$('file-dialog-body').textContent,/^Line 2 of 2/);p.$('file-dialog').close();
  const f=p.find('.fx-tools input');await p.type(f,'8080');await p.click(p.$('fd-in-files'),slow);assert.match(p.text('.fd-said'),/4 places in 3 files\. Not looked at: 1 file that is no text/);assert.match(p.text('.fd-list'),/held\.md1 place · locked by holder/);
  p.run("edAccess=async id=>api('file_edit_access',{project_id:id})");
  await p.click(p.$('fd-replace'));await p.type(p.$('fd-with'),'9090',150);same(p.$('fd-go').textContent,'Replace 3 places in 2 files');
  const second=p.all('.fd-ticks input').filter(x=>/^Place 2 of 2/.test(x.attrs['aria-label']))[0];second.click();await wait();same(p.$('fd-go').textContent,'Replace 2 places in 2 files');
  p.find('.fd-with').onsubmit({preventDefault(){}});await wait(1500);assert.match(p.text('.fd-done'),/Replaced 2 places in 2 files, revision 2\./,p.said.join(' / ')+p.text('.fd-said'));
  same((await api('read_file',{project_id:at.project,path:'docs/setup.md'})).text.split('\n')[2],'Open port 9090, then port 8080 again.');
  await p.notes.findLast(o=>o&&o.action).action.run();await wait(slow);assert.match((await api('read_file',{project_id:at.project,path:'src/app.py'})).text,/^port = 8080/);
  await p.click(p.$('fd-replace'));await p.type(p.$('fd-with'),'9090',150);p.find('.fd-with').onsubmit({preventDefault(){}});await wait(1500);same((await api('read_file',{project_id:at.project,path:'held.md'})).text,'port 8080\n');
  await p.type(p.$('search'),'port = 9090',900);await p.click(p.$('fd-more'));await p.click(p.$('fd-exact'),900);assert.match(p.$('search-results').textContent,/src\/app\.py · File · Shop .* line 1/);same(p.said.filter(x=>x[0]==='!'),[]);
  console.log('find, live: ok');process.exit(0);
}
(async()=>{
if(process.argv[2])return await live(process.argv[2],JSON.parse(process.argv[3]));
/* ---- Jump to ---- */
let api=hub(FILES),p=await open(api);p.env.projects=[{id:'P',name:'Paper',revision:3},{id:'Q',name:'Quarry',revision:1}];
same((await p.jump('')).map(x=>x[0]).includes('Recently opened'),false,'nobody opened anything: nothing new');
let l=await p.jump('b.m');same(l[0],['Files','b.md','docs · Paper']);await p.enter();same(p.opens(),[['dialog','docs/b.md']]);p.$('file-dialog').close();
l=await p.jump('a.py:2');same(l[0].slice(0,2),['Files','a.py:2']);await p.enter();assert.match(p.$('file-dialog-body').textContent,/^Line 2 of 3\./);same(p.$('file-dialog-body').querySelector('.ww-on').textContent,'port = 80');p.$('file-dialog').close();
l=await p.jump('quarry');same(l[0].slice(0,2),['Projects','Quarry'],'a name that matches well stays first');same(p.got('file_names').at(-1),{query:'quarry',project_id:'',limit:8});
p.h.slow.file_names=300;l=await p.jump('held');same(l.filter(x=>x[0]==='Files'),[],'while the hub thinks: nothing yet');const input=p.$('cmdk').querySelector('.cmdk-input');input.value='heldx';input.oninput();await wait(450);same(p.lines().filter(x=>x[0]==='Files'),[],'a late answer to other letters is not shown');p.h.slow={};
p.h.fail.file_names='No';same(await p.jump('zzz.md'),[]);p.h.fail={};same(p.said,[]);
// what was opened last: written from the address, not under nobody's name, checked by the hub, cleared with Undo
for(const x of ['#project/Q/files','#file/P/a.py','#board/task/bt_1','#talk/tk_1','#talk','#settings/data','#projects','#file/P/docs%2Fb.md','#file/P/gone.md'])p.run('fdSeenHash')(x);
p.env.location.hash='#project/Q';p.h.slow.recent_check=80;l=await p.jump('',10);same(l.slice(0,4).map(x=>x.slice(0,2)),[['Recently opened','gone.md'],['Recently opened','b.md'],['Recently opened','a.py'],['Recently opened','Clear this list']]);
await wait(140);p.h.slow={};l=p.lines();assert(!l.some(x=>x[1]==='gone.md'),'gone');same(l.filter(x=>x[0]==='Recently opened').map(x=>x[1]+' '+x[2]),['b.md File · Paper','Named by the hub Conversation · Paper','Named by the hub Task · Paper','a.py File · Paper','Clear this list ']);
p.env.location.hash='#home';l=await p.jump('');assert(l.some(x=>x[0]==='Recently opened'&&x[1]==='Paper'),'from somewhere else the project is there too, by the name the hub gives');
p.run("fileLinkOpen=()=>({id:'P',path:'docs/b.md'})");p.run('fdSeenHash')('#file/P/docs%2Fb.md/~setup');p.run('fileLinkOpen=undefined');same(p.run("fdOpened()[0]").p,'docs/b.md','the file, without the heading its address names');
const clear=p.$('cmdk').querySelectorAll('.cmdk-item').find(n=>n.textContent.startsWith('Clear this list'));clear.onclick();same((await p.jump(''))[0][0],'Go to');p.notes.at(-1).action.run();same((await p.jump(''))[0][0],'Recently opened');p.$('cmdk').close();
{const q=await open(hub(FILES),{store:new Map()});q.env.portalWhoData=null;q.run('fdSeenHash')('#file/P/a.py');same(q.store.size,0);q.env.portalWhoData={hub_account:true};await wait(600);same(q.store.size,1)}
/* ---- the hub's search ---- */
api=hub(FILES);const kept=new Map();p=await open(api,{store:kept});p.env.projects=[{id:'P',name:'Paper',revision:3}];p.run("view('projects')");await wait();
const s=p.$('search');assert(p.$('fd-bar').hidden,'nothing typed: nothing more on the page');
await p.type(s,'retry');same([p.$('fd-bar').hidden,p.$('fd-picks').hidden,p.env.location.hash],[false,true,'#projects/find/'+encodeURIComponent('q=retry')]);same([p.got('search_everything').length,p.got('search_narrow').length],[1,0],'no filter: the search it always was');
await p.click(p.$('fd-more'));await p.click(p.$('fd-exact'),80);const pick=async(k,v)=>{const n=p.$('fd-pick-'+k);n.value=v;await n.onchange();await wait(60)};await pick('project','P');await pick('kind','code');await pick('days','7');
let a=p.got('search_narrow').at(-1);same([a.query,a.project_id,a.exact,a.days,a.exts.slice(0,3)],['retry','P',true,7,['js','mjs','cjs']]);assert.match(p.$('search-results').textContent,/1 match, best first · Looked through 3 files, then time was up/);assert.match(p.$('search-results').textContent,/a\.py · File · Paper · revision 3 · line 2/);
await p.click(p.$('search-results').querySelectorAll('button').find(b=>b.className.includes('hit')),80);same(p.opens().at(-1),['dialog','a.py']);p.$('file-dialog').close();
p.answers.push('Retry code');await p.click(p.$('fd-keep'),60);assert.match(p.said.at(-1),/"Retry code" is kept with your account/);same(p.$('fd-keep').textContent,'Forget this search');const hash=p.env.location.hash;
await p.type(s,'other');await p.type(s,'other words');p.$('search-button').click();await wait(60);p.$('fd-exact').click();await wait(60);
// a reload and Back: the same words, the same filters
let r=await open(api,{store:kept});r.env.projects=[{id:'P',name:'Paper'}];r.env.kept[ 'aihub.search.kept']=p.env.kept['aihub.search.kept'];assert.equal(r.run('fdGo')(decodeURIComponent(hash.split('/')[2])),true);await wait(120);same([r.$('search').value,r.$('fd-pick-project').value,r.$('fd-pick-kind').value,r.$('fd-picks').hidden,r.env.location.hash],['retry','P','code',false,hash]);
same(r.got('search_narrow').at(-1).exact,true);assert.equal(r.run('fdGo')(''),true);await wait(80);same([r.$('search').value,r.$('search-results').children.length,r.env.location.hash,r.run('fdGo')('')],['',0,'#projects',false]);
for(const bad of ['q=x&days=99&kind=zz&exact=0&in=%00','%%%','q='+'y'.repeat(999)])r.run('fdGo')(bad);await wait(60);same(r.run('JSON.stringify(fdFilter)'),'{}');assert(r.$('search').value.length<=200);r.run('fdGo')('');
// earlier and kept ones under the empty box
r.$('search').focus();r.$('search').dispatch(r.ev('focus',{bubbles:false}));await wait();const past=()=>r.$('fd-past').querySelectorAll('button').map(b=>b.textContent);same(r.$('fd-past').hidden,false);assert(past().includes('Retry code')&&past().includes('Clear')&&past().some(x=>/^other words · /.test(x)),past().join('|'));assert(!past().includes('other'),'the start of the same words is one search');
await r.click(r.$('fd-past').querySelectorAll('button').find(b=>b.textContent==='Retry code'),120);same([r.$('search').value,r.$('fd-past').hidden],['retry',true]);r.$('fd-keep').click();await wait(60);same(r.env.kept['aihub.search.kept'],'[]');await r.notes.at(-1).action.run();assert.match(r.env.kept['aihub.search.kept'],/Retry code/);
r.h.fail.search_narrow='Type at least two letters to search';await r.type(r.$('search'),'zz');assert.match(r.$('search-results').textContent,/Cannot search for that yet/);same(r.said.filter(x=>x[0]==='!'),[]);
{const n=await open(hub(FILES),{may:op=>op!=='search_narrow'});n.run("view('projects')");await n.type(n.$('search'),'retry');same(n.$('fd-more').hidden,true)}
/* ---- in the files, and replace ---- */
api=hub(FILES);p=await open(api);await p.run("openProject('P')");await wait();let f=p.find('.fx-tools input');same([p.find('.fd-offer').hidden,p.find('.fd-panel').hidden],[true,true],'nothing typed: Files as it was');
await p.type(f,'port',160);same(p.find('.fd-offer').hidden,false);assert.match(p.text('.fd-offer'),/In the files.*“port” inside the files\./);
await p.click(p.$('fd-in-files'),60);assert(p.F().classList.contains('fd-open'));assert.match(p.text('.fd-said'),/^6 places in 3 files\. Not looked at: 1 file that is no text\.$/);same(p.$('fd-with-row').hidden,true);
const line=n=>p.all('.fd-line')[n];await line(0).click();await wait(60);same(p.opens().at(-1),['pane','a.py']);assert.match(p.$('file-pane-body').textContent,/^Line 2 of 3/);same(p.run('marked.at(-1)'),'port');
// two lines one after the other, and the first answer comes last: the second line stays
{p.run("var late=0,select0=selectFile;selectFile=async(f,b)=>{if(late)return new Promise(y=>setTimeout(y,late));return select0(f,b)}");p.env.late=80;line(0).click();p.env.late=0;line(1).click();await wait(160);assert.match(p.$('file-pane-body').textContent,/^Line 3 of 3/,'not the line of the other press');p.run('selectFile=select0')}
{const b=p.$('file-pane-body');same(p.run('fdLine')(b,{id:'P',path:'other.md'},1),false,'the box shows another file by now');p.env.big_='x\n'.repeat(25000);p.run("wwText($('file-pane-body'),{project_id:'P',path:'big.txt',revision:3},big_,[])");
same(p.run('fdLine')(b,{id:'P',path:'big.txt'},24000),true);assert.match(b.textContent,/^Line 24,000 of 25,000\. Shown: 22,000 to 25,000\./);same(b.querySelector('.ww-on').dataset.line,'24000');same(b._ww.lines.length,3001,'Edit goes on from these lines')}
await p.click(p.$('fd-replace'));same(p.$('fd-go').textContent,'Take out 4 places in 2 files');await p.type(p.$('fd-with'),'PORT',150);same(p.$('fd-go').textContent,'Replace 4 places in 2 files');
same(p.all('.fd-now').filter(n=>!n.hidden).map(n=>n.textContent),['Then: PORT = 80','Then: print(PORT)','Then: PORT and PORT']);assert.match(p.text('.fd-list'),/The hub writes this part itself/);assert.match(p.text('.fd-list'),/locked by Laptop/);
const tick=label=>p.all('input').find(n=>n.attrs['aria-label']===label);const struck=()=>p.all('.fd-was').flatMap(w=>w.children).map(m=>!m.classList.contains('fd-stays')),before=struck();tick('Place 2 of 2 in line 1 of docs/b.md').click();await wait();assert.equal(before.filter(Boolean).length-struck().filter(Boolean).length,1,'a place without its tick is not struck through (hub 1.307.0)');assert(before.includes(false),'nor one that is locked');same(p.all('.fd-now').at(-1).textContent,'Then: PORT and port');tick('All places in a.py').click();await wait();same(p.$('fd-go').textContent,'Replace 1 place in 1 file');same(tick('Line 2 of a.py').checked,false);tick('All places').click();await wait();same(p.$('fd-go').textContent,'Replace 4 places in 2 files');
tick('Place 2 of 2 in line 1 of docs/b.md').click();const send=async ms=>{const b=p.find('.fd-with');b.onsubmit({preventDefault(){}});await wait(ms||150)};
// somebody saved: nothing is, and one press looks again
api.h.rev++;await send();same(api.h.saves.length,0);assert.match(p.text('.fd-said'),/Nothing is saved: somebody saved this project meanwhile/);await p.click(p.find('.fd-done button'),100);same(p.find('.fd-done').hidden,true);
// two presses at once, and a lost answer: one save
await p.type(p.$('fd-with'),'PORT',150);tick('Place 2 of 2 in line 1 of docs/b.md').click();await wait();p.h.slow.text_replace_plan=60;p.h.lost.patch_files=0;const was=p.got('patch_files').length;p.find('.fd-with').onsubmit({preventDefault(){}});p.find('.fd-with').onsubmit({preventDefault(){}});await wait(90);p.h.lost.patch_files=1;await wait(1900);p.h.slow={};
same(api.h.saves.length,1,p.said.join('/')+p.text('.fd-said'));same([api.h.files['docs/b.md'],api.h.files['held.md'],api.h.files['a.py']],['PORT and port\nHUB port\n','port\n','# app\nPORT = 80\nprint(PORT)\n']);same([api.h.saves[0].merge,api.h.saves[0].device,api.h.saves[0].summary],[false,'Portal','Replace "port" with "PORT" in 2 files']);
assert.match(p.text('.fd-done'),/Replaced 3 places in 2 files, revision 5\.Undo/);same(p.run('current.revision'),5);assert.match(p.text('.fd-said'),/^3 places in 2 files/,'looked again at the new revision');
const u=p.notes.findLast(o=>o&&o.action).action.run;await Promise.all([u(),u()]);await wait(60);same(api.h.saves.length,2,'one Undo');same(api.h.files,FILES);same(api.h.saves[1].merge,true);
// taking text out asks first; somebody at work asks first; where changes wait it is sent for review
await p.click(p.$('fd-replace'));p.answers.push(false);await send();same([api.h.saves.length,p.asked.at(-1).title],[2,'Take this text out?']);await p.type(p.$('fd-with'),'X',150);api.h.ci={verdict:'conflict',reasons:['Codex is changing a.py']};p.answers.push(false);await send();same([api.h.saves.length,p.text('.fd-said')],[2,'Nothing is saved.']);api.h.ci=null;
p.env.access.review='propose';p.run('fdIn.may=null;fdLook()');await wait(80);same(p.$('fd-go').textContent,'Send 4 places for review');await send();same([api.h.proposed.length,api.h.saves.length],[1,2]);assert.match(p.text('.fd-done'),/Sent for review: 4 places in 2 files/);p.env.access.review='save';
// refused: the words of the hub, and what was typed stays
await p.click(p.$('fd-replace'));await p.type(p.$('fd-with'),'keep me',150);p.h.fail.patch_files='A possible secret';await send();same([p.text('.fd-said'),p.$('fd-with').value],['Not saved. A possible secret','keep me']);p.h.fail={};
p.h.lost.patch_files=9;await send(1800);assert.match(p.text('.fd-said'),/this may be saved or not/);p.h.lost.patch_files=0;await p.click(p.find('.fd-done button'),80);api.h.files={...FILES};
// too many, an older revision, no right to save: no Replace
api.h.full='many';p.run('fdLook()');await wait(60);same(p.$('fd-replace').hidden,true);assert.match(p.text('.fd-said'),/Too many places to list/);api.h.full='';p.env.access.may_edit=false;p.run('fdIn.may=null;fdLook()');await wait(60);same(p.$('fd-replace').hidden,true);p.env.access.may_edit=true;
await p.type(f,'nowhere',500);assert.match(p.text('.fd-said'),/Nothing has exactly this text/);await p.click(p.$('fd-back'));same([p.find('.fd-panel').hidden,p.F().classList.contains('fd-open')],[true,false]);await p.type(f,'port',160);f.dispatch(p.ev('keydown',{key:'Enter'}));await wait(60);same(p.find('.fd-panel').hidden,false,'Enter looks in the files');
p.find('.fx-crumbs').parentNode.parentNode;p.run("fxp.go('docs/')");await wait(60);same(p.find('.fd-panel').hidden,true,'another folder: its names');await p.type(f,'port',160);await p.click(p.$('fd-in-files'),60);same(p.got('text_find').at(-1).folder,'docs/');
await p.run("openProject('Z')");await wait(40);same(p.find('.fd-panel').hidden,true,'another project closes it');
{const n=await open(hub(FILES),{narrow:true});await n.run("openProject('P')");await wait();await n.type(n.find('.fx-tools input'),'port',160);await n.click(n.$('fd-in-files'),60);n.all('.fd-line')[1].click();await wait(60);assert.match(n.$('file-dialog-body').textContent,/^Line 3 of 3/)}
console.log('find: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
