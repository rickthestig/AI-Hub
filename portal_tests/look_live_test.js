// node portal_tests/look_live_test.js (hub_tests/look_live_cases.py runs it)
// Hub 1.258.1: Waiting for you on Home (static/ui/glance.js) says one thing once: failed device tasks and a failed backup have a line of their own, so the
// hub's alert about the same is not a second item.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};
async function waiting(status){
  const p=page({globals:{portalWho:async()=>({hub_account:true}),openProject(){}}}),{env,make}=p,overview=make('div');overview.id='home-overview';p.main.append(overview);
  const el=(tag,cls,text)=>{const n=make(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
  env.AIHubWidgets={hidden:()=>['saves','computers','latest'],place:()=>false,off:()=>false};let show;
  env.AIHubUI={$:env.$,el,button:(t,c)=>el('button',c,t),plural:(n,w)=>`${n} ${w}${n===1?'':'s'}`,ago:()=>'',cachedRead:async op=>op==='hub_status'?status:[],onApi(){},onView:(v,f)=>{show=f},getProjects:()=>[],play(){}};
  p.load('ui/glance.js');env.AIHubUI.startGlance();show();await settle();
  return p.walk(p.main).filter(n=>n.className==='glance-text').map(n=>n.textContent);
}
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  const failed={id:'tasks-failed',text:'48 device task(s) failed in the last 7 days'},backup={id:'backup-failed',text:'The last database backup failed: no room'},disk={id:'disk-low',text:'Low disk space: 5 MiB free'};
  const status=(alerts,more)=>({alerts,warnings:alerts.map(a=>a.text),...more});
  assert.deepEqual(await waiting(status([failed],{tasks_failed_7d:48})),['48 device tasks failed this week']);
  assert.deepEqual(await waiting(status([backup,failed,disk],{tasks_failed_7d:1,backup:{enabled:true,last_error:'no room'}})),['1 device task failed this week','The last backup failed',disk.text]);
  assert.deepEqual(await waiting({warnings:['Something else']}),['Something else'],'an older hub sends no ids');
  done=true;console.log('look live: ok');
})();
