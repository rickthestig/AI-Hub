// node portal_tests/local_undo_test.js (hub_tests/local_undo_cases.py runs it)
// Hub 1.266.0 (static/js/local-undo.js): a computer's part in its Details (what it keeps, on or off, delete), a project's tool (pick a moment, beside the
// folder or in place after a count and a yes), requests that wait for a computer that is off, a late answer, an older hub, and a person's own page.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const NOW=1000000,m=(n,at,o={})=>({n,at,seen:at,files:12,bytes:100,whole:true,...o});
const ask=(id,how,state,o={})=>({id,how,folder:'f1',project:'p1',moment:3,moment_at:NOW-600,state,note:'',result:{},by:'',made:NOW-20,done:state==='asked'?null:NOW-5,...o});
const pc=(o={})=>({device:'k1',name:'laptop',on:true,days:7,gb:2,remote:true,stopped:'',bytes:180<<20,said:NOW-9,seen:NOW-9,awake:true,folders:[{id:'f1',project:'p1',name:'Shop',moments:[m(3,NOW-601,{seen:NOW}),m(2,NOW-9000,{whole:false,files:1})]}],asks:[],...o});
const brief=(o={})=>pc({folders:[{id:'f1',project:'p1',name:'Shop',count:14,first:NOW-9000,seen:NOW}],...o}),got=(...computers)=>({now:NOW,yes:3600,computers});
const PRE=`var timers=[];var setTimeout=(f,ms)=>{timers.push([ms,f]);return timers.length},clearTimeout=()=>{},setInterval=()=>0;function fmtDateTime(t){return 'T'+Math.round(t-${NOW})}`;
function make(answer,{ids={},pre=''}={}){
  const p=env([],{pre:'var window=globalThis;'+PRE+pre,ids});p.next=a=>p.run(`auto=op=>/local_undo$/.test(op)?${JSON.stringify(a)}:undefined`);p.next(answer);p.load('js/local-undo.js');
  p.tool=async()=>{const out=p.run("el('div')");p.main.append(out);p.context=out;p.run('globalThis').theOut=out;p.run("theDone=window.localUndo.tool(theOut,'p1')");await settle();return out};
  p.held=op=>p.run(`held[${JSON.stringify(op)}]||[]`);p.sent=op=>JSON.parse(JSON.stringify(p.held(op).map(x=>x.a)));p.let=async(op,i,v)=>{p.held(op)[i].y(v);await settle()};p.last=async()=>{p.run('timers.at(-1)[1]()');await settle()};
  p.pick=async(s,v)=>{s.value=v;s.onchange&&s.onchange();await settle()};p.tags=(n,t)=>p.walk(n).filter(x=>x.tag===t);return p;
}
async function details(){
  const p=make(got(brief())),box=p.run("el('div')");p.main.append(box);p.run('globalThis').b=box;p.run("window.localUndo.into('k1',b);window.localUndo.load()");await settle();
  assert.match(p.flat(box),/Undo on this computer/);assert.match(p.flat(box),/14 moments, 180 MB, since T-9000\. It keeps 7 days and at most 2 GB, for itself alone\./);
  p.next(got(brief({asks:[ask('a1','off','asked',{folder:'',project:''})]})));const off=p.button(box,'Turn off');off.onclick();await settle();assert.match(p.run('asked[0].text'),/keeps no new moments/);assert.deepEqual(p.sent('local_undo_ask'),[{device:'k1',how:'off'}]);assert.equal(off.disabled,true,'one press at a time');
  await p.let('local_undo_ask',0,ask('a1','off','asked'));assert.match(p.flat(box),/Asked laptop\. That can take a minute\./);assert.equal(p.button(box,'Turn off').disabled,true);assert.equal(p.run('timers.at(-1)[0]'),3000);
  p.next(got(brief({on:false,asks:[ask('a1','off','done',{note:'Undo is off there now.'})]})));await p.last();assert.match(p.flat(box),/Off: nothing new is kept\. From before: 14 moments/);assert.match(p.flat(box),/Undo is off there now\./);assert(p.button(box,'Turn on')===off,'the focus stays');
  p.button(box,'Turn on').onclick();await settle();assert.equal(p.run('asked.length'),1,'turning it on asks nothing');assert.equal(p.sent('local_undo_ask')[1].how,'on');
}
async function detailsOther(){
  for(const [x,want] of [[got(),/keeps no moments yet.*aihub-1\.98\.0/],[got(brief({folders:[],bytes:0})),/No moment yet: it keeps one when/],[got(brief({stopped:'disk'})),/Paused now: its disk is nearly full/],[got(brief({remote:false})),/takes no requests from here/],[got(brief({stopped:'python'})),/no sqlite3/]]){
    const p=make(x),box=p.run("el('div')");p.main.append(box);p.run('globalThis').b=box;p.run("window.localUndo.into('k1',b);window.localUndo.load()");await settle();assert.match(p.flat(box),want);
    if(x.computers[0]&&!x.computers[0].remote||!x.computers.length)assert.equal(p.tags(box,'div').find(d=>d.classList.contains('actions')).hidden,true);
  }
  const p=make(got(brief())),box=p.run("el('div')");p.main.append(box);p.run('globalThis').b=box;p.run("window.localUndo.into('k1',b);window.localUndo.load();answer=async()=>false");await settle();p.button(box,'Delete its moments').onclick();await settle();assert.equal(p.sent('local_undo_ask').length,0);assert.equal(p.run('asked[0].danger'),true);
  const no=make(got(brief()),{pre:'function portalMay(){return false}'}),b2=no.run("el('div')");no.run('globalThis').b=b2;no.run("window.localUndo.into('k1',b);window.localUndo.load()");await settle();assert.equal(b2.children.length,0);assert.equal(no.run('calls.length'),0);
}
async function beside(){
  const p=make(got(pc())),out=await p.tool();const [where,when]=p.tags(out,'select');assert.equal(where.children.length,1);assert.equal(when.children.length,2);assert.match(when.children[0].textContent,/T-601, 12 files, unchanged until T0/);assert.match(when.children[1].textContent,/T-9000, 1 file, not complete/);
  assert.equal(p.tags(out,'label').find(l=>l.textContent==='Computer').htmlFor,where.id);await p.pick(when,'2');p.next(got(pc({awake:false,asks:[ask('a1','beside','asked',{moment:2})]})));p.button(out,'Bring back into a folder beside it').onclick();await settle();
  assert.deepEqual(p.sent('local_undo_ask'),[{device:'k1',how:'beside',folder:'f1',moment:2}]);await p.let('local_undo_ask',0,ask('a1','beside','asked'));assert.match(p.flat(out),/Waits for laptop, which is not on now\. It is dropped after 7 days\./);assert.equal(p.run('timers.at(-1)[0]'),15000);assert.equal(p.button(out,'Bring back in place').disabled,true);assert.equal(when.value,'2','what was picked stays');
  p.button(out,'Take it back').onclick();await settle();assert.deepEqual(p.sent('local_undo_cancel'),[{id:'a1'}]);p.next(got(pc({asks:[ask('a1','beside','failed',{note:'Taken back'})]})));await p.let('local_undo_cancel',0,{});assert.match(p.flat(out),/Not done: Taken back\./);assert.equal(p.button(out,'Bring back in place').disabled,false);
}
async function inPlace(){
  const p=make(got(pc())),out=await p.tool();const counted=ask('c1','count','done',{note:'2 files go back to how they were, 1 file made since stays.',result:{change:2,back:0,mark:'x'}});
  p.next(got(pc({asks:[ask('c1','count','asked')]})));p.button(out,'Bring back in place').onclick();await settle();assert.equal(p.sent('local_undo_ask')[0].how,'count');await p.let('local_undo_ask',0,ask('c1','count','asked'));assert.equal(p.run('asked.length'),0,'no question before the computer counted');
  p.next(got(pc({asks:[counted]})));p.run('answer=async()=>false');await p.last();const q=p.run('asked[0]');assert.match(q.text,/laptop, as it was T-600: 2 files go back .* 1 file made since stays\. The computer keeps the folder as it is now first, so this can be undone\. The next save from there sends these files to the hub/);assert.equal(p.sent('local_undo_ask').length,1,'no is no');
  await p.run('theOut&&1');p.run('answer=async()=>true');p.next(got(pc({asks:[ask('d1','place','done',{note:'2 files back to how they were.'}),counted]})));p.button(out,'Bring back these files in place').onclick();await settle();assert.deepEqual(p.sent('local_undo_ask')[1],{device:'k1',how:'place',folder:'f1',moment:3,count:'c1'});await p.let('local_undo_ask',1,ask('d1','place','asked'));
  assert.match(p.flat(out),/2 files back to how they were\./);assert.equal(p.button(out,'Bring back these files in place'),undefined,'a yes counts once');assert.equal(p.run('asked.length'),2);
}
async function countsThatAreNoQuestion(){
  for(const a of [ask('c1','count','done',{note:'Nothing differs from that moment.',result:{change:0,back:0,mark:'x'}}),ask('c1','count','done',{done:NOW-4000,note:'old',result:{change:1,mark:'x'}}),ask('c1','count','failed',{note:'That moment is not there any more'})]){const p=make(got(pc({asks:[a]}))),out=await p.tool();assert.equal(p.button(out,'Bring back these files in place'),undefined,a.note);assert(p.flat(out).includes(a.note))}
  const p=make(got(pc({asks:[ask('c1','count','done',{note:'1 file goes back.',result:{change:1,back:0,mark:'x'}})]}))),out=await p.tool();assert.equal(p.run('asked.length'),0,'a count from before is offered, not asked');assert(p.button(out,'Bring back these files in place'));
}
async function empty(){
  const p=make(got()),out=await p.tool();assert.match(p.flat(out),/No computer keeps moments of this project yet\..*when|by itself each time an agent starts/);assert.equal(p.tags(out,'div').find(d=>d.classList.contains('undo-bring')).hidden,true);
  const two=make(got(pc({person:'Ann',folders:[...pc().folders,{id:'f2',project:'p1',name:'Shop',moments:[m(1,NOW-50)]}]}))),o=await two.tool(),[w]=two.tags(o,'select');assert.deepEqual([...w.children].map(x=>x.textContent),['laptop (Ann), folder 1','laptop (Ann), folder 2']);await two.pick(w,'k1/f2');assert.equal(two.tags(o,'select')[1].children.length,1);
  const r=make(got(pc({remote:false}))),x=await r.tool();assert.match(r.flat(x),/On that computer: aihub\.py undo/);assert.equal(r.button(x,'Bring back in place').disabled,true);
}
async function lateAndFaults(){
  const p=make(got(pc())),out=await p.tool();p.button(out,'Bring back into a folder beside it').onclick();await settle();p.held('local_undo_ask')[0].n(Error('This computer has another undo request to answer first'));await settle();assert.match(p.run('toasts').join(),/another undo request/);assert.equal(p.button(out,'Bring back into a folder beside it').disabled,false,'and it can be pressed again');
  const q=make(got());q.run('auto=()=>undefined');const box=q.run("el('div')");q.main.append(box);q.run('globalThis').b=box;q.run("window.localUndo.into('k1',b);window.localUndo.load();window.localUndo.load()");await settle();await q.let('local_undo',1,got(brief()));await q.let('local_undo',0,got());assert.match(q.flat(box),/14 moments/,'a late answer changes nothing');
  const old=make(got());old.run("auto=()=>{throw Error('Unknown operation')}");const b3=old.run("el('div')");old.run('globalThis').b=b3;old.run("window.localUndo.into('k1',b);window.localUndo.load()");await settle();assert.equal(old.run('toasts').length,0);
}
async function ownPage(){
  const ids={'me-undo-panel':'section','me-undo-bring':'div','me-undo':'div'},p=make(got(pc()),{ids});await settle();assert.equal(p.nodes['me-undo-panel'].hidden,false);assert.match(p.flat('me-undo-bring'),/Shop on laptop/);assert.match(p.flat('me-undo'),/2 moments, 180 MB, since T-9000/);
  p.button('me-undo-bring','Bring back into a folder beside it').onclick();await settle();assert.equal(p.run('calls').at(-1)[0],'me_local_undo_ask');
  const none=make(got(),{ids});await settle();assert.equal(none.nodes['me-undo-panel'].hidden,true);
}
(async()=>{for(const f of [details,detailsOther,beside,inPlace,countsThatAreNoQuestion,empty,lateAndFaults,ownPage]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('local-undo.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
