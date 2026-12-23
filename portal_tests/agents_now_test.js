// node portal_tests/agents_now_test.js (hub_tests/receiver_cases.py runs it)
// Hub 1.230.0 (static/js/agents-now.js): a session whose save at the end of its turn failed says so, comes first and stays listed until a
// later save works; one that only left a file out says that and leaves the list like any other; text from a computer is never markup.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
const p=page(),{run,env,document}=p,now=()=>p.now()/1000;
env.MutationObserver=class{observe(){}};
run(`var currentView='home',rows=[];function pill(t,k){return el('span',t,'pill pill-'+k)}function timeEl(){return el('time','now')}
function motionOK(){return false}function anim(){return null}function openProject(){}function api(){return Promise.resolve(rows)}`);
const home=p.make('section');home.id='home-view';const wrap=p.make('div'),toggle=p.make('button');toggle.id='toggle-archived';wrap.append(toggle);home.append(wrap);p.main.append(home);
p.load('js/agents-now.js');
const row=(session,more)=>({client:'k',client_label:'laptop',agent:'claude',session,state:'stopped',task:'Do '+session,updated:now(),stale:false,...more});
const show=async rows=>{env.rows=rows;await run('agentsNow()')},panel=()=>document.getElementById('now-front');
const listed=()=>p.walk(panel()).filter(n=>/\bnow-row\b/.test(n.className)),texts=n=>p.text(n);
await show([row('fine'),row('busy',{state:'working'}),row('bad',{save_problem:'Save failed: <b>the hub</b> was away.'}),row('big',{save_problem:'Saved, but without video.mp4 (too large)'})]);
let rows=listed();assert.equal(rows.length,4);
assert.match(texts(rows[0]),/Do bad/,'the failed save comes first');assert.match(texts(rows[0]),/Save failed: <b>the hub<\/b> was away\. The work is still in the folder/);assert.match(texts(rows[0]),/Not saved/);
assert.ok(rows[0].className.includes('is-unsaved'));assert.equal(p.walk(rows[0]).filter(n=>n.tagName==='B').length,0);
const big=rows.find(r=>/Do big/.test(texts(r)));assert.match(texts(big),/Saved, but without video\.mp4/);assert.doesNotMatch(texts(big),/Not saved|tries again/);
assert.match(texts(panel()),/1 save failed · 1 working/);
const fine=rows.find(r=>/Do fine/.test(texts(r)));assert.equal(p.walk(fine).find(n=>/now-unsaved/.test(n.className)).hidden,true);
// an hour later only the one that failed is still listed (the working one too)
await p.advance(3600e3);rows=listed();assert.deepEqual(rows.map(r=>p.walk(r).find(n=>n.className==='now-task').textContent),['Do bad','Do busy']);
// while its agent works again the row says Working, with the problem still there; a later save that worked clears it
await show([row('bad',{state:'working',save_problem:'Save failed: x'})]);rows=listed();assert.match(texts(rows[0]),/Working/);assert.match(texts(rows[0]),/Save failed: x/);
await show([row('bad')]);assert.doesNotMatch(texts(panel()),/Save failed|save failed/);
// hub 1.251.0: other scripts add buttons to a row; one that fails or has nothing to say leaves the rest alone
run(`NOW_ACTIONS.unshift(r=>r.state==='asking'?el('button','Answer '+r.session):null);NOW_ACTIONS.push(()=>{throw Error('no')})`);
await show([row('q',{state:'asking'}),row('w',{state:'working'})]);rows=listed();assert.match(texts(rows[0]),/Answer q/);assert.doesNotMatch(texts(rows[1]),/Answer/);
finished=true;console.log('agents_now_test: ok');
})().catch(e=>{console.error(e);process.exitCode=1;finished=true});
