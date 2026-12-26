// node portal_tests/copy_link_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.223.0 (static/js/copy.js, static/js/view-link.js, static/js/route.js): one way to copy, with a fallback; marked elements get a
// Copy button once, a block in its corner, and "Copied" is said; a masked value, a password box and the show-once key boxes never get
// one; the link to this page is the address route.js keeps, drawn as a QR code by the hub's own encoder; an open board task is part of
// the address and leaves it when its pop-up closes.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {page,STATIC}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};

let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
/* ---- copy.js, alone (it needs no other portal script) ---- */
const p=page();
p.env.copyNoStart=true;
const clip=[];p.env.navigator.clipboard={writeText:async t=>{clip.push(t)}};
p.env.el=undefined;p.env.$=undefined;   // nothing of the portal's
p.load('js/copy.js');
const run=p.run;
// querySelectorAll('[data-copy]') and the known selectors, on the stand-in page
const marked=()=>p.walk(p.body).filter(n=>n.dataset&&n.dataset.copy!==undefined&&n.tag!=='#text');
p.document.querySelectorAll=sel=>sel==='[data-copy]'?marked():sel==='#project-id'?[p.nodes['project-id']].filter(Boolean):sel==='#add-computer pre'?p.walk(p.body).filter(n=>n.tag==='pre'&&n.known):[];
// (isConnected is not part of the stand-in: an element counts as gone once it is detached)
const live=n=>{let c=n;while(c){if(c===p.html)return true;c=c.parentNode}return false};
const mk=(tag,text,id)=>{const n=p.make(tag);n.textContent=text||'';if(id)n.id=id;Object.defineProperty(n,'isConnected',{get:()=>live(n)});return n};
// 1. copyText: the clipboard when there is one; the old copy command when it refuses; false when both fail; nothing for nothing.
assert.equal(await run("copyText('abc')"),true);assert.deepEqual(clip,['abc']);
assert.equal(await run("copyText('')"),false);
p.env.navigator.clipboard.writeText=async()=>{throw Error('denied')};
let cmd=0,made=null;p.document.execCommand=c=>{cmd++;made=p.body.children.find(n=>n.tag==='textarea');return c==='copy'};
assert.equal(await run("copyText('by the old way')"),true);assert.equal(cmd,1);assert.equal(made.value,'by the old way');assert(made.removed,'the hidden box is taken away again');
p.document.execCommand=()=>false;assert.equal(await run("copyText('x')"),false);
delete p.env.navigator.clipboard;p.document.execCommand=()=>true;assert.equal(await run("copyText('no clipboard at all')"),true);
p.env.navigator.clipboard={writeText:async t=>{clip.push(t)}};clip.length=0;
// 2. A marked word gets its button after it; a marked block is wrapped and gets it in the corner; each once.
const line=mk('p'),id=mk('code','p_4f9a'),cmdBlock=mk('pre','python aihub.py setup');
id.dataset.copy='';id.dataset.copyLabel='project id';cmdBlock.dataset.copy='';cmdBlock.dataset.copyLabel='command';
line.append(id);p.body.append(line,cmdBlock);
assert.equal(run('copyDecorate(document)'),2);assert.equal(run('copyDecorate(document)'),0,'once');
const btn=line.children[1];assert.equal(btn.tag,'button');assert.equal(btn.textContent,'Copy');assert.equal(btn.getAttribute('aria-label'),'Copy project id');assert.equal(btn.type,'button');
const wrap=cmdBlock.parentNode;assert.equal(wrap.className,'copy-block');assert.deepEqual(wrap.children.map(c=>c.tag),['pre','button']);
assert.equal(p.body.children.filter(n=>n.className==='copy-said sr-only').length,1,'one status line, there before it is needed');
// 3. Pressing it copies what is shown, says Copied (on the button and to a screen reader) and goes back to Copy.
const press=async b=>{p.fire(b,'click');await settle()};
await press(btn);assert.deepEqual(clip,['p_4f9a']);assert.equal(btn.textContent,'Copied');assert(btn.classList.contains('is-copied'));
await p.advance(40);assert.equal(p.body.children.find(n=>n.className==='copy-said sr-only').textContent,'Copied project id.');
await p.advance(1800);assert.equal(btn.textContent,'Copy');assert(!btn.classList.contains('is-copied'));
await press(wrap.children[1]);assert.equal(clip[1],'python aihub.py setup');
id.textContent='p_new';await press(btn);assert.equal(clip[2],'p_new','what is shown now, not what was shown when the button was made');
// a refusal says so
p.env.navigator.clipboard.writeText=async()=>{throw Error('denied')};p.document.execCommand=()=>false;
await press(btn);assert.equal(btn.textContent,'Not copied');await p.advance(40);
assert.equal(p.body.children.find(n=>n.className==='copy-said sr-only').textContent,'Could not copy. Select the text and copy it yourself.');
p.env.navigator.clipboard.writeText=async t=>{clip.push(t)};
// 4. Other text than what is shown, and the box's value for a field.
const badge=mk('span','Revision 12 · latest');badge.dataset.copy='';badge.dataset.copyText='12';p.body.append(badge);
const field=mk('input');field.tagName='INPUT';field.value='https://hub.example/ai/mcp';field.dataset.copy='';p.body.append(field);
run('copyDecorate(document)');clip.length=0;
await press(p.body.children[p.body.children.indexOf(badge)+1]);await press(p.body.children[p.body.children.indexOf(field)+1]);
assert.deepEqual(clip,['12','https://hub.example/ai/mcp']);
// 5. Never a secret that is not shown in full, never the show-once boxes, never a password box.
const never=[];
for(const [tag,text,setup] of [['code','sk-ab…yz'],['code','aihub_••••••••3f'],['code','ghp_***************'],['code','4f9a...77de'],
  ['pre','new-key-value',n=>n.classList.add('admins-code')],['code','recovery',n=>{const w=mk('div');w.className='key-hygiene-shown';p.body.append(w);w.append(n)}],
  ['input','hunter2',n=>{n.tagName='INPUT';n.type='password';n.value='hunter2'}]]){
  const n=mk(tag,text);n.dataset.copy='';if(setup)setup(n);if(!n.parentNode)p.body.append(n);never.push(n)}
assert.equal(run('copyDecorate(document)'),0);
for(const n of never){p.env.n=n;assert.equal(run('copyAllowed(n)'),false,n.textContent||n.value);assert.notEqual((n.nextSibling||{}).tag,'button')}
// a button made by hand for such an element copies nothing either
p.env.n=never[0];clip.length=0;const forced=run("copyButton(n,'key')");p.body.append(forced);await press(forced);assert.deepEqual(clip,[]);assert.equal(forced.textContent,'Not copied');
// an empty show-once box gets none either, and a masked value gets its button only once it is shown in full
const emptyKey=mk('pre','');emptyKey.classList.add('admins-code');emptyKey.dataset.copy='';p.body.append(emptyKey);assert.equal(run('copyDecorate(document)'),0);assert.equal(emptyKey.dataset.copyDone,'never');
never[0].textContent='sk-shown-in-full-now';assert.equal(run('copyDecorate(document)'),1,'the whole value is on the page now');
const later=mk('code','');later.dataset.copy='';p.body.append(later);assert.equal(run('copyDecorate(document)'),1);
// 6. When the element goes, so does its button.
const gone=mk('code','temp');gone.dataset.copy='';const holder=mk('p');holder.append(gone);p.body.append(holder);run('copyDecorate(document)');
assert.equal(holder.children.length,2);gone.remove();run('copyDecorate(document)');assert.equal(holder.children.length,0);
// 7. The portal's own places are marked without their scripts changing.
const pid=mk('code','p_known','project-id'),setup=mk('pre','python aihub.py list');setup.known=true;
p.body.append(pid,setup);
assert.equal(run('copyKnown(document)'),2);assert.equal(run('copyKnown(document)'),0);
assert.equal(pid.dataset.copyLabel,'project id');assert.equal(setup.dataset.copyLabel,'commands');
run('copyDecorate(document)');clip.length=0;
await press(p.body.children[p.body.children.indexOf(pid)+1]);assert.deepEqual(clip,['p_known']);
// every known place still exists in the portal's own files
const all=['index.html','js/detail.js','js/admin-api.js','js/scim.js','js/sso.js','js/integrations.js','js/trackers.js','js/flight-recorder.js','js/compliance.js','js/provenance.js','js/git-link.js','js/status.js'].map(f=>fs.readFileSync(path.join(STATIC,f),'utf8')).join('\n');
for(const idName of ['project-id','connector-url','add-computer','pane-handoff','status-warnings','admin-api-body','scim-panel','sso-callback','trackers-body','flight-body','compliance-shown','provenance-body','git-sign-public'])
  assert(all.includes(`id="${idName}"`)||all.includes(`id='${idName}'`),'#'+idName+' is still on the page');
assert(all.includes("'integrations-app'"),'.integrations-app is still made');
const known=JSON.parse(run('JSON.stringify(COPY_KNOWN.map(k=>k[0]))'));
assert(!known.some(s=>/admins-code|key-hygiene|token-value|recovery/.test(s)),'no known place is a key or a code');

/* ---- route.js: an open board task in the address ---- */
const src=fs.readFileSync(path.join(STATIC,'js/route.js'),'utf8');
const ctx=vm.createContext({console,setTimeout,Promise,encodeURIComponent,decodeURIComponent});
vm.runInContext(`var window=globalThis,calls=[],listeners={},notices=[],els={};
var location={pathname:'/ai/',search:'',hash:''};
var history={state:null,replaceState(s,t,u){const i=u.indexOf('#');location.hash=i<0?'':u.slice(i)}};
function addEventListener(type,fn){listeners[type]=fn}
function $(id){return els[id]||null}
els['board-tab']={hidden:false};
var currentView='home',current=null,detailPane='overview',tabBars=[],SETTINGS_TABS=[['general','General']],settingsTabs=null;
function bar(keys){const t={current:keys[0],buttons:keys.map(k=>({dataset:{tab:k},hidden:false})),select(k){t.current=k}};tabBars.push(t);return t}
var viewTabSets={board:bar(['board','completed'])};
function view(name){currentView=name;calls.push('view '+name)}
function openProject(){return Promise.resolve()}function showPane(){}
function notice(t){notices.push(t)}
var dlg={open:false,handlers:{},addEventListener(t,fn){this.handlers[t]=fn},close(){this.open=false;this.handlers.close&&this.handlers.close()}};
function boardOpen(id){calls.push('task '+id);if(id==='gone')return Promise.reject(new Error('No such task'));els['board-task-dialog']=dlg;dlg.open=true;return Promise.resolve()}`,ctx);
vm.runInContext(src,ctx);
const g=k=>vm.runInContext(k,ctx);
await g('routeStart()');
g("view('board')");assert.equal(g('location.hash'),'#board');
await g("boardOpen('t42')");await settle();
assert.equal(g('location.hash'),'#board/task/t42','the open task is in the address');
await g("boardOpen('t 43/x')");await settle();assert.equal(g('location.hash'),'#board/task/t%2043%2Fx','Next: the address follows, safely written');
g('dlg.close()');assert.equal(g('location.hash'),'#board','closing the pop-up takes it out');
g("viewTabSets.board.select('completed')");assert.equal(g('location.hash'),'#board/completed','the board tabs work as before');
// an address with a task opens the Board and the task; a task that is gone says so and leaves the Board open
g("calls.length=0;view('home')");
assert.equal(await g("routeGo('#board/task/t7')"),true);assert.deepEqual([...g('calls')].slice(-2),['view board','task t7']);
g('dlg.close()');g("location.hash='#board/task/gone'");await g("routeRun('#board/task/gone')");
assert.deepEqual([...g('notices')],['No such task']);assert.equal(g('currentView'),'board');assert.equal(g('location.hash'),'#board/completed');
// someone who may not open the Board does not get there through an address
g("els['board-tab'].hidden=true;calls.length=0");assert.equal(await g("routeGo('#board/task/t7')"),false);assert.deepEqual([...g('calls')],[]);
// 1.301.0: opened over another page it has its address too, and closing it gives that page's back
g("els['board-tab'].hidden=false;view('home')");await g("boardOpen('t9')");await settle();assert.equal(g('location.hash'),'#board/task/t9');assert.equal(g('currentView'),'home');g('dlg.close()');await settle();assert.equal(g('location.hash'),'');

/* ---- view-link.js ---- */
const q=page();
q.env.shortcutsNoStart=true;q.env.copyNoStart=true;q.env.location.pathname='/ai/';q.env.location.origin='https://hub.example';q.env.location.hostname='hub.example';
q.load('js/shortcuts.js');q.load('js/copy.js');
q.run("var hashNow='#project/p1/files/3';function routeHash(){return hashNow}function polishPlace(){return 'Garden notes'}");
const qclip=[];q.env.navigator.clipboard={writeText:async t=>{qclip.push(t)}};
const drawn=[];q.env.aihubQRSvg=(text,label)=>{if(text.length>300)throw Error('Too long');drawn.push([text,label]);const s=q.make('svg');s.setAttribute('aria-label',label);return s};
const taskDlg=q.make('dialog');taskDlg.id='board-task-dialog';const taskHead=q.make('div');taskHead.className='dialog-head';taskDlg.append(taskHead);q.body.append(taskDlg);
q.run("function boardOpen(id){document.getElementById('board-task-dialog').open=true;return Promise.resolve()}");
q.load('js/view-link.js');
const link=q.document.getElementById('hub-tool-link');assert(link&&!link.classList.contains('hub-tool-phone'),'the link button is in the quick tools at every width');
assert.equal(link.getAttribute('aria-label'),'Link to this page');
assert.equal(q.run('viewLinkUrl()'),'https://hub.example/ai/#project/p1/files/3');
q.run("hashNow=''");assert.equal(q.run('viewLinkUrl()'),'https://hub.example/ai/','Home has no # part');
q.run("hashNow=null");q.env.location.hash='#board';assert.equal(q.run('viewLinkUrl()'),'https://hub.example/ai/#board','while a project is still opening, the address as it stands');
q.run("hashNow='#project/p1/files/3'");
link.click();
const d=q.document.getElementById('view-link-dialog');assert(d&&d.open);assert.equal(d.getAttribute('aria-labelledby'),'view-link-title');
assert.equal(q.document.getElementById('view-link-url').value,'https://hub.example/ai/#project/p1/files/3');assert.equal(q.document.getElementById('view-link-url').readOnly,true);
assert.equal(q.document.getElementById('view-link-what').textContent,'Opens Garden notes in this hub.');
assert.deepEqual(drawn,[['https://hub.example/ai/#project/p1/files/3',"QR code of this page's address"]]);
assert.equal(q.document.getElementById('view-link-cap').textContent,'Open on your phone: point its camera at this code.');
assert(q.text(d).includes('It gives no access by itself'),'the pop-up says the link lets nobody in');
const copyBtn=q.walk(d).find(n=>n.tag==='button'&&n.textContent==='Copy link');q.fire(copyBtn,'click');await settle();
assert.deepEqual(qclip,['https://hub.example/ai/#project/p1/files/3']);assert.equal(copyBtn.textContent,'Copied');
assert.equal(q.run('viewLinkOpen()'),false,'not twice');d.close();
// a hub opened by this computer's own address: the code is drawn, and the words say a phone cannot reach it
q.env.location.hostname='localhost';link.click();assert(q.document.getElementById('view-link-cap').textContent.includes('a phone cannot reach'));d.close();q.env.location.hostname='hub.example';
// an address too long for a code: no picture, the link still copies
q.run("hashNow='#project/"+'x'.repeat(400)+"'");link.click();
assert.equal(q.document.getElementById('view-link-code').hidden,true);assert.equal(q.document.getElementById('view-link-cap').textContent,'This address is too long to draw as a code. Copy the link instead.');d.close();
// Jump to lists it
assert.deepEqual([...q.env.jumpToExtras.map(f=>f().map(x=>x.label)).flat()],['Copy a link to this page, or open it on your phone']);
// an open board task gets its own Copy link under its title, for that task
await q.run("boardOpen('t42')");await settle();
const tb=q.document.getElementById('view-link-task');assert(tb&&tb.parentNode===taskHead);
qclip.length=0;q.fire(tb,'click');await settle();assert.deepEqual(qclip,['https://hub.example/ai/#board/task/t42']);
await q.run("boardOpen('t43')");await settle();assert.equal(taskHead.children.length,1,'one button, whichever task is open');
qclip.length=0;q.fire(tb,'click');await settle();assert.deepEqual(qclip,['https://hub.example/ai/#board/task/t43']);
// the real encoder draws a real address
const QR=require(path.join(STATIC,'qr-code.js'));const code=QR.qr('https://hub.example/ai/#board/task/t42');assert(code.size>=21&&code.size<=77);
finished=true;
console.log('Copy and link: one way to copy, buttons where they are wanted and never on a secret, a link and a code for this page, tasks in the address');
})().catch(e=>{console.error(e);process.exit(1)});
