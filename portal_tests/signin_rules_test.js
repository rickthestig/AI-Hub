// Sign-in rules' scripts: idle-use.js marks only the hub's own API calls, and the panel sends only what was changed.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const root=path.join(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
{
  const seen=[],on={};let now=1e6;
  const env={Headers,Date:{now:()=>now},Object,String,Math,addEventListener:(k,f)=>{on[k]=f}};
  env.window={fetch:(u,i)=>{seen.push([u,i&&i.headers&&new Headers(i.headers).get('X-AI-Idle'),i])}};
  vm.runInNewContext(read('static/js/idle-use.js'),env);
  now+=90500;
  const f=env.window.fetch;
  f('api/rpc',{method:'POST',headers:{'X-AI-Request':'1'}});on.keydown();now+=2000;f('../api/rpc',{});f('/ai/api/blob/x',{method:'PUT'});f('https://other.test/api/rpc',{});f('oauth/portal/logout',{});
  assert.deepEqual(seen.map(s=>s[1]||null),['91','2','2',null,null]);
  assert.equal(new Headers(seen[0][2].headers).get('X-AI-Request'),'1');assert.equal(seen[0][2].method,'POST');
}
{
  const nodes={},env={$:id=>nodes[id]||(nodes[id]={value:''}),document:{},Object,Number,String,Array};
  vm.createContext(env);vm.runInContext(read('static/js/signin-rules.js')+';globalThis.F=SIGNIN_RULES_FIELDS',env);
  const was={multi:false,notice_on:false,notice_accept:false,notice_title:'Notice',notice_text:'',owner_idle:120,owner_total:720,team_idle:120,team_total:480,idle_by_use:false,owner_sessions:0,team_sessions:0,passkeys_only:false,breach_check:'off',person_idle_days:0};
  for(const [k] of env.F)nodes['signin-rules-'+k]={value:String(was[k])};
  const changed=()=>JSON.parse(JSON.stringify(env.signinRulesChanged(was)));
  assert.deepEqual(changed(),{});
  nodes['signin-rules-owner_idle'].value='15';nodes['signin-rules-team_idle'].value='15';nodes['signin-rules-notice_on'].value='true';nodes['signin-rules-owner_total'].value='';
  assert.deepEqual(changed(),{notice_on:true,owner_idle:15});   // nothing about people on a one-person hub, and an empty box keeps what was
  was.multi=true;assert.equal(changed().team_idle,15);
}
console.log('ok');
