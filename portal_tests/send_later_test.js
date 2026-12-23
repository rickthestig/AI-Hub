// node portal_tests/send_later_test.js (hub_tests/flows_cases.py runs it)
// Hub 1.242.0 (static/js/send-later.js): the times offered are in the person's own zone, clock changes included; Later sits beside Send task and
// keeps the form until the hub has it; the list says what waits and what became of the rest, with Change, Send now and Cancel (with Undo).
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const last=(p,op)=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='${op}').pop()||null)`));
const start=(o={})=>{const p=env(['js/send-later.js'],{pre:'var made=null;currentView="connections";'+(o.pre||''),ids:{'prompt-form':'form'}});p.run('auto=(op,a)=>({later_options:{resets:[]},later_list:{waiting:[],past:[]},send_later:{id:"s1",to_label:"Box",at:2e9}})[op]');return p};
const row=(o={})=>({id:'s1',kind:'at',at:Date.now()/1000+7200,tz:'UTC',routine:'',name:'Do it',prompt:'Do it',to:'k1',to_label:'Box',agent:'',limit_agent:'',state:'waiting',detail:'',handoff:'',status:'',by:'You (portal)',sent:null,...o});
(async()=>{
  { // zones: the same wall time is another moment, and a time the clocks skip is the one after
    const p=start(),at=(d,t,z)=>p.run(`laterEpoch('${d}','${t}','${z}')`);
    assert.equal(at('2027-01-10','22:00','Europe/Berlin'),Date.UTC(2027,0,10,21)/1000);assert.equal(at('2027-07-10','22:00','America/Chicago'),Date.UTC(2027,6,11,3)/1000);
    assert.equal(at('2027-03-14','02:30','America/Chicago'),Date.UTC(2027,2,14,8,30)/1000);assert.equal(at('2027-11-07','03:00','America/Chicago'),Date.UTC(2027,10,7,9)/1000);assert.equal(at('2027-10-31','12:00','Asia/Kolkata'),Date.UTC(2027,9,31,6,30)/1000);
    assert(Number.isNaN(at('','22:00','UTC')));
    const names=(iso)=>JSON.parse(p.run(`JSON.stringify(laterChoices(${Date.parse(iso)/1000},'UTC').map(c=>[c.id,c.at]))`));
    assert.deepEqual(names('2027-01-13T10:00:00Z').map(x=>x[0]),['tonight','morning','monday']);assert.equal(names('2027-01-13T10:00:00Z')[2][1],Date.UTC(2027,0,18,8)/1000);
    assert.deepEqual(names('2027-01-13T23:00:00Z').map(x=>x[0]),['morning','monday']);assert.deepEqual(names('2027-01-17T10:00:00Z').map(x=>x[0]),['tonight','morning']);   // Sunday: tomorrow is Monday
  }
  { // Later beside Send task: asks first, keeps the words until the hub has them
    const p=start();p.run(`var words='';laterAttach($('prompt-form'),()=>({prompt:words,to:'k1',agent:'codex'}),()=>{words=''})`);
    p.button('prompt-form','Later…').onclick();await settle();assert.equal(p.run('toasts.pop()'),'Write the task first.');
    p.run('words="Paint";auto=(op)=>op==="later_options"?{resets:[{agent:"codex",at:2e9,out:true,left:0}]}:op==="send_later"?(()=>{throw Error("The hub keeps up to 100 for later: cancel one first")})():{waiting:[],past:[]}');
    p.button('prompt-form','Later…').onclick();await settle();const d=p.nodes['later-dialog'];assert.equal(d.open,true);assert.match(p.flat(d),/When codex's usage limit resets/);assert.match(p.flat(d),/up to 12 hours later/);
    p.button(d,'Send later').onclick();await settle();assert.equal(p.run('words'),'Paint');assert.match(p.run('toasts.pop()'),/cancel one first/);assert.equal(d.open,true);
    p.run('auto=(op)=>op==="send_later"?{to_label:"Box",at:2e9}:{waiting:[],past:[],resets:[]}');const pick=p.walk(d).find(n=>n.tag==='select');pick.value='reset0';pick.onchange();
    p.button(d,'Send later').onclick();await settle();assert.equal(last(p,'send_later')[1].kind,'reset');assert(!('at' in last(p,'send_later')[1]));assert.equal(p.run('words'),'');assert.equal(d.open,false);
  }
  { // a day and time that has passed is refused before anything is sent
    const p=start();p.run(`laterAsk({routine:'r1',name:'Tidy',to:'k1',agent:''})`);await settle();const d=p.nodes['later-dialog'],pick=p.walk(d).find(n=>n.tag==='select'),[day,time]=p.walk(d).filter(n=>n.tag==='input');
    pick.value='own';pick.onchange();day.value='2020-01-01';time.value='10:00';p.button(d,'Send later').onclick();await settle();assert.match(p.run('toasts.pop()'),/That time has passed/);assert.equal(last(p,'send_later'),null);
    pick.value='morning';p.button(d,'Send later').onclick();await settle();const a=last(p,'send_later')[1];assert.equal(a.routine,'r1');assert(a.at>p.run('Date.now()/1000')&&!('prompt' in a));
  }
  { // the list
    const p=start();p.run('currentView="connections"');p.run(`var list=${JSON.stringify({waiting:[row()],past:[row({id:'s2',state:'missed',name:'Old',detail:'The hub was off at that time, and came back more than 12 hours later, so it was not sent. Send it now or pick another time'}),row({id:'s3',state:'sent',name:'Gone',sent:2e9})]})};auto=(op)=>op==='later_list'?list:{state:'sent',to_label:'Box',resets:[]}`);
    p.run('laterRefresh(true)');await settle();const box=p.nodes['later-list'];assert.match(p.flat(box),/Sent later \(1 waiting\)/);assert.match(p.flat(box),/The hub was off at that time/);
    const rows=p.walk(box).filter(n=>n.classList.contains('later-row')),names=r=>p.walk(r).filter(n=>n.tag==='button').map(n=>n.textContent);
    assert.deepEqual(rows.map(names),[['Change','Send now','Cancel'],['Pick a new time','Send now'],[]]);
    p.button(rows[0],'Cancel').onclick();await settle();assert.deepEqual(last(p,'later_cancel')[1],{id:'s1'});p.button(rows[1],'Send now').onclick();await settle();assert.deepEqual(last(p,'later_now')[1],{id:'s2'});
    p.run('list={waiting:[],past:[]};laterRefresh(true)');await settle();assert.equal(p.main.contains(box),false);   // nothing kept: nothing shows
  }
  { // board work: no time unless one is picked, and the part shows only while it still waits
    const p=start();assert.equal(p.run('JSON.stringify(laterTaskField().get())'),'{}');assert.equal(p.run('laterTaskPart({status:"underway",kind:"task"}).length'),0);assert.equal(p.run('laterTaskPart({status:"todo",kind:"task",id:"b",not_before:null}).length'),3);
  }
  console.log('send later ok');
})().catch(e=>{console.error(e);process.exit(1)});
