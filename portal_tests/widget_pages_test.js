// node portal_tests/widget_pages_test.js (hub_tests/widget_pages_cases.py runs it)
// Hub 1.244.0: pages of widgets over Home and the section on a project (static/js/widget-pages.js with the real widgets.js and route.js): nothing
// new shows until there is a page, tabs, an address, New page, options with Undo, only the open page is read, and "this project".
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const plain=x=>JSON.parse(JSON.stringify(x)),same=(a,b,m)=>assert.deepEqual(plain(a),plain(b),m);
const COLS=o=>Object.entries(o).map(([id,label])=>({id,label}));
const SOURCES=[{id:'saves',label:'Saves',text:'',op:'project_activity_summary',filters:['project','days'],displays:['number','bars','chart','list','table'],needs:[],columns:COLS({project:'Project',saves:'Saves'}),by:'day',days:true},
  {id:'computers',label:'Computers',text:'',op:'computers_list',filters:['words'],displays:['list','number'],needs:[],columns:COLS({computer:'Computer'}),by:'',days:false},{id:'deploy',label:'Deploy',text:'',op:'deploy_status',filters:['project'],displays:['text'],needs:['project'],columns:[],by:'',days:false}];
const READY=[{id:'costs',name:'Costs',icon:'coin',text:'What it cost',project:false,widgets:2},{id:'project',name:'One project at a glance',icon:'folder',text:'One project',project:true,widgets:2}];
function start({me=false,multi=false,boards=[],layouts={},widgets=[],project=[]}={}){
  const t=page({globals:{MutationObserver:function(){this.observe=()=>{}},requestAnimationFrame:()=>1,cancelAnimationFrame(){},matchMedia:()=>({matches:true}),getComputedStyle:()=>({columnGap:'24px'}),scrollTo(){},history:{state:null,replaceState(s,_,u){t.env.history.state=s;t.env.location.hash=(u.match(/#.*$/)||[''])[0]},pushState(s,_,u){t.env.history.state=s;t.env.location.hash=(u.match(/#.*$/)||[''])[0]}}}});
  const {env,body,make,main,load,run}=t,calls=[],said=[];let n=0;
  const st={boards,layouts:{projects:{order:['right-now']},status:{order:['checks']},project:{order:project},me:{order:[]},...layouts},widgets};
  const answer=()=>{
    const lay=l=>({size:{},removed:[],hidden:{},place:{},came:'yours',...l}),home=me?['me']:['projects','status','project'];
    return plain({mode:multi?'multi':'single',surface:me?'me':'portal',pages:home.map(id=>({id,name:id})),may:{build:true,hub:multi,share:multi},count:{mine:st.widgets.length,max:100},sources:SOURCES,ready:[],defaults:{projects:[{id:'right-now',title:'Right now',parts:[]}],status:[{id:'checks',title:'Checks',parts:[]}],project:[],me:[]},home:{},parts:{},settings:multi?{members_build:true,member_sources:[],offerable:[],default_layouts:{},group_layouts:{},groups:[],shared:[],locked:[],pages:[]}:undefined,
      layouts:Object.fromEntries([...home,...st.boards.map(b=>b.id)].map(k=>[k,lay(st.layouts[k]||{order:[]})])),widgets:st.widgets.map(w=>({mine:true,shared:false,by:'me',usable:true,why:'',updated:1,...w,spec:{kind:'data',size:'small',filters:{},refresh:0,rows:5,display:'number',...w.spec}})),boards:st.boards,ready_pages:READY,page_max:{pages:12,widgets:20,name:40},page_groups:[{id:'g1',name:'Ops'}]});
  };
  const board=(name,icon,ids=[])=>{const id='d_'+(++n);st.boards.push({id,name,icon,mine:true,off:false,shared:false,by:'',...(multi?{everyone:false,groups:[],only_you:ids.length}:{})});st.layouts[id]={order:ids};return id};
  const hub={get:answer,save:a=>{
      if(a.id==='project'){st.widgets.push({id:'w_p',spec:{title:'Is it live',source:'deploy',display:'text',filters:{project:'@this'}}});st.layouts.project={order:['w_p']};return {...answer(),id:'project'}}
      if(a.id){Object.assign(st.boards.find(b=>b.id===a.id),{name:a.name,icon:a.icon});return {...answer(),id:a.id}}
      return (id=>({...answer(),id}))(board(a.like?st.boards.find(b=>b.id===a.like).name+' (copy)':a.name,a.icon||'page',[...(st.layouts[a.like]||{order:[]}).order]))},
    tabs:a=>{if(a.order)st.boards.sort((x,y)=>a.order.indexOf(x.id)-a.order.indexOf(y.id));if(a.off)for(const b of st.boards)b.off=a.off.includes(b.id);return answer()},
    remove:a=>{const i=st.boards.findIndex(b=>b.id===a.id);hub.gone=[i,st.boards.splice(i,1)[0]];return {...answer(),undo:'u1',widgets_gone:1}},undo:()=>{st.boards.splice(hub.gone[0],0,hub.gone[1]);return {}},share:a=>{Object.assign(st.boards.find(b=>b.id===a.id),{everyone:a.everyone,groups:a.groups,shared:a.everyone||!!a.groups.length});return answer()}};
  const names={widgets_get:'get',me_widgets_get:'get',widget_page_save:'save',me_widget_page_save:'save',widget_page_tabs:'tabs',me_widget_page_tabs:'tabs',widget_page_remove:'remove',me_widget_page_remove:'remove',undo_restore:'undo',me_undo_restore:'undo',widget_page_share:'share'};
  const reads={list_projects:[{id:'p1',name:'Shop',updated:1},{id:'p2',name:'Lab',updated:1}],project_activity_summary:{p1:[1766299000,1766299001],p2:[1766299000]},computers_list:[],deploy_status:a=>({revision:3,message:'live '+a.project_id})};
  env.api=async(op,args)=>{calls.push([op,plain(args||{})]);if(names[op])return hub[names[op]](args||{});if(!(op in reads))throw Error('Unknown operation '+op);return typeof reads[op]==='function'?reads[op](args):reads[op]};
  env.notice=(x,bad)=>said.push(x);env.undoOffer=(text,got,then)=>{said.push(text);env.undoNow=async()=>{await env.api('undo_restore',{id:got.undo});await then()}};env.asked=[];env.askYesNo=async o=>{env.asked.push(o);return true};
  if(me){body.className='me-page';const s=make('section');s.id='me-allow-panel';main.append(s)}
  else{
    const add=(id,tag='div',up=main)=>{const x=make(tag);x.id=id;up.append(x);return x};body.dataset.view='home';
    add('title','h1');const home=add('home-view','section');add('home-overview','div',home);const over=add('pane-overview'),cols=make('div');cols.className='columns';over.append(cols);for(const k of ['home','projects','board'])add(k+'-tab','button');
    Object.assign(env,{homes:0});run(`var currentView='home',current=null,detailPane='overview',viewTabSets={},settingsTabs=null,SETTINGS_TABS=[['general','General']];function homeRefresh(){if(wpShowing())return;homes++}
      function view(n){currentView=n;document.body.dataset.view=n;if(n==='home'){homeRefresh();$('title').textContent='Home'}}function renderDetail(){}function showPane(){}
      async function openProject(id){currentView='detail';document.body.dataset.view='detail';current={id,revision:1,selected_revision:1};renderDetail()}`);
  }
  for(const f of ['widget-grid','widgets-arrange','widgets-open','widget-pages','widgets',...(me?[]:['route'])])load('js/'+f+'.js');
  const all=x=>t.walk(x||body),text=x=>all(x).filter(y=>!y.children.length).map(y=>y.textContent).join(' ').replace(/\s+/g,' ').trim(),flush=async()=>{for(let i=0;i<120;i++)await Promise.resolve()};
  const find=(root,label)=>all(root).filter(x=>x.tag==='button').find(x=>text(x)===label||x.attrs['aria-label']===label),press=async(root,label)=>{const b=find(root,label);assert(b,'no button '+label+' in '+text(root));assert(!b.disabled,label);await b.onclick({preventDefault(){}});await flush()};
  const $=id=>all().find(x=>x.id===id),dialog=()=>all().find(x=>x.tag==='dialog'),tabs=()=>all($('widget-tabs')).filter(x=>x.tag==='button').map(x=>text(x)+(x.attrs['aria-current']?'*':'')),seen=()=>all().filter(x=>x.classList.contains('widget-card')&&!all().some(y=>y.hidden&&all(y).includes(x))).map(x=>x.attrs['aria-label']);
  return {...t,env,st,calls,said,all,text,find,press,flush,$,dialog,tabs,seen,board,async go(){t.fire(env,'load');await t.advance(1);await flush();if(!me){await run('routeStart()');await flush()}}};
}
const W=(id,title,source='saves',filters={},display='number')=>({id,spec:{title,source,filters,display}});
(async()=>{
  // Nobody made a page: Home is as it was, with one small way in beside Customize; a project's Overview has one quiet line.
  let t=start();await t.go();
  assert(t.$('widget-tabs').hidden&&t.$('widget-page').hidden);assert(!t.$('home-view').classList.contains('on-page'));assert(!t.find(t.$('widgets-projects'),'New page'),'Home has it in its New menu');assert(t.env.wpNew.can());assert.equal(t.env.location.hash,'');assert.equal(t.env.homes,1);assert(!t.calls.some(c=>/project_activity|deploy/.test(c[0])));
  // A ready-made page: named, opened, with an address; Home keeps still and its own parts step aside.
  t.run('wpNew()');await t.flush();await t.press(t.dialog(),'Costs What it cost');const name=()=>t.all(t.dialog()).find(x=>x.tag==='input');assert.equal(name().value,'Costs');t.all(t.dialog()).find(x=>x.tag==='form').reportValidity=()=>true;
  name().value='Money';await t.press(t.dialog(),'A star');await t.press(t.dialog(),'Make the page');same(t.calls.filter(c=>c[0]==='widget_page_save').pop()[1],{name:'Money',icon:'star',ready:'costs'});
  same(t.tabs(),['Home','Money*','New page']);assert.equal(t.env.location.hash,'#page/d_1');assert.equal(t.$('title').textContent,'Money');assert(t.$('home-view').classList.contains('on-page'));
  assert.match(t.text(t.$('widgets-d_1')),/This page is empty/);const homes=t.env.homes;t.run('homeRefresh()');assert.equal(t.env.homes,homes,'Home is not read while another page is open');
  await t.press(t.$('widget-tabs'),'Home');assert.equal(t.env.location.hash,'');assert.equal(t.$('title').textContent,'Home');assert(!t.$('home-view').classList.contains('on-page'));assert(t.env.homes>homes);
  // An address opens its page, a page that is gone says so and shows Home, and another part of the portal comes back to Home itself.
  await t.run(`routeGo('#page/d_1')`);await t.flush();same(t.tabs(),['Home','Money*','New page']);assert.equal(t.run('routePlace')('#page/d_1'),'page/d_1');await t.run(`routeGo('#page/d_9')`);await t.flush();assert.match(t.said.pop(),/not there any more/);same(t.tabs(),['Home*','Money','New page']);
  t.run(`view('projects')`);assert.equal(t.run('wpHash()'),'');t.run(`view('home')`);same(t.tabs(),['Home*','Money','New page']);same(t.run('jumpToExtras.flatMap(f=>f())').map(x=>x.label),['Page: Money','New page of widgets']);

  // Only the page that is open is read. Options: copy, order, name, remove with Undo.
  t=start({boards:[{id:'d_a',name:'A',icon:'page',mine:true,off:false},{id:'d_b',name:'B',icon:'chart',mine:true,off:false}],layouts:{d_a:{order:['w_1']},d_b:{order:['w_2']}},widgets:[W('w_1','Saves here'),W('w_2','Machines','computers')]});await t.go();
  same(t.tabs(),['Home*','A','B','New page']);assert(!t.calls.some(c=>/activity|computers_list/.test(c[0])),'nothing of a closed page is read');same(t.seen(),[]);
  await t.press(t.$('widget-tabs'),'A');same(t.seen(),['Saves here']);assert.match(t.text(t.$('widgets-d_a')),/3 saves in the last 14 days/);assert(!t.calls.some(c=>c[0]==='computers_list'));await t.press(t.$('widget-tabs'),'B');same(t.seen(),['Machines']);assert(t.calls.some(c=>c[0]==='computers_list'));
  await t.press(t.$('widgets-d_b'),'Page options');assert(t.find(t.dialog(),'Move right').disabled);await t.press(t.dialog(),'Move left');same(t.tabs(),['Home','B*','A','New page']);await t.press(t.dialog(),'Duplicate');same(t.tabs(),['Home','B','A','B (copy)*','New page']);
  await t.press(t.$('widgets-d_1'),'Page options');t.all(t.dialog()).find(x=>x.tag==='form').reportValidity=()=>true;t.all(t.dialog()).find(x=>x.tag==='input').value='Copy';await t.press(t.dialog(),'Save name and icon');same(t.tabs(),['Home','B','A','Copy*','New page']);assert.equal(t.$('title').textContent,'Copy');
  await t.press(t.dialog(),'Remove page');same(t.tabs(),['Home*','B','A','New page']);assert.equal(t.said.pop(),'Removed "Copy" and 1 widget only it had.');assert.equal(t.env.asked.length,0);assert.equal(t.env.location.hash,'');await t.env.undoNow();await t.flush();same(t.tabs(),['Home','B','A','Copy*','New page']);
  // Arranging one page ends when another is opened.
  await t.press(t.$('widget-tabs'),'A');await t.press(t.$('widgets-d_a'),'Arrange');assert(t.all().some(x=>x.classList.contains('is-arranging')));await t.press(t.$('widget-tabs'),'B');assert(!t.all().some(x=>x.classList.contains('is-arranging')));
  await t.press(t.$('widgets-d_b'),'Customize');assert(!t.find(t.dialog(),'Reset to the built-in layout'));t.dialog().close();

  // A project's Overview: one line, the usual widgets in one press, read for the project on screen and again for the next one.
  t=start();await t.go();await t.run(`openProject('p1')`);await t.flush();const over=()=>t.$('widgets-project');assert(over().classList.contains('is-bare'));assert.match(t.text(over()),/Widgets about this project/);
  await t.press(over(),'Add the usual ones');same(t.calls.filter(c=>c[0]==='deploy_status').map(c=>c[1]),[{project_id:'p1'}]);assert(!over().classList.contains('is-bare'));assert.match(t.text(over()),/live p1/);
  over().hidden=true;await t.run(`openProject('p2')`);await t.flush();assert.match(t.text(over()),/live p2/);assert.doesNotMatch(t.text(over()),/live p1/);assert(!over().hidden);
  // The builder starts from this project there; a widget about "this project" anywhere else says where it belongs.
  await t.press(over(),'Customize');await t.press(t.dialog(),'Add widget');await t.press(t.dialog(),'Build your own');const pick=()=>t.all(t.dialog()).find(x=>x.dataset&&x.dataset.filter==='project');assert.equal(pick().value,'@this');assert.match(t.text(pick()),/This project/);
  t=start({boards:[{id:'d_a',name:'A',icon:'page',mine:true,off:false}],layouts:{d_a:{order:['w_1']}},widgets:[W('w_1','Live','deploy',{project:'@this'},'text')]});await t.go();await t.press(t.$('widget-tabs'),'A');assert.match(t.text(t.$('widgets-d_a')),/it shows on a project's Overview/);assert(!t.calls.some(c=>c[0]==='deploy_status'));

  // More than one person: an owner shares, someone else's page can only be taken off the tabs, and put back.
  t=start({multi:true,boards:[{id:'d_a',name:'Team',icon:'person',mine:true,off:false,shared:false,everyone:false,groups:[],only_you:2,by:''},{id:'d_b',name:'Theirs',icon:'page',mine:false,off:false,shared:true,everyone:true,groups:[],by:'Sam'}],layouts:{d_a:{order:[]},d_b:{order:[],came:'shared'}}});await t.go();
  await t.press(t.$('widget-tabs'),'Team');await t.press(t.$('widgets-d_a'),'Page options');assert.match(t.text(t.dialog()),/Share the 2 widgets on it that only you see, too/);t.all(t.dialog()).find(x=>x.value==='g1').checked=true;await t.press(t.dialog(),'Save sharing');same(t.calls.filter(c=>c[0]==='widget_page_share').pop()[1],{id:'d_a',everyone:false,groups:['g1'],widgets:true});
  await t.press(t.dialog(),'Remove page');assert.match(t.env.asked[0].text,/leaves everyone's tabs/);await t.press(t.$('widget-tabs'),'Theirs');assert.match(t.text(t.$('widgets-d_b')),/Nothing on this page is shared with you yet/);await t.press(t.$('widgets-d_b'),'Page options');assert(!t.find(t.dialog(),'Remove page'));assert(t.find(t.dialog(),'Stop sharing it'));
  await t.press(t.dialog(),'Take it off my tabs');same(t.calls.filter(c=>c[0]==='widget_page_tabs').pop()[1],{off:['d_b']});assert(t.$('widget-tabs').hidden);t.run('wpNew()');await t.flush();await t.press(t.dialog(),'Put back: Theirs');same(t.tabs(),['Home','Theirs*','New page']);

  // A person's own page: the same tabs over its widgets, no address, no sharing.
  t=start({me:true,multi:true,boards:[{id:'d_a',name:'Mine',icon:'star',mine:true,off:false}],layouts:{d_a:{order:['w_1']}},widgets:[W('w_1','Saves here')]});await t.go();same(t.tabs(),['Your page*','Mine','New page']);
  await t.press(t.$('widget-tabs'),'Mine');same(t.seen(),['Saves here']);assert(t.$('widgets-me').hidden);await t.press(t.$('widgets-d_a'),'Page options');assert(!t.find(t.dialog(),'Save sharing'));await t.press(t.dialog(),'Duplicate');assert.equal(t.calls.filter(c=>c[0]==='me_widget_page_save').length,1);await t.press(t.$('widget-tabs'),'Your page');assert(!t.$('widgets-me').hidden);
  console.log('widget pages: ok');
})().catch(e=>{console.error(e);process.exit(1)});
