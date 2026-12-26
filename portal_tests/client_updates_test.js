// node portal_tests/client_updates_test.js (hub_tests/client_rounds_cases.py runs it)
// Hub 1.265.0: Update by themselves (static/js/client-updates.js): the switch, who goes first, how each computer stands, and a round that stopped, in the portal and on a
// person's own page. An older hub shows nothing.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const G={on:true,latest:'aihub-1.99.0',state:'going',line:'',words:'',note:'',first:'',choices:[{pc:'pc-1',name:'eg-server'},{pc:'pc-2',name:'funnypc'}],elsewhere:0,now:1,
  computers:[{pc:'pc-1',device:'a',name:'eg-server',state:'done',words:'done'},{pc:'pc-2',device:'b',name:'<b>funnypc',state:'next',words:'next'},{pc:'pc-3',device:'c',name:'SCHEWL',state:'left',words:'stays on aihub-1.98.0 (pinned there)'}]};
async function page(answer,{me=false,may=true}={}){
  const p=env([],{ids:{'client-updates':'div',...(me?{'me-client-updates':'section'}:{'connections-view':'section'})},pre:`var window=globalThis,setInterval=()=>0,addEventListener=()=>{};document.addEventListener=()=>{};function portalMay(){return ${may}}`});
  p.run(`var asked=[],ANSWER=${JSON.stringify(answer)};auto=(op,a)=>{asked.push([op,a]);if(ANSWER.error)throw Error(ANSWER.error);return ANSWER}`);
  p.load('js/client-updates.js');await settle();p.box=p.run("$('client-updates')");p.find=t=>p.walk(p.box).filter(n=>n.tag===t);return p;
}
(async()=>{
  let p=await page({...G,on:false,state:'off'});assert.equal(p.run('asked[0][0]'),'client_updates');assert.match(p.flat(p.box),/Update by themselves/);assert.equal(p.find('li').length,0);let on=p.find('input')[0];assert.equal(on.checked,false);
  p.run(`ANSWER=${JSON.stringify(G)}`);on.checked=true;await on.onchange();await settle();assert.equal(JSON.stringify(p.run('asked[1]')),'["client_updates_set",{"on":true}]');
  assert.equal(p.find('li').length,3);assert.match(p.flat(p.box),/<b>funnypc.*next/s);assert.match(p.flat(p.box),/pinned there/);assert.equal(p.find('b').length,0,'names are text');
  const s=p.find('select')[0];assert.equal(s.children.length,3);s.value='pc-2';await s.onchange();assert.equal(JSON.stringify(p.run('asked[2]')),'["client_updates_set",{"first":"pc-2"}]');
  p=await page({...G,state:'stopped',words:'Update stopped: funnypc went back to aihub-1.98.0',note:'it started 3 times and did not stay'});assert.match(p.flat(p.box),/went back to aihub-1\.98\.0.*started 3 times/s);
  const [again,leave]=p.find('button');assert.equal(p.flat(again)+p.flat(leave),'Try againLeave it');await again.onclick();await settle();assert.equal(p.run('asked[1][0]'),'client_updates_again');
  await p.find('button')[1].onclick();await settle();assert.equal(p.run('asked[2][0]'),'client_updates_leave');
  p=await page({...G,state:'left'});assert.match(p.flat(p.box),/You left aihub-1\.99\.0 as it is/);p=await page({...G,elsewhere:2});assert.match(p.flat(p.box),/2 computers of other people/);
  p=await page(G,{may:false});assert.ok(p.find('input')[0].disabled&&p.find('select')[0].disabled);
  p=await page({error:'Unknown operation'});assert.equal(p.find('input').length,0);assert.equal([...p.run('toasts')].length,0,'an older hub: nothing is said');
  p=await page(G,{me:true});assert.equal(p.run('asked[0][0]'),'me_client_updates');assert.equal(p.run("$('me-client-updates').hidden"),false);p=await page({...G,on:false,computers:[]},{me:true});assert.equal(p.run("$('me-client-updates').hidden"),true);
  p=await page({...G,unsigned:{computers:['<i>desk'],how:'sign it'}});assert.match(p.flat(p.box),/aihub-1\.99\.0 is not signed yet\. <i>desk takes it only after your signature: sign it\./);assert.equal(p.find('i').length,0);
  console.log('client updates ok');
})().catch(e=>{console.error(e);process.exit(1)});
