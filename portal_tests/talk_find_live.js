// node portal_tests/talk_find_live.js <hub address> <mark> (hub_tests/talk_find_cases.py runs it against its own local hub, with a real computer waiting)
// Hub 1.280.0: static/js/talk-find.js asking that hub over /api/rpc as the page does, from the press to the command that goes on with the conversation.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,mark]=process.argv;
(async()=>{
  const p=env([],{pre:'var window=globalThis;',ids:{search:'input'}});p.run('window').setTimeout=setTimeout;p.run('window').clearTimeout=clearTimeout;p.load('js/talk-find.js');
  p.run('window').hubAsk=async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  p.run('talkFind.open("zebra REDIRECT")');const text=()=>p.flat(p.walk(p.html).find(n=>n.id==='talk-find-dialog'));
  for(const end=Date.now()+60000;Date.now()<end&&!/conversation found|Nothing found/.test(text());){await settle();await new Promise(r=>setTimeout(r,50))}
  assert.match(text(),/1 conversation found/);assert.match(text(),/Why does the zebra redirect loop/);assert(text().includes('aihub.py find open '+mark),text());assert.doesNotMatch(text(),/ghp_/);
  console.log('ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
