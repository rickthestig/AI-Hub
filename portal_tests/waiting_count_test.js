// node portal_tests/waiting_count_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.222.0 (static/js/waiting-count.js, static/js/recent-messages.js, static/js/polish.js): the tab's title carries how many things
// wait, from the answers the page already gets, and asks again only what went quiet, never while the hub is down; the bell keeps the last
// 20 messages for this tab's visit, newest first, errors marked, never a secret; it opens and closes properly and says what is new.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};

let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
/* ---- The count ---- */
const p=page({title:'AI Hub'});
p.run(`var currentView='home',current=null,asked=[],answers={approvals_inbox:{count:2,waiting:[{},{}]},board_list:{columns:{todo:[{status:'todo'}],needs_you:[{status:'needs_you'}]},items:[],repeating:{open:[]}}};
var mayNot=[];function portalMay(op){return !mayNot.includes(op)}function portalWho(){return Promise.resolve({role:'owner'})}
function api(op,args){asked.push(op);return op in answers?Promise.resolve(answers[op]):Promise.reject(new Error('No such operation'))}
function groupHome(board){const rows=[...Object.values(board.columns).flat(),...(board.repeating?.open||[]),...(board.items||[]).filter(t=>t.status==='needs_you')];return {attention:{total:rows.filter(t=>t.status==='needs_you').length}}}`);
p.env.polishNoStart=true;p.env.getComputedStyle=()=>({getPropertyValue:()=>''});
p.document.querySelectorAll=sel=>sel==='link[rel~=icon]'?[]:[];
p.load('js/polish.js');p.load('js/waiting-count.js');
const run=p.run,title=()=>p.document.title;
run("polishTitle('My hub')");assert.equal(title(),'My hub');
// what the page reads is heard: Home's two numbers
await run("api('approvals_inbox')");assert.equal(title(),'(2) My hub');
await run("api('board_list',{done:0})");assert.equal(title(),'(3) My hub');
run("currentView='board';polishTitle()");assert.equal(title(),'(3) Board · My hub','the count comes first, then the place');
run("currentView='detail';current={id:'p',name:'Garden notes'};polishTitle()");assert.equal(title(),'(3) Garden notes · My hub');
// the numbers follow the answers; none shows no count
p.env.answers.approvals_inbox={count:0,waiting:[]};await run("api('approvals_inbox')");assert.equal(title(),'(1) Garden notes · My hub');
p.env.answers.board_list={columns:{todo:[],needs_you:[]},items:[],repeating:{open:[]}};await run("api('board_list',{done:30})");assert.equal(title(),'Garden notes · My hub');
// a renamed hub keeps the count; one project's board is not the whole count; an answer without a count changes nothing
p.env.answers.approvals_inbox={waiting:[{},{},{},{}]};await run("api('approvals_inbox')");assert.equal(run("polishTitle('Mission Control')"),'(4) Garden notes · Mission Control');
p.env.answers.board_list={columns:{needs_you:[{status:'needs_you'},{status:'needs_you'}]},items:[]};await run("api('board_list',{project_id:'p',done:0})");assert.equal(title(),'(4) Garden notes · Mission Control');
assert.equal(run("waitingHeard('approvals_inbox',{},{})"),false);assert.equal(run("waitingHeard('list_projects',{},[])"),false);
// repeating jobs and items that need you count as Home counts them; without Home's helper the count is the same
assert.equal(run("waitingBoard({columns:{needs_you:[{status:'needs_you'}]},repeating:{open:[{status:'needs_you'},{status:'todo'}]},items:[{status:'needs_you'},{status:'done'}]})"),3);
run('var keep=groupHome;groupHome=undefined');assert.equal(run("waitingBoard({columns:{needs_you:[{status:'needs_you'}]},repeating:{open:[{status:'needs_you'}]},items:[{status:'needs_you'}]})"),3);run('groupHome=keep');
assert.equal(run('waitingBoard({})'),null);assert.equal(run('polishTitleCount(-3)'),'Garden notes · Mission Control');assert.equal(run('polishTitleCount(2.9)'),'(2) Garden notes · Mission Control');
// asking again: nothing while the answers are fresh; after a minute, only what went quiet and only what this person may read
run('waitingState.shown=-1;waitingPaint()');p.env.asked.length=0;
assert.equal(await run('waitingTick()'),0);assert.deepEqual([...p.env.asked],[]);
p.setNow(p.now()+61000);await run("api('board_list',{done:0})");p.env.asked.length=0;
assert.equal(await run('waitingTick()'),1);assert.deepEqual([...p.env.asked],['approvals_inbox']);
assert.equal(await run('waitingTick()'),0,'no faster than once a minute');
p.setNow(p.now()+61000);p.env.asked.length=0;p.env.mayNot.push('approvals_inbox');
assert.equal(await run('waitingTick()'),1);assert.deepEqual([...p.env.asked],['board_list']);p.env.mayNot.length=0;await run("api('approvals_inbox')");
// a hidden tab asks every two minutes; an unreachable hub is not asked; a failed read is tried again next time
p.document.hidden=true;p.setNow(p.now()+61000);p.env.asked.length=0;assert.equal(await run('waitingTick()'),0);
p.setNow(p.now()+60000);assert.equal(await run('waitingTick()'),2);p.document.hidden=false;
p.setNow(p.now()+200000);p.env.asked.length=0;p.env.ofb={down:true};assert.equal(await run('waitingTick()'),0);
p.env.ofb={down:false};p.env.navigator.onLine=false;assert.equal(await run('waitingTick()'),0);p.env.navigator.onLine=true;
delete p.env.answers.approvals_inbox;assert.equal(await run('waitingTick()'),2);assert.equal(title().startsWith('('),true,'a read that failed keeps the last number');
// the wrapper passes answers and errors through unchanged
assert.equal(await run("api('board_list',{done:0})"),p.env.answers.board_list);
await assert.rejects(()=>run("api('nope')"),/No such operation/);
// the icon: a dot is drawn over the page's own icon, and the plain icon comes back at none; nothing to draw on, nothing changes
const link={type:'image/png',href:'oauth/assets/favicon-32.png',getAttribute:k=>({href:'oauth/assets/favicon-32.png',type:'image/png'})[k],removeAttribute(){}};
const svg={type:'image/svg+xml',href:'oauth/assets/favicon.svg',getAttribute:k=>({href:'oauth/assets/favicon.svg',type:'image/svg+xml'})[k],removeAttribute(){}};
p.document.querySelectorAll=sel=>sel==='link[rel~=icon]'?[link,svg]:[];
p.env.getComputedStyle=()=>({getPropertyValue:v=>v==='--danger'?' #c00 ':''});
const drawn=[];p.env.Image=function(){const im=this;Object.defineProperty(im,'src',{set(v){im._src=v;drawn.push(v);if(im.onload)im.onload()}})};
p.document.createElement=tag=>tag==='canvas'?{getContext:()=>({drawImage(){},beginPath(){},arc(){},fill(){}}),toDataURL:()=>'data:image/png;base64,AAAA'}:p.make(tag);
run('waitingState.approvals=2;waitingState.board=0');assert.equal(run('waitingIcon(2)'),true);
assert.deepEqual(drawn,['oauth/assets/favicon-32.png']);assert.equal(link.href,'data:image/png;base64,AAAA');assert.equal(svg.href,'data:image/png;base64,AAAA');assert.equal(svg.type,'image/png');
run('waitingIcon(5)');assert.equal(drawn.length,1,'the dot is drawn once, the number is in the title');
assert.equal(run('waitingIcon(0)'),true);assert.equal(link.href,'oauth/assets/favicon-32.png');assert.equal(svg.href,'oauth/assets/favicon.svg');assert.equal(svg.type,'image/svg+xml');
p.env.getComputedStyle=()=>({getPropertyValue:()=>''});assert.equal(run('waitingIcon(1)'),false,'no colour to draw with: left alone');assert.equal(link.href,'oauth/assets/favicon-32.png');
p.env.getComputedStyle=()=>({getPropertyValue:()=>'#c00'});p.document.createElement=tag=>{if(tag==='canvas')throw Error('no canvas');return p.make(tag)};
run('waitingIcon(1)');assert.equal(link.href,'oauth/assets/favicon-32.png','a browser that cannot draw keeps the plain icon');
p.document.querySelectorAll=()=>[];assert.equal(run('waitingIcon(1)'),false);

/* ---- The bell and its messages (the pane's other parts: catch_up_test.js) ---- */
const q=page();
q.env.shortcutsNoStart=true;q.load('js/shortcuts.js');
q.run("function secretChecksNotice(r){notice('Something the check said about '+r.secrets.length+' place',true)}");
q.load('js/recent-messages.js');
const r=q.run,bell=()=>q.document.getElementById('hub-tool-bell'),panel=()=>q.document.getElementById('recent-messages');
const kept=()=>JSON.parse(q.session.getItem('aihub.recent-messages.%2F')||'[]');
assert(bell(),'the bell is in the quick tools');assert.equal(bell().parentNode.id,'hub-tools');assert(!bell().classList.contains('hub-tool-phone'),'on every width');
assert.equal(bell().getAttribute('aria-expanded'),'false');assert.equal(bell().getAttribute('aria-controls'),'recent-messages');assert.equal(bell().getAttribute('aria-label'),'Notifications');
assert.equal(panel().hidden,true);assert.equal(panel().getAttribute('role'),'dialog');
// every message is kept with its time, newest first, errors marked; the dot and the name say what is new
q.env.notice('Checkpoint saved.');q.setNow(q.now()+5000);q.env.notice('That name is taken.',true);
assert.deepEqual(kept().map(m=>[m.text,m.error]),[['That name is taken.',true],['Checkpoint saved.',false]]);assert(kept()[0].t>kept()[1].t);
assert(bell().classList.contains('has-dot'));assert.equal(bell().getAttribute('aria-label'),'Notifications, 2 new messages');
assert.equal(q.local.length,0,'nothing outlives the tab');
// the same message again is one line, counted
q.env.notice('That name is taken.',true);q.env.notice('That name is taken.',true);assert.equal(kept().length,2);assert.equal(kept()[0].n,3);
// never a secret: the hub's secret notice, and anything shaped like a key, a token or a password
q.run("secretChecksNotice({secrets:[{path:'a.env',kind:'API key'}]})");assert.equal(kept().length,2,'the secret check path is left out');
assert.deepEqual(q.env.notices.pop().slice(0,2),['Something the check said about 1 place',true],'it is still shown');
for(const secret of ['Possible secret found: notes.md line 3 (API key). It was kept; remove it if it is a real key or password.','Key made: sk-abcdefghijklmnopqrstuvwx','Your token is ghp_0123456789abcdefghijABCDEFGHIJ0123',
  'Copied eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc','password: hunter2hunter2','Recovery key is 4f9a-22bc-77de','Saved https://user:pa55word@git.example/repo.git',
  'New key 9f8e7d6c5b4a39281716f5e4d3c2b1a0ffee','-----BEGIN OPENSSH PRIVATE KEY----- b3BlbnNzaC1r']){
  q.env.notice(secret);assert.equal(kept().length,2,'not kept: '+secret);assert.equal(r('recentLooksSecret(s)',q.env.s=secret),true)}
for(const fine of ['Checkpoint saved.','Handoff sent. On the receiving computer run: python modelswitch.py pickup','Saved 3 files in revision 12.','The token was revoked.','Password is required.','Your password is too short.','Environment saved. Board tasks not started yet get it, and so do tasks you restart; tasks running now show Restart on the board.']){
  q.env.s=fine;assert.equal(r('recentLooksSecret(s)'),false,fine)}
// only the last 20
for(let i=0;i<25;i++)q.env.notice('Message '+i+'.');
assert.equal(kept().length,20);assert.equal(kept()[0].text,'Message 24.');assert.equal(kept()[19].text,'Message 5.');
// opening: the list is drawn newest first, takes focus, the dot goes; errors say Error in words
q.env.notice('Could not save.',true);
bell().click();
assert.equal(panel().hidden,false);assert.equal(bell().getAttribute('aria-expanded'),'true');assert.equal(panel().focused,true);
assert(!bell().classList.contains('has-dot'));assert.equal(bell().getAttribute('aria-label'),'Notifications');
const rows=()=>panel().querySelector('.recent-list').children;
assert.equal(rows().length,20);assert.equal(rows()[0].querySelector('.recent-text').textContent,'Could not save.');
assert.equal(rows()[0].querySelector('.recent-kind').textContent,'Error');assert.equal(rows()[1].querySelector('.recent-kind'),null);
assert(rows()[0].querySelector('.recent-time').textContent.length>0);
// a message that arrives while it is open joins the list and is not "new"
q.env.notice('Refreshed.');assert.equal(rows()[0].querySelector('.recent-text').textContent,'Refreshed.');assert(!bell().classList.contains('has-dot'));
// Escape closes it and focus goes back to the bell; a press outside closes it too; a press inside does not
bell().focused=false;q.fire(panel(),'keydown',{key:'Escape'});assert.equal(panel().hidden,true);assert.equal(bell().focused,true);assert.equal(bell().getAttribute('aria-expanded'),'false');
bell().click();assert.equal(panel().hidden,false);
q.fire(q.document,'click',{target:rows()[0]});assert.equal(panel().hidden,false);
q.fire(q.document,'click',{target:q.body});assert.equal(panel().hidden,true);
bell().click();q.fire(q.document,'focusin',{target:q.body});assert.equal(panel().hidden,true,'Tab out of it closes it');
// Clear empties it for good
bell().click();const clear=q.document.getElementById('recent-messages-clear');assert.equal(clear.hidden,false);clear.click();
assert.equal(kept().length,0);assert.equal(q.session.getItem('aihub.recent-messages.%2F'),null);assert.equal(rows()[0].textContent,'No messages yet.');assert.equal(clear.hidden,true);
// a reload in the same tab still has them; a browser that refuses storage keeps them until the page is left
q.env.notice('Kept across a reload.');
const q2=page();q2.env.shortcutsNoStart=true;q2.session.setItem('aihub.recent-messages.%2F',q.session.getItem('aihub.recent-messages.%2F'));
q2.load('js/shortcuts.js');q2.load('js/recent-messages.js');q2.document.getElementById('hub-tool-bell').click();
assert.equal(q2.document.getElementById('recent-messages').querySelector('.recent-text').textContent,'Kept across a reload.');
const q3=page();q3.env.shortcutsNoStart=true;q3.session.setItem=()=>{throw Error('refused')};q3.load('js/shortcuts.js');q3.load('js/recent-messages.js');
q3.env.notice('Still here.');q3.document.getElementById('hub-tool-bell').click();
assert.equal(q3.document.getElementById('recent-messages').querySelector('.recent-text').textContent,'Still here.');
// the offline banner's quietened repeats are not listed; the answer to a press is
const q4=page();q4.env.shortcutsNoStart=true;q4.load('js/shortcuts.js');q4.load('js/recent-messages.js');
q4.run("var OFB_GESTURE_MS=6000,ofb={down:true,gesture:0};function ofbQuietText(t){return /^Could not reach the hub/.test(t)}");
q4.env.notice('Could not reach the hub. Check your connection, then try again.',true);assert.equal(q4.session.length,0);
q4.env.ofb.gesture=q4.now();q4.env.notice('Could not reach the hub. Check your connection, then try again.',true);assert.equal(q4.session.length,1);
await settle();
finished=true;
console.log('Waiting count and recent messages: the title counts what waits, the bell keeps what was said and never a secret');
})().catch(e=>{console.error(e);process.exit(1)});
