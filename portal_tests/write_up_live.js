// node portal_tests/write_up_live.js <hub address> <json> (hub_tests/write_ups_cases.py runs it against its own local hub)
// Hub 1.297.0: Write it up from the facts to a file in the project, asking that hub over /api/rpc as the portal does; this script is the computer that writes as well.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json);
(async()=>{
  let busy=0;const rpc=async(op,args,auth={Authorization:'Bearer web-secret'})=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',...auth},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(op+': '+d.error);return d}finally{busy--}};
  const p=env([],{now:Date.now(),ids:{box:'div','ptool-dialog':'dialog'},pre:"var window=globalThis;var portalMay=()=>true;var said=[],copied=[];async function copyText(t){copied.push(t);return true}async function edAccess(id){return api('file_edit_access',{project_id:id})}async function projectReload(){}"});
  Object.assign(p.env,{crypto:globalThis.crypto,Uint8Array,hubAsk:(op,a)=>rpc(op,JSON.parse(JSON.stringify(a||{})))});const box=p.nodes.box;p.nodes['ptool-dialog'].append(box);p.nodes['ptool-dialog'].open=true;p.load('js/write-up.js');
  p.run("api=(op,a)=>hubAsk(op,a);notice=(t,bad)=>{said.push([t,!!bad])};current=null");
  const tick=async()=>{for(let still=0;still<4;){await settle();await new Promise(r=>setTimeout(r,10));still=busy?0:still+1}},press=async label=>{const b=p.button(box,label);assert(b&&!b.disabled,label+' in '+p.flat(box));p.fire(b,'click');await tick()};
  p.env.id_=at.project;p.run("wuInto($('box'),id_)");await tick();assert.match(p.flat(box),/A save says: Baskets with a sum/);await press('Copy for any chat');assert.match(p.run('copied[0]'),/Use only the numbered facts/);
  await press('Write');assert.match(p.flat(box),/Waiting for small on/);
  const [w]=(await rpc('prompt_handoffs_poll',{},at.writer)).waiting,h=await rpc('prompt_handoff_claim',{handoff_id:w.id,lease:true},at.writer),n=/\[(\d+)\] A save says: Baskets/.exec(h.prompt)[1];
  await rpc('prompt_handoff_reply',{handoff_id:h.id,reply:`- Built baskets with a sum [${n}].`,failed:false},at.writer);await p.advance(3000);await tick();assert.match(p.flat(box),/Built baskets with a sum\./);
  await press('Edit');const ta=box.querySelector('textarea');ta.value=`- Built baskets with a sum, my words [${n}].`;box.querySelector('form').onsubmit({preventDefault(){}});await tick();assert.match(p.flat(box),/changed by you/);
  await press('Save in the project');assert.match(p.run('said[said.length-1][0]'),/^Saved docs\/write-ups\/cv\.md as revision 3/);assert(!p.run('said.some(x=>x[1])'));
  console.log('live ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
