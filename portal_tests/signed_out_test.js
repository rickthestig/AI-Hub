// node portal_tests/signed_out_test.js (hub_tests/portal_nav_cases.py runs it)
// Hub 1.231.0, Q-04 (static/js/reauth.js with the real base.js, offline-banner.js and pages): a session that ended opens the sign-in window
// only for something you pressed; timers leave one banner and stop asking; Cancel is not asked again; signing in here or in another tab
// takes the banner away and brings the page up to date, but never over something typed; the four separate pages sign in the same way and
// keep what you typed; the desktop app, which has one window, signs in there; a step-up (403) window is as before.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page,STATIC}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<80;i++)await Promise.resolve()};
const Abort={AbortSignal:undefined,AbortController:class{constructor(){this.signal={}}abort(){}}};
let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
// The network: signed in or not, and what was asked. The window that window.open gives.
const NET=`var net={mode:'signedout',calls:[]};
function fetch(url,o){const q=JSON.parse(o.body);net.calls.push(q.op);
  if(net.mode==='signedout')return Promise.resolve({ok:false,status:401,json:()=>Promise.resolve({error:'Authentication required'})});
  if(net.mode==='stepup')return Promise.resolve({ok:false,status:403,json:()=>Promise.resolve({error:'Confirm it is you again',stepup:true})});
  if(net.mode==='down')return Promise.reject(new TypeError('Failed to fetch'));
  return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(net.answer?net.answer(q.op,q.args):{})})}
var popups=[];window.open=(u,t,f)=>{const w={closed:false,opener:1,location:{origin:'null',pathname:'blank',replace(x){w.at=x}},close(){w.closed=true},focus(){w.focused=true}};popups.push(w);return w};`;
function portal(){
  const p=page({globals:{matchMedia:()=>({matches:false,addEventListener(){}}),...Abort,Symbol,Error,TypeError,URL,encodeURIComponent}});
  const box=p.make('div');box.id='notice';const icons=p.make('template');icons.id='icons';icons.content={querySelector:()=>null};
  p.main.append(box);p.body.append(icons);
  delete p.env.el;delete p.env.$;
  p.run(NET+`var currentView='board',refreshed=[];function boardRefresh(){refreshed.push('board')}function openDialog(d){d.showModal()}`);
  p.load('js/reauth.js');p.load('js/base.js');p.load('js/offline-banner.js');
  return {...p,box,net:p.env.net,toasts:()=>box.children.filter(t=>!t.removed).map(t=>t.querySelector('.toast-text').textContent),
    banner:()=>p.document.getElementById('signed-out'),window:()=>p.document.getElementById('hub-reauth'),
    timer:async op=>{p.run(`run(()=>api('${op}'))()`);await settle()},
    press:async(op,b)=>{b=b||(()=>{const n=p.make('button');p.main.append(n);return n})();p.fire(p.document,'pointerdown',{target:b});p.run(`run(()=>api('${op}'))()`);await settle()}};
}
(async()=>{
// 1. Twenty reads on a timer after the session ended: no window, one banner, no messages, and after the first nothing is sent.
{
  const p=portal();
  for(let i=0;i<20;i++)await p.timer('board_stamp');
  assert.equal(p.window(),null,'a timer never opens the window');
  assert(p.banner(),'the banner says it');assert.equal(p.walk(p.main).filter(n=>n.id==='signed-out').length,1);
  assert.equal(p.text(p.banner()),'You are signed out. This page has stopped updating. What you typed is still here.Sign in');assert.equal(p.banner().getAttribute('role'),'status');
  assert.deepEqual(p.toasts(),[],'and no message repeats it');assert.equal(p.net.calls.length,1,'the timers pause');
  // one small check a minute, only while the tab is looked at
  p.net.calls.length=0;await p.advance(61000);assert.deepEqual([...p.net.calls],['portal_whoami']);
  p.document.hidden=true;await p.advance(300000);assert.equal(p.net.calls.length,1);
  p.document.hidden=false;p.fire(p.document,'visibilitychange');await settle();assert.equal(p.net.calls.length,2,'coming back to the tab looks at once');
  assert.equal(p.window(),null);
  // 2. A press opens the window; typing or selecting text does not.
  const area=p.make('textarea');p.main.append(area);p.fire(p.document,'pointerdown',{target:area});p.fire(p.document,'keydown',{key:'a',target:area});p.fire(p.document,'keydown',{key:'Enter',target:area});
  await p.timer('board_list');assert.equal(p.window(),null,'writing in a box is not asking for something');
  await p.press('checkpoint');assert(p.window()&&p.window().open);assert.equal(p.window().children[0].textContent,'Sign in again');
  assert.deepEqual(p.toasts(),[],'the window is the answer: no red message says the same again (1.312.6)');
  // Cancel: the banner stays, and five more timers do not bring the window back.
  p.window().children[2].children[0].onclick();await settle();
  for(let i=0;i<5;i++)await p.timer('board_stamp');
  assert.equal(p.window(),null,'cancelled: not asked again');assert(p.banner());
  // The banner's own button opens it; the sign-in page comes back to this page and place.
  p.net.calls.length=0;p.banner().querySelector('button').onclick();assert(p.window().open);
  p.window().children[2].children[1].onclick();const w=p.env.popups[0];
  assert.equal(w.at,'https://hub.example/oauth/portal?next=%2F');
  // Back from the sign-in: the window closes, the banner goes, the page is brought up to date once.
  p.net.mode='ok';p.env.refreshed.length=0;w.location.origin='https://hub.example';w.location.pathname='/';
  await p.advance(500);await settle();
  assert.equal(p.window(),null);assert.equal(p.banner(),null);assert(w.closed);assert.deepEqual([...p.env.refreshed],['board']);
  p.net.calls.length=0;await p.timer('board_stamp');assert.equal(p.net.calls.length,1,'and the timers ask again');
}
// 3. Signed in from another tab: noticed by the check, with an open window closed too. Text typed here is not drawn over: an offer instead.
{
  const p=portal();
  const note=p.make('textarea');note.defaultValue='';note.isConnected=true;p.main.append(note);note.value='half a note';p.fire(p.document,'input',{target:note});
  await p.press('checkpoint');assert(p.window().open);
  p.net.mode='ok';p.setNow(p.now()+10000);await p.advance(61000);
  assert.equal(p.window(),null);assert.equal(p.banner(),null);assert.deepEqual([...p.env.refreshed],[],'nothing is redrawn under typed text');
  const off=p.document.getElementById('offline-banner');assert.equal(off.hidden,false);
  assert.equal(off.querySelector('.offline-text').textContent,'Signed in again. This page may be out of date: what you typed is still here.');assert.equal(note.value,'half a note');
  off.querySelector('button').onclick();assert.deepEqual([...p.env.refreshed],['board']);assert.equal(off.hidden,true);
  // sent since: the box is empty again and no longer counts
  note.value='';assert.equal(p.run('reauthTyped()'),false);
}
// 4. The hub away while signed out: the offline banner's own tries still go out, and a request that was never sent is not an answer.
{
  const p=portal();await p.timer('board_stamp');
  p.net.mode='down';p.setNow(p.now()+61000);await p.timer('portal_whoami');
  const off=p.document.getElementById('offline-banner');assert.equal(off.hidden,false);
  await p.timer('board_stamp');assert.equal(off.hidden,false,'held back is not "the hub answered"');
  p.net.calls.length=0;await p.advance(3100);assert.deepEqual([...p.net.calls],['portal_whoami']);
}
// 5. A step-up is a window as before, also from a timer, with no banner; the desktop app signs in in its own window.
{
  const p=portal();p.net.mode='stepup';await p.timer('tokens_create');
  assert.equal(p.window().children[0].textContent,'Confirm your identity');assert.equal(p.banner(),null);
  p.window().children[2].children[1].onclick();assert.equal(p.env.popups[0].at,'https://hub.example/oauth/portal?stepup=1&next=%2F');
  const d=portal();d.run("window.aihubDesktop={};var went=[];location.assign=u=>went.push(u)");await d.press('checkpoint');
  assert.match(d.window().children[1].textContent,/^The app signs you in in this window, then comes back to this page\. Copy anything/);
  d.window().children[2].children[1].onclick();assert.equal(d.env.popups.length,0);assert.deepEqual([...d.env.went],['https://hub.example/oauth/portal?next=%2F']);
}
// 6. The banner is reachable while a pop-up covers the page, and goes back to the page when it closes.
{
  const p=portal(),dlg=p.make('dialog');dlg.id='memory-dialog';dlg.matches=s=>s===':modal'&&dlg.open;dlg.prepend=n=>{dlg.children.length?dlg.insertBefore(n,dlg.children[0]):dlg.append(n)};p.body.append(dlg);dlg.showModal();
  p.document.querySelectorAll=s=>s==='dialog[open]'&&dlg.open?[dlg]:[];
  await p.timer('board_stamp');assert.equal(p.banner().parentNode,dlg);
  dlg.close();assert.equal(p.banner().parentNode,p.main);
}
// 7. The four separate pages: the page stays, with what you typed; the same window; nothing goes to another address.
for(const [file,html] of [['alerts.js','alerts.html'],['clashes.js','clashes.html'],['setup-guide.js','setup-guide.html'],['login-setup.js','login-setup.html']]){
  const text=fs.readFileSync(path.join(STATIC,html),'utf8'),js=fs.readFileSync(path.join(STATIC,file),'utf8');
  const at=text.indexOf('<script src="js/reauth.js" defer>');assert(at>0&&at<text.indexOf(`<script src="${file}" defer>`),html+' loads reauth.js before its own script');
  assert(!/location\.assign\(signinUrl/.test(js),file+' does not leave the page to sign in');
  assert(/sessionEnded\(signinUrl\(false\)\)/.test(js),file);
}
{
  const ID='abcdef012345',p=page({globals:{...Abort,Error,TypeError,URL,URLSearchParams,encodeURIComponent,askYesNo:async()=>true}});
  delete p.env.el;delete p.env.$;delete p.env.notice;
  Object.assign(p.env.location,{pathname:'/static/clashes.html',hash:'#'+ID,href:'https://hub.example/static/clashes.html#'+ID});
  p.run(NET+"var went=[];location.assign=u=>went.push(u);net.mode='ok'");
  for(const m of fs.readFileSync(path.join(STATIC,'clashes.html'),'utf8').matchAll(/<(\w+)[^>]*\bid="([\w-]+)"/g)){const n=p.make(m[1]);n.id=m[2];p.main.append(n)}
  p.env.net.answer=()=>({state:'open',id:'clash:'+ID,summary:'A save',project_name:'P',files:[{path:'a.txt',status:'clash',regions:[{region:0,project:'one',incoming:'two',base:'zero',lines:[1,1],pick:''}]}],ready:false,left:1});
  p.load('js/reauth.js');p.load('clashes.js');await settle();
  const area=p.walk(p.nodes['cl-files']).find(n=>n.tag==='textarea');assert(area,'the clash is drawn: '+p.text(p.nodes['note']));
  area.value='my own lines';p.env.net.mode='signedout';
  const keep=p.walk(p.nodes['cl-files']).find(n=>n.tag==='button'&&/keep/i.test(n.textContent));
  p.fire(p.document,'pointerdown',{target:keep});await keep.onclick({currentTarget:keep});await settle();
  assert.deepEqual([...p.env.went],[],'the page is not left');assert(p.document.getElementById('hub-reauth').open);
  assert.equal(p.walk(p.nodes['cl-files']).find(n=>n.tag==='textarea').value,'my own lines','what was typed is still there');
  p.document.getElementById('hub-reauth').children[2].children[1].onclick();
  const w=p.env.popups[0];assert.equal(new URL(w.at).searchParams.get('next'),'/static/clashes.html#'+ID);
  p.env.net.mode='ok';w.location.origin='https://hub.example';w.location.pathname='/static/clashes.html';await p.advance(500);
  assert.equal(p.document.getElementById('signed-out'),null);assert.equal(p.nodes['note'].textContent,'Sign-in returned. Retry your action.');
}
finished=true;
console.log('ok: a sign-in that ended leaves one banner, a press opens the window, timers pause, typed text stays, on the portal and the four separate pages');
})().catch(e=>{console.error(e);finished=true;process.exit(1)});
