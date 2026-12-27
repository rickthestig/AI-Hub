// node portal_tests/online_test.js (hub_tests/online_pages_cases.py runs it)
// Hub 1.333.0 (static/js/online.js): the place while it is off, the form (what goes, what stops it, what is asked), the press, a page's row, who may, answers that come
// late, and the part of Settings, Security.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const HOST='pages.example.net';
const base=(o={})=>({on:true,host:HOST,reached:5,check:'https://check.'+HOST+'/',pages:[],may_make:true,may_stop:true,days:[1],max:30,limits:{day:100},reopens:0,...o});
const PAGE={id:'on_1',project:'p1',project_name:'Garden',name:'garden-x7',address:`https://garden-x7.${HOST}/`,start:'site/index.html',revision:3,latest:5,files:2,size:10,hosts:[],first:1,put:2,by:'erek',expires:9,state:'on',open:true,off:null,off_by:'',views:4,last_view:1,day_bytes:0,version:2,behind:1};
const LOOK={project:'p1',revision:5,latest:5,starts:['site/index.html','other.html'],start:'site/index.html',root:'site',count:2,size:30,more:0,wants:[],hosts:[],missing:[],stops:[],asks:[],seen:'s1',changed:null,suggest:'garden-abc234',
  rows:[{path:'site/index.html',size:10,on:true,named:true,why:''},{path:'site/a.js',size:20,on:true,named:true,why:''},{path:'site/<b>.txt',size:1,on:false,named:false,why:''}]};
const start=(files=[])=>{
  const p=env(['js/copy.js','js/online.js',...files],{ids:{'online-pages-panel':'div','online-pages':'div'},pre:`var window=globalThis,copied=[];var location={origin:'https://hub.example.org',hostname:'hub.example.org',pathname:'/ai/'};var navigator={clipboard:{async writeText(t){copied.push(t)}}};
    function fmtDate(t){return 'day '+t}function settingsPanel(tab,id,h,t){const s=el('section');s.id=id;document.body.append(s);return s}const pane=el('div');pane.id='settings-pane-security';document.body.append(pane);`});
  p.run("current={id:'p1',revision:5,selected_revision:5}");return p;
};
const auto=(p,g,l=LOOK,more='')=>p.run(`var G=${JSON.stringify(g)},L=${JSON.stringify(l)};auto=(op,a)=>op==='online_get'?G:op==='online_look'?(a.start?{...L,...(a.files?{rows:L.rows.map(r=>({...r,on:a.files.includes(r.path)})),seen:'s'+a.files.length}:{}),hosts:a.hosts||L.hosts}:{starts:L.starts,start:''}):${more||'undefined'}`);
const see=(p,at='online-pages')=>p.flat(at),plain=x=>JSON.parse(JSON.stringify(x)),sent=(p,op)=>plain(p.run('calls')).filter(c=>c[0]===op).map(c=>c[1]);
const press=async(p,label,root='online-pages')=>{const b=p.button(root,label);assert(b,'no button '+label+' in '+see(p,root));b.onclick();await settle()};
const draw=async p=>{p.run('renderOnlinePages()');await settle()};
const tick=async(p,text)=>{const l=p.walk(p.nodes['online-pages']).find(n=>n.tag==='label'&&p.flat(n).includes(text));assert(l,'no tick '+text);const t=l.querySelector('input');t.checked=!t.checked;t.onchange();await settle();return t};
async function off(){
  const p=start();auto(p,base({on:false,host:''}));await draw(p);assert.equal(p.nodes['online-pages-panel'].hidden,false);assert.match(see(p),/has no address for pages yet/);assert(!p.button('online-pages','Put a page online'));
  p.run(`G.host='${HOST}'`);await draw(p);assert.match(see(p),/switched off on this hub/);
  const n=start();p.run('');n.run(`auto=()=>{throw Error('no')}`);await draw(n);assert.equal(n.nodes['online-pages-panel'].hidden,true,'somebody who may not sees no panel');
}
async function put(){
  const p=start();auto(p,base());await draw(p);assert.match(see(p),/Did an agent make you a web page\?/);await press(p,'Put a page online');assert.equal(sent(p,'online_put').length,0);
  assert.match(see(p),/What goes online/);assert.match(see(p),/2 files, 30 B/);assert.match(see(p),/1 other file beside it/);assert.match(see(p),/site\/<b>\.txt/);
  assert.equal(sent(p,'online_look').at(-1).name,'garden-abc234','a name nobody guesses, looked at with the rest');
  await tick(p,'<b>.txt');assert.deepEqual(sent(p,'online_look').at(-1).files,['site/index.html','site/a.js','site/<b>.txt']);assert.equal(sent(p,'online_look').at(-1).revision,5,'the revision stays the one on show');
  p.run('answer=async()=>false');await press(p,'Put it online');assert.equal(sent(p,'online_put').length,0);const q=plain(p.run('asked').at(-1));assert.deepEqual(q.lines[0],'garden-abc234.'+HOST);assert.match(q.text,/Anyone who has the address can open it/);
  p.run('answer=async()=>true');await press(p,'Put it online');assert.deepEqual(sent(p,'online_put')[0],{project_id:'p1',name:'garden-abc234',expires_days:30,seen:'s3',start:'site/index.html',revision:5,files:['site/index.html','site/a.js','site/<b>.txt'],hosts:[],sure:false});
  p.run(`G=${JSON.stringify(base({pages:[PAGE]}))};held.online_put[0].y({page:${JSON.stringify(PAGE)}})`);await settle();assert.match(see(p),/The hub sends this address to nobody/);assert(!p.button('online-pages','Put it online'));await press(p,'Copy');assert.deepEqual([...p.run('copied')],[PAGE.address]);
  await draw(p);assert.match(see(p),/sends this address to nobody/);p.run("current={id:'p2',revision:1,selected_revision:1};G.pages=[]");await draw(p);assert.doesNotMatch(see(p),/garden-x7/,'never in another project');
}
async function found(){
  const p=start();auto(p,base(),{...LOOK,stops:['site/index.html asks for a password.'],asks:['It says PayPal.']});await draw(p);await press(p,'Put a page online');assert.match(see(p),/can't go online yet/);assert.doesNotMatch(see(p),/Look at this first/);
  await press(p,'Put it online');assert.match(p.run('toasts').at(-1),/asks for a password/);assert.equal(p.run('asked').length,0);
  p.run('L.stops=[]');await tick(p,'<b>.txt');assert.match(see(p),/Look at this first/);await press(p,'Put it online');assert.match(p.run('toasts').at(-1),/tick that it may/);assert.equal(sent(p,'online_put').length,0);
  await tick(p,'I looked');p.run("L.asks=['Something else.']");await tick(p,'<b>.txt');await press(p,'Put it online');assert.equal(sent(p,'online_put').length,0,'a new question is a new yes');await tick(p,'I looked');await press(p,'Put it online');assert.equal(sent(p,'online_put')[0].sure,true);
  p.run("held.online_put[0].n(Error('The files changed since you looked'))");await settle();assert.match(p.run('toasts').at(-1),/changed since/);assert(p.button('online-pages','Put it online'),'the form stays');
}
async function sites(){
  const p=start();auto(p,base(),{...LOOK,wants:['fonts.example.com'],missing:['site/gone.png']});await draw(p);await press(p,'Put a page online');assert.match(see(p),/won't be there: site\/gone\.png/);const t=await tick(p,'fonts.example.com');assert(t);assert.deepEqual(sent(p,'online_look').at(-1).hosts,['fonts.example.com']);await press(p,'Put it online');assert.deepEqual(sent(p,'online_put')[0].hosts,['fonts.example.com']);
  // the look that comes back late never wins
  const q=start();auto(q,base());await draw(q);await press(q,'Put a page online');q.run('auto=()=>undefined');await tick(q,'a.js');await tick(q,'<b>.txt');q.run(`held.online_look[1].y({...L,count:9,seen:'new'});held.online_look[0].y({...L,count:7,seen:'old'})`);await settle();assert.match(see(q),/9 files/);assert.doesNotMatch(see(q),/7 files/);
  q.run('auto=()=>undefined');await tick(q,'a.js');q.button('online-pages','Put it online').onclick();await settle();assert.equal(q.run('asked').length,0,'waits for the look under way');q.run(`held.online_look[2].y({...L,seen:'last'})`);await settle();assert.equal(sent(q,'online_put')[0].seen,'last');
}
async function row(){
  const p=start();auto(p,base({pages:[PAGE]}),{...LOOK,changed:{new:[],gone:['x'],other:['y']}});await draw(p);
  assert.match(see(p),/garden-x7\.pages\.example\.net/);assert.match(see(p),/Online for anyone with the address, until day 9/);assert.match(see(p),/revision 3 · put there day 2 by erek · online since day 1/);assert.match(see(p),/One of its files is different in the project now/);
  const a=p.walk(p.nodes['online-pages']).find(n=>n.tag==='a');assert.equal(a.rel,'noopener noreferrer');
  await press(p,'Update');assert.match(see(p),/From revision 3 to 5: 1 file changed, 1 gone/);p.run('answer=async()=>true');await press(p,'Update the page');const u=sent(p,'online_update')[0];assert.deepEqual([u.id,u.version,u.revision,'name' in u],['on_1',2,5,false]);p.run("held.online_update[0].n(Error('x'))");await settle();await press(p,'Cancel');
  await press(p,'Change');const name=p.walk(p.nodes['online-pages']).find(n=>n.tag==='input');name.value='garden-new';await press(p,'Save');assert.deepEqual(sent(p,'online_set')[0],{id:'on_1',name:'garden-new'});p.run("held.online_set[0].y({})");await settle();
  await press(p,'Take down');assert.equal(sent(p,'online_down').length,1,'one press, no question');p.run(`G.pages[0]={...G.pages[0],state:'off',open:false,off:3,off_by:'erek'};held.online_down[0].y({})`);await settle();assert.match(see(p),/Taken down ago by erek/);assert(!p.button('online-pages','Copy address'));
  p.run('answer=async()=>false');await press(p,'Put back');await press(p,'Remove');assert.equal(sent(p,'online_set').length,1);assert.equal(sent(p,'online_remove').length,0);p.run('answer=async()=>true');await press(p,'Remove');assert.equal(sent(p,'online_remove').length,1);
  const s=start();auto(s,base({pages:[PAGE],may_make:false}));await draw(s);assert(s.button('online-pages','Take down'));assert(s.button('online-pages','Remove'));for(const x of ['Update','Change','Put a page online'])assert(!s.button('online-pages',x),x);
  const r=start();auto(r,base({pages:[PAGE],may_make:false,may_stop:false}));await draw(r);for(const x of ['Take down','Remove'])assert(!r.button('online-pages',x),x);
}
async function hub(){
  const p=start(['js/share-links.js']);const at='settings-share-links';p.run(`var G=${JSON.stringify(base({on:false,host:'',check:'',reached:null}))};auto=op=>op==='share_links_get'?{on:false,links:[]}:op==='online_get'?G:op==='online_hub_set'?{}:undefined`);
  const go=async()=>{p.run('shareLinksLoad()');await settle()};await go();assert.match(see(p,at),/Pages online:  \| off/);assert(!p.button(at,'Switch pages online on'),'an address first');
  const host=p.nodes['online-host']||p.walk(p.nodes[at]).find(n=>n.id==='online-host');host.value=HOST;await press(p,'Save address',at);assert.deepEqual(sent(p,'online_hub_set')[0],{host:HOST});
  p.run(`G=${JSON.stringify(base({on:false,reached:null,reopens:2}))}`);await go();assert.match(see(p,at),/Nobody has opened it since/);p.run('answer=async()=>false');await press(p,'Switch pages online on',at);assert.match(p.run('asked').at(-1).text,/2 pages open again.*not been opened yet/);assert.equal(sent(p,'online_hub_set').length,1);
  p.run('answer=async()=>true');await press(p,'Switch pages online on',at);assert.deepEqual(sent(p,'online_hub_set')[1],{on:true});p.run(`G=${JSON.stringify(base({pages:[PAGE]}))}`);await go();assert.match(see(p,at),/Garden: /);await press(p,'Take every page down',at);assert.deepEqual(sent(p,'online_hub_set')[2],{on:false});
}
(async()=>{for(const t of [off,put,found,sites,row,hub]){await t();console.log('ok',t.name)}})().catch(e=>{console.error(e);process.exit(1)});
