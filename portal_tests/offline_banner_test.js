// node portal_tests/offline_banner_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.221.0 (static/js/offline-banner.js) with the real base.js and pending-outcomes.js under it: one banner when a request never reaches
// the hub, a gateway answers for it or the browser goes offline; tries again by itself, more slowly each time, and not in a hidden tab;
// goes when the hub answers, refreshes the view once and clears the repeats; never redraws under someone typing; keeps the answer to a
// press on screen and never hides another error; a sign-in that ended and a cancelled request are not "offline"; a lost answer is checked.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};

let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
const p=page({globals:{matchMedia:()=>({matches:false,addEventListener(){}}),AbortSignal:undefined,AbortController:class{constructor(){this.signal={}}abort(){}},Symbol,Error,TypeError}});
const box=p.make('div');box.id='notice';const icons=p.make('template');icons.id='icons';icons.content={querySelector:()=>null};
p.main.append(box);p.body.append(icons);
// The network, made inside the page so its errors are the page's own kinds.
p.run(`var net={mode:'ok',calls:[],answer:function(){return {}}};
function fetch(url,o){const q=JSON.parse(o.body);net.calls.push(q.op);
  if(net.mode==='down')return Promise.reject(new TypeError('Failed to fetch'));
  if(net.mode==='abort'){const e=new Error('The operation was aborted.');e.name='AbortError';return Promise.reject(e)}
  if(net.mode==='gateway')return Promise.resolve({ok:false,status:502,json:()=>Promise.reject(new Error('not json'))});
  if(net.mode==='signedout')return Promise.resolve({ok:false,status:401,json:()=>Promise.resolve({error:'Authentication required'})});
  if(net.mode==='refused')return Promise.resolve({ok:false,status:400,json:()=>Promise.resolve({error:'Name is required'})});
  return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve(net.answer(q.op,q.args))})}
var stepUps=0;function stepUp(){stepUps++}
var currentView='home',refreshed=[];
function homeRefresh(){refreshed.push('home')}function boardRefresh(){refreshed.push('board')}function openProject(id,rev){refreshed.push('project '+id+' '+rev);return Promise.resolve()}`);
p.load('js/base.js');p.load('js/pending-outcomes.js');p.load('js/offline-banner.js');
const net=p.env.net,run=p.run;
const banner=()=>p.document.getElementById('offline-banner'),words=()=>banner().querySelector('.offline-text').textContent,said=()=>p.document.getElementById('offline-said').textContent;
const toasts=()=>box.children.filter(t=>!t.removed).map(t=>t.querySelector('.toast-text').textContent);
const background=async op=>{run(`run(()=>api('${op}'))()`);await settle()};
const press=async(op,target)=>{p.fire(p.document,'pointerdown',{target:target||p.body});run(`run(()=>api('${op}'))()`);await settle()};

// 0. Nothing shows while the hub answers; the live line is on the page from the start.
assert(banner()&&banner().hidden,'the banner is made hidden');assert.equal(p.document.getElementById('offline-said').getAttribute('aria-live'),'polite');
await background('list_projects');assert.equal(banner().hidden,true);assert.deepEqual(toasts(),[]);
const seen=run('ofb.lastOk');assert(seen>0,'the last time the hub answered is kept');

// 1. A refresh timer fails: one banner, no toast, said once.
net.mode='down';net.calls.length=0;
await background('agent_status_list');
assert.equal(banner().hidden,false);assert(words().startsWith('Cannot reach the hub. Trying again… Last reached the hub '),words());
assert.deepEqual(toasts(),[],'a timer does not raise its own message while the banner says it');
assert.equal(said(),'Cannot reach the hub. This page will catch up by itself when it answers.');
await background('board_stamp');await background('approvals_inbox');
assert.deepEqual(toasts(),[]);assert.equal(p.walk(p.main).filter(n=>n.id==='offline-banner').length,1,'one banner however many requests fail');
// 2. Something you press still says so plainly, once; another error is never hidden.
await press('checkpoint');
assert.deepEqual(toasts(),['Could not reach the hub. Check your connection, then try again.']);
await press('memory_save');assert.equal(toasts().length,1,'the same words are one message');
run("notice('That name is taken.',true)");await settle();
assert.deepEqual(toasts(),['Could not reach the hub. Check your connection, then try again.','That name is taken.']);
// typing does not count as pressing; Enter does; the banner's own button does not
p.setNow(p.now()+60000);box.replaceChildren();
p.fire(p.document,'keydown',{key:'a',target:p.body});await background('board_list');assert.deepEqual(toasts(),[]);
p.fire(p.document,'pointerdown',{target:banner().querySelector('button')});
await background('board_list');assert.deepEqual(toasts(),[],'pressing Try now does not let the repeats through');
p.fire(p.document,'keydown',{key:'Enter',target:p.body});await background('board_list');assert.equal(toasts().length,1);
box.replaceChildren();p.setNow(p.now()+60000);

// 3. It tries again by itself: after 3 s, then 6, 12, 24, 45 and every 60, with the cheapest read; a hidden tab waits.
run('ofb.tries=0;ofbSchedule()');net.calls.length=0;
await p.advance(2900);assert.deepEqual([...net.calls],[]);
await p.advance(200);assert.deepEqual([...net.calls],['portal_whoami']);
await p.advance(5800);assert.equal(net.calls.length,1);await p.advance(200);assert.equal(net.calls.length,2);
await p.advance(12100);assert.equal(net.calls.length,3);await p.advance(24100);assert.equal(net.calls.length,4);await p.advance(45100);assert.equal(net.calls.length,5);
await p.advance(60100);assert.equal(net.calls.length,6);await p.advance(60100);assert.equal(net.calls.length,7,'never slower than once a minute');
assert(net.calls.every(c=>c==='portal_whoami'));assert.deepEqual(toasts(),[],'its own tries raise nothing');
p.document.hidden=true;await p.advance(200000);assert.equal(net.calls.length,7,'a tab nobody looks at does not ask');
p.document.hidden=false;p.fire(p.document,'visibilitychange');await settle();assert.equal(net.calls.length,8,'coming back to the tab tries at once');
// Try now tries at once and says it is still down
const again=banner().querySelector('button');assert.equal(again.textContent,'Try now');
again.onclick();assert.equal(again.disabled,true,'busy while it tries');await settle();
assert.equal(net.calls.length,9);assert.equal(again.disabled,false);assert.equal(said(),'Still cannot reach the hub.');

// 4. The hub answers: the banner goes, the repeats are cleared, the view is refreshed once, and it is said.
await press('checkpoint');assert.equal(toasts().length,1);
net.mode='ok';p.env.refreshed.length=0;
await p.advance(61000);
assert.equal(banner().hidden,true);assert.equal(said(),'Back online. This page is up to date again.');
assert.deepEqual([...p.env.refreshed],['home'],'the view on screen, once');
assert.deepEqual(toasts(),[],'the "could not reach" message goes with the banner');
await p.advance(200000);assert.deepEqual([...p.env.refreshed],['home']);
// an open project is opened again at the revision on screen
run("currentView='detail';current={id:'p1',revision:9,selected_revision:7}");
net.mode='down';await background('x');net.mode='ok';p.env.refreshed.length=0;await background('y');
assert.deepEqual([...p.env.refreshed],['project p1 7']);
run("current={id:'p1',revision:9,selected_revision:9}");net.mode='down';await background('x');net.mode='ok';p.env.refreshed.length=0;await background('y');
assert.deepEqual([...p.env.refreshed],['project p1 undefined']);
run("currentView='board'");

// 5. Typing while it was down: nothing is redrawn; the banner offers the refresh instead.
net.mode='down';await background('board_list');
p.fire(p.document,'input',{target:p.body});
net.mode='ok';p.env.refreshed.length=0;await background('board_stamp');
assert.equal(banner().hidden,false);assert.equal(words(),'Back online. This page may be out of date: what you typed is still here.');
assert(banner().classList.contains('banner-info')&&!banner().classList.contains('banner-warn'));
assert.deepEqual([...p.env.refreshed],[]);assert.equal(banner().querySelector('button').textContent,'Refresh this page');
banner().querySelector('button').onclick();assert.deepEqual([...p.env.refreshed],['board']);assert.equal(banner().hidden,true);
// a pop-up open, or text in the focused box, counts the same
const qs=p.document.querySelector;p.document.querySelector=s=>s.startsWith('dialog[open]')?{}:qs(s);assert.equal(run('ofbBusyTyping()'),true);p.document.querySelector=qs;
run('ofb.typed=false');p.document.activeElement={tagName:'TEXTAREA',value:'half a note',type:'textarea'};assert.equal(run('ofbBusyTyping()'),true);
p.document.activeElement={tagName:'INPUT',value:'on',type:'checkbox'};assert.equal(run('ofbBusyTyping()'),false);p.document.activeElement=p.body;

// 6. The browser says offline, then online.
p.env.navigator.onLine=false;p.fire(p.env,'offline');
assert.equal(banner().hidden,false);assert(words().startsWith('You are offline. Last reached the hub '));
assert.equal(said(),'You are offline. This page will catch up by itself when the connection is back.');
net.mode='down';await background('board_list');assert(words().startsWith('You are offline.'),'a failed request while offline keeps the offline words');assert.deepEqual(toasts(),[]);
p.env.navigator.onLine=true;net.mode='ok';net.calls.length=0;p.env.refreshed.length=0;
p.fire(p.env,'online');await settle();
assert.deepEqual([...net.calls],['portal_whoami'],'back online: it asks at once');assert.equal(banner().hidden,true);assert.deepEqual([...p.env.refreshed],['board']);

// 7. A gateway answering for a hub that is restarting counts; a refusal, an ended sign-in and a cancelled request do not.
net.mode='gateway';await background('board_list');assert.equal(banner().hidden,false);assert.deepEqual(toasts(),[]);
net.mode='refused';await press('create_project');assert.equal(banner().hidden,true,'a refusal is an answer');assert.deepEqual(toasts(),['Name is required']);box.replaceChildren();
net.mode='signedout';await background('board_list');assert.equal(banner().hidden,true);assert.equal(p.env.stepUps,1,'the sign-in flow is left to reauth.js');
assert.deepEqual(toasts(),['Sign in to continue, then retry.']);box.replaceChildren();
net.mode='abort';await background('board_list');assert.equal(banner().hidden,true);
net.mode='down';await background('x');net.mode='abort';await background('y');assert.equal(banner().hidden,false,'a cancelled request says nothing either way');
net.mode='signedout';await background('z');assert.equal(banner().hidden,true,'the hub answered: the banner goes even if the answer is "sign in"');box.replaceChildren();
for(const [m,want] of [['new TypeError("x")',''],['Object.assign(new TypeError("Could not reach the hub. Check your connection, then try again."),{unreachable:true})','unreachable'],
  ['Object.assign(new TypeError("You are offline. Check your connection, then try again."),{unreachable:true})','offline'],['new Error("Request failed (503)")','unreachable'],
  ['new Error("Request failed (500)")',''],['new Error("Request failed (404)")',''],['null','']])assert.equal(run(`ofbLost(${m})`),want,m);

// 8. A lost answer (pending-outcomes.js) keeps its own message and list, and is checked when the hub is back.
net.mode='down';p.setNow(p.now()+60000);
await background('approval_approve');   // no press: still shown, it is not a repeat
assert.equal(toasts().length,1);assert(toasts()[0].startsWith('The connection dropped before the Hub answered.'));
assert.equal(banner().hidden,false);
assert(p.document.getElementById('pending-outcomes'),'Waiting to confirm lists it');
net.mode='ok';net.answer=op=>op==='approvals_inbox'?{waiting:[]}:{};net.calls.length=0;
await background('board_stamp');await settle();
assert([...net.calls].includes('approvals_inbox'),'asked what became of it, with a read');
assert(![...net.calls].includes('approval_approve'),'nothing is sent again');
assert.equal(JSON.parse(p.local.getItem(run('poScope()')))[0].state,'gone');
finished=true;
console.log('Offline banner: one banner, gentle retries, a clean recovery, no lost typing, real errors kept');
})().catch(e=>{console.error(e);process.exit(1)});
