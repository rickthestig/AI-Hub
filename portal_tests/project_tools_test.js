// node portal_tests/project_tools_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.198.0 (UX-PROJECT, UX-PERSONAL; static/js/project-tools.js) against a stand-in page: the project's Tools menu opens a tool in two
// actions with the project and revision in its heading, says first when an older revision is open, drops a slow answer once another tool or
// project took over, and keeps pins per device; a tool the key may not use leaves the menu and the pins. Since hub 1.269.0 the tools stand in
// groups: the headings name them and take no focus, and the arrow keys, Home and End go through the tools in reading order.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const store={v:{},getItem(k){return this.v[k]??null},setItem(k,v){this.v[k]=String(v)}};
const banner=mk('p');banner.id='historical-banner';const page=mk('div');page.append(banner);
banner.before=x=>page.insertBefore(x,banner);
let denied=new Set(),opened=[],release=null;
const make=mk,el=(...a)=>{const n=make(...a);n.on={};n.addEventListener=(t,f)=>{n.on[t]=f};n.style.setProperty=(k,v)=>{n.style[k]=v};const all=n.querySelectorAll;n.querySelectorAll=q=>q==='[role=menuitem]'?walk(n).filter(x=>x.attrs.role==='menuitem'):all(q);n.getBoundingClientRect=()=>({bottom:260});n.focus=()=>{n.focused=true;env.document.activeElement=n};return n};
const moved=[],env={el,innerHeight:900,innerWidth:1440,scrollBy:o=>moved.push(o.top),$:id=>nodes[id],document:{body:mk('body'),activeElement:null,addEventListener(){}},localStorage:store,notice(){},
  openDialog:d=>{d.open=true;d.from=env.document.activeElement},shut:d=>{d.open=false;d.onclose&&d.onclose()},run:f=>async()=>f(),portalWho:async()=>({}),portalMay:op=>!denied.has(op),
  current:{id:'p1',name:'Jobsite',revision:7,selected_revision:7},
  seTool:async()=>{},progressInto:async()=>{},localUndo:{tool:async()=>{}},
  wlTests:async(out,p)=>{opened.push('tests:'+p);out.append(mk('p','3 scheduled tests'))},
  wlGraph:async(out,p)=>{opened.push('graph:'+p);await new Promise(r=>{release=r});out.append(mk('p','graph of '+p))},
  wlMergeQueue:async()=>{},wlControl:async()=>{},wlBisect:async()=>{},wlRelease:async()=>{},agentRulesInto:async()=>{},wlFixtures:async()=>{},wuInto:async()=>{},
  projectShortcuts:()=>{}};
env.document.body.append=x=>{x.parentNode=env.document.body};
env.window=env;
vm.createContext(env);
vm.runInContext(read('project-tools'),env);
const items=()=>walk(nodes['project-tools-menu']).filter(n=>n.attrs&&n.attrs.role==='menuitem').map(n=>n.children[0].textContent);
(async()=>{
  await env.ptAdd(env.current);
  const bar=nodes['project-shortcuts'];assert(bar,'a shortcuts bar');
  nodes['project-tools'].focus=()=>{env.document.activeElement=nodes['project-tools']};
  nodes['project-tools'].onclick();
  const menu=nodes['project-tools-menu'],groups=()=>menu.children.filter(n=>n.attrs.role==='group');
  const drawn=()=>groups().map(g=>[nodes[g.attrs['aria-labelledby']].textContent,g.children.slice(1).map(r=>r.children[0].children[0].textContent)]);
  same(drawn(),[['Test and check',['Tests','Changes','Find the breaking revision','Fixtures','Experiments','New errors','Break-in test','App tester']],['Rules',['Project lead','Rules for agents','Runs by itself','Why a setting wins']],['Look and share',['Graph','Show progress to someone','Put it online','Canvas','Write it up']],['Release and undo',['Release safeguards','Undo on a computer']]]);
  assert(groups().every(g=>g.children[0]===nodes[g.attrs['aria-labelledby']]&&g.children[0].tag==='p'&&g.children[0].tabIndex===undefined),'a heading takes no focus');
  assert(menu.classList.contains('pt-two'));assert.equal(menu.style['--pt-room'],'622px','as high as the window has room for below the button');
  vm.runInContext('globalThis.theTools=PT_TOOLS;globalThis.theGroups=PT_GROUPS',env);assert(env.theTools.every(t=>env.theGroups.some(g=>g[0]===t.group)),'every tool stands in a group');
  same(items(),env.theTools.map(t=>t.label));
  // Arrow keys, Home and End, in reading order; from a pin they start at its own entry; Escape closes and Tools has the focus.
  const here=()=>env.document.activeElement.children[0].textContent,key=k=>{let stopped=false;menu.on.keydown({key:k,preventDefault(){stopped=true}});return stopped};
  assert.equal(here(),'Tests');const seen=[];for(let i=0;i<env.theTools.length;i++){seen.push(here());assert(key('ArrowDown'))}same(seen,items());assert.equal(here(),'Tests','round again');
  key('ArrowUp');assert.equal(here(),'Undo on a computer');key('Home');assert.equal(here(),'Tests');assert(key('End'));assert.equal(here(),'Undo on a computer');assert.equal(key('x'),false);
  walk(menu).find(n=>n.attrs['aria-label']==='Pin Runs by itself to the project shortcuts').focus();key('ArrowDown');assert.equal(here(),'Why a setting wins');
  key('Escape');assert(menu.hidden);assert.equal(env.document.activeElement,nodes['project-tools']);nodes['project-tools'].onclick();
  // Two actions: Tools, then Tests.
  await walk(nodes['project-tools-menu']).find(n=>n.attrs.role==='menuitem'&&text(n).includes('Tests')).onclick();
  same(opened,['tests:p1']);
  assert(nodes['ptool-dialog'].from===nodes['project-tools'],'Tools has the focus when the pop-up opens, so the browser gives it back');
  assert(nodes['ptool-dialog'].open);
  assert(nodes['ptool-body'].focused&&nodes['ptool-body'].tabIndex===-1,'it opens on the part that scrolls, not on Back to project under it');
  assert.equal(nodes['ptool-title'].textContent,'Tests');
  assert.equal(nodes['ptool-meta'].textContent,'Jobsite · revision 7 (latest)');
  assert(text(nodes['ptool-body']).includes('3 scheduled tests'));
  walk(nodes['ptool-dialog']).find(n=>n.textContent==='Back to project').onclick();
  assert(!nodes['ptool-dialog'].open,'Back to project closes it');
  // An older revision: said first.
  env.current.selected_revision=5;
  await env.ptOpen('tests');
  assert(text(nodes['ptool-body']).includes('You are viewing revision 5. This tool reads the project as it is now, at revision 7.'));
  // A slow answer for one tool does not land after another tool opened.
  env.current.selected_revision=7;
  const slow=env.ptOpen('graph');
  await new Promise(r=>setImmediate(r));
  await env.ptOpen('tests');
  release();await slow;
  assert(!text(nodes['ptool-body']).includes('graph of p1'),'the late graph answer is dropped');
  assert(text(nodes['ptool-body']).includes('3 scheduled tests'));
  // Pins: kept per device, shown among the shortcuts, Restore default clears them.
  nodes['project-tools'].onclick();
  walk(nodes['project-tools-menu']).find(n=>n.attrs&&n.attrs['aria-label']==='Pin Graph to the project shortcuts').onclick();
  same(JSON.parse(store.v['aihub.project.pins']),['graph']);
  assert(bar.children.some(c=>c.classList.contains('pt-pinned')&&c.textContent==='Graph'),'Graph pinned to the bar');
  // A tool this key may no longer use leaves the menu and the pins.
  denied.add('graph_view');
  await env.ptAdd(env.current);
  nodes['project-tools'].onclick();
  assert(!items().includes('Graph'));
  assert(!nodes['project-shortcuts'].children.some(c=>c.classList.contains('pt-pinned')),'no pin for a revoked tool');
  // A group with nothing you may use has no heading; with one group left there is one column.
  for(const op of ['release_status','local_undo'])denied.add(op);await env.ptAdd(env.current);nodes['project-tools'].onclick();
  const left=()=>nodes['project-tools-menu'].children.filter(n=>n.attrs.role==='group').map(g=>g.children[0].textContent);same(left(),['Test and check','Rules','Look and share']);
  for(const op of ['break_in_get','app_tester_get','app_errors_list','maint_tests_get','merge_queue_view','bisect_list','fixtures_list','experiment_list','progress_preview','online_put','file_versions','write_up_look'])denied.add(op);await env.ptAdd(env.current);env.innerHeight=400;nodes['project-tools'].onclick();
  same(left(),['Rules']);assert(!nodes['project-tools-menu'].classList.contains('pt-two'));same(moved,[118]);assert.equal(nodes['project-tools-menu'].style['--pt-room'],'160px','a short window: the page moves up first, and where it cannot the menu is as high as fits, never less than that');
  denied.clear();await env.ptAdd(env.current);nodes['project-tools'].onclick();
  walk(nodes['project-tools-menu']).find(n=>n.textContent==='Restore default').onclick();
  same(JSON.parse(store.v['aihub.project.pins']),[]);
  console.log('Project tools: two actions to a tool, revision in the heading, older revision said first, late answers dropped, pins kept and revoked');
})().catch(e=>{console.error(e);process.exitCode=1});
