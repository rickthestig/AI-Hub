// node portal_tests/wake_up_test.js (hub_tests/wake_up_cases.py runs it)
// Hub 1.258.0 (static/js/wake-up.js): a computer that allows it has Wake it and says how the try goes; the page looks again while it goes on; by itself
// with quiet hours; an older hub, a late answer and a person's own page.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const pc=(o={})=>({pc:'pc-1',name:'laptop',awake:false,last_seen:1,can_be_woken:true,sends:false,card:{name:'eth0',link:'cable',armed:'yes',ends:'00:0f'},via:['server'],why:'',rule:{by_itself:false,quiet_from:'22:00',quiet_to:'07:00',tz:''},last:null,...o});
const got=(...computers)=>({now:1000,computers,reasons:['A cable helps','Look in the BIOS'],quiet:['22:00','07:00']}),tried=(state,o={})=>({id:'wk_1',state,via:'server',by_itself:false,by:'',at:990,sent_at:null,woke_at:null,took:null,note:'',...o});
const PRE=`var timers=[];window.wakeUp=undefined;var setTimeout=(f,ms)=>{timers.push([ms,f]);return timers.length},clearTimeout=()=>{},setInterval=()=>0;function displayZone(){return 'Europe/Berlin'}`;
function make(answer,{pre='',ids={'wake-how':'details'}}={}){
  const p=env([],{pre:'var window=globalThis;'+PRE+pre,ids});p.run(`auto=op=>op==='computer_wakes'||op==='me_computer_wakes'?${JSON.stringify(answer)}:undefined`);p.load('js/wake-up.js');
  p.slot=id=>{const s=p.run(`window.wakeUp.slot(${JSON.stringify(id)})`);p.main.append(s);return s};p.next=a=>p.run(`auto=op=>/computer_wakes$/.test(op)?${JSON.stringify(a)}:undefined`);p.show=async()=>{p.run('window.wakeUp.load()');await settle()};
  return p;
}
async function press(){
  const p=make(got(pc())),s=p.slot('pc-1');await p.show();assert.match(p.flat(s),/Asleep or off\. server can wake it\./);assert.match(p.flat(s),/When work waits: ask me/);assert.equal(p.nodes['wake-how'].hidden,true);
  const b=p.button(s,'Wake it');assert.equal(b.getAttribute('aria-label'),'Wake it: laptop');p.next(got(pc({last:tried('asked')})));b.onclick();await settle();assert.equal(b.disabled,true);const c=p.run('held.computer_wake[0]');assert.equal(JSON.stringify(c.a),'{"id":"pc-1"}');c.y({});await settle();
  assert.match(p.flat(s),/server is asked to send the signal/);assert.equal(p.button(s,'Waking it').disabled,true);
  const look=async a=>{p.next(a);const t=p.run('timers').at(-1);assert.equal(t[0],3000);t[1]();await settle()};
  await look(got(pc({last:tried('sent',{sent_at:995})})));assert.match(p.flat(s),/Signal sent from server\. Waiting for laptop\./);
  const n=p.run('timers').length;await look(got(pc({awake:true,last:tried('awake',{woke_at:999,took:48})})));assert.match(p.flat(s),/Awake, it took 48 seconds\./);assert.equal(p.button(s,/Wak/),undefined);assert.equal(p.run('timers').length,n,'nothing goes on, so it looks no more');
}
async function failures(){
  const p=make(got(pc({last:tried('no_answer')})));const s=p.slot('pc-1');await p.show();assert.match(p.flat(s),/No answer after 3 minutes\. server sent the signal\./);assert.match(p.flat(s),/What it can be/);assert.match(p.flat(s),/Look in the BIOS/);assert(p.button(s,'Wake it'));
  p.next(got(pc({last:tried('failed',{note:'server did not take the request'})})));await p.show();assert.match(p.flat(s),/Not sent: server did not take the request\./);
  p.next(got(pc({last:tried('no_answer',{at:1000-7200})})));await p.show();assert.doesNotMatch(p.flat(s),/No answer/);
  p.next(got(pc({via:[],why:'None of the computers that may wake it is on now: server.'})));await p.show();assert.match(p.flat(s),/is on now: server/);assert.equal(p.button(s,'Wake it'),undefined);
  // an error of the press is said, and the button works again
  p.next(got(pc()));await p.show();p.button(s,'Wake it').onclick();await settle();p.run("held.computer_wake[0].n(Error('laptop is awake'))");await settle();assert.match(p.run('toasts').join(),/laptop is awake/);assert.equal(p.button(s,'Wake it').disabled,false);
  p.next(got(pc({can_be_woken:false,sends:true}),pc({pc:'pc-2'})));await p.show();assert.match(p.flat(s),/May wake your other computers/);assert.equal(p.button(s,'Wake it'),undefined);
  p.next(got());await p.show();assert.equal(s.children.length,0);assert.equal(p.nodes['wake-how'].hidden,false,'nobody uses it: how to begin');
}
async function byItself(){
  const p=make(got(pc()));const s=p.slot('pc-1');await p.show();const boxes=()=>p.walk(s).filter(n=>n.tag==='input'),[ask,self,from,to]=boxes();assert.equal(ask.checked,true);assert.equal(from.value,'22:00');assert.equal(p.walk(s).find(n=>n.classList.contains('wake-hours')).hidden,true);
  // a try that goes on is still said while somebody is in the form
  p.document.activeElement=from;p.document.activeElement.tagName='INPUT';p.next(got(pc({last:tried('asked')})));await p.show();assert.match(p.flat(s),/is asked to send/);assert.equal(boxes()[2],from);p.document.activeElement=null;
  ask.checked=false;self.checked=true;self.onchange();await settle();assert.equal(JSON.stringify(p.run('held.computer_wake_set[0].a')),JSON.stringify({id:'pc-1',by_itself:true,quiet_from:'22:00',quiet_to:'07:00',tz:'Europe/Berlin'}));p.run("held.computer_wake_set[0].y({by_itself:true,quiet_from:'22:00',quiet_to:'07:00',tz:''})");await settle();
  assert.match(p.flat(s),/When work waits: wake it by itself, not between 22:00 and 07:00/);from.value='';from.onchange();await settle();assert.equal(p.run('held.computer_wake_set.length'),1,'half of the hours is not sent');to.value='';to.onchange();await settle();assert.equal(p.run('held.computer_wake_set.length'),2);
}
async function changedMeanwhile(){
  // the choice is changed while a look is on its way during a try: the page still says what became of the try, and looks again
  const p=make(got(pc({last:tried('sent',{sent_at:995})})));const s=p.slot('pc-1');await p.show();const timers=()=>p.run('timers').length,box=()=>p.walk(s).filter(n=>n.tag==='input'),line=()=>p.walk(s).find(n=>n.classList.contains('wake-rule')).children[0].textContent;let n=timers();
  p.run('auto=()=>undefined;timers.at(-1)[1]()');await settle();const [ask,self]=box();ask.checked=false;self.checked=true;self.onchange();await settle();p.run("held.computer_wake_set[0].y({by_itself:true,quiet_from:'22:00',quiet_to:'07:00',tz:''})");await settle();
  p.run(`held.computer_wakes[0].y(${JSON.stringify(got(pc({last:tried('sent',{sent_at:995,via:'desk'})})))})`);await settle();assert.equal(timers(),n+1,'it looks again');assert.match(p.flat(s),/Signal sent from desk/);assert.match(line(),/wake it by itself/,'a look from before the change does not take it back');assert.equal(box()[1].checked,true);
  p.next(got(pc({awake:true,last:tried('awake',{woke_at:999,took:4})})));p.run('timers.at(-1)[1]()');await settle();assert.match(p.flat(s),/Awake, it took 4 seconds/);assert.match(line(),/ask me/,'and one from after it says how it is');
}
async function oneAtATime(){
  const p=make(got(pc()));const s=p.slot('pc-1');await p.show();const [ask,self,from,to]=p.walk(s).filter(n=>n.tag==='input'),sent=()=>p.run('held.computer_wake_set').map(x=>x.a.by_itself+' '+x.a.quiet_from+' '+x.a.quiet_to),yes=(i,f,t='07:00',by=true)=>p.run(`held.computer_wake_set[${i}].y({by_itself:${by},quiet_from:'${f}',quiet_to:'${t}',tz:''})`);
  ask.checked=false;self.checked=true;self.onchange();from.value='20:00';from.onchange();from.value='21:30';from.onchange();await settle();assert.deepEqual([...sent()],['true 22:00 07:00'],'one is on its way at a time');
  yes(0,'22:00');await settle();assert.equal(from.value,'21:30','an answer does not undo what was typed since');assert.deepEqual([...sent()],['true 22:00 07:00','true 21:30 07:00'],'then the newest, and not the one between');yes(1,'21:30');await settle();assert.equal(from.value,'21:30');assert.match(p.flat(s),/not between 21:30 and 07:00/);assert.equal(p.run('toasts').length,1);
  from.value='';from.onchange();await settle();assert.equal(sent().length,2);assert.match(p.flat(s),/Give both hours, or neither\. Not saved yet\./);await p.show();assert.equal(from.value,'','a look leaves it as it is');
  self.checked=false;ask.checked=true;ask.onchange();await settle();assert.equal(sent()[2],'false  ','Ask me needs no hours');yes(2,'21:30','07:00',false);await settle();assert.equal(from.value,'21:30','the boxes show what the hub has');assert.doesNotMatch(p.flat(s),/Give both hours/);
  self.checked=true;ask.checked=false;self.onchange();await settle();p.document.activeElement=self;p.document.activeElement.tagName='INPUT';p.run("held.computer_wake_set[3].n(Error('no connection'))");await settle();assert.equal(ask.checked,true,'refused: the choice is not shown as made');assert.match(p.run('toasts').join(),/no connection/);
}
async function staysPut(){
  const p=make(got(pc({last:tried('asked')})));const s=p.slot('pc-1');await p.show();const sum=p.walk(s).find(x=>x.tag==='summary'),state=p.walk(s).find(x=>x.getAttribute&&x.getAttribute('role')==='status');p.document.activeElement=sum;
  p.next(got(pc({last:tried('sent')})));await p.show();assert(p.walk(s).includes(sum),'the focus is not lost');assert(p.walk(s).includes(state),'a screen reader hears the new words');assert.match(state.textContent,/Signal sent/);
  p.next(got(pc({last:tried('no_answer')})));await p.show();const b=p.button(s,'Wake it');assert.equal(b.disabled,false);p.document.activeElement=b;await p.show();assert(p.button(s,'Wake it')===b);p.next(got(pc({awake:true})));await p.show();assert(p.document.activeElement===sum,'the button went, so the focus goes on');
  assert.match(p.flat(s),/the quick tasks it runs without asking/);p.next(got(pc({asks:true})));await p.show();assert.match(p.flat(s),/this computer asks before it runs one/);
}
async function lateAndOthers(){
  const p=make(got());const s=p.slot('pc-1');p.run('auto=()=>undefined;window.wakeUp.load();window.wakeUp.load()');await settle();p.run(`held.computer_wakes[1].y(${JSON.stringify(got(pc({name:'newer',via:['server']})))})`);await settle();p.run(`held.computer_wakes[0].y(${JSON.stringify(got())})`);await settle();assert(p.button(s,'Wake it'),'an answer that comes late does not take it away');
  const old=make(got());const t=old.slot('pc-1');old.run("auto=()=>{throw Error('Unknown operation')}");await old.show();assert.equal(t.children.length,0);assert.equal(old.run('toasts').length,0);
  const no=make(got(pc()),{pre:"function portalMay(){return false}"});no.slot('pc-1');await no.show();assert.equal(no.run('calls').length,0);
  const me=make(got(pc()),{ids:{'me-wake-panel':'section','me-wake':'div'}});await settle();assert.equal(me.nodes['me-wake-panel'].hidden,false);assert.match(me.flat('me-wake'),/laptop/);me.button('me-wake','Wake it').onclick();await settle();assert.equal(me.run('held.me_computer_wake.length'),1);
  const none=make(got(),{ids:{'me-wake-panel':'section','me-wake':'div'}});await settle();assert.equal(none.nodes['me-wake-panel'].hidden,true);
}
(async()=>{for(const f of [press,failures,byItself,changedMeanwhile,oneAtATime,staysPut,lateAndOthers]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('wake-up.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
