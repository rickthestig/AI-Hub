// An opened preview (hub 1.246.0): the page around it (static/preview-page.js) and the helper inside it (static/preview-shim.js), on stand-ins: node portal_tests/preview_open_test.js
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const ROOT=path.join(__dirname,'..','static'),read=f=>fs.readFileSync(path.join(ROOT,f),'utf8'),settle=async()=>{for(let i=0;i<12;i++)await new Promise(r=>setImmediate(r))};
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);

/* ---- the helper: a sandboxed page, where storage and cookies throw ---- */
function shim(){
  const B='https://hub.test/ai/oauth/preview/TOK',calls=[],said=[],on={};
  const refuse=()=>{throw new Error('SecurityError')};
  class El{constructor(t){this.tagName=t;this.a={}}setAttribute(k,v){this.a[k]=v}getAttribute(k){return k in this.a?this.a[k]:null}removeAttribute(k){delete this.a[k]}closest(){return this}}
  class Img extends El{get src(){return this._s}set src(v){this._s=v}}
  class XHR{open(...a){calls.push(['xhr',...a])}setRequestHeader(k,v){calls.push(['head',k,v])}}
  class WS{constructor(u){calls.push(['ws',u])}}WS.OPEN=1;
  class ES{constructor(u){calls.push(['es',u])}}
  class Nav{sendBeacon(u){calls.push(['beacon',u])}}
  const me={src:B+'/~aihub/shim.js',getAttribute:k=>k==='data-cookies'?'csrftoken=abc; theme=dark':null,remove(){this.gone=true}};
  const document={currentScript:me,baseURI:B+'/shop/',readyState:'complete',addEventListener(){}};Object.defineProperty(document,'cookie',{configurable:true,get:refuse,set:refuse});
  const w={document,URL,Headers,Element:El,HTMLImageElement:Img,XMLHttpRequest:XHR,WebSocket:WS,EventSource:ES,Navigator:Nav,navigator:new Nav(),console,Proxy,Object,String,
    history:{pushState(s,t,u){if(u)refuse();calls.push(['push',s])},replaceState(){}},fetch(u,i){calls.push(['fetch',u,i]);return 'F'},addEventListener:(n,f)=>{(on[n]=on[n]||[]).push(f)},parent:{postMessage:(d,to)=>said.push([d.aihubPreview,to])}};
  w.window=w;for(const k of ['localStorage','sessionStorage'])Object.defineProperty(w,k,{configurable:true,get:refuse});
  vm.createContext(w);vm.runInContext(read('preview-shim.js'),w);
  return {w,calls,said,on,El,Img,B,me,P:'/ai/oauth/preview/TOK'};
}
function helper(){
  const {w,calls,said,on,El,Img,P,me}=shim();
  assert.ok(me.gone,'it leaves the page as it was');same(said,[['shown','*']]);
  for(const [u,want] of [['/api/items',P+'/api/items'],['api/items','api/items'],[P+'/x',P+'/x'],['//elsewhere.test/x','//elsewhere.test/x'],['https://elsewhere.test/x','https://elsewhere.test/x'],['https://hub.test/api','https://hub.test'+P+'/api'],['https://hub.test','https://hub.test'+P+'/']]){
    calls.length=0;w.fetch(u);assert.equal(calls[0][1],want,u)}
  calls.length=0;new w.XMLHttpRequest().open('GET','/a');new w.EventSource('/events');new w.WebSocket('wss://hub.test/live');new w.WebSocket('/live');w.navigator.sendBeacon('/b');
  same(calls,[['xhr','GET',P+'/a'],['es',P+'/events'],['ws','wss://hub.test'+P+'/live'],['ws','wss://hub.test'+P+'/live'],['beacon',P+'/b']]);assert.equal(w.WebSocket.OPEN,1);assert.equal(said.filter(x=>x[0]==='live').length,1,'said once');
  calls.length=0;w.fetch('/me',{headers:{Authorization:'Bearer j.w.t'},method:'PUT'});assert.equal(calls[0][2].headers.get('x-preview-authorization'),'Bearer j.w.t');assert.equal(calls[0][2].method,'PUT');new w.XMLHttpRequest().setRequestHeader('authorization','B');same(calls.slice(1),[['head','X-Preview-Authorization','B'],['head','authorization','B']]);
  w.localStorage.setItem('a',1);w.localStorage.b='2';assert.equal(w.localStorage.getItem('a'),'1');assert.equal(w.localStorage.b,'2');assert.equal(w.localStorage.length,2);w.localStorage.removeItem('a');assert.equal(w.localStorage.getItem('a'),null);assert.equal(w.sessionStorage.length,0);
  assert.equal(w.document.cookie,'csrftoken=abc; theme=dark');w.document.cookie='theme=light; path=/';w.document.cookie='csrftoken=; max-age=0';assert.equal(w.document.cookie,'theme=light');
  w.history.pushState({p:1},'','/about');same(calls.at(-1),['push',{p:1}],'an address this page may not take is left out, and the app goes on');
  const i=new Img('IMG');i.src='/p.png';assert.equal(i.src,P+'/p.png');const l=new El('LINK');l.setAttribute('href','/s.css');assert.equal(l.a.href,P+'/s.css');const a=new El('A');a.setAttribute('href','/about');assert.equal(a.a.href,'/about','a router reads what it wrote');
  on.click[0]({target:a});assert.equal(a.a.href,P+'/about');const f=new El('FORM');f.setAttribute('action','/save');on.submit[0]({target:f});assert.equal(f.a.action,P+'/save');
  const r=new El('A');r.setAttribute('href','/x');on.click[0]({target:r,defaultPrevented:true});assert.equal(r.a.href,'/x');
  on.securitypolicyviolation[0]({blockedURI:'https://hub.test/x'});assert.ok(!said.some(x=>x[0]==='blocked'));on.securitypolicyviolation[0]({blockedURI:'https://cdn.test/x.js'});same(said.at(-1),['blocked','*']);
}

/* ---- the page around it ---- */
const VIEW=(over={})=>({id:'pv_1a',title:'Dark mode',project:'p',project_name:'Shop',state:'running',why:'',services:['web'],allowed:'',longest:8,default:1,own_address:false,boot:'b1',computer:{name:'desk',ready:true,why:'',client:'aihub-1.94.0',last_seen:1},opening:null,others:[],last:null,...over});
const OPEN=(over={})=>({id:'po_1',left_seconds:3600,outside:false,service:'web',live:false,...over});
function page(hash='#pv_1a',person=false){
  const {mk,walk,text,nodes}=require('./stand_in_dom.js')(),html=read('preview.html'),make=mk;
  for(const m of html.matchAll(/<([a-z0-9]+)([^>]*)\sid="([^"]+)"([^>]*)>/g)){const n=make(m[1]);n.id=m[3];n.hidden=/\shidden/.test(m[2]+m[4]);if(m[1]==='select')Object.defineProperty(n,'options',{get(){return n.children}})}
  const calls=[],held=[],listeners={},timers=[],went=[];let auto=()=>undefined;
  const w={document:{getElementById:i=>nodes[i]||null,createElement:t=>make(t),addEventListener(){},hidden:false,title:''},location:{hash,origin:'https://hub.test',pathname:'/ai/static/preview.html',hostname:'hub.test',assign:u=>went.push(u)},
    addEventListener:(n,f)=>{listeners[n]=f},setInterval:f=>{timers.push(f)},setTimeout:()=>0,navigator:{clipboard:{writeText:async()=>{}}},aihubQRSvg:u=>{const n=make('svg');n.url=u;return n},console,Date,encodeURIComponent,JSON,
    fetch:(u,o)=>new Promise(y=>{const b=JSON.parse(o.body),answer=(d,s=200)=>y({ok:s===200,status:s,json:async()=>JSON.parse(JSON.stringify(d))});calls.push([b.op,b.args]);assert.equal(o.headers['X-AI-Request'],'1');
      if(person&&b.op.startsWith('board_'))return answer({error:'Unknown operation'},400);const got=auto(b.op.replace(/^(board|me)_preview_/,''),b.args);got===undefined?held.push({op:b.op,a:b.args,answer}):got instanceof Error?answer({error:got.message},got.status||400):answer(got)})};
  w.window=w;vm.createContext(w);
  return {w,nodes,calls,held,listeners,timers,went,walk,text,start:async f=>{auto=f;vm.runInContext(read('preview-page.js'),w);await settle()},set:f=>{auto=f},frame:()=>nodes['pv-frame'].children[0]};
}
async function opening(person){
  const p=page('#pv_1a',person);let open=null,n=0;
  const hub=(op,a)=>{if(op==='open')open=OPEN({outside:a.outside,left_seconds:(a.hours||1)*3600});if(op==='close')open=null;return op==='enter'?{url:'/ai/oauth/preview/T'+(++n)+'/',own:false,boot:'b1'}:VIEW({opening:open,last:open?null:{why:'Closed by you'}})};
  await p.start(hub);
  assert.equal(p.nodes['pv-panel'].hidden,false);assert.equal(p.nodes['pv-acts'].hidden,true);assert.equal(p.nodes['pv-hours'].options.length,8);assert.equal(p.nodes['pv-hours'].value,'1','an hour unless you choose');assert.match(p.nodes['pv-what'].textContent,/Shop.*desk/);
  assert.equal(p.nodes['pv-qr'].children[0].url,'https://hub.test/ai/static/preview.html#pv_1a','the code holds this page, never the preview\'s address');
  p.nodes['pv-hours'].value='2';p.nodes['pv-form'].onsubmit({preventDefault(){}});p.nodes['pv-form'].onsubmit({preventDefault(){}});await settle();
  same(p.calls.filter(c=>/_open$/.test(c[0])).map(c=>c[1]),[{id:'pv_1a',hours:2,service:'',outside:false}],'two presses, one opening');assert.ok(p.calls.some(c=>c[0]===(person?'me_':'board_')+'preview_open'));
  const f=p.frame();assert.equal(f.src,'/ai/oauth/preview/T1/');assert.equal(f.attrs.sandbox,'allow-scripts allow-forms allow-modals');assert.equal(f.attrs.referrerpolicy,'no-referrer');assert.equal(p.nodes['pv-panel'].hidden,true);assert.equal(p.nodes['pv-state'].textContent,'2 h left');
  assert.ok(!p.walk(p.nodes['pv-panel']).concat(p.walk(p.nodes['pv-note'])).some(x=>/T1/.test(x.textContent)),'its address is not shown');
  p.timers[0]();await settle();assert.equal(p.frame(),f,'a look at the hub leaves the page alone');
  f.contentWindow={};p.listeners.message({source:{},data:{aihubPreview:'blocked'}});assert.equal(p.nodes['pv-note'].hidden,true,'another window\'s word counts for nothing');
  p.listeners.message({source:f.contentWindow,data:{aihubPreview:'<b>evil</b>'}});assert.equal(p.nodes['pv-note'].hidden,true);
  p.listeners.message({source:f.contentWindow,data:{aihubPreview:'blocked'}});assert.equal(p.nodes['pv-note'].hidden,false);p.walk(p.nodes['pv-note']).find(x=>x.tag==='button').onclick();await settle();
  same(p.calls.filter(c=>/_open$/.test(c[0])).at(-1)[1],{id:'pv_1a',hours:0,service:'',outside:true},'the time stays as it was');assert.equal(p.frame().src,'/ai/oauth/preview/T2/');
  p.set((op,a)=>op==='page'?VIEW({opening:open,boot:'b2'}):op==='enter'?{url:'/ai/oauth/preview/T9/',own:false,boot:'b2'}:hub(op,a));p.timers[0]();await settle();assert.equal(p.frame().src,'/ai/oauth/preview/T9/','a restarted hub: a new address by itself');
  p.set(hub);p.nodes['pv-close'].onclick();await settle();assert.equal(p.nodes['pv-frame'].hidden,true);assert.equal(p.nodes['pv-panel'].hidden,false);assert.match(p.nodes['pv-what'].textContent,/Closed by you/);assert.match(p.text(p.nodes['pv-note']),/every device/);assert.match(read('preview.html'),/id="pv-close"[^>]*>Close everywhere</);
}
async function dropped(){
  // another device reloaded so often that this one's address was dropped: a new one, once, and an address that still works is left alone
  const p=page();let n=0,oldest=5;await p.start(op=>op==='enter'?{url:'/ai/oauth/preview/T'+(++n)+'/',own:false,boot:'b1',address:n===1?7:90}:VIEW({opening:OPEN(),address:oldest}));
  assert.equal(n,1);oldest=7;p.timers[0]();await settle();assert.equal(n,1);oldest=8;p.timers[0]();await settle();assert.equal(n,2);p.timers[0]();await settle();assert.equal(n,2);assert.equal(p.frame().src,'/ai/oauth/preview/T2/');
}
async function words(){
  const say=async(over)=>{const p=page();await p.start(()=>VIEW(over));return [p.text(p.nodes['pv-why']),p.nodes['pv-form'].hidden,p.nodes['pv-state'].textContent]};
  let [t,h]=await say({allowed:'off'});assert.match(t,/off on this hub/);assert.equal(h,true);
  [t,h]=await say({computer:{name:'desk',ready:false,why:'old',client:'aihub-1.90.0'}});assert.match(t,/aihub-1\.90\.0.*aihub-1\.94\.0/);assert.equal(h,false);
  assert.match((await say({computer:{name:'desk',ready:false,why:'switch'}}))[0],/aihub\.py deploys previews on/);assert.match((await say({computer:{name:'desk',ready:false,why:'away',last_seen:5}}))[0],/off, asleep or offline/);
  assert.match((await say({state:'stopping',why:'It expired'}))[0],/not running any more: it expired/);assert.match((await say({services:[]}))[0],/no page to open/);
  const p=page('#nothing');await p.start(()=>undefined);assert.equal(p.calls.length,0);assert.equal(p.nodes['pv-h'].textContent,'No preview named');
  const q=page();await q.start(()=>undefined);q.held[0].answer({error:'Authentication required'},401);await settle();same(q.went,['../oauth/portal?next=%2Fai%2Fstatic%2Fpreview.html%23pv_1a']);
}
async function late(){
  const p=page();await p.start(()=>VIEW());p.set(()=>undefined);p.timers[0]();p.timers[0]();await settle();
  p.held[1].answer(VIEW({title:'New'}));await settle();p.held[0].answer(VIEW({title:'Old'}));await settle();assert.equal(p.nodes['pv-title'].textContent,'New','an answer that comes late changes nothing');
}
async function own(){
  const url='https://p1.previews.example.net/~aihub/enter?k=1',start=async(tab,over={})=>{const p=page();let open=null;p.opened=0;p.w.open=()=>{p.opened++;return tab};await p.start((op,a)=>{if(op==='open'){if(over.fails)return new Error('No room');p.asked=[a.hours,a.outside];open=OPEN({outside:a.outside})}if(op==='close')open=null;return op==='enter'?{url,own:true,boot:'b1',address:0}:VIEW({own_address:true,opening:open})});p.press=async()=>{p.nodes['pv-form'].onsubmit({preventDefault(){}});await settle()};return p};
  const tab=()=>({went:[],closed:false,opener:1,location:{replace(u){this.t.went.push(u)}},close(){this.closed=true}}),made=()=>{const t=tab();t.location.t=t;return t};
  let t=made(),p=await start(t);assert.equal(p.opened,0);await p.press();same([t.went,t.closed,t.opener,p.went],[[url],false,null,[]],'the preview is in a tab of its own, and this page stays');same(p.asked,[1,false]);
  // open already: the time stays unless another is chosen, and what is chosen counts
  assert.equal(p.nodes['pv-hours'].options.length,9);assert.equal(p.nodes['pv-hours'].value,'0');assert.equal(p.nodes['pv-hours'].options[0].textContent,'Leave the time as it is');p.asked=null;await p.press();same([p.asked,t.went.length],[null,2],'only gone to');
  p.nodes['pv-hours'].value='3';await p.press();same([p.asked,t.went.length],[[3,false],3]);assert.equal(p.nodes['pv-hours'].value,'0','and is not set again by the next press');
  p.nodes['pv-outside'].checked=true;await p.press();same(p.asked,[0,true]);p.nodes['pv-outside'].checked=false;
 assert.equal(p.frame(),undefined);
  assert.equal(p.nodes['pv-acts'].hidden,false);assert.match(p.nodes['pv-what'].textContent,/Come back to this one to close it/);p.nodes['pv-close'].onclick();await settle();assert.equal(p.nodes['pv-acts'].hidden,true);
  t=made();p=await start(t,{fails:true});await p.press();assert.ok(t.closed,'nothing came of it: no empty tab stays');assert.match(p.text(p.nodes['pv-note']),/No room/);
  p=await start(null);await p.press();same(p.went,[url],'a browser that gives no tab');
}
(async()=>{helper();await opening(false);await opening(true);await words();await late();await dropped();await own();console.log('preview: ok')})().catch(e=>{console.error(e);process.exit(1)});
