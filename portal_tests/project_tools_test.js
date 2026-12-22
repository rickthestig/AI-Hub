// node portal_tests/project_tools_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.198.0 (UX-PROJECT, UX-PERSONAL; static/js/project-tools.js) against a stand-in page: the project's Tools menu opens a tool in two
// actions with the project and revision in its heading, says first when an older revision is open, drops a slow answer once another tool or
// project took over, and keeps pins per device; a tool the key may not use leaves the menu and the pins.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const store={v:{},getItem(k){return this.v[k]??null},setItem(k,v){this.v[k]=String(v)}};
const banner=mk('p');banner.id='historical-banner';const page=mk('div');page.append(banner);
banner.before=x=>page.insertBefore(x,banner);
let denied=new Set(),opened=[],release=null;
const env={el:mk,$:id=>nodes[id],document:{body:mk('body'),activeElement:null,addEventListener(){}},localStorage:store,notice(){},
  openDialog:d=>{d.open=true},shut:d=>{d.open=false;d.onclose&&d.onclose()},run:f=>async()=>f(),portalWho:async()=>({}),portalMay:op=>!denied.has(op),
  current:{id:'p1',name:'Jobsite',revision:7,selected_revision:7},
  wlTests:async(out,p)=>{opened.push('tests:'+p);out.append(mk('p','3 scheduled tests'))},
  wlGraph:async(out,p)=>{opened.push('graph:'+p);await new Promise(r=>{release=r});out.append(mk('p','graph of '+p))},
  wlMergeQueue:async()=>{},wlControl:async()=>{},wlBisect:async()=>{},wlRelease:async()=>{},wlDecisions:async()=>{},wlFixtures:async()=>{},
  projectShortcuts:()=>{}};
env.document.body.append=x=>{x.parentNode=env.document.body};
env.window=env;
vm.createContext(env);
vm.runInContext(read('project-tools'),env);
const items=()=>walk(nodes['project-tools-menu']).filter(n=>n.attrs&&n.attrs.role==='menuitem').map(n=>n.children[0].textContent);
(async()=>{
  await env.ptAdd(env.current);
  const bar=nodes['project-shortcuts'];assert(bar,'a shortcuts bar');
  nodes['project-tools'].onclick();
  same(items().slice(0,4),['Tests','Changes','Graph','Automation']);
  // Two actions: Tools, then Tests.
  await walk(nodes['project-tools-menu']).find(n=>n.attrs.role==='menuitem'&&text(n).includes('Tests')).onclick();
  same(opened,['tests:p1']);
  assert(nodes['ptool-dialog'].open);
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
  denied.clear();await env.ptAdd(env.current);nodes['project-tools'].onclick();
  walk(nodes['project-tools-menu']).find(n=>n.textContent==='Restore default').onclick();
  same(JSON.parse(store.v['aihub.project.pins']),[]);
  console.log('Project tools: two actions to a tool, revision in the heading, older revision said first, late answers dropped, pins kept and revoked');
})().catch(e=>{console.error(e);process.exitCode=1});
