// node portal_tests/unsaved_test.js (hub_tests/unsaved_cases.py runs it)
// Hub 1.277.0 (static/js/unsaved.js): the fold on a project's Overview, the words for each state, Save it now with its question, an agent at work, a computer
// that is off, a late answer, another project meanwhile, Home's line, a computer's Details, an older hub, and a person's own page.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const NOW=1000000,row=(o={})=>({device:'k1',name:'Laptop',folder:'f1',folder_name:'shop',project:'p1',project_name:'Shop',revision:40,behind:3,changed:6,added:0,deleted:0,clash:0,since:NOW-80000,busy:false,part:false,seen:NOW-9,awake:true,late:false,saves:true,ask:null,...o});
const got=(folders=[row()],o={})=>({now:NOW,hours:24,choices:[0,12,24,72,168],folders,quiet:[],...o}),ask=(state,o={})=>({id:'us_1',state,note:'',revision:0,by:'',made:NOW-5,done:state==='asked'?null:NOW-2,...o});
const PRE=`var timers=[];var setTimeout=(f,ms)=>{timers.push([ms,f]);return timers.length},clearTimeout=()=>{},setInterval=()=>0;function fmtDateTime(t){return 'T'+Math.round(t-${NOW})}function fmtDate(t){return 'D'+Math.floor(t/86400)}`;
function make(answer,{ids={'pane-overview':'div','home-overview':'div'},pre=''}={}){
  const p=env([],{pre:'var window=globalThis;'+PRE+pre,ids});p.next=a=>p.run(`auto=op=>/^(unsaved_list|me_unsaved)$/.test(op)?${JSON.stringify(a)}:undefined`);p.next(answer);p.load('js/unsaved.js');
  p.held=op=>p.run(`held[${JSON.stringify(op)}]||[]`);p.sent=op=>JSON.parse(JSON.stringify(p.held(op).map(x=>x.a)));p.let=async(op,i,v)=>{p.held(op)[i].y(v);await settle()};p.last=async()=>{p.run('timers.at(-1)[1]()');await settle()};
  p.project=async(id='p1')=>{p.run(`current={id:${JSON.stringify(id)}}`);p.run('renderUnsaved()');await settle();return p.run("$('unsaved-overview')")};
  p.tags=(n,t)=>p.walk(n).filter(x=>x.tag===t);p.shown=(n,label)=>{const b=p.button(n,label);return b&&!b.hidden&&!b.parentNode.hidden?b:null};return p;
}
async function words(){
  const p=make(got()),box=await p.project();assert.equal(box.hidden,false);assert.match(p.flat(box),/Not saved yet: 6 files on Laptop/);assert.match(p.flat(box),/: 6 changed files not saved since yesterday then, at revision 40 \(3 behind\)\./);assert.equal(p.nodes['pane-overview'].children[0],box);
  const cases=[[{changed:0,behind:0,since:null},/: in step\./],[{changed:0,since:null},/: nothing unsaved, at revision 40 \(3 behind\)\./],[{changed:1,added:1,deleted:1,since:NOW-60},/3 files \(1 changed, 1 new, 1 deleted\) not saved since today then/],[{changed:0,added:1},/1 new file not saved/],
    [{part:true,since:NOW-900000},/at least 6 changed files not saved since T-900000/],[{clash:1},/1 file changed there and on the hub, and waits for a choice on that computer/],[{awake:false,seen:NOW-80000},/That is as of yesterday then: the computer is off/],[{busy:true},/An agent is at work there now/],[{changed:0,part:true,since:null},/not all looked at/]];
  for(const [o,want] of cases){const q=make(got([row(o)]));assert.match(q.flat(await q.project()),want)}
  const two=make(got([row(),row({folder:'f2',folder_name:'copy',changed:0,since:null,behind:0}),row({device:'k2',name:'Desktop',changed:2,person:'Ann'})])),b=await two.project();assert.match(two.flat(b),/Not saved yet: 8 files on Laptop and Desktop/);assert.match(two.flat(b),/Laptop, folder copy \| : in step/);assert.match(two.flat(b),/Desktop \(Ann\)/);
  const none=make(got([row({changed:0,since:null,behind:0})]));assert.match(none.flat(await none.project()),/Not saved yet: nothing/);
}
async function quiet(){
  const p=make(got([],{quiet:[{device:'k3',name:'Old one',why:'old'},{device:'k4',name:'Shy',why:'refuses'}]})),b=await p.project();assert.match(p.flat(b),/no computer says/);assert.match(p.flat(b),/client is too old to say/);assert.match(p.flat(b),/report_unsaved/);
  const e=make(got([]));assert.equal((await e.project()).hidden,true);const old=make(got());old.run("auto=()=>{throw Error('Unknown operation')}");assert.equal((await old.project()).hidden,true);assert.equal(old.run('toasts').length,0);
  const no=make(got(),{pre:'function portalMay(){return false}'});assert.equal(await no.project(),null);assert.equal(no.run('calls').length,0);
}
async function save(){
  const p=make(got()),b=await p.project();p.next(got([row({ask:ask('asked')})]));p.shown(b,'Save it now').onclick();await settle();const q=p.run('asked[0]');assert.match(q.title,/Save it now on Laptop\?/);assert.match(q.text,/6 changed files of the folder shop as a new revision.*Nothing is written over/);
  assert.deepEqual(p.sent('unsaved_save'),[{device:'k1',folder:'f1',anyway:false}]);assert.equal(p.button(b,'Save it now').disabled,true);await p.let('unsaved_save',0,{});assert.match(p.flat(b),/Asked Laptop to save/);assert.equal(p.shown(b,'Save it now'),null);assert(p.shown(b,'Take it back'));assert.equal(p.run('timers.at(-1)[0]'),3000);
  p.next(got([row({changed:0,since:null,behind:0,revision:44,ask:ask('done',{note:'Saved as revision 44.'})})]));await p.last();assert.match(p.flat(b),/Saved as revision 44\./);assert.match(p.flat(b),/: in step/);assert.equal(p.shown(b,'Take it back'),null);
  const n=make(got());n.run('answer=async()=>false');const nb=await n.project();n.shown(nb,'Save it now').onclick();await settle();assert.equal(n.sent('unsaved_save').length,0);
  const bad=make(got()),bb=await bad.project();bad.shown(bb,'Save it now').onclick();await settle();bad.held('unsaved_save')[0].n(Error('That computer does not have this folder any more'));await settle();assert.match(bad.run('toasts')[0],/does not have this folder/);assert.equal(bad.button(bb,'Save it now').disabled,false);
}
async function atWork(){
  const p=make(got([row({busy:true})])),b=await p.project();p.shown(b,'Save it now').onclick();await settle();assert.match(p.run('asked[0].title'),/still working there: save anyway/);assert.equal(p.sent('unsaved_save')[0].anyway,true);
  const w=make(got([row({ask:ask('working',{note:'An agent is still working there, so nothing was saved.'})})])),wb=await w.project();assert.equal(w.shown(wb,'Save it now'),null);assert.match(w.flat(wb),/nothing was saved/);w.shown(wb,'Save anyway').onclick();await settle();assert.equal(w.sent('unsaved_save')[0].anyway,true);
  const v=make(got([row({ask:ask('working',{note:'An agent is still working there, so nothing was saved.',done:NOW-3600})})])),vb=await v.project();assert.equal(!!v.shown(vb,'Save anyway'),false);assert.doesNotMatch(v.flat(vb),/still working/);v.shown(vb,'Save it now').onclick();await settle();assert.equal(v.sent('unsaved_save')[0].anyway,false,'that agent is long done');
}
async function off(){
  const p=make(got([row({awake:false})])),b=await p.project();p.shown(b,'Save it now').onclick();await settle();assert.match(p.run('asked[0].text'),/waits until it is back/);
  const w=make(got([row({awake:false,ask:ask('asked')})])),wb=await w.project();assert.match(w.flat(wb),/Waits until Laptop is back/);assert.equal(w.run('timers.at(-1)[0]'),15000);w.shown(wb,'Take it back').onclick();await settle();assert.deepEqual(w.sent('unsaved_cancel'),[{id:'us_1'}]);
  const r=make(got([row({saves:false})])),rb=await r.project();assert.equal(r.shown(rb,'Save it now'),null);assert.match(r.flat(rb),/"remote_save": false/);
}
async function late(){
  const p=make(got());p.run('auto=()=>undefined');p.run("current={id:'p1'};renderUnsaved()");await settle();p.run("current={id:'p2'};renderUnsaved()");await settle();assert.equal(p.held('unsaved_list').length,2);
  await p.let('unsaved_list',1,got([row({project:'p2',name:'Desk'})]));await p.let('unsaved_list',0,got());const b=p.run("$('unsaved-overview')");assert.match(p.flat(b),/Desk/);assert.doesNotMatch(p.flat(b),/Laptop/);
  p.run('renderUnsaved();renderUnsaved()');await settle();await p.let('unsaved_list',3,got([row({name:'New'})]));await p.let('unsaved_list',2,got([row({name:'Old'})]));assert.match(p.flat(b),/New/);
}
async function hours(){
  const p=make(got()),b=await p.project(),[s]=p.tags(b,'select');assert.equal(s.value,'24');assert.deepEqual([...s.children].map(o=>o.textContent),['never','12 hours','a day','3 days','a week']);s.value='0';s.onchange();await settle();assert.deepEqual(p.sent('unsaved_hours_set'),[{hours:0}]);await p.let('unsaved_hours_set',0,{});assert.match(p.run('toasts')[0],/says nothing/);
}
async function home(){   // 1.285.0: the row stands in Home's Needs attention (home_calm_test.js); pressing it opens the fold
  const p=make(got([row({late:true})]),{pre:'var opened=[];async function openProject(id){opened.push(id);current={id}}'});p.run("window.unsavedOpen('p1')");await settle(400);assert.deepEqual([...p.run('opened')],['p1']);assert.equal(p.run("$('unsaved-overview')").open,true);
}
async function details(){
  const all={...got([row(),row({device:'k2'})]),computers:[{device:'k1',name:'Laptop',on:true,refuses:false},{device:'k2',name:'Desk',on:false,refuses:false}]},p=make(all),box=p.run("el('div')");p.main.append(box);p.run('globalThis').b=box;p.run("window.unsavedWork.into('k1',b);window.unsavedWork.load()");await settle();
  assert.match(p.flat(box),/Not saved yet \| Shop/);assert.equal(p.tags(box,'li').length,1);p.button(box,'Turn off').onclick();await settle();assert.match(p.run('asked[0].text'),/forgets what is not saved/);assert.deepEqual(p.sent('unsaved_switch'),[{device:'k1',on:false}]);
  const o=make({...got([]),computers:[]}),b2=o.run("el('div')");o.main.append(b2);o.run('globalThis').b=b2;o.run("window.unsavedWork.into('k9',b);window.unsavedWork.load()");await settle();assert.match(o.flat(b2),/too old to say/);assert.equal(o.shown(b2,'Turn off'),null);
}
async function ownPage(){
  const ids={'me-unsaved-panel':'section','me-unsaved':'ul'},p=make({...got(),computers:[{device:'k1',name:'Laptop',on:true,refuses:false}]},{ids});await settle();assert.equal(p.nodes['me-unsaved-panel'].hidden,false);assert.match(p.flat('me-unsaved'),/Shop on Laptop/);p.button('me-unsaved','Save it now').onclick();await settle();assert.equal(p.run('calls').at(-1)[0],'me_unsaved_save');
  const n=make({...got([]),computers:[]},{ids});await settle();assert.equal(n.nodes['me-unsaved-panel'].hidden,true);
}
(async()=>{for(const f of [words,quiet,save,atWork,off,late,hours,home,details,ownPage]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('unsaved.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
