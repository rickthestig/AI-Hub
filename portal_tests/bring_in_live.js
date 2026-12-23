// node portal_tests/bring_in_live.js URL PROJECT < {"headers": {...}}: the real pop-up of static/js/bring-in.js against a hub that runs on this computer
// (hub_tests/bring_in_cases.py starts both). A file is chosen, checked, saved, saved again and taken back, over /api/rpc.
const {page}=require('./smalls_env.js'),assert=require('node:assert/strict');
const [,,URL_,PROJECT]=process.argv,headers=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
(async()=>{
  const api=async(op,args={})=>{const r=await fetch(URL_+'/api/rpc',{method:'POST',headers:{...headers,'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
  const p=page({globals:{Blob,TextDecoder,DecompressionStream,Error,RegExp,String,Object,Array,Uint8Array,DataView,Number,isFinite,encodeURIComponent,portalWho:async()=>({hub_account:true}),currentView:'memories',api}});
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});n.replaceWith=x=>{n.parentNode.insertBefore(x,n);n.remove()};return n};
  p.load('js/bring-in-read.js');p.load('js/bring-in.js');
  const all=()=>p.walk(p.document.getElementById('bring-in-dialog')),text=()=>all().map(n=>n.children.length?'':n.textContent).join(' | '),btn=re=>all().find(n=>n.tag==='button'&&re.test(n.textContent));
  const until=async(what,f)=>{for(let i=0;i<400;i++){if(f())return;await new Promise(r=>setTimeout(r,25))}throw Error('waited for '+what+': '+text())};
  p.env.bringInShow(null);await until('the project with rules',()=>/1 rule file in/.test(text()));btn(/^Look at them/).click();await until('the cards',()=>btn(/^Save 2 of 4/));
  assert(/You have this already/.test(text())&&/Looks like planted instructions/.test(text()),text());
  btn(/^Save 2 of 4/).click();await until('saved',()=>/2 saved\./.test(text()));
  let there=(await api('memory_catalog')).filter(m=>m.project_id===PROJECT);assert.deepEqual(there.map(m=>m.name).sort(),['Commits','Deploy steps','Python']);
  btn(/^Undo$/).click();await until('taken back',()=>/Taken back: 2 memories/.test(text())&&btn(/^Save 2 of 4/));
  there=(await api('memory_catalog')).filter(m=>m.project_id===PROJECT);assert.deepEqual(there.map(m=>m.name),['Deploy steps']);
  console.log('bring-in, live: looked, saved, taken back');
})().catch(e=>{console.error(e);process.exit(1)});
