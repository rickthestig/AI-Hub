// node portal_tests/team_peers_test.js (hub_tests/team_peers_cases.py runs it)
// Hub 1.329.0 (static/js/profiles.js): a profile that names a computer this hub does not have. The page asks which one is meant also when the
// profile cannot be loaded without an answer, and loading sends the names that were checked.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const R='hub routing: none of the allowed computers is on this hub: map them to your computers';
const step={section:'local_ai',what:'Local AI limits: old-pc',before:null,after:{max_download_gb:9}};
const answer=(o={})=>({sha256:'s',sections:['routing'],changes:[],warnings:[],missing_hosts:[],hosts:['home'],refused:[],unchanged:false,...o});
(async()=>{
  const p=env([],{ids:{'profiles-result':'div'}});p.load('js/profiles.js');
  p.run("askYesNo=async()=>true;profilesVersions=async()=>{};globalThis.settingsField=(t,i)=>{const l=el('label',t);l.append(i);return l}");
  const say=a=>p.run(`auto=op=>op==='profile_check'?${JSON.stringify(a)}:op==='profile_apply'?{version:3,sections:[]}:undefined`);
  const sent=op=>JSON.parse(JSON.stringify(p.run('calls').filter(x=>x[0]===op).map(x=>x[1])));
  const box=p.run("$('profiles-result')");
  const inputs=()=>p.walk(box).filter(n=>n.dataset&&n.dataset.host!==undefined);
  p.document.querySelectorAll=()=>inputs();   // the only selector this page asks
  const buttons=t=>p.walk(box).filter(n=>n.tag==='button'&&p.flat(n)===t);
  say(answer({refused:[R],missing_hosts:['old-pc']}));await p.run("profilesCheck({text:'one'})");await settle();
  assert.match(p.flat(box),/cannot be loaded yet.*none of the allowed computers/);assert.deepEqual(inputs().map(n=>n.dataset.host),['old-pc']);assert.equal(buttons('Load this profile').length,0,'nothing to load yet');
  inputs()[0].value='hom';say(answer({refused:[R],missing_hosts:['old-pc (as hom)']}));await buttons('Check again')[0].onclick();await settle();
  assert.deepEqual(inputs().map(n=>[n.dataset.host,n.value]),[['old-pc','hom']],'a wrong name stays in its own box');
  inputs()[0].value='home';say(answer({changes:[step]}));await buttons('Check again')[0].onclick();await settle();
  assert.deepEqual(inputs().map(n=>[n.dataset.host,n.value]),[['old-pc','home']],'the name given stays on the page');
  await buttons('Load this profile')[0].onclick();await settle();
  assert.deepEqual(sent('profile_check').at(-1).map,{'old-pc':'home'});assert.deepEqual(sent('profile_apply')[0].map,{'old-pc':'home'},'loaded as it was checked');
  say(answer({refused:[R],missing_hosts:['old-pc']}));await p.run("profilesCheck({text:'two'})");await settle();inputs()[0].value='home';
  say(answer({changes:[step]}));await p.run("profilesCheck({text:'three'})");await settle();
  assert.deepEqual(sent('profile_check').at(-1).map,{},'another profile starts with no names');assert.equal(inputs().length,0);
  console.log('team_peers_test ok');
})().catch(e=>{console.error(e);process.exit(1)});
