// node portal_tests/project_race_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: an answer that comes late for project A is never drawn, or acted on, under project B; the prune question names its project;
// a project's Settings show none of the switches of the project before, not while loading and not after a read that failed.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const A=`{id:'A',name:'Alpha',revision:300,selected_revision:300,manifest:{'a.txt':'1'},history:[],history_total:0,pruned_total:0}`,B=`{id:'B',name:'Beta',revision:40,selected_revision:40,manifest:{'b.txt':'2'},history:[],history_total:0,pruned_total:0}`;
const acts={};for(const i of ['restore-revision','compare-latest','archive-project','archived-badge','historical-banner','delete-project','prune-preview','prune-run','prune-result','stats','handoff-list','count-handoff','handoff-send','handoff-agent','diff-restore','close-diff'])acts[i]='button';
Object.assign(acts,{'keep-last':'input','handoff-note':'textarea','handoff-device':'select','project-access':'div','project-access-panel':'article','diff-dialog':'dialog','diff-title':'h2','diff-summary':'p','diff-paths':'div','diff-file':'pre',history:'div','history-note':'p'});
const pre=`var window=globalThis;window.__AIHUB_BUNDLED=true;var DEPLOY_CHOICES=[['auto','At once']];function choiceSelect(){return el('select')}var opened=[];async function openProject(id,r){opened.push([id,r])}`;
(async()=>{
  { // Storage figures
    const p=env(['js/actions.js'],{pre,ids:acts});
    p.run(`current=${A};renderStats();current=${B};renderStats()`);
    p.run(`held.project_stats[1].y({files:2,bytes_current:20,bytes_history:30,revisions:40,pruned:0})`);await settle();
    p.run(`held.project_stats[0].y({files:900,bytes_current:9,bytes_history:9,revisions:300,pruned:0})`);await settle();
    assert.match(p.flat('stats'),/^2 \| files/);
    // A prune preview asked for in A, answered in B: B says nothing and offers nothing.
    p.nodes['keep-last'].value='10';p.run(`current=${A}`);p.nodes['prune-run'].hidden=true;p.nodes['prune-preview'].onclick();
    p.run(`current=${B};resetPrune();held.checkpoints_prune[0].y({revisions:290,first:1,last:290,bytes:9})`);await settle();
    assert.equal(p.nodes['prune-result'].textContent,'');assert.equal(p.nodes['prune-run'].hidden,true);
    // In its own project the question names it, and only that project is pruned.
    p.nodes['prune-preview'].disabled=false;p.nodes['prune-preview'].onclick();p.run(`held.checkpoints_prune[1].y({revisions:30,first:1,last:30,bytes:9})`);await settle();
    assert.equal(p.nodes['prune-run'].hidden,false);
    p.run('auto=()=>({revisions:30,bytes:1});calls.length=0');p.nodes['prune-run'].onclick();await settle();
    assert.equal(p.run('asked[0].title'),'Prune 30 old revisions of "Beta"?');
    assert.deepEqual(JSON.parse(p.run('JSON.stringify(calls[0])')),['checkpoints_prune',{project_id:'B',keep_last:10,keep_days:0,dry_run:false}]);
    // Another project opened while the question is up: nothing is pruned.
    p.run(`prunePreview={project:'B',keep:10,revisions:30};calls.length=0;answer=async()=>{current=${A};return true}`);
    p.nodes['prune-run'].onclick();await settle();
    assert.equal(p.run('calls.length'),0);assert.match(p.run('toasts[toasts.length-1]'),/nothing was pruned/);
  }
  { // Handoffs, and a save that ends after you moved on
    const p=env(['js/handoffs.js'],{pre,ids:acts});
    const h=(id,to)=>`[{id:'${id}',status:'pending',revision:1,to_label:'${to}',from_label:'x',reports:[]}]`;
    p.run(`current=${A};refreshHandoffs();current=${B};refreshHandoffs();held.handoffs_list[1].y(${h('b','Desk')});`);await settle();
    p.run(`held.handoffs_list[0].y(${h('a','Laptop')})`);await settle();
    assert.match(p.flat('handoff-list'),/Desk/);assert.doesNotMatch(p.flat('handoff-list'),/Laptop/);
    p.run(`current=${A}`);p.nodes['handoff-note'].value='for A';p.nodes['handoff-send'].onclick();
    p.run(`current=${B}`);p.nodes['handoff-note'].value='begun in B';p.run('held.handoff_send[0].y({})');await settle();
    assert.equal(p.nodes['handoff-note'].value,'begun in B');
    p.run(`calls.length=0;projectReload('A')`);await settle();assert.equal(p.run('opened.length'),0,'a finished save does not pull you back');
  }
  { // The comparison
    const p=env(['js/history.js'],{pre,ids:acts});
    const d=(n)=>`{a:1,b:2,added:['${n}.txt'],removed:[],changed:[],unchanged:0}`;
    p.run(`current=${A};showDiff(1,2);current=${B}`);p.run(`held.diff_revisions[0].y(${d('a')})`);await settle();
    assert.equal(p.nodes['diff-dialog'].open,false,"A's comparison does not open over B");
    p.run(`showDiff(1,2);held.diff_revisions[1].y(${d('b')})`);await settle();
    assert.equal(p.nodes['diff-title'].textContent,'Changes: revision 1 → 2 · Beta');
    // Its file rows and Restore keep to the comparison's own project.
    p.run(`diffState.restore=1;current=${A};calls.length=0;loadFileDiff('b.txt')`);
    assert.equal(p.run('calls[0][1].project_id'),'B');
    p.nodes['diff-restore'].onclick();await settle();assert.equal(p.run('calls[1][1].project_id'),'B');
  }
  { // The checkpoint form
    const p=env([],{pre,ids:{'checkpoint-form':'form',summary:'textarea',prompt:'textarea','next-steps':'textarea'}});
    const src=fs.readFileSync(path.join(__dirname,'../static/js/projects.js'),'utf8').split('\n').find(l=>l.startsWith("$('checkpoint-form').onsubmit"));
    const b=p.make('button');p.nodes['checkpoint-form'].append(b);p.run(`var resets=0;$('checkpoint-form').reset=()=>{resets++};var polishDrafts=new Map([['A',{summary:'did it','next-steps':'later'}]])`);p.nodes.summary.value='did it';p.nodes['next-steps'].value='sooner';p.run(src);
    p.run(`current=${A}`);p.nodes['checkpoint-form'].onsubmit();p.run(`current=${B};held.checkpoint[0].y({})`);await settle();
    assert.equal(p.run('resets'),0);assert.equal(p.run('opened.length'),0);assert.equal(p.run('toasts[0]'),'Checkpoint saved in "Alpha".');
    assert.equal(p.run("JSON.stringify(polishDrafts.get('A'))"),'{"next-steps":"later"}','what was sent is no longer kept as a draft; what was not, is');
    p.nodes['checkpoint-form'].onsubmit();p.run('held.checkpoint[1].y({})');await settle();
    assert.equal(p.run('resets'),1);assert.equal(p.run('opened[0][0]'),'B');
  }
  { // Settings: nothing of A under B while loading, nor after a failed read; the rest still loads
    const detail=fs.readFileSync(path.join(__dirname,'../static/js/detail.js'),'utf8'),cut=(a,b)=>detail.slice(detail.indexOf(a),detail.indexOf(b));
    const ids={...acts};for(const m of cut('const PROJECT_PANELS=','function projectPanelsBlank').matchAll(/'([a-z-]+)'/g))ids[m[1]]=ids[m[1]]||'div';
    const p=env(['js/handoffs.js'],{pre:pre+cut('const PROJECT_PANELS=','function detailSkeleton'),ids});
    p.run(`var ok=(op)=>op==='computers_list'?[{id:'pc',name:'PC',clients:[{id:'c1',label:'Laptop',agents:[]}]}]:op==='access_list'?{retention:true,protected:[],grants:[]}:op==='project_rule'?{}:op==='access_settings'?{deploys:'auto',deploy_rules:{}}:op==='conversation_carry_get'?{projects:[]}:[];auto=ok;current=${A}`);
    await p.run('renderHandoffForm()');await settle();
    assert.match(p.flat('project-access'),/Protect this project/);assert.equal(p.nodes['project-access-panel'].hidden,false);
    p.run('projectPanelsBlank()');
    for(const m of p.run('PROJECT_PANELS'))assert.equal(p.nodes[m[0]].hidden,true,m[0]);
    assert.equal(p.walk(p.nodes['project-access']).filter(x=>x.tag==='input').length,0);
    p.run(`current=${B};auto=op=>{if(op==='computers_list')throw Error('Database busy');return ok(op)}`);
    await p.run('renderHandoffForm()');await settle();
    assert.match(p.flat('project-access'),/Couldn't load your computers/);
    p.run('calls.length=0;auto=()=>({})');
    const box=p.walk(p.nodes['project-access']).filter(x=>x.tag==='input')[1];box.checked=true;await box.onchange();await settle();
    assert.equal(p.run('calls[0][1].project_id'),'B','the switches on screen are B\'s');
    // The conversation read ends after another project was opened: A's Grant access never lands in B's box.
    p.run(`current=${A};auto=op=>op==='conversation_carry_get'?undefined:ok(op);renderHandoffForm()`);await settle();
    p.run(`current=${B};$('project-access').replaceChildren();held.conversation_carry_get.pop().y({projects:[]})`);await settle();
    assert.equal(p.nodes['project-access'].children.length,0);
    // One part failing does not reject the rest, and is said once.
    p.run(`toasts.length=0;auto=op=>{if(op==='project_stats')throw Error('Busy');return ok(op)};var ran=0;function renderHistory(){}function renderProjectActions(){}function resetPrune(){}async function renderStats(){await api('project_stats',{})}async function renderDeps(){ran++}`);
    await p.run('renderDetailExtras()');await settle();
    assert.equal(p.run('ran'),1);assert.deepEqual([...p.run('toasts')],['Part of this project did not load: Busy']);
    // Every part drawn from renderDetailExtras (and the three loadFileSizes starts) has its panel in the list.
    const at=n=>{const dir=path.join(__dirname,'../static/js');for(const f of fs.readdirSync(dir)){if(!f.endsWith('.js'))continue;const s=fs.readFileSync(path.join(dir,f),'utf8'),i=s.indexOf('async function '+n+'(');if(i>=0)return s}return ''};
    const extras=fs.readFileSync(path.join(__dirname,'../static/js/handoffs.js'),'utf8'),names=[...new Set([...extras.slice(extras.indexOf('async function renderDetailExtras')).matchAll(/typeof (render\w+)===/g)].map(m=>m[1]))];
    assert(names.length>12);
    const listed=[...p.run('PROJECT_PANELS')].map(m=>m[0]);
    for(const n of names)assert(listed.some(id=>at(n).includes(`'${id}'`)),n+' has no panel in PROJECT_PANELS');
  }
  { // File sizes: A's failed read does not clear B's
    const src=fs.readFileSync(path.join(__dirname,'../static/js/files.js'),'utf8');
    const p=env([],{pre:pre+'var fileInfo={},paneFile=null;'+src.slice(src.indexOf('async function loadFileSizes'),src.indexOf('function resetFilePane')),ids:{files:'div'}});
    p.run(`current=${A};loadFileSizes();current=${B};loadFileSizes();held.file_sizes[1].y({sizes:{'b.txt':5}})`);await settle();
    p.run(`held.file_sizes[0].n(Error('no'))`);await settle();assert.equal(p.run("fileInfo.sizes['b.txt']"),5);
  }
  console.log('project race: ok');
})().catch(e=>{console.error(e);process.exit(1)});
