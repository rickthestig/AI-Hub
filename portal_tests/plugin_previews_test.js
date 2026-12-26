// node portal_tests/plugin_previews_test.js (hub_tests/point_fix_cases.py runs it)
// Hub 1.312.0: the app's preview beside a plugin's screen (static/js/plugin-previews.js) and pick mode in the previewed page (static/preview-shim.js): what a person sees and
// presses, and an app and a plugin that were written to do harm.
const assert=require('node:assert/strict'),vm=require('node:vm'),{make,hub,wait,read}=require('./plugin_page.js'),{page}=require('./canvas_page.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),code=async(p,c,m)=>{let e=null;try{await p}catch(x){e=x}assert(e,'refused: '+(m||c));assert.equal(e.code,c,m||e.message);return e},ch=String.fromCodePoint;

/* ---- pick mode, in the app's page ---- */
function appPage(){
  const p=page({}),{doc,env}=p,N=doc.body.constructor,said=[],on={},parent={postMessage:(d,to)=>said.push([JSON.parse(JSON.stringify(d)),to])};
  Object.defineProperties(N.prototype,{parentElement:{get(){return this.parentNode}},nodeValue:{get(){return this._t}},nextElementSibling:{get(){const k=this.parentNode?.children||[];return k[k.indexOf(this)+1]||null}},previousElementSibling:{get(){const k=this.parentNode?.children||[];return k[k.indexOf(this)-1]||null}},
    attributes:{get(){return Object.entries(this.attrs).map(([name,value])=>({name,value}))}},
    outerHTML:{get(){return this.nodeType===3?this._t:`<${this.tag}${Object.entries(this.attrs).map(([k,v])=>` ${k}="${v}"`).join('')}>${this.kids.map(k=>k.outerHTML).join('')}</${this.tag}>`}}});
  N.prototype.matches=function(s){return s.split(',').some(q=>{const m=/^([a-z]*)((?:\[[^\]]+\])*)$/.exec(q.trim());if(!m)throw Error(q);return (!m[1]||m[1]===this.tag)&&(m[2].match(/[^[\]]+/g)||[]).every(a=>{const [k,v]=a.split('=');return k in this.attrs&&(v===undefined||this.attrs[k]===v.replace(/"/g,''))})})};
  const find=N.prototype.querySelectorAll,twin=n=>{const c=n.nodeType===3?doc.createTextNode(n._t):doc.createElement(n.tag);Object.assign(c.attrs,n.attrs);c.append(...n.kids.map(twin));return c};
  N.prototype.querySelectorAll=function(s){return s==='*'?(function go(n){return n.children.flatMap(k=>[k,...go(k)])})(this):find.call(this,s)};
  doc.querySelectorAll=s=>{const all=[doc.documentElement,...doc.documentElement.querySelectorAll('*')];const m=/^#(\w+)$/.exec(s);return m?all.filter(n=>n.id===m[1]):s.startsWith('#')||s.includes('>')?all.filter(n=>path(n).endsWith(s)):all.filter(n=>path(n).endsWith(s))};
  const path=n=>{const q=[];for(;n&&n.nodeType===1;n=n.parentNode){let s=n.tag;if(n.id)s='#'+n.id;else if(n.attrs.name)s+=`[name="${n.attrs.name}"]`;else if(n.parentNode){const k=n.parentNode.children.filter(x=>x.tag===n.tag);if(k.length>1)s+=`:nth-of-type(${k.indexOf(n)+1})`}q.unshift(s)}return q.join(' > ')};
  Object.assign(doc,{currentScript:{src:'https://hub.test/ai/oauth/preview/TOK/~aihub/shim.js',getAttribute:()=>'',remove(){}},readyState:'complete',cookie:'',title:'Shop',baseURI:'https://hub.test/ai/oauth/preview/TOK/',implementation:{createHTMLDocument:()=>({importNode:twin})},getElementById:p.$});
  Object.assign(env,{parent,Element:N,getComputedStyle:()=>({getPropertyValue:k=>k==='color'?'rgb(1, 2, 3)':''}),location:{pathname:'/ai/oauth/preview/TOK/settings',hash:''},history:{pushState(s,t,u){if(u)throw Error('no')},replaceState(){}},addEventListener:(t,f)=>{(on[t]=on[t]||[]).push(f)}});
  p.run(read('preview-shim.js'));
  const fire=(type,target,o={})=>{const e={type,target,composedPath:()=>[target],clientX:5,clientY:5,button:0,preventDefault(){this.prevented=true},stopImmediatePropagation(){this.stopped=true},...o};for(const f of on[type]||[]){f(e);if(e.stopped)break}return e};
  return {p,doc,env,said,parent,fire,pick:(v,o={})=>fire('message',doc.body,{source:parent,data:{aihubPick:v},...o}),picked:()=>said.filter(s=>s[0].aihubPreview==='picked').map(s=>s[0].pick),click(n){fire('pointerover',n);const d=fire('pointerdown',n);fire('pointerup',n);const c=fire('click',n);return [d.stopped,c.stopped,c.prevented]},outline:()=>doc.documentElement.kids.find(k=>k.style.cssText)};
}
function picking(){
  const a=appPage(),{doc,p}=a,add=(at,t,attrs={},text)=>{const n=p.el(t,text);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);at.append(n);return n};
  const form=add(doc.body,'form'),secret=add(form,'input',{type:'password',value:'hunter2',name:'pw'}),hide=add(form,'input',{type:'hidden',value:'csrf-token-1'}),area=add(form,'textarea',{},'my private words'),save=add(form,'button',{'data-source':'src/Settings.jsx:41:7','aria-label':'Save it'},'Save'),send=add(form,'input',{type:'submit',value:'Send'});secret.value='typed-secret';send.type='submit';send.value='Send';add(form,'script',{},'alert(1)');
  // off: every press is the app's, and nothing is told
  same(a.click(save),[undefined,undefined,undefined]);same(a.fire('keydown',save,{key:'Enter'}).stopped,undefined);same(a.said.map(s=>s[0].aihubPreview),['shown']);assert(!a.outline());
  for(const o of [{source:{}},{source:a.env},{data:{aihubPick:'true'}},{data:null}]){a.pick(true,o);same(a.click(save),[undefined,undefined,undefined],'only the page around it turns it on')}
  // on: the press tells what it is, and the app does not get it
  same(a.pick(true).stopped,true);same(a.click(save),[true,true,true]);let [got]=a.picked();same(a.picked().length,1,'one press, one pick');
  same([got.tag,got.role,got.label,got.text,got.path,got.title,got.selector,got.source,got.styles.color,got.view],['button','button','Save it','Save','/settings','Shop','button',{file:'src/Settings.jsx',line:41},'rgb(1, 2, 3)',{w:1200,h:800}]);assert(a.outline());same(a.said.at(-1)[1],'*');
  a.click(form);got=a.picked().at(-1);assert(/<form>/.test(got.html));for(const x of ['hunter2','typed-secret','csrf-token','private words','alert(1)'])assert(!JSON.stringify(got).includes(x),x);
  a.click(area);a.click(secret);for(const g of a.picked().slice(-2)){same(g.text,'');assert(!/private|secret|hunter/.test(JSON.stringify(g)))}
  a.click(send);got=a.picked().at(-1);same([got.label,got.role],['Send','submit']);
  // a finger that scrolls picks nothing; long texts are cut
  let n=a.picked().length;a.fire('pointerdown',save);a.fire('pointercancel',save);a.fire('pointerup',save);a.fire('pointerdown',save);a.fire('pointerup',save,{clientY:90});same(a.picked().length,n);
  const long=add(doc.body,'p',{},'x'.repeat(9000));a.click(long);got=a.picked().at(-1);same([got.text.length,got.html.length],[500,2000]);
  // by keyboard: to a neighbour, pick, and out again; the app hears no key
  a.fire('focusin',save);same(a.fire('keydown',save,{key:'ArrowUp'}).stopped,true);a.fire('keydown',save,{key:'Enter'});same(a.picked().at(-1).tag,'form');same(a.fire('keydown',save,{key:'Tab'}).stopped,undefined,'Tab still moves');
  a.fire('keydown',save,{key:'Escape'});same(a.said.at(-1)[0],{aihubPreview:'pick-over'});assert(!a.outline());n=a.picked().length;same(a.click(save),[undefined,undefined,undefined]);same(a.picked().length,n);
  // an app that keeps its place in the address, which it may not write here; hints of React, Vue and Svelte
  a.env.history.pushState({},'','/cart?x=1');a.pick(true);a.click(save);same(a.picked().at(-1).path,'/cart?x=1');
  const src=(o,t='div')=>{const n=Object.assign(add(doc.body,t),o);a.click(n);return a.picked().at(-1).source};function Price(){}
  same(src({__reactFiber$x1:{type:'div',return:{type:Price,_debugSource:{fileName:'src/Price.tsx',lineNumber:9}}}}),{file:'src/Price.tsx',line:9,component:'Price'});same(src({__vueParentComponent:{type:{__file:'src/Row.vue',__name:'Row'}}}),{file:'src/Row.vue',component:'Row'});same(src({__svelte_meta:{loc:{file:'src/A.svelte',line:3}}}),{file:'src/A.svelte',line:4});same(src({}),null);
  a.pick(false);assert(!a.outline());
}

/* ---- the hub's side ---- */
function previewsHub(over={}){
  const h=hub(),st={on:true,why:'',can_start:true,start_why:'',computers:[{id:'c1',name:'desk'}],revision:12,previews:[{id:'pv_1',title:'Shop, revision 12'}],open:{},n:0,ready:true,words:'',state:'running',boot:'b1',phone:false,...over};h.st=st;
  const view=id=>({id,title:'Shop, revision 12',state:st.state,words:st.words,ready:st.ready,boot:st.boot,address:st.open[id]?1:null,opening:st.open[id]||null,ended:st.ended||''});
  h.answer=({method:m,args:a})=>{
    if(m==='previews.list')return {ok:st};if(m==='previews.start'||m==='previews.start_task')return {ok:{id:'pv_9'}};if(m==='previews.stop')return {ok:{}};if(m==='board.get')return {ok:{title:'Fix the button'}};
    if(m==='previews.look')return st.gone?{refused:{code:'not_found',error:'There is no such preview in this project'}}:{ok:view(a.id)};
    if(m==='previews.open'){const was=st.open[a.id];st.open[a.id]={id:'po_'+a.id,outside:a.outside||false,service:'web',live:false,left_seconds:3600};return {ok:{...view(a.id),fresh:!was}}}
    if(m==='previews.enter')return {ok:{url:st.url||'/ai/oauth/preview/'+'t'.repeat(30)+(++st.n)+'/',boot:st.boot,address:st.n}};if(m==='previews.close'){delete st.open[a.id];return {ok:{closed:true}}}
    return {ok:{}};
  };return h;
}
async function ready(h=previewsHub()){
  const p=make(h,{files:['js/plugin-host.js','js/plugin-previews.js']});let looks=null;const every=p.env.setInterval;p.env.setInterval=(f,ms)=>{if(ms===7000)looks=f;return every(f,ms)};p.host=p.mount();await wait();const f=p.last(),s=await f.sdk().ready();await wait(80);p.sent=[];
  s.on('pick',x=>p.sent.push(['pick',x]));s.on('preview',x=>p.sent.push(['preview',x]));
  return Object.assign(p,{f,s,look:async()=>{looks();await wait(40)},pv:()=>p.box.querySelector('.ph-pv'),app:()=>p.box.querySelectorAll('iframe').filter(n=>n.className!=='ph-frame'),states:()=>p.sent.filter(x=>x[0]==='preview').map(x=>x[1].state),picks:()=>p.sent.filter(x=>x[0]==='pick').map(x=>x[1])});
}
const word=(n,w,x={})=>n.say({aihubPreview:w,...x});
async function starting(){
  const p=await ready(),{s}=p;p.answers.push(false);same(await s.previews.start(),null);same(p.did('previews.start'),[],'Not now starts nothing');
  p.answers.push(true);same(await s.previews.start(),{id:'pv_9'});const q=p.asked.at(-1);same([q.from,q.yes,q.arm>=500],['From the plugin Library plugin','Start it',true]);assert.match(q.title,/revision 12/);assert.match(q.node.textContent,/desk/);same(p.did('previews.start'),[{revision:12,hours:4,computer:'c1'}]);
  p.answers.push(true);await s.previews.startTask('bt_1');same(p.did('previews.start_task'),[{task:'bt_1',hours:4,computer:'c1'}]);assert.match(p.asked.at(-1).text,/Fix the button/);
  p.answers.push(true);same(await s.previews.stop('pv_1'),true);same(p.did('previews.stop'),[{id:'pv_1'}]);p.answers.push(false);same(await s.previews.stop('pv_1'),false);await code(s.previews.stop('pv_77'),'not_found');
  for(const f of [()=>s.previews.stop('../x'),()=>s.previews.show(7),()=>s.previews.startTask('a b')])await code(f(),'bad');
  Object.assign(p.h.st,{on:false,why:'An owner turns that on in Settings.'});const n=p.asked.length;assert.match((await code(s.previews.start(),'refused')).message,/An owner turns that on/);same(p.asked.length,n);
}
async function showing(){
  const p=await ready(),{s,h}=p;await code(s.previews.pick(true),'bad','nothing shows yet');same(await s.previews.show('pv_1'),true);await wait();
  const [app]=p.app();same([app.attrs.sandbox,app.attrs.referrerpolicy],['allow-scripts allow-forms allow-modals','no-referrer']);assert.match(app.src,/^\/ai\/oauth\/preview\/t{30}1\/$/);assert(!JSON.stringify(p.sent).includes('oauth/preview'),'its address is never told');assert.notEqual(app.parentNode,p.f.parentNode);
  word(app,'shown');await wait();same(p.states(),['loading','shown']);assert.match(p.pv().textContent,/Shop, revision 12/);const size=p.pv().querySelector('select');same(size.children.map(o=>o.textContent),['Fit','Desktop, 1280','Tablet, 768','Phone, 390']);
  // picks count only while the bar says so, only from that frame, and only in the known form
  const got=[];app.contentWindow.postMessage=(d,to)=>got.push([d,to]);const pick={selector:'#a'+ch(0x202e),tag:'button',text:'Save\n'+ch(0x200b)+'x'.repeat(900),html:'<b>'+'y'.repeat(9000),path:'/s',title:'T',role:'button',label:5,box:{x:1.6,y:NaN,w:1e99,h:'4'},view:{w:390,h:800},styles:{color:'red',evil:'x',width:'10px'},source:{file:'a.js',line:3,x:1},extra:{a:1}};
  word(app,'picked',{pick});await wait();same(p.picks(),[]);assert.equal(p.box.querySelector('.ph-pv-pick').hidden,true);
  await s.previews.pick(true);await wait();same(got.at(-1),[{aihubPick:true},'*']);assert.equal(p.box.querySelector('.ph-pv-pick').hidden,false);assert.match(p.box.querySelector('.ph-pv-pick').textContent,/Library plugin learns what you click/);same(p.sent.at(-1)[1],{id:'pv_1',state:'shown',slot:'',picking:true});
  app.say({aihubPreview:'picked',pick},{source:{}});app.say({aihubPreview:'picked',pick},{origin:'https://hub.test'});p.f.say({aihubPreview:'picked',pick});await wait();same(p.picks(),[],'another window\'s word counts for nothing');
  word(app,'picked',{pick});word(app,'picked',{pick});await wait();const [g]=p.picks();same(p.picks().length,1,'two at once are one');same(Object.keys(g),['preview','slot','selector','tag','role','label','text','html','path','title','box','view','styles','source']);same([g.selector,g.label,g.text.length,g.html.length,g.box,g.styles,g.source],['#a','',500,2000,{x:2,y:0,w:100000,h:0},{color:'red',width:'10px'},{file:'a.js',line:3,component:''}]);
  for(const bad of [null,'x',[1],{tag:'<img src=x>'}]){await wait(160);word(app,'picked',{pick:bad})}await wait();assert(p.picks().slice(1).every(x=>x.tag==='element'&&x.text===''));
  got.length=0;word(app,'shown');same(got,[[{aihubPick:true},'*']],'the next page of the app picks too');word(app,'pick-over');await wait();same(p.sent.at(-1)[1].picking,false);assert.equal(p.box.querySelector('.ph-pv-pick').hidden,true);
  const n=p.sent.length;for(let i=0;i<500;i++)word(app,'live');await wait();assert(p.sent.length-n<=100,'a page that talks without end is not passed on');
  // files of other sites: only by the person's press
  h.st.open.pv_1.outside=false;p.sent.length=0;const q=await ready();await q.s.previews.show('pv_1');word(q.app()[0],'blocked');await wait();same(q.states().at(-1),'blocked');{const b=q.button(q.pv(),'Allow them and reload');assert(b.disabled,'a click meant for the app does not land on it');await wait(850);assert(!b.disabled);await b.click()}await wait(40);same(q.did('previews.open').at(-1),{id:'pv_1',outside:true});assert.match(q.app()[0].src,/2\/$/);
  await q.button(q.pv(),'Reload').click();await wait(40);const was=q.app()[0];assert.match(was.src,/3\/$/);await q.look();assert.equal(q.app()[0],was,'a look at the hub leaves the page alone');
  q.h.st.boot='b2';await q.look();assert.match(q.app()[0].src,/4\/$/,'a hub that started again: a new address by itself');
  // closed elsewhere, and opened again by a press
  delete q.h.st.open.pv_1;q.h.st.ended='Its time was up';await q.look();same(q.app(),[]);assert.match(q.pv().textContent,/It is closed: Its time was up\./);same(q.states().at(-1),'closed');await q.look();same(q.did('previews.open').length,2,'not by itself');await q.button(q.pv(),'Open it again').click();await wait(40);same(q.app().length,1);
  // a preview opens only after a press
  {const r=await ready();r.pressed=false;await code(r.s.previews.show('pv_1'),'refused');same(r.did('previews.open'),[]);r.pressed=true;await r.s.previews.show('pv_1',{slot:'before'});r.pressed=false;await r.s.previews.show('pv_2',{slot:'after'});   // one press opens both
    await r.s.previews.pick(true);const [,x]=r.app();word(x,'picked',{pick:{tag:'p'}});await wait();same(r.picks(),[],'a pick nobody clicked');r.pressed=true;word(x,'picked',{pick:{tag:'p',html:'<img src="/ai/oauth/preview/'+'t'.repeat(30)+'/x.png">'}});await wait();same(r.picks().map(p=>p.html),['<img src="/x.png">'],'the address stays out')}
  {const h=previewsHub(),was=h.answer;h.answer=async a=>{if(a.method==='previews.close')await new Promise(f=>setTimeout(f,30));return was(a)};const r=await ready(h);await r.s.previews.show('pv_1');await r.s.previews.show('pv_1',{slot:'before'});await wait(60);await r.look();same(r.app().length,1,'the same preview in another place stays open');assert(h.st.open.pv_1)}
  // Close ends what was opened here; the end of the screen does too
  await q.button(q.pv(),'Close').click();await wait();same([q.pv(),q.did('previews.close')],[null,[{id:'pv_1'}]]);await q.s.previews.show('pv_1');q.host.close();await wait();same(q.did('previews.close').length,2);
}
async function two(){
  const h=previewsHub();h.st.open.pv_1={id:'po_x',outside:false,service:'web',live:false,left_seconds:99};const p=await ready(h),{s}=p;   // pv_1 is open on the person's phone
  await s.previews.show('pv_1',{slot:'before'});await s.previews.show('pv_2',{slot:'after',label:'Mine'+ch(0x202e)});await wait(40);same(p.app().length,2);const [b,a]=p.app(),which=p.box.querySelector('.ph-pv-which');same(which.children.map(x=>[x.textContent,x.attrs['aria-pressed']]),[['Before','false'],['After','true']]);same([b.parentNode.hidden,a.parentNode.hidden],[true,false]);assert.match(p.box.querySelector('.ph-pv-title').textContent,/^Shop, revision 12 \(Mine\)$/);
  const said=[];for(const [n,x] of [['b',b],['a',a]])x.contentWindow.postMessage=d=>said.push([n,d.aihubPick]);await s.previews.pick(true);which.children[0].click();await wait();same(said,[['a',true],['a',false],['b',true]],'picking goes with the one that shows');
  word(a,'picked',{pick:{tag:'p'}});await wait();same(p.picks(),[]);word(b,'picked',{pick:{tag:'p'}});await wait();same([p.picks()[0].slot,p.picks()[0].preview],['before','pv_1']);
  await s.previews.hide();await wait();same(p.did('previews.close'),[{id:'pv_2'}],'what is open on the phone goes on');
  // it waits for one that starts, says what is in the way, and refuses an address that is not a preview's
  const q=await ready(previewsHub({ready:false,state:'starting',words:'It is starting on desk. This can take a few minutes'}));await q.s.previews.show('pv_3');await wait();assert.match(q.pv().textContent,/It is starting on desk/);same(q.did('previews.open'),[]);Object.assign(q.h.st,{ready:true,state:'running',words:''});await q.look();same(q.app().length,1);
  q.h.st.url='https://evil.test/';await q.s.previews.hide();await code(q.s.previews.show('pv_3'),'bad');same(q.pv(),null);q.h.st.gone=true;await code(q.s.previews.show('pv_3'),'not_found');
  const x=await ready();const raw=await x.last().raw();const back=[];raw.port.onmessage=e=>back.push(e.data);['previews.open','previews.enter','previews.look','previews.close','previews.constructor'].forEach((call,n)=>raw.port.postMessage({n,call,args:{id:'pv_1'}}));await wait();same(back.map(m=>m.error&&m.error.code),['bad','bad','bad','bad','bad'],'the hub\'s own calls are not the plugin\'s');same(x.did('previews.enter'),[]);
}
(async()=>{picking();await starting();await showing();await two();console.log('previews beside a plugin: ok');process.exit(0)})().catch(e=>{console.error(e);process.exit(1)});
