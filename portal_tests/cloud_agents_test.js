// node portal_tests/cloud_agents_test.js <hub address> <step> <json> (hub_tests/cloud_agents_cases.py runs it, one step after another, against its own
// local hub). Hub 1.247.0: cloud agents (static/js/cloud-agents.js) in the real board.js, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.document.createTextNode=t=>{const n=p.document.createElement('#text');n.textContent=t;return n};
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{};var copied=[];async function copyText(t){copied.push(t);return true}');
  p.run(require('node:fs').readFileSync(require('node:path').join(__dirname,'../static/js/agents-now.js'),'utf8').match(/const NOW_NAMES=.*?;/)[0]);
  for(const f of ['board','cloud-agents'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  p.run(`projects=${JSON.stringify((await ask('list_projects')).map(x=>({id:x.id,name:x.name})))}`);
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};   // until the hub has answered everything
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),find=(n,f)=>p.walk(n).find(f),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const field=(root,text)=>{const l=find(root,n=>n.tag==='label'&&n.textContent===text);assert(l,text);return l.children[l.children.length-1]},box=()=>p.nodes['cloud-agents'];
  const link=(root,text)=>{const a=find(root,n=>n.tag==='a'&&(text instanceof RegExp?text.test(n.textContent):n.textContent===text));assert(a,String(text));assert.equal(a.rel,'noopener noreferrer');return a.href};
  const open=async id=>{p.run(`boardOpen(${JSON.stringify(id)})`);await tick();return p.nodes['board-task-body']};
  const steps={
    // The board's button; what leaves is on the page and in the question; a no changes nothing; then a computer, an agent and a project.
    async set(){
      p.run('$("board-view").append(boardPanel())');await press(p.nodes['board-panel'],'Cloud agents');assert(box().open);let t=flat(box());assert.match(t,/Off/);assert.match(t,/reads the whole repository/);assert.match(t,/allowance/);assert.match(t,/Not settled: .*Whether you use Codex Cloud this way is your decision/);assert.equal(link(box(),"Read OpenAI's terms of use"),'https://openai.com/policies/row-terms-of-use/');assert(!p.button(box(),'Add a cloud agent'));
      p.run('answer=async()=>false');await press(box(),'Turn on');assert.equal(p.run('asked.length'),1);assert.match(p.run('asked[0].lines').join(' '),/your decision/);assert.equal((await ask('cloud_agents_get')).on,false);
      p.run('answer=async()=>true');await press(box(),'Turn on');assert.equal((await ask('cloud_agents_get')).on,true);t=flat(p.nodes['ca-computers']);assert.match(t,/Codex Cloud \(version 0\.178\.0\): ready/);assert.match(t,/Claude Code in the cloud .*you start it on its page/);
      assert.match(flat(p.nodes['ca-agents']),/No cloud agent is on the list/);
      for(const [agent,name] of [['codex-cloud','Mine'],['claude-cloud','By hand']]){
        await press(box(),'Add a cloud agent');const f=find(p.nodes['ca-agents'],n=>n.tag==='form');field(f,'Agent').value=agent;field(f,'Agent').onchange();assert.equal(field(f,'Started by').value,at.computer);field(f,'Label').value=name;
        assert.equal(!!find(f,n=>n.tag==='label'&&n.textContent==='Model').hidden,agent==='claude-cloud');await press(f,'Add')}
      assert.match(flat(p.nodes['ca-agents']),/Mine Cloud Can take work/);
      await press(p.nodes['ca-agents'],'Edit');field(find(box(),n=>n.tag==='form'),'Tasks at once').value='2';await press(box(),'Save');const got=(await ask('cloud_agents_get')).agents;assert.deepEqual(got.map(a=>[a.agent,a.own_label,a.max_parallel]),[['codex-cloud','Mine',2],['claude-cloud','By hand',1]]);
      const row=()=>find(p.nodes['ca-projects'],n=>n.dataset&&n.dataset.id===at.project);assert.match(flat(row()),/Not allowed/);assert.match(flat(row()),/octo\/app, branch main · GitHub has/);
      await press(row(),'Allow');assert.match(flat(row()),/Allowed/);p.run(`answer=async()=>' env_9 '`);await press(row(),'Codex environment');assert.match(flat(row()),/Codex environment env_9/);
      assert.equal((await ask('cloud_agents_get')).projects.find(x=>x.id===at.project).environment,'env_9');
      const merge=find(p.nodes['ca-rules'],n=>n.tag==='select');assert.equal(merge.value,'ask');
    },
    // In a task: given to Codex, and the choice when GitHub is behind.
    async give(){
      let b=await open(at.task);assert.match(flat(b),/Give it to a cloud agent/);assert.match(flat(b),/uses your plan's allowance/);const row=find(b,n=>n.classList&&n.classList.contains('ca-give')&&/Mine/.test(flat(n)));await press(row,'Give it');assert.match(said(),/Given to Codex Cloud/);
      b=await open(at.task);assert.match(flat(b),/It starts when its turn comes/);assert(p.button(b,'Let any agent take it'));
    },
    async behind(){
      const b=await open(at.behind);assert.match(flat(b),/GitHub is 1 revision behind/);assert(p.button(b,'Give it, and wait for GitHub'));await press(b,'Start from what GitHub has');assert.match(flat(p.nodes['board-task-body']),/It starts when its turn comes/);
    },
    // On its card: the words, the page and Stop; no Move to review. Its own window has the same.
    async card(){
      const got=await ask('board_list'),t=got.columns.underway.find(x=>x.id===at.task);p.run('window').theTask=t;const c=p.run('boardCard(theTask)');assert.match(flat(c),/In the cloud.*Codex Cloud: working in the cloud/);assert.equal(link(c,'Its page'),'https://chatgpt.com/codex/tasks/abc');
      assert(!p.button(c,'Move to review'));const main=find(c,n=>n.tag==='button'&&n.classList.contains('board-card'));assert(!p.walk(main).some(n=>n.tag==='a'||(n.tag==='button'&&n!==main)),'nothing to press inside a button');
      const b=await open(at.task);assert.match(flat(b),/Working in the cloud/);assert.equal(link(b,'Open its page'),'https://chatgpt.com/codex/tasks/abc');const acts=p.nodes['board-task-actions'];assert(!p.button(acts,'Move to review'));assert(!p.button(acts,'Restart with current settings'));
      p.run('answer=async()=>false');await press(c,'Stop');assert.match(p.run('asked[asked.length-1].text'),/no command that stops/);assert.equal((await ask('board_task_get',{id:at.task})).cloud.run.state,'running');
      p.run('answer=async()=>true');await press(b,'Stop waiting');assert.match(said(),/Stop it on its page too/);assert.match(flat(p.nodes['board-task-body']),/Stopped/);assert.match(flat(p.nodes['board-task-body']),/Waiting until you send the task back to work: .*Also b\.txt/);assert(p.button(p.nodes['board-task-body'],'Bring its result back'));
    },
    // It may still be working there: Back to To do asks first, in its window, from the board's menu and for several at once; a reply waits for the result.
    async again(){
      const status=async()=>(await ask('board_task_get',{id:at.task})).status,b=await open(at.task),acts=p.nodes['board-task-actions'];assert.match(flat(b),/Waits for its result/);assert(p.button(b,'Send with the answer'));
      p.run('answer=async()=>false');await press(acts,'Back to To do');assert.equal(p.run('asked[asked.length-1].title'),'Start this task over?');assert.match(p.run('asked[asked.length-1].text'),/may still be working on it.*a second time/);assert.equal(await status(),'needs_you');
      const t=(await ask('board_list')).columns.needs_you.find(x=>x.id===at.task);p.run('window').again=t;assert.equal(await p.run('boardCloudAgain(again)'),false);assert.equal(await p.run("boardCloudAgain({status:'needs_you',cloud:null})"),true);
      p.load('js/board-views.js');assert.equal(p.run("bvBulkEffect('todo',[again]).cloud"),1);
      p.run('answer=async()=>true');await press(acts,'Back to To do');assert.equal(await status(),'todo');
    },
    // Claude Code: the steps, the text to copy, the filled link, the session's address, and the result fetched by the computer.
    async guided(){
      let b=await open(at.task);await press(find(b,n=>n.classList&&n.classList.contains('ca-give')&&/By hand/.test(flat(n))),'Give it');b=p.nodes['board-task-body'];
      const go=new URL(link(b,/^Open Claude Code/));assert.equal(go.origin+go.pathname,'https://claude.ai/code');assert.equal(go.searchParams.get('repositories'),'octo/app');assert.match(go.searchParams.get('prompt'),/By hand task/);
      await press(b,'Copy the text');assert.equal(p.run('copied[0]'),go.searchParams.get('prompt'));
      field(b,'Address of the session').value='https://claude.ai/settings';await press(b,'Keep the link');assert.match(said(),/not the page of one session/);
      field(b,'Address of the session').value='https://claude.ai/code/session_01ABCdef99?x=1';await press(b,'Keep the link');b=p.nodes['board-task-body'];assert.equal(link(b,'Open its page'),'https://claude.ai/code/session_01ABCdef99');
      field(b,'Its pull request or branch').value='https://github.com/octo/app/pull/12';await press(b,'Bring its result back');assert.match(said(),/Your computer fetches it/);b=p.nodes['board-task-body'];assert.match(flat(b),/Bringing its result back/);assert.equal(link(b,'Open the pull request'),'https://github.com/octo/app/pull/12');
    },
    // Sub agents: a cloud agent is told apart, and Edit opens its own form. Off again: said, and nothing else to press.
    async roster(){
      p.run('$("board-view").append(boardPanel())');p.run('boardRoster()');await tick();const r=p.nodes['board-roster'];assert.match(flat(r),/Mine Sub agent Cloud/);assert.match(flat(r),/Codex Cloud/);
      await press(find(r,n=>n.classList&&n.classList.contains('token-row')&&/Mine/.test(flat(n))),'Edit');assert(box().open);assert.equal(field(find(box(),n=>n.tag==='form'),'Label').value,'Mine');await press(box(),'Cancel');
      await press(box(),'Turn off');assert.match(flat(box()),/get no work while this is off/);assert(!p.nodes['ca-agents']||!p.walk(box()).includes(p.nodes['ca-agents']));
      const jump=p.run('jumpToExtras.flatMap(f=>f()).map(x=>x.label)');assert(jump.includes('Cloud agents'));
    },
  };
  await steps[step]();console.log('ok '+step);
})().catch(e=>{console.error(e);process.exit(1)});
