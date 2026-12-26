// node portal_tests/local_undo_live.js <hub address> <step> <json> (hub_tests/local_undo_cases.py runs it, one step after another, against its own local hub)
// Hub 1.266.0: a project's Tools, Undo on a computer (static/js/project-tools.js, local-undo.js) and a computer's Details, asking that hub over /api/rpc as the portal does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json);
(async()=>{
  const p=env([],{now:Date.now(),pre:"var window=globalThis;var timers=[];var setTimeout=(f,ms)=>{timers.push(f);return timers.length},clearTimeout=()=>{},setInterval=()=>0;function fmtDateTime(t){return 'at '+Math.round(t)}",ids:{'historical-banner':'p'}});let busy=0;
  p.run('window').hubAsk=async(op,args)=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d}finally{busy--}};
  p.run("api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))};current={id:"+JSON.stringify(at.project)+",name:'Shop',revision:1,selected_revision:1}");
  for(const f of ['project-tools','local-undo'])p.load('js/'+f+'.js');
  const tick=async()=>{for(let still=0;still<4;){await settle();await new Promise(r=>setTimeout(r,10));still=busy?0:still+1}};
  p.run("theBar=el('div');$('historical-banner').parentNode.append(theBar)");p.run("theTool=PT_TOOLS.find(t=>t.key==='undo')");assert.equal(p.run('theTool.op'),'local_undo');
  const out=p.run("theOut=el('div')");p.main.append(out);p.run('theTool.open(theOut,current.id)');await tick();
  const press=async label=>{const b=p.button(out,label);assert(b&&!b.disabled,label+': '+p.flat(out));b.onclick();await tick()};
  const steps={
    async beside(){assert.match(p.flat(out),/laptop .*2 files/);await press('Bring back into a folder beside it');assert.match(p.flat(out),/Asked laptop/);
      const box=p.run("theBox=el('div')");p.main.append(box);p.run(`localUndo.into(${JSON.stringify(at.device)},theBox);localUndo.load()`);await tick();assert.match(p.flat(box),/1 moment, 1 KB, since at \d+\. It keeps 7 days and at most 2 GB/)},
    async count(){assert.match(p.flat(out),/2 files brought back into a new folder beside the project's own/);await press('Bring back in place');assert.equal(p.run('asked.length'),0)},
    async place(){assert.match(p.flat(out),/1 file goes back to how it was, 1 file deleted since comes back, 1 file made since stays/);await press('Bring back these files in place');assert.match(p.run('asked[0].text'),/comes back, 1 file made since stays\. The computer keeps the folder as it is now first/);assert.equal(p.run('calls').filter(c=>c[1].how==='place').length,1)},
    async after(){assert.match(p.flat(out),/1 file back to how it was, 1 file brought back that was deleted\. The folder as it was before is moment 2\./)},
  };
  await steps[step]();assert.deepEqual([...p.run('toasts')],[]);console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
