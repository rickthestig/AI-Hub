// node portal_tests/tool_list_test.js (hub_tests/tool_list_cases.py runs it)
// Hub 1.279.0 (static/js/tool-list.js): the list with its forms, one Save for many changes, where each computer stands, the servers by computer with "Use this one
// everywhere", a word that was left out, a late answer, an answer that comes while somebody is at a form, earlier versions, and a role that may not see it.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const pc=(name,o={})=>({device:'k'+name,computer:'pc-'+name,name,label:name,awake:true,seen:1,state:'never',said:1,report:false,tighten:false,weekly:false,version:0,left:[],changed:[],agents:{},...o});
const srv=(o={})=>({name:'github',command:'npx',args:['-y','a b'],keys:1,on:true,ours:false,...o}),agent=(servers,rules=[])=>({servers,rules,more:0,why:''});
const got=(o={})=>({now:9,version:2,by:'Me',made:5,servers:[],rules:[],warn:[],versions:[],needs:'aihub-1.99.0',computers:[],...o});
function make(answer,{pre=''}={}){
  const p=env([],{pre:"var window=globalThis;function fmtDateTime(t){return 'T'+t}"+pre,ids:{'settings-pane-infrastructure':'div'}});
  p.run('function settingsPanel(pane,id,title,text){const n=el("article");n.id=id;n.append(el("h3",title),el("p",text));$("settings-pane-"+pane).append(n);return n}');
  p.next=a=>p.run(`auto=op=>op==='tool_list'?${JSON.stringify(a)}:undefined`);p.next(answer);p.load('js/tool-list.js');p.body=()=>p.nodes['tool-list-body'];p.text=()=>p.flat(p.body());
  p.tags=(t,n)=>p.walk(n||p.body()).filter(x=>x.tag===t);p.field=l=>{const x=p.tags('label').find(n=>n.textContent===l);return p.walk(p.body()).find(n=>n.id===x.htmlFor)};
  p.press=async(l,root)=>{const b=p.button(root||p.body(),l);assert(b,l+' is there: '+p.text().slice(0,600));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){}})}else b.onclick&&b.onclick({preventDefault(){}});await settle()};
  p.sent=op=>JSON.parse(JSON.stringify(p.run('calls').filter(c=>c[0]===op).map(c=>c[1])));return p;
}
async function words(){
  const p=make(got());const s=x=>JSON.parse(JSON.stringify(p.run('toolList.split')(x)));
  assert.deepEqual(s('npx -y  @a/b'),['npx','-y','@a/b']);assert.deepEqual(s(`sh -c 'a "b" c' "" "x \\"y\\""`),['sh','-c','a "b" c','','x "y"']);assert.deepEqual(s('C:\\t\\x.exe a\\ b'),['C:\\t\\x.exe','a b']);assert.equal(s('a "b'),null);
}
async function empty(){
  const p=make(got());await p.run('toolList.load()');await settle();assert.match(p.text(),/Empty\. Add a tool server/);assert.match(p.text(),/No computer of the hub's own account is connected yet/);assert(!p.button(p.body(),'Save the list'));
}
async function many_changes_one_save(){
  const p=make(got({computers:[pc('lap')]}));await p.run('toolList.load()');await settle();
  await p.press('Add a tool server');await p.press('Put it in the list');assert.match(p.text(),/Give it a name/);p.field('Name').value='github';p.field('Command').value="npx -y 'a b'";p.field('Names of its keys').value='GITHUB_TOKEN, B';await p.press('Put it in the list');
  assert.match(p.text(),/Every agent on every computer\. Needs GITHUB_TOKEN and B/);await p.press('Add a rule');p.field('It begins with').value='rm *';await p.press('Put it in the list');assert.match(p.text(),/no \*/);p.field('It begins with').value=' git   push ';await p.press('Put it in the list');
  assert.equal(p.sent('tool_list_set').length,0,'nothing goes before Save');assert.match(p.text(),/Not saved yet/);p.next(got({version:3,computers:[pc('lap',{state:'waits',version:2})]}));p.run('var was=auto;auto=(op,a)=>op==="tool_list_set"?{version:3}:was(op,a)');await p.press('Save the list');
  assert.deepEqual(p.sent('tool_list_set'),[{servers:[{name:'github',agents:['claude','codex','gemini','opencode'],computers:[],command:'npx',args:['-y','a b'],keys:['GITHUB_TOKEN','B']}],rules:[{kind:'command',text:'git push',do:'never'}],expect:2}]);
  assert.match(p.run('toasts').join(),/waits for your yes there/);assert.doesNotMatch(p.text(),/Not saved yet/);assert.match(p.text(),/Has version 2\. The newer one waits/);assert.match(p.text(),/Type this on lap\. .*aihub\.py tools apply/);
}
async function edit_and_forget(){
  const s={name:'docs',url:'https://d.example/mcp',token:'D',agents:['claude'],computers:['pc-lap']},p=make(got({servers:[s],rules:[{kind:'tool',server:'github',tool:'',do:'ask'}],computers:[pc('lap'),pc('desk')]}));await p.run('toolList.load()');await settle();
  assert.match(p.text(),/Claude Code on lap\. Needs D/);assert.match(p.text(),/every tool of github/);await p.press('Edit');assert.equal(p.field('Address').value,s.url);assert.equal(p.field('Command').parentNode.hidden,true);await p.press('Change it');assert.doesNotMatch(p.text(),/Not saved yet/,'the same is no change');
  await p.press('Take out');assert.match(p.text(),/Not saved yet/);p.next(got({version:9}));await p.run('toolList.load()');await settle();assert.match(p.text(),/Not saved yet/,'an answer that comes meanwhile takes nothing away');await p.press('Forget these changes');assert.match(p.text(),/docs/);
}
async function compared(){
  const own=srv({command:'npx',args:['(left out)'],keys:0}),p=make(got({computers:[pc('lap',{report:true,agents:{claude:agent([srv()],[['allow','Bash(ls:*)']]),codex:agent([srv(),srv({name:'solo',keys:2})])}}),pc('desk',{report:true,agents:{claude:agent([own])}}),pc('mini')]}));await p.run('toolList.load()');await settle();const t=p.text();
  assert.match(t,/Only on lap/);assert.match(t,/Not the same everywhere/);assert.match(t,/Claude Code, Codex/);assert.match(t,/Not there/);assert.match(t,/npx -y 'a b'/);assert.match(t,/Rules of Claude Code on lap: 1/);assert.match(t,/To compare mini, type there: .*tools report on/);
  const uses=p.tags('button').filter(b=>b.textContent==='Use this one everywhere');assert.equal(uses.length,3);assert(uses.every(b=>/^Use (github|solo) as on (lap|desk) everywhere$/.test(b.attrs['aria-label'])));
  uses[2].onclick();await settle();assert.equal(p.field('Name').value,'solo');assert.match(p.text(),/It is given 2 keys there\. Name them/);await p.press('Cancel');
  p.tags('button').filter(b=>b.textContent==='Use this one everywhere')[1].onclick();await settle();assert.match(p.text(),/Some of what desk has was left out/);await p.press('Put it in the list');assert.match(p.text(),/Replace "\(left out\)" first/);p.field('Command').value='npx ok';await p.press('Put it in the list');assert.match(p.text(),/Not saved yet/);assert.equal(p.tags('button').filter(b=>b.textContent==='Use this one everywhere').length,1,'what is in the list is not offered again');
}
async function what_a_computer_says(){
  const p=make(got({servers:[{name:'s',command:'x',args:[],keys:[],agents:['codex'],computers:[]}],warn:['Allowing "bash" lets an agent run any program without asking'],computers:[pc('lap',{state:'in_force',tighten:true,left:['NOT KEPT: Codex here reads no rules','Claude Code: server own'],changed:[{server:'s',added:['<b>new'],gone:[],reworded:['w'],at:1}]}),pc('old',{state:'old'})]}));await p.run('toolList.load()');await settle();const t=p.text();
  assert.match(t,/Has this list/);assert.match(t,/The tools of s changed since you allowed them\./);assert.match(t,/New: <b>new/);assert.match(t,/Worded anew: w/);assert.match(t,/tools check --ok/);assert.match(t,/A "never" that does not hold there \| Codex here reads no rules/);assert.match(t,/Left as it was there: 1/);assert.match(t,/Needs a newer AI Hub client \(aihub-1\.99\.0\)/);assert.match(t,/lets an agent run any program/);assert.doesNotMatch(t,/Type this on/);
}
async function earlier_and_late(){
  const v=(n,o={})=>({version:n,by:'Me',note:'',made:n,servers:1,rules:0,...o}),p=make(got({versions:[v(2),v(1)]}));await p.run('toolList.load()');await settle();assert.equal(p.tags('button').filter(b=>b.textContent==='Use this one again').length,1);await p.press('Use this one again');assert.deepEqual(p.sent('tool_list_back'),[{version:1}]);
  const q=make(got());q.run('auto=()=>undefined;toolList.load();toolList.load()');await settle();const h=q.run('held.tool_list');h[1].y(got({rules:[{kind:'command',text:'new one',do:'ask'}],version:5}));await settle();h[0].y(got());await settle();assert.match(q.text(),/new one/,'a late answer changes nothing');
  const no=make(got(),{pre:'function portalMay(){return false}'});await no.run('toolList.load()');await settle();assert.equal(no.nodes['settings-tools'].hidden,true);assert.equal(no.run('calls.length'),0);
  const bad=make(got());bad.run("auto=()=>{throw Error('no such thing')}");await bad.run('toolList.load()');await settle();assert.match(bad.text(),/Could not read the list: no such thing/);
}
(async()=>{for(const f of [words,empty,many_changes_one_save,edit_and_forget,compared,what_a_computer_says,earlier_and_late]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('tool-list.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
