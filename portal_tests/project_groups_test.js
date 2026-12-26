// node portal_tests/project_groups_test.js [<hub address> <json>] (hub_tests/project_groups_cases.py runs it, alone and against its own local hub)
// Hub 1.295.0, static/js/project-groups.js with the real projects.js, file-explorer.js, project-rename.js and home.js on a stand-in page: nothing changes without a group; the parts,
// their order and which are closed; the filter, the sort and the archive; the mark everywhere; the offer; Sort into groups with its suggestions, Undo, a refusal, a lost answer and two presses;
// archiving the quiet ones; and the group, colour and mark in the pop-up that edits a project.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),NOW=Date.UTC(2027,0,4,12);
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const P=(id,name,o={})=>({id,name,description:'',revision:3,updated:NOW/1000-3600,archived:false,last:{},...o});
const IDS={'project-dialog':'dialog','new-project':'button','cancel-project':'button','create-form':'form',name:'input',description:'input','projects-tab':'button',back:'button',refresh:'button','connections-tab':'button','checkpoint-form':'form',upload:'input',
  'search-results':'div',search:'input','search-kind':'select','search-button':'button','search-history':'input','search-history-row':'label','project-name':'h2','project-description':'p','home-view':'section','home-overview':'div','home-state':'span','home-refresh':'button'};
function make(list,{store={},may='()=>true',who='{hub_account:true}',ask}={}){
  const p=env([],{ids:IDS,now:NOW}),d=p.document;for(const [k,v] of Object.entries(store))p.local.setItem(k,v);
  const all=(root,s)=>p.walk(root).slice(1).filter(x=>x.tag!=='#text'&&(s.startsWith('#projects-view>')?x.classList&&x.classList.contains('toggle-row'):x.matches(s.replace(':scope > ',''))));
  d.querySelectorAll=s=>all(p.html,s);d.querySelector=s=>d.querySelectorAll(s)[0]||null;
  const mk=d.createElement;d.createElement=t=>{const n=mk(t);n.querySelectorAll=s=>all(n,s);n.querySelector=s=>n.querySelectorAll(s)[0]||null;n.closest=s=>{let x=n;while(x&&!(x.matches&&x.matches(s)))x=x.parentNode;return x||null};
    if(!n.prepend)n.prepend=(...x)=>{for(const y of x.reverse())n.insertBefore(y,n.firstChild)};return n};
  for(const id of ['create-form','checkpoint-form']){const f=p.nodes[id],b=d.createElement('button');b.className='primary';const a=d.createElement('div');a.className='actions';a.append(b);f.append(a);f.querySelector=s=>s.includes('actions')?a:b}
  const row=d.createElement('div');row.className='toggle-row';const arch=d.createElement('button');arch.id='toggle-archived';row.append(arch);const grid=d.createElement('div');grid.id='project-list';const view=d.createElement('section');view.id='projects-view';view.append(row,grid);p.main.append(view);
  p.run(`window=globalThis;portalMay=${may};portalWhoData=${who};displayZone=()=>'';prefGet=()=>'';jumpToExtras=[];hub=${JSON.stringify(list)};currentView='projects';
    notice=(t,e,o)=>{toasts.push(t);last={t,e:!!e,o:o||null}};var last=null;timeEl=(t,m,x)=>el('time',(x||'')+'then');auto=op=>op==='list_projects'?JSON.parse(JSON.stringify(hub)):undefined;countUp=()=>{};connections=()=>{};searchWords=()=>[];setInterval=()=>0;`);
  let open=0;if(ask){p.run('window').hubAsk=async(...x)=>{open++;try{return await ask(...x)}finally{open--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}')}
  const v=require('node:fs').readFileSync(__dirname+'/../static/js/views.js','utf8');p.run(v.slice(v.indexOf('function moreMenu('),v.indexOf('/* ---- Status pills'))+v.match(/async function refresh\(\)[^\n]*/)[0]+';function skelCards(){return []}');
  for(const f of ['project-groups','projects','project-rename','file-explorer','home','home-calm'])p.load(`js/${f}.js`);
  p.run(`currentView='projects';moreMenu=(f=>(...a)=>{const m=f(...a);m.menu.items=()=>[...m.menu.children].map(b=>b.textContent);return m})(moreMenu)`);
  p.go=async()=>{await p.run('refresh()');await settle();p.run('pgTools()')};
  p.parts=()=>grid.children.filter(x=>x.className==='pg-part').map(s=>{const b=s.querySelector('.pg-fold'),g=s.querySelector('.pg-cards');return [b.dataset.group,g.children.length,b.getAttribute('aria-expanded')]});
  p.fold=k=>d.querySelectorAll('.pg-fold').find(b=>b.dataset.group===k);p.cards=()=>d.querySelectorAll('.card').map(c=>c.dataset.pid);p.grid=grid;p.prefs=()=>JSON.parse(p.local.getItem('aihub-project-groups')||'{}');
  p.menu=k=>p.fold(k).closest('.pg-head').querySelector('.hc-menu');p.sent=op=>p.run('calls').filter(c=>c[0]===op).map(c=>c[1]);
  p.wait=async()=>{for(let i=0;i<8;i++){await settle();if(ask)await new Promise(r=>setTimeout(r,25));if(open)i=0}};
  p.press=async b=>{assert(b,'the button is there');assert(!b.disabled,b.textContent+' can be pressed');if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){},submitter:b})}else b.onclick({preventDefault(){},currentTarget:b});await p.wait()};
  p.tick=async id=>{const t=p.run('pgBox').list.querySelectorAll('input').find(x=>x.dataset.pid===id);t.checked=!t.checked;t.onchange();await settle()};
  p.box=()=>p.run('pgBox');p.toast=()=>p.run('last');return p;
}
async function live(){
  const ask=async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
  const p=make([],{ask}),[a,b,c]=at.ids;await p.go();await p.wait();same(p.parts(),[]);p.run('pgSortOpen()');await p.wait();
  const idea=p.box().ideas.children.find(x=>p.flat(x).includes(at.names[0]));assert(idea,'the hub suggests them: '+p.flat(p.box().ideas));await p.press(p.button(idea,'Use'));
  const g=p.parts()[0];assert(at.names[0].startsWith(g[0])&&g[1]===3,JSON.stringify(p.parts()));await p.toast().o.action.run();await p.wait();same(p.parts(),[],'Undo');
  for(const id of [a,b])await p.tick(id);p.box().name.value='Birds';p.box().name.oninput();await p.press(p.box().go);same(p.parts()[0],['Birds',2,'true']);
  p.run(`current=projects.find(x=>x.id===${JSON.stringify(b)});prOpen()`);const f=p.run('pgFieldsBox');f.mark.value='NAS';await p.press(p.run('prBox').save);assert.match(f.box.children.map(x=>x.textContent).join(),/one emoji, or one or two letters/);
  f.mark.value='N';p.walk(f.box).filter(x=>x.type==='radio').forEach(r=>{r.checked=r.value==='purple'});await p.press(p.run('prBox').save);assert(!p.run('prBox').d.open);same(p.run('pgLook')(b),{group:'Birds',colour:'purple',mark:'N'});
  assert.equal(p.walk(p.grid).find(x=>x.dataset&&x.dataset.pid===b&&x.classList.contains('pg-mark')).dataset.mark,'N');console.log('ok live');
}
(async()=>{
if(url)return live();
// nothing is grouped: the page as it was
let L=[P('a','Alpha'),P('b','Beta'),P('c','Gamma',{archived:true})],p=make(L);await p.go();
same(p.grid.children.map(x=>x.tag),['button','button'],'cards, no parts');same(p.parts(),[]);assert.equal(p.nodes['pg-offer'],undefined);assert.equal(p.document.querySelectorAll('.pg-mark').length,0);same(p.nodes['projects-more-menu'].items(),['Sort into groups']);
// groups, their order, folds
L=[P('a','Alpha',{group:'Lab'}),P('b','Beta',{group:'Apps',colour:'blue',mark:'B'}),P('c','Gamma'),P('d','Delta',{group:'Lab',archived:true}),P('e','Epsilon',{group:'Lab'})];p=make(L);await p.go();
same(p.parts(),[['Apps',1,'true'],['Lab',2,'true'],['',1,'true']]);same(p.cards(),['b','a','e','c']);assert.match(p.flat(p.fold('')),/Other projects \| 1 \| , 1 project/);
await p.press(p.fold('Lab'));same(p.parts()[1],['Lab',2,'false']);same(p.prefs().closed,['Lab']);assert(p.grid.children[1].children[1].hidden);p.run('renderProjects(false)');same(p.parts()[1],['Lab',2,'false'],'closed stays closed');
same(p.menu('Lab').items(),['Move up','Rename this group']);same(p.menu('Apps').items(),['Move down','Rename this group']);await p.press(p.button(p.menu('Lab'),'Move up'));same(p.parts().map(x=>x[0]),['Lab','Apps','']);same(p.prefs().order,['Lab','Apps']);
await p.press(p.nodes['toggle-archived']);same(p.parts()[0],['Lab',3,'false']);await p.press(p.nodes['toggle-archived']);
p.nodes['project-filter'].value='alpha';p.nodes['project-filter'].oninput();same(p.parts(),[['Lab',1,'true']],'a filter opens what it finds');await p.press(p.fold('Lab'));same(p.prefs().closed,['Lab'],'and changes nothing of yours');p.nodes['project-filter'].value='';p.nodes['project-filter'].oninput();same(p.parts()[0],['Lab',2,'false']);
p.run("projectSort='name'");p.run('renderProjects(false)');same(p.cards().slice(0,2),['a','e']);
// the marks: one helper, and all follow
const big=p.document.querySelectorAll('.pg-mark').find(x=>x.dataset.pid==='b');assert.equal(big.className,'pg-mark pg-c-blue pg-big');assert.equal(big.dataset.mark,'B');assert.equal(big.getAttribute('aria-hidden'),'true');assert.equal(big.textContent,'','the name beside it stays the name');
const none=p.run('pgMark')('a');p.main.append(none);assert.equal(none.className,'pg-mark pg-none pg-dot');p.run("hub[0].colour='red'");await p.go();assert.equal(none.className,'pg-mark pg-dot pg-c-red','it follows');
const row=p.run('hcRow')({kind:'project',project:'b',title:'Beta',why:'Saved',at:1});assert.equal(row.querySelector('strong').children[0].dataset.mark,'B');assert.equal(row.querySelector('strong').textContent,'Beta');
// Explorer
p.run("fxHubInit();fxHubMode('explorer')");let rows=()=>p.run('fxh').view.node.querySelector('.fx-list').children;same(rows().map(r=>r.dataset.group??'row'),['Lab','Apps','row','','row']);await p.press(rows()[0]);same(rows().map(r=>r.dataset.group??'row'),['Lab','row','row','Apps','row','','row']);same(p.prefs().closed,[]);
// rename a group, with Undo
p.run("answer=async()=>'Homelab'");p.run("auto=(op,a)=>{if(op==='list_projects')return JSON.parse(JSON.stringify(hub));if(op==='project_sort_set'){const was={};for(const [k,v] of Object.entries(a.groups)){const x=hub.find(p=>p.id===k);was[k]=x.group||'';if(v)x.group=v;else delete x.group}return {changed:1,was,gone:[]}}if(op==='project_archive'){hub.find(p=>p.id===a.project_id).archived=a.archived;return {}}if(op==='project_sort_ideas')return {ideas}}");p.run('var ideas=[]');
await p.press(p.button(p.menu('Lab'),'Rename this group'));same(p.sent('project_sort_set')[0].groups,{a:'Homelab',d:'Homelab',e:'Homelab'},'the archived one too');same(p.parts().map(x=>x[0]),['Homelab','Apps','']);await p.toast().o.action.run();await p.wait();same(p.parts().map(x=>x[0]).sort(),['','Apps','Lab']);
// no group left: as it was
p.run('for(const x of hub)delete x.group');await p.go();same(p.parts(),[]);same(p.grid.children.map(x=>x.tag),['button','button','button','button']);
// the pinned ones first, where the look has pins
p=make([P('a','A',{group:'Lab'}),P('b','B',{group:'Lab'}),P('c','C')],{store:{'aihub-pins':'["c"]'}});await p.go();same(p.parts().map(x=>x[0]),['Lab','']);const o=p.document.createElement('div');o.id='project-order';p.main.append(o);p.run('pgAgain()');same(p.parts(),[[' pinned',1,'true'],['Lab',2,'true']]);
// the offer
const many=n=>Array.from({length:n},(_,i)=>P('p'+i,'Project '+i));
p=make(many(12));await p.go();assert.equal(p.nodes['pg-offer'],undefined,'twelve are not many');p=make(many(13));await p.go();assert.match(p.flat('pg-offer'),/^Sort 13 projects into groups\?/);await p.press(p.button('pg-offer','No thanks'));assert.equal(p.document.getElementById('pg-offer'),null);await p.go();assert.equal(p.document.getElementById('pg-offer'),null);assert.equal(p.prefs().asked,true);
p=make(many(13),{may:"op=>!['project_sort_set','project_sort_ideas'].includes(op)"});await p.go();assert.equal(p.document.getElementById('pg-offer')||null,null);assert(p.nodes['projects-more'].parentNode.hidden,'a role that may not sees nothing');
// Sort into groups
const old=NOW/1000-100*86400;p=make([P('a','Lab one'),P('b','Lab two'),P('c','Bread',{updated:old}),P('k','AI Hub Agent Kit',{updated:old}),P('z','Old',{updated:old-86400})]);await p.go();let go=0;
p.run('pgSortOpen()');await settle();let b=p.box();assert(b.d.open);same(p.flat(b.ideas),'');p.run('held').project_sort_ideas[0].y({ideas:[{group:'Lab',projects:['a','b'],why:'their names begin the same',there:false}]});await p.wait();assert.match(p.flat(b.ideas),/Lab \| Lab one, Lab two \| 2 projects, their names begin the same/);
assert(b.go.disabled);await p.tick('a');assert(b.go.disabled,'a group is needed');b.name.value='New';b.name.oninput();assert(!b.go.disabled);b.form.onsubmit({preventDefault(){},submitter:b.go});b.form.onsubmit({preventDefault(){},submitter:b.go});await settle();assert.equal(p.sent('project_sort_set').length,1,'two presses are one');
p.run('held').project_sort_set[0].n(Error('Could not reach the hub.'));await p.wait();same([p.toast().t,p.toast().e],['Could not reach the hub.',true]);assert(b.picked.has('a')&&b.name.value==='New'&&!b.go.disabled,'what was ticked stays');
await p.press(p.button(b.ideas,'Not now'));assert.equal(p.flat(b.ideas),'');same(p.prefs().no,['lab/2']);
// the quiet ones: listed first, nothing ticked, the kit left out, and only what is ticked
b.quiet.checked=true;b.quiet.onchange();assert.match(b.quietT.textContent,/2 projects without a save for 90 days/);same(p.walk(b.list).filter(x=>x.tag==='input').map(x=>x.dataset.pid).slice(0,2),['z','c']);assert.equal(b.picked.size,0);assert(b.name.hidden&&b.go.disabled);await p.tick('z');assert.equal(b.go.textContent,'Archive 1');
b.form.onsubmit({preventDefault(){},submitter:b.go});await settle();same(p.sent('project_archive'),[{project_id:'z',archived:true}]);p.run('held').project_archive[0].y({});p.run("hub.find(x=>x.id==='z').archived=true");await p.wait();assert.match(p.toast().t,/^Archived 1 project\./);assert.match(b.quietT.textContent,/1 project without/);
// the hub cannot suggest: sorting by hand still works
p=make([P('a','A'),P('b','B')]);await p.go();p.run('pgSortOpen()');await settle();p.run('held').project_sort_ideas[0].n(Error('no'));await p.wait();assert.match(p.flat(p.box().ideas),/sort by hand/);
// the pop-up of one project
p.run("current=projects[0];prOpen()");let f=p.run('pgFieldsBox');f.mark.value='abc';p.run('prBox').form.onsubmit({preventDefault(){}});await p.wait();assert.equal(p.sent('project_look_set').length,0);assert.match(p.flat(f.box),/A mark is one emoji/);
f.mark.value=String.fromCodePoint(0x1f468,0x200d,0x1f469,0x200d,0x1f467);p.run('prBox').form.onsubmit({preventDefault(){}});await p.wait();same(p.sent('project_look_set')[0],{project_id:'a',mark:f.mark.value});p.run('held').project_look_set[0].n(Error('Only an owner'));await p.wait();assert(p.run('prBox').d.open);assert.match(p.run('prBox').problem.textContent,/Not saved\. Only an owner/);
p.run('prClose();prOpen()');f.box.querySelector('input').value='Kitchen';p.run('prBox').name.input.value='A2';p.run('prBox').form.onsubmit({preventDefault(){}});await p.wait();p.run('held').project_look_set[1].y({group:'Kitchen',colour:'',mark:''});await p.wait();same(p.sent('project_rename'),[{project_id:'a',name:'A2'}],'both are saved');
p.run("hub[0].group='Kitchen'");p.run('held').project_rename[0].y({id:'a',name:'A2',description:'',changed:['name']});await p.wait();assert(!p.run('prBox').d.open);same(p.run('pgLook')('a').group,'Kitchen');
// 1.298.0: the pin on a project's page (static/ui/project-order.js) moves it to Pinned at once, and back
p=make([P('a','A',{group:'Lab'}),P('b','B',{group:'Lab'})]);await p.go();{const acts=p.document.createElement('div'),q=p.document.querySelector;p.document.querySelector=s=>s==='#detail-view .project-actions'?acts:s==='#project-list .pg-cards'?p.grid.querySelector('.pg-cards'):q(s);
  p.run("window.AIHubUI={$,el:(t,c,x)=>el(t,x,c),watch(){},onView(){},getCurrent:()=>({id:'b',name:'B'}),getProjects:()=>projects}");p.load('ui/project-order.js');p.run('AIHubUI.startProjectOrder()');const pin=acts.children[0];
  same(p.parts().map(x=>x.slice(0,2)),[['Lab',2]]);await p.press(pin);same(p.parts().map(x=>x.slice(0,2)),[[' pinned',1],['Lab',1]]);await p.press(pin);same(p.parts().map(x=>x.slice(0,2)),[['Lab',2]])}
console.log('project groups: the parts, the marks, sorting, archiving and the pop-up');
})().catch(e=>{console.error(e);process.exit(1)});
