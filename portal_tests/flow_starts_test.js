// node portal_tests/flow_starts_test.js (hub_tests/flows_cases.py runs it)
// Hub 1.242.0 (static/js/flow-starts.js, rule-tries.js): the flow editor's Start by itself is off until Turn on, sends the schedule as a routine does,
// refuses while the steps are not saved, shows what it waits for and why it did not start, and tries settings over the past without saving them;
// a rule, saved or still being written, is tried over the past and explains itself, with text from events set as text.
const assert=require('node:assert/strict'),fs=require('node:fs');
const {env,settle}=require('./portal_data_env.js');
const off={routine:'r1',flow:true,on:false,schedule:'',tz:'',utc_offset:null,on_save:false,paths:[],quiet:10,max_day:4,only_new:false,off_why:'',by:'',plan:{kind:'',minutes:null,days:[],at:''},when:'',next_run:null,note:'',limits:{max_day:[1,24,4],quiet:[1,240,10],days:[1,60,14]},held:'',waiting:null,rules:[],log:[],started_today:0};
const on={...off,on:true,schedule:'daily 02:00',on_save:true,plan:{kind:'at',minutes:null,days:['mon','tue','wed','thu','fri','sat','sun'],at:'02:00'},when:'Every day at 02:00 (UTC)',next_run:2e9,held:'Its last run is still going',waiting:{revision:7,since:1,at:2e9},started_today:1,
  rules:[{id:'er_1',sentence:'When a deploy fails, start the flow',on:false}],log:[{id:2,at:1,how:'save',state:'nomatch',detail:'Revision 6: It changed <b>x</b>',revision:6,run:'',run_state:'',times:1},{id:1,at:1,how:'schedule',state:'started',detail:'',revision:5,run:'rf_1',run_state:'done',times:1}]};
const routines=fs.readFileSync(__dirname+'/../static/js/routines.js','utf8'),cut=(a,b)=>routines.slice(routines.indexOf(a),routines.indexOf(b));
const pre=cut('const ROUTINE_DAYS','const RUN_STATUS')+cut('function routineField','function routineInput')+cut('function routineSchedule','function routineForm')+'var saved=true;';
const last=(p,op)=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='${op}').pop()||null)`));
const start=async g=>{const p=env(['js/flow-starts.js'],{pre});p.run(`var g=${JSON.stringify(g)};auto=(op,a)=>op==='flow_starts_get'?g:op==='flow_starts_set'?{...g,on:a.on,next_run:2e9}:op==='flow_starts_try'?{days:a.days,looked_from:1,held_from:5,cut:false,starts:2,left_out:1,rows:[{at:3,how:'save',what:'For revision 3',state:'start',why:''},{at:2,how:'save',what:'Revision 2 was saved',state:'nomatch',why:'It changed README.md'}],more:0,next:[2e9],does:'Each start would add 1 task to the board: Build it'}:[]`);p.run('var box=flowStartsPart({id:"r1",name:"Nightly"},()=>saved);$("main")?.append(box)');p.main.append(p.run('box'));await settle();return p};
(async()=>{
  let p=await start(off),box=p.run('box');
  assert.match(p.flat(box),/Start by itself: off/);assert.match(p.flat(box),/Now it runs only when you press Run it now/);assert(!p.button(box,'Turn off'));
  const sel=p.walk(box).find(n=>n.tag==='select'),hiddenText=n=>{for(;n;n=n.parentNode)if(n.hidden)return true;return false};
  sel.value='every';sel.onchange();const every=p.walk(box).find(n=>n.type==='number');assert(!hiddenText(every));every.value='12';const unit=p.walk(box).filter(n=>n.tag==='select')[1];unit.value='h';
  p.run('saved=false');const form=p.walk(box).find(n=>n.tag==='form');form.onsubmit();await settle();assert.match(p.run('toasts.pop()'),/Save the flow first/);assert.equal(last(p,'flow_starts_set'),null);
  p.run('saved=true');form.onsubmit();await settle();let a=last(p,'flow_starts_set')[1];assert.equal(a.on,true);assert.equal(a.schedule,'every 12h');assert.equal(a.on_save,false);assert.equal(a.max_day,4);assert(a.tz);
  p=await start(on);box=p.run('box');let t=p.flat(box);
  assert.match(t,/Starts by itself: every day at 02:00 \(utc\), and after a save/i);assert.match(t,/Revision 7 was saved: it starts once the project is quiet/);assert.match(t,/It would not start now: Its last run is still going/);assert.match(t,/start the flow \(off\)/);assert.match(t,/It changed <b>x<\/b>/);assert.match(t,/the run ended well/);assert(!p.walk(box).some(n=>n.tag==='b'));
  p.button(box,'Try it over').onclick();await settle();t=p.flat(box);assert.match(t,/It would have started 2 times in the last 14 days/);assert.match(t,/Nothing was started/);assert.match(t,/no match/);assert.equal(last(p,'flow_starts_set'),null);assert.equal(last(p,'flow_starts_try')[1].days,14);
  p.button(box,'Turn off').onclick();await settle();assert.equal(last(p,'flow_starts_set')[1].on,false);
  // rules
  const q=env(['js/event-rules.js','js/rule-tries.js'],{ids:{'event-rules':'div'}});
  q.run(`var io={edit:true,past:true,call:async(op,a)=>{calls.push([op,a]);return op==='history'?{back:a.back,looked_from:1,held_from:null,cut:false,runs:1,left:1,then:'board',rows:[{at:2,what:'"<i>Paint</i>" finished',state:'would',why:'',title:'Follow up',text:'> Task: <i>Paint</i>'},{at:1,what:'x',state:'skipped',why:'its cool-down'}],more:0}:{looked:5,now:'This rule is off',quiet:null,rows:[{at:1,what:'Revision 2 was saved',state:'nomatch',detail:'It changed README.md'}]}},again(){},wait:busyHandler,say(){},time:x=>el('span','t'+x),undone(){}};
   var got={project:'A',on:true,rules:[{id:'e1',when:'done',then:'flow',flow:'r1',sentence:'When x, start the flow',enabled:true,off_why:'',cooldown:30,max_day:10,paths:[],watch:'',days:14,title:'',text:'',routine:'',priority:2,by:'',runs:[],ran_today:0,held_today:{},last_held:null}],
    choices:{when:[{id:'done',name:'Done',places:['project','task'],alert_places:['project','task'],title_places:['project'],title:'T'}],then:[{id:'board',name:'Board',refused:''},{id:'flow',name:'Start a flow',refused:''}],routines:[],flows:[{id:'r1',name:'Nightly',on:true}],limits:{rules:20,title:160,text:4000,alert:280,cooldown:[1,10080,30],max_day:[1,100,10],days:[1,365,14]}}};
   eventRulesDraw($('event-rules'),got,io)`);
  q.button('event-rules','Why').onclick();await settle();let r=q.flat('event-rules');assert.match(r,/It would not run now: This rule is off/);assert.match(r,/It changed README\.md/);
  q.button('event-rules','Try it over').onclick();await settle();r=q.flat('event-rules');assert.match(r,/It would have run once in the last 14 days/);assert.match(r,/no record of this kind/);assert.match(r,/<i>Paint<\/i>/);assert(!q.walk(q.nodes['event-rules']).some(n=>n.tag==='i'));assert.deepEqual(last(q,'history')[1],{id:'e1',back:14});
  q.button('event-rules','Edit').onclick();await settle();const f=q.walk(q.nodes['event-rules']).find(n=>n.tag==='form');assert.match(q.flat(f),/It starts one run of the flow/);
  q.button(f,'Try it over').onclick();await settle();const h=last(q,'history')[1];assert.equal(h.then,'flow');assert.equal(h.flow,'r1');assert(!('enabled' in h));assert(!('text' in h));
  console.log('flow starts ok');
})().catch(e=>{console.error(e);process.exit(1)});
