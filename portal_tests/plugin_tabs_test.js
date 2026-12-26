// node portal_tests/plugin_tabs_test.js (hub_tests/plugin_host_cases.py runs it)
// Hub 1.310.0: where a plugin's screens show: the tabs of a project with the real detail.js, route.js, files.js and plugin-tabs.js on a page whose history works like a browser's, the
// button above a file, Jump to, the page of its own (static/plugin-page.js) and a person's own page (static/js/me-plugins.js).
const assert=require('node:assert/strict'),vm=require('node:vm'),{make,hub,wait,read}=require('./plugin_page.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),cut=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);return s.slice(i,s.indexOf(b,i))};
const S=(plugin,key,title,where='project')=>({plugin,name:plugin[0].toUpperCase()+plugin.slice(1),key,title,where,ready:true,why:''});
function browser(p,at=''){   // entries with their own state, and go() that lands a moment later
  const {env}=p,stack=[{hash:at,state:null}];let pos=0;const fire=type=>env.dispatchEvent({type}),part=u=>{const i=u.indexOf('#');return i<0?'':u.slice(i)},copy=s=>JSON.parse(JSON.stringify(s));
  env.location={origin:'https://hub.test',pathname:'/ai/',search:'',hostname:'hub.test',reload(){p.reloaded=true},assign(u){p.went=u},get hash(){return stack[pos].hash},set hash(x){if(x===stack[pos].hash)return;stack.length=pos+1;stack.push({hash:x,state:null});pos++;setTimeout(()=>{fire('popstate');fire('hashchange')},0)}};
  env.history={get state(){return stack[pos].state},replaceState(s,t,u){stack[pos]={hash:part(u),state:copy(s)}},pushState(s,t,u){stack.length=pos+1;stack.push({hash:part(u),state:copy(s)});pos++},go(n){setTimeout(()=>{if(pos+n<0||pos+n>=stack.length)return;const was=stack[pos].hash;pos+=n;fire('popstate');if(stack[pos].hash!==was)fire('hashchange')},0)}};
  p.url=()=>env.location.hash;p.back=async()=>{env.history.go(-1);await wait(90)};p.forward=async()=>{env.history.go(1);await wait(90)};p.go=async x=>{env.location.hash=x;await wait(120)};p.entries=()=>stack.map(e=>e.hash);
}
async function portal(h,at){
  h.ops={get_project:a=>({id:a.project_id,name:a.project_id==='P'?'Thesis':'Other',revision:h.rev||7,selected_revision:a.revision||h.rev||7,manifest:{'paper.pdf':'h1','a.md':'h2'}}),...h.ops};
  const p=make(h,{files:[]});browser(p,at);const {env}=p,mk=(t,id,up)=>{const n=p.el(t);n.id=id;(up||p.doc.body).append(n);return n};
  const bar=mk('div','detail-tabs');bar.append(p.el('span',undefined,'subnav-indicator'));
  for(const k of ['overview','files','settings']){const b=mk('button','tab-'+k,bar);b.dataset.pane=k;b.setAttribute('role','tab');b.setAttribute('aria-selected',String(k==='overview'));mk('div','pane-'+k).hidden=k!=='overview'}
  for(const id of ['detail-view','file-dialog-body'])mk('div',id);
  p.run(`var viewTabSets={},SETTINGS_TABS=[['general','General']],settingsTabs=null,tabBars=[],scrollY=0,anim=()=>{},skelRows=()=>[];function scrollTo(){}
    currentView='home';function view(n){currentView=n;pluginTabsView(n)}function projectPanelsBlank(){pluginTabsBlank()}function detailSkeleton(){}function lockDetail(){}async function renderDetailExtras(){}function renderDetail(){pluginTabsRender()}
    async function projectReload(id){if(current&&current.id===id)await openProject(id)}openFileDialog=async f=>{opened_.push(f)};var opened_=[];fxLoadProject=async()=>({revision:7,manifest:{'paper.pdf':'h1'},sizes:{},parts:new Set()});`);
  const d=read('js/detail.js');p.run(cut(d,"let detailPane='overview'",'function setCount('));p.run(cut(d,'let openSeq=0','function projectOverviewTools('));
  p.run(read('js/plugin-host.js'));p.run(read('js/plugin-tabs.js'));p.run('var projectDrawn=renderDetail');p.run(read('js/route.js'));await p.run('routeStart()');await wait(120);
  p.tabs=()=>bar.querySelectorAll('[role=tab]').map(b=>b.textContent||b.dataset.pane);p.pane=()=>p.run('detailPane');p.open=async(id='P')=>{await p.run(`openProject('${id}')`);await wait(60)};p.press=async id=>{p.$('tab-'+id).onclick();await wait(60)};
  p.live=()=>p.doc.querySelectorAll('iframe').length;p.shown=()=>p.doc.querySelectorAll('.plugin-slot').filter(n=>!n.hidden&&!n.parentNode.hidden).map(n=>n.attrs['aria-label']);
  return p;
}
const LIB='plugin.lib.main';
(async()=>{
// one tab for the screen, made only when it is opened, with an address that comes back
let h=hub({screens:[S('lib','main','Library'),S('lib','whole','Everywhere','hub')],opens:[{type:'pdf',plugin:'lib',screen:'main',label:'Open in the library',name:'Lib'},{type:'csv',plugin:'gone',screen:'x',label:'Nothing',name:'Gone'}]}),p=await portal(h);
await p.open();same([p.tabs(),p.live(),p.url()],[['overview','files','Library','settings'],0,'#project/P'],'a tab, and no frame before it is opened');
await p.press(LIB);same([p.live(),p.shown(),p.url(),p.$('pane-overview').hidden,p.$('tab-'+LIB).attrs['aria-selected']],[1,['Library'],'#project/P/'+LIB,true,'true']);assert(p.$('pane-'+LIB).textContent.includes('From the plugin Lib'));
same(p.h.calls.filter(c=>c[0]==='plugin_open').map(c=>c[1]),[{id:'lib',screen:'main',project_id:'P'}]);
await p.press('files');const first=p.last();await p.press(LIB);same([p.live(),p.last()===first],[1,true],'kept while you move between the tabs');
p.$('tab-'+LIB).onkeydown(p.ev('keydown',{key:'ArrowRight'}));same(p.pane(),'settings','the arrows go through it');p.$('tab-settings').onkeydown(p.ev('keydown',{key:'ArrowLeft'}));same(p.pane(),LIB);await wait(30);
const s=await first.sdk().ready();await s.params.set({file:'a b/ü.pdf',page:'3'});await wait(320);const at=p.url();assert.match(at,/^#project\/P\/plugin\.lib\.main\/~file=a\+b%2F/);same(p.entries().length,2,'it adds nothing to the history');
assert.equal(p.$('pane-'+LIB).querySelector('.plugin-bar').querySelector('a').href,'static/plugin.html#lib/main/P/'+at.split('/').pop());
// leaving the project closes it; Back opens it again as it was
p.run("view('projects');routeWrite()");await wait();same([p.live(),p.url()],[0,'#projects']);await p.back();same([p.live(),p.shown(),p.url()],[1,['Library'],at]);const again=await p.last().sdk().ready();same(again.params.get(),{file:'a b/ü.pdf',page:'3'});
// the same address opened cold, and another set of parameters while it is open
p=await portal(hub({screens:h.screens}),at);same([p.pane(),p.shown(),p.url(),p.entries().length],[LIB,['Library'],at,1]);const cold=await p.last().sdk().ready();same(cold.params.get().page,'3');let told;cold.on('params',x=>told=x);await p.go('#project/P/'+LIB+'/~page=9');same([told,p.live(),p.url()],[{page:'9'},1,'#project/P/'+LIB+'/~page=9']);
// a screen that is not there: the project opens, with a word
p=await portal(hub({screens:[]}),'#project/P/plugin.gone.main');same([p.pane(),p.url(),p.tabs()],['overview','#project/P',['overview','files','settings']]);assert.match(p.said.at(-1),/not open in this project/);
// another project never shows the tab of the one before; what is not saved asks first
h=hub({screens:[S('lib','main','Library')]});h.ops={plugin_screens:a=>a.project_id==='P'?undefined:{screens:[],opens:[]}};p=await portal(h);await p.open();await p.press(LIB);const l=await p.last().sdk().ready();await l.ui.dirty(true);
p.answers.push(false);await assert.rejects(p.run("openProject('Q')"),/still in the project/);same([p.asked.length,p.live(),p.run('current.id')],[1,1,'P']);await wait(60);same(p.url(),'#project/P/'+LIB,'the address stays too');
p.run("view('board')");same(p.live(),1,'it waits, with what is not saved');assert.match(p.said.at(-1),/not saved/);p.run("view('projects')");p.answers.push(true);await p.open('Q');same([p.live(),p.pane(),p.tabs()],[0,'overview',['overview','files','settings']]);
// turned off meanwhile: the frame goes, and the tab the next time the project is drawn
p=await portal(hub({screens:[S('lib','main','Library')]}));await p.open();await p.press(LIB);p.h.on=false;p.tick();await wait(260);same(p.live(),0);assert.match(p.shown().length&&p.$('pane-'+LIB).textContent,/turned off/);p.run('pluginTabsKnown.clear()');await p.open();same([p.pane(),p.tabs().includes('Library')],['overview',false]);
// it saved files: the project is read again when you go to another tab
p=await portal(hub({screens:[S('lib','main','Library')]}));await p.open();await p.press(LIB);const w=await p.last().sdk().ready();await w.files.save([{path:'a',text:'b'}]);p.h.rev=8;await p.press('files');await wait();same([p.run('current.revision'),p.pane(),p.live()],[8,'files',1]);
await w.ui.openFile('paper.pdf').then(()=>assert.fail('it does not show'),e=>same(e.code,'busy'));await p.press(LIB);await w.ui.openFile('paper.pdf');same(p.run('opened_[0].path'),'paper.pdf');await assert.rejects(w.ui.openFile('__proto__'),/not in the project/);await w.ui.openTask('t1');same(p.opened.at(-1),['task','t1']);
// more than two: one tab with a chooser; the address names the screen
p=await portal(hub({screens:[S('lib','main','Library'),S('fix','main','Point and fix'),S('tab','x','Tables')]}),'#project/P/plugin.fix.main/~a=1');same([p.tabs(),p.pane(),p.shown(),p.url()],[['overview','files','Plugins','settings'],'plugins',['Point and fix'],'#project/P/plugin.fix.main/~a=1']);
const chips=()=>p.$('pane-plugins').querySelector('.plugin-choose').children;await chips()[2].onclick();await wait(60);same([p.shown(),p.live(),p.url(),chips().map(c=>c.attrs['aria-pressed'])],[['Tables'],2,'#project/P/plugin.tab.x',['false','false','true']]);await chips()[1].onclick();await wait();same([p.shown(),p.live()],[['Point and fix'],2]);
p=await portal(hub({screens:[S('a','m','Same'),S('b','m','Same')]}));await p.open();same(p.tabs().slice(2,4),['Same (A)','Same (B)']);
// names the hub would never send
p=await portal(hub({screens:[S('../x','m','X'),{...S('ok','m','<b>\n'+'y'.repeat(90)),name:'N'}]}));await p.open();same(p.tabs().length,4);assert(p.tabs()[2].length<=40&&p.tabs()[2].startsWith('<b> y'));
// ---- a file a plugin can open ----
p=await portal(h=hub({screens:[S('lib','main','Library')],opens:[{type:'pdf',plugin:'lib',screen:'main',label:'Open in the library',name:'Lib'},{type:'md',plugin:'gone',screen:'x',label:'No',name:'Gone'}]}));await p.open();
const box=p.el('div'),up=p.el('div');up.append(box);p.doc.body.append(up);p.env.box2=box;const file=x=>{p.env.f_={project_id:'P',path:'paper.pdf',revision:7,...x};p.run('pluginTabsFile(box2,f_)')};
file();await wait();same(up.children[0].children.map(b=>[b.textContent,b.className]),[['Open in the library','primary']]);file({path:'a.md'});await wait();same(up.children.length,1,'no button for a screen that is not there');p.run('fileLinkNewest=f=>f.revision===7');file({revision:3});await wait();same(up.children.length,1,'nor for an older revision');
file();await wait();const b=up.children[0].children[0];await b.onclick();await wait(80);same([p.pane(),p.url(),p.shown()],[LIB,'#project/P/'+LIB+'/~file=paper.pdf',['Library']]);same((await p.last().sdk().ready()).params.get(),{file:'paper.pdf'});p.run('pluginTabsFile(box2,null)');same(up.children.length,1);
// Jump to: the screens of this project, and of the whole hub on a page of their own
p=await portal(hub({screens:[S('lib','main','Library'),S('lib','whole','Everywhere','hub')]}));await p.open();p.run('jumpToExtras.at(-1)()');await wait();const lines=p.run('jumpToExtras.at(-1)()');same(lines.map(x=>x.label),['Library in Thesis','Everywhere']);await lines[1].run();same(p.opened_,[['static/plugin.html#lib/whole','_blank','noopener']]);await lines[0].run();await wait(60);same(p.shown(),['Library']);
// ---- the page of its own ----
async function own(at,h,who=()=>200){
  const p=make(h,{files:[]});browser(p,at);p.doc.title='';p.doc.getElementById=p.$;for(const [t,id] of [['a','pv-back'],['h1','pp-title'],['span','pp-from'],['main','pp-screen'],['div','notice']]){const n=p.el(t);n.id=id;p.doc.body.append(n)}
  p.env.fetch=async(url,o)=>{const {op,args}=JSON.parse(o.body);p.urls=url;const st=who(op);if(st!==200)return {ok:false,status:st,json:async()=>({error:'Not for you'})};try{const d=await h.api(op,args);return {ok:true,status:200,json:async()=>d}}catch(e){return {ok:false,status:400,json:async()=>({error:e.message})}}};
  for(const f of ['js/plugin-host.js'])p.run(read(f));const c=read('plugin-page.js');vm.runInContext('delete globalThis.$;delete globalThis.el;delete globalThis.api;delete globalThis.notice',p.env);vm.runInContext(c,p.env);await wait(80);return p;
}
p=await own('#lib/main/P/~file=a.pdf',hub({screens:[S('lib','main','Library')]}));same([p.last().src,p.$('pp-title').textContent,p.$('pp-from').textContent,p.doc.title,p.$('pv-back').href,p.urls],['../oauth/plugin/abcdefghijklmnop1234/index.html','Library','Thesis · From the plugin Lib','Library · Lib · AI Hub','../#project/P','../api/rpc']);
const o=await p.last().sdk().ready();same(o.params.get(),{file:'a.pdf'});await o.params.set({file:'b.pdf'});await wait(320);same(p.url(),'#lib/main/P/~file=b.pdf');await o.ui.openFile('x/y.md');await o.ui.openTask('t1');same(p.opened_.map(x=>x[0]),['../#file/P/x%2Fy.md','../#board/task/t1']);await p.go('#lib/other/P');same(p.reloaded,true);
p=await own('#lib/main/P',hub({screens:[S('lib','main','Library')]}),op=>op.startsWith('me_')?200:403);same([p.h.calls.map(c=>c[0]).every(x=>x.startsWith('me_')),p.live===undefined,p.frames_.length,p.$('pv-back').href],[true,true,1,'../me']);const m=await p.last().sdk().ready();await assert.rejects(m.ui.openFile('a'),/cannot be opened from here/);
p=await own('#lib/main/P',hub({screens:[S('lib','main','Library')]}),()=>401);same([p.went,p.frames_.length],['../oauth/portal?next=%2Fai%2F%23lib%2Fmain%2FP',0]);p=await own('',hub());assert.match(p.$('pp-screen').textContent,/Open this page from a plugin/);
// ---- a person's own page ----
async function person(ops){const h=hub();h.ops=ops;const p=make(h);for(const id of ['me-plugins-panel','me-plugins']){const n=p.el('div');n.id=id;p.doc.body.append(n)}p.$('me-plugins-panel').hidden=true;p.run("var row=(a,b,...x)=>{const n=el('div',a+' / '+b);n.append(...x);return n}");p.run(read('js/me-plugins.js'));await wait(60);return p}
p=await person({list_projects:()=>[{id:'P',name:'Thesis'},{id:'Q',name:'Old',archived:true},{id:'R',name:'Empty'}],plugin_screens:a=>({screens:a.project_id==='P'?[S('lib','main','Library'),{...S('x','m','Later'),ready:false},S('bad id','m','No')]:a.project_id?[]:[S('lib','whole','Everywhere','hub')]})});
same([p.$('me-plugins-panel').hidden,p.$('me-plugins').children.map(n=>n.textContent)],[false,['For the whole hub','Everywhere / From the plugin LibOpen','Thesis','Library / From the plugin LibOpen','Later / From the plugin X · an owner still has to get its files']]);same(p.$('me-plugins').querySelectorAll('a').map(a=>a.href),['static/plugin.html#lib/whole','static/plugin.html#lib/main/P']);
p=await person({plugin_screens:()=>{throw Error('Unknown operation')}});same([p.$('me-plugins-panel').hidden,p.h.calls.length],[true,1],'an older hub is asked once');
console.log('plugin screens, their places: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
