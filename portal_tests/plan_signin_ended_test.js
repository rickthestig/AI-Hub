// node portal_tests/plan_signin_ended_test.js (hub_tests/plan_signins_cases.py runs it)
// Hub 1.323.0: a worker's sign-in that is over is said where it is made (static/js/opencode-config.js), above the button that makes a new one, and at its key file.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk}=require('./stand_in_dom.js')();
const el=(tag,t,cls)=>mk(tag,t,cls);
const env={el,$:id=>nodes[id]||null,document:{createElement:t=>mk(t)},Option:function(l,v){const o=mk('option',l);o.value=v;return o},pill:(t,k)=>mk('span',t,'pill pill-'+k),notice:()=>{},busyHandler:(b,f)=>f,run:f=>f,
  fmtDateTime:t=>'time '+t,api:async()=>({}),setTimeout,Promise,Number,String,JSON,Object,Array,Error};
vm.createContext(env);vm.runInContext(fs.readFileSync(__dirname+'/../static/js/opencode-config.js','utf8'),env);
const box=el('div');box.id='opencode-plan-login';nodes['opencode-plan-login']=box;
const words=n=>walk(n).map(x=>x.children.length?'':x.textContent).filter(Boolean).join(' ');
const show=d=>{vm.runInContext('openCodeLoginView',env)(d);return words(box)};
const computers=[{id:'k1',label:'Worker'}],done={id:'l1',state:'done',version:3,computer:'Worker'};
assert(!show({login:done,computers}).includes('Ended'));
const said=show({login:done,computers,ended:{version:3,at:5}});
assert(said.startsWith('Ended: sign in again.')&&said.includes('time 5')&&!said.includes('Workers use CODEX_AUTH_JSON version 3')&&said.includes('Sign in Codex with a device code'),said);
assert(!show({login:{id:'l2',state:'waiting',url:'https://auth.openai.com/x',code:'ABCD-12345'},computers,ended:{version:3,at:5}}).includes('Ended'));   // a new one is being made
const key={name:'CLAUDE_CODE_OAUTH_TOKEN',in_use:1,versions:[{version:1,created:1,size:9}]},row=vm.runInContext('openCodeKeyRow',env);
assert(!words(row(key)).includes('Ended'));
assert(words(row({...key,ended:{version:1,at:5}})).includes('claude setup-token'));
console.log('ok');
