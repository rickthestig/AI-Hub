// node portal_tests/unsaved_live.js <hub address> <step> <json> (hub_tests/unsaved_cases.py runs it, one step after another, against its own local hub)
// Hub 1.277.0: the fold Not saved yet on a project's Overview (static/js/unsaved.js), asking that hub over /api/rpc as the portal does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json);
(async()=>{
  const p=env([],{now:Date.now(),pre:"var window=globalThis;var timers=[];var setTimeout=(f,ms)=>{timers.push(f);return timers.length},clearTimeout=()=>{},setInterval=()=>0;function fmtDateTime(t){return 'at '+Math.round(t)}",ids:{'pane-overview':'div'}});let busy=0;
  p.run('window').hubAsk=async(op,args)=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d}finally{busy--}};
  p.run("api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))};current={id:"+JSON.stringify(at.project)+",name:'Shop',revision:1,selected_revision:1}");
  p.load('js/unsaved.js');
  const tick=async()=>{for(let still=0;still<4;){await settle();await new Promise(r=>setTimeout(r,10));still=busy?0:still+1}};
  p.run('renderUnsaved()');await tick();const box=p.run("$('unsaved-overview')"),press=async label=>{const b=p.button(box,label);assert(b&&!b.hidden&&!b.disabled,label+': '+p.flat(box));b.onclick();await tick()};
  const steps={
    async save(){assert.match(p.flat(box),/laptop .*: 1 new file not saved since .*, at revision 0\./);await press('Save it now');assert.match(p.run('asked[0].text'),/1 new file of the folder shop/);assert.match(p.flat(box),/Asked laptop/)},
    async anyway(){assert.match(p.flat(box),/still working there, so nothing was saved/);await press('Save anyway');assert.match(p.run('asked[0].title'),/save anyway/)},
    async after(){assert.match(p.flat(box),/: in step.*Saved as revision 1\./)},
  };
  await steps[step]();assert.deepEqual([...p.run('toasts')],[]);console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
