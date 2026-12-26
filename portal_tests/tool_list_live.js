// node portal_tests/tool_list_live.js <hub address> <step> <json> (hub_tests/tool_list_cases.py runs it, one step after another, against its own local hub)
// Hub 1.279.0: static/js/tool-list.js asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step]=process.argv;
(async()=>{
  const p=env([],{pre:"var window=globalThis;function fmtDateTime(t){return 'T'}",ids:{'settings-pane-infrastructure':'div'}});let busy=0;
  p.run('function settingsPanel(pane,id,title,text){const n=el("article");n.id=id;n.append(el("h3",title),el("p",text));$("settings-pane-"+pane).append(n);return n}');p.load('js/tool-list.js');
  p.run('window').hubAsk=async(op,args)=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},text=()=>p.flat(p.nodes['tool-list-body']);
  const press=async l=>{const b=p.button(p.nodes['tool-list-body'],l);assert(b,l+' is there: '+text().slice(0,900));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const field=l=>{const x=p.walk(p.nodes['tool-list-body']).find(n=>n.tag==='label'&&n.textContent===l);return p.walk(p.nodes['tool-list-body']).find(n=>n.id===x.htmlFor)};
  await p.run('toolList.load()');await tick();
  const steps={
    async add(){
      assert.match(text(),/own \| .*node --key '\(left out\)'/);await press('Add a tool server');field('Name').value='docs';field('How it starts').value='url';field('How it starts').onchange();field('Address').value='https://docs.example.com/mcp';await press('Put it in the list');
      await press('Add a rule');field('It begins with').value='git push';await press('Put it in the list');await press('Save the list');assert.match(p.run('toasts').join(),/waits for your yes there/);assert.match(text(),/Has not taken this list yet/);
    },
    async waits(){assert.match(text(),/It waits for your yes there/);assert.match(text(),/aihub\.py tools apply/)},
    async done(){assert.match(text(),/Has this list/);const mine=/([^|]+) \| Has this list/.exec(text())[1].trim();assert(!new RegExp('Type this on [^.]*'+mine+'\\b').test(text()),text())}};   // other tests may have left computers that still wait
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
