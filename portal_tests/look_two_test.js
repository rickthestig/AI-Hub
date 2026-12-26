// node portal_tests/look_two_test.js (hub_tests/look_two_cases.py runs it)
// Hub 1.258.1: faults seen on the live hub's Board, a project's page, Connect devices and Settings: a finished task opened by its address, the filter that
// finds nothing open, the leader's JSON and a review's Markdown, Cancel tasks in the bulk bar, the draft of Add to the board, a rule tried without its text,
// lessons that wait in Approvals, keys that are on no computer, where the focus goes in Changes, and "Loading…" while the board is first read.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),NOW=1766300000;
async function board(){
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.env.URLSearchParams=URLSearchParams;p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}}');
  for(const f of ['access-keys','markdown','board','prefs','board-views','board-filter','send-later','cost-stop'])p.load('js/'+f+'.js');
  p.run(`var cols={todo:[],underway:[],review:[],needs_you:[]},items=[],repeating={jobs:[]},one={},waits=[];projects=[{id:'p1',name:'Jobsite'}];
   var viewTabSets={board:{waiting:on=>waits.push(on),select(){},buttons:[{dataset:{tab:'tasks'}}]}};
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',project:'p1',updated:${NOW-4*86400},created_by_label:'me',handoff:'',folders:[],...more});
   auto=(op,a)=>{if(op==='board_list')return {items,columns:cols,counts:Object.fromEntries(Object.entries(cols).map(([k,v])=>[k,v.length])),completed_total:0,repeating};if(op==='board_task_get')return one[a.id];
     if(op==='board_completed')return {rows:[],total:0,projects:[]};if(op==='agent_results_list'||op==='board_previews')return [];return {}};
   boardAgentsState={agents:[],installed:[]};boardSettingsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  p.draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};p.open=async id=>{await p.run(`boardOpen('${id}')`);await settle();return p.nodes['board-task-dialog']};
  return p;
}
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  { // a finished task the board has not loaded: what was read says so
    const p=await board();p.run(`one.x=T('x',{status:'done',depends:['gone'],review:'**Fine**, see \`a.py\`',result:'It works'})`);await p.open('x');
    const sum=p.flat(p.nodes['board-task-body'].children[0]);assert.match(sum,/Finished · 4 d ago/);assert.doesNotMatch(sum,/Queued|Last change|It waits/);assert.match(sum,/Nothing is blocking it/);assert(!p.button('board-task-actions','Check again'));
    const all=p.walk(p.nodes['board-task-body']);assert.equal(all.find(n=>n.tag==='strong').textContent||p.flat(all.find(n=>n.tag==='strong')),'Fine');assert(all.some(n=>n.tag==='code'));assert.doesNotMatch(p.flat('board-task-body'),/\*\*/);
  }
  { // an item: the leader's JSON is folded, its state is said once, and how to reply is said the same way twice
    const p=await board();p.run(`one.i=T('i',{kind:'product',status:'done',parts:{done:1},result:'{"tools":[],"tasks":[{"title":"One"}]}',tasks:[{id:'k',title:'One',status:'done'}]});one.w=T('w',{kind:'product',status:'needs_you',parts:{},result:'I need more words'})`);await p.open('i');
    const fold=p.walk(p.nodes['board-task-body']).find(n=>n.tag==='summary'&&n.textContent==='What the leader sent');assert(fold&&fold.parentNode.tag==='details'&&!fold.parentNode.open);assert.doesNotMatch(p.flat('board-task-body'),/The leader's answer/);
    assert.equal(p.flat('board-task-meta').match(/Done/g).length,1);const sum=p.flat(p.nodes['board-task-body'].children[0]);assert.match(sum,/open one of its tasks/);assert.doesNotMatch(sum,/or reply to the agent/);
    await p.open('w');assert.match(p.flat('board-task-body'),/The leader's answer/);assert.match(p.flat('board-task-body'),/I need more words/,'words of the leader stay');assert.match(p.flat(p.nodes['board-task-body'].children[0]),/ · /);
  }
  { // Find with no open match, and the runs it only filters away
    const p=await board();assert.equal(p.nodes['board-panel'],undefined);p.run(`repeating={jobs:[{job:'j',label:'README',open:1}],open:[T('r',{job:'j'})]}`);await p.draw();
    same(p.run('waits'),[true,false],'Loading while the first read is on its way');await p.draw();same(p.run('waits.slice(2)'),[false],'later ones say nothing');assert.match(read('js/settings-page.js'),/t\.waiting=on=>\{const s=on\?'Loading…':'Nothing here yet\.';if\(empty\.textContent!==s\)empty\.textContent=s\}/);
    p.run(`bfSet({q:'website'})`);assert.match(p.nodes['bf-said'].textContent,/^No open task matches/);assert.match(p.flat('board-runs'),/0 of 1 open/);assert.doesNotMatch(p.flat('board-runs'),/nothing open/);
    const go=p.nodes['bf-past'];assert.equal(go.hidden,false);go.onclick();await settle();const ask=p.run(`calls.filter(c=>c[0]==='board_completed').pop()[1]`);same([ask.view,ask.query],['all','website']);
    p.run('bfSet({})');assert.equal(go.hidden,true);assert.match(p.flat('board-runs'),/1 open/);
    // The bulk bar says what its button cancels; the question's yes stays.
    p.run(`cols.todo=[T('a')]`);await p.draw();p.button('board-panel','Select').onclick();p.run(`bvSelected.add('a');bvBulkBar()`);assert(!p.button('bv-bulk','Cancel'));p.button('bv-bulk','Cancel tasks').onclick({preventDefault(){}});await settle();same([p.run('asked[0].yes'),p.run('asked[0].danger')],['Cancel them',true]);
  }
  { // Add to the board: what was picked comes back with the text, and Start fresh clears it all
    const p=await board();await p.draw();const at=t=>p.walk(p.nodes['board-add-dialog']).find(n=>n.tag==='label'&&p.walk(n).some(x=>x.textContent===t)),inside=(t,tag)=>p.walk(at(t)).find(n=>n.tag===tag);
    const show=()=>{p.run('boardAdd()');return {when:inside('Goes out','select'),day:inside('Day','input'),stop:p.nodes['board-add-stop-at']}},change=(n,v,box)=>{n.value=v;p.fire(box,'input')};
    let f=show();const later=n=>{while(!n.classList.contains('later-pick')&&!n.classList.contains('cost-stop-add'))n=n.parentNode;return n};
    f.when.value='own';f.when.onchange();change(f.day,'2099-03-04',later(f.day));change(f.stop,'2.5',later(f.stop));p.button('board-add-dialog','Cancel').onclick();
    f=show();same([f.when.value,f.day.value,f.stop.value],['own','2099-03-04','2.5']);assert.equal(f.day.parentNode.parentNode.hidden,false);
    p.button('board-add-dialog','Start fresh').onclick();same([f.when.value,f.stop.value],['','']);p.button('board-add-dialog','Cancel').onclick();f=show();same([f.when.value,f.stop.value],['','']);
  }
  { // a rule: a text is needed to save it, not to try it; files are said at their field
    const p=env(['js/event-rules.js','js/rule-tries.js'],{pre:'var sent=[];'}),W={id:'saved',name:'A save',places:['project'],alert_places:['project'],title_places:['project'],title:'Look'};
    p.env.got={project:'A',rules:[],choices:{when:[{...W,id:'done',name:'Done'},W],then:[{id:'board',name:'Add',refused:''},{id:'routine',name:'Run',refused:''}],routines:[],limits:{rules:9,title:160,text:4000,alert:280,cooldown:[1,9,3],max_day:[1,9,3],days:[1,9,3]}}};
    p.run(`var form=eventRuleForm(null,got,{past:true,wait:busyHandler,time:()=>'then',call:async(op,a)=>{sent.push([op,a]);return {runs:0,rows:[],back:14,then:'board',held_from:1,looked_from:1}}},()=>{})`);
    const form=p.run('form'),[paths,text]=p.walk(form).filter(n=>n.tag==='textarea'),[when,,then]=p.walk(form).filter(n=>n.tag==='select'),press=async()=>{p.button(form,'Try it over').onclick();await settle()};
    same([paths.required,text.required],[false,true]);await press();same([p.run('sent.length'),p.run('sent[0][0]'),p.run('sent[0][1].text')],[1,'history','']);
    when.value='saved';when.onchange();let told=0;paths.reportValidity=()=>{told++};await press();same([paths.required,told,p.run('sent.length')],[true,1,1]);paths.value='src/*';await press();assert.equal(p.run('sent.length'),2);
    then.value='routine';then.onchange();assert.equal(text.required,false,'a hidden field never holds the form back');
  }
  { // lessons in Approvals: each by its own name, its text once, without marks
    const p=env(['js/approvals.js'],{ids:{'approvals-list':'div'},pre:'var portalMay=()=>true;async function approvalsNotes(){return true}'}),item=(n,o)=>p.run('approvalsRow')({id:'lesson:'+n,kind:'lesson',what:'keep a lesson from board reviews as a memory of Hub',name:'Lesson: Say **what** `'+n+'` is…',text:'Reviews asked: say `'+n+'`.',project_name:'Hub',at:1,seen:1,target:'memory',...o});
    const title=n=>p.flat(p.walk(n).find(x=>x.tag==='strong')),a=item('a.md');same([title(a),title(item('b.md'))],['Say what a.md is…','Say what b.md is…']);
    assert.match(p.flat(a),/Keep a lesson from board reviews as a memory of Hub\. Reviews asked: say a\.md\./);assert.equal(p.run('approvalsPlain')('**all** of src/**/*.py'),'all of src/**/*.py');
    p.run('approvalsFresh=async()=>{}');p.button(a,'Approve').onclick();await settle();const q=p.run('asked.pop()');assert.match(q.text,/^Say what a\.md is…\n\nKeep a lesson/);
    assert.equal(title(p.run('approvalsRow')({id:'d1',kind:'deploy',what:'pull revision 3',at:1})),'Pull revision 3');
  }
  { // a lesson's name and facts are two things
    const src=read('js/lessons.js');assert(src.includes("el('strong',o.name),' ',el('small',lessonsFacts(o)"));
  }
  { // keys on no computer stand under a heading of their own, after the computers
    const ids={tokens:'div','update-all':'button','update-kit':'input','computers-panel':'article'},src=read('js/connections.js'),p=env([],{ids,pre:"var connDone=0,currentView='connections';function pcs(){return []}function conversationsNext(){return null}function connectors(){}function signinWaiting(){}function accessSettings(){}function run(f){return f}function choiceAsk(){}function fmtWhen(){return 'then'}"});
    p.run(src.slice(0,src.indexOf('/* Which conversation each agent carries on')).replace(/^\$\('update-all'\).*$/m,'var updateAll=busyHandler($("update-all"),async()=>{'));
    const key=(id,label,o)=>({id,label,info:{},modes:{},homes:[],enrolled:true,bound:true,...o});
    p.env.keys=[key('k1','Desk'),key('k2','New one',{enrolled:false,bound:false}),key('k3','Spare',{enrolled:false,bound:false})];p.env.comps=[{id:'pc-1',name:'Desk PC',clients:[{id:'k1'}]},{id:'',name:'New one',clients:[{id:'k2'}]},{id:'',name:'Spare',clients:[{id:'k3'}]}];
    p.run(`auto=op=>op==='tokens_list'?JSON.parse(JSON.stringify(keys)):op==='computers_list'?comps:op==='client_latest'?{client:''}:[];connectionsLoad()`);await settle();
    const heads=()=>p.nodes.tokens.children.map(n=>n.classList.contains('computer-head')?'# '+n.children.find(c=>c.tag==='strong').textContent:p.walk(n).find(c=>c.tag==='strong').textContent);
    same(heads(),['# Desk PC','Desk','# Keys that are on no computer','New one','Spare']);assert.match(p.flat('tokens'),/2 keys/);
    p.env.comps=p.env.comps.slice(1);p.env.keys=p.env.keys.slice(1);p.run('connectionsLoad()');await settle();same(heads(),['New one','Spare'],'no computers yet: no heading');
  }
  { // Changes of a revision: the list that had the focus is hidden, so the reading view takes it; it is never taken from where a person is
    const file={path:'a.py',status:'changed',add:1,del:0,why:'x',sig:'a'.repeat(32),read:'',diff:'@@ -1 +1 @@\n-a\n+b',cut:false},guide={kind:'compare',project:'p',a:1,b:2,partial:'',about:'',conflicts:[],counts:{},notes:[],answer:{how:'',to:'',item:'',why:''},sections:[{id:'core',title:'Start here',about:'',files:[file]}]};
    const p=env(['js/guided-review.js'],{ids:{'diff-dialog':'dialog','diff-title':0,'diff-summary':0,'diff-paths':0,'diff-file':'pre','diff-restore':'button','close-diff':'button',other:'button'},pre:'var portalMay=()=>true;'});p.env.guide=guide;p.run(`auto=op=>op==='review_guide'?JSON.parse(JSON.stringify(guide)):{}`);
    p.document.activeElement=p.body;p.run("gvDialog({project_id:'p',a:1,b:2})");await settle();const at=p.document.activeElement;assert(p.nodes['diff-guided'].contains(at)&&['button','summary'].includes(at.tag),'the focus is inside');
    p.document.activeElement=p.nodes.other;p.run("gvDialog({project_id:'p',a:1,b:3})");await settle();assert(p.document.activeElement===p.nodes.other);
  }
  done=true;console.log('look two: ok');
})().catch(e=>{console.error(e);process.exit(1)});
