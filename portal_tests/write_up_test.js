// node portal_tests/write_up_test.js (hub_tests/write_ups_cases.py runs it)
// Hub 1.297.0: Write it up (static/js/write-up.js) on a stand-in page: the facts with their ticks, what is sent (ids, never words), no writer, a draft while
// it is written, its numbers, editing, saving into the project, and answers that come late or are refused.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
function page(){
  const p=env([],{now:Date.now(),ids:{box:'div','ptool-dialog':'dialog'},pre:"var window=globalThis;var portalMay=()=>true;var said=[],copied=[],opened=[];async function copyText(t){copied.push(t);return true}async function edAccess(){return access}var access={may_edit:true,archived:false,review:'save'};async function projectReload(){}async function openProject(...a){opened.push(a)}async function boardOpen(id){opened.push(id)}"});
  Object.assign(p.env,{crypto:{getRandomValues:a=>a},Uint8Array});p.nodes['ptool-dialog'].append(p.nodes.box);p.nodes['ptool-dialog'].open=true;p.load('js/write-up.js');p.run("notice=(t,bad)=>{said.push([t,!!bad])};current={id:'p',revision:4,selected_revision:4,name:'Shop'}");return p;
}
const F=(id,group,o={})=>({id,group,text:'Fact '+id,at:0,on:true,fixed:false,...o}),NOW=Date.now()/1000;
const LOOK={project:'p',name:'Shop',revision:4,kind:'cv',most:99,kinds:[{id:'cv',title:'Lines for a CV'},{id:'status',title:'A status update'}],groups:[{id:'about',title:'What it is'},{id:'built',title:'What was built'},{id:'who',title:'Agents and people'}],
  facts:[F('name','about',{fixed:true}),F('save:1','built',{at:NOW,text:'A save says: <b>one</b>'}),F('save:2','built'),F('save:3','built',{on:false}),F('task:t','built'),F('who','who',{fixed:true})],left:{secret:1,saves:3},writers:[{id:'w1',computer:'pc',agent:'claude',model:'',local:false,label:'Claude Code on desk (uses your plan)'}],drafts:[]};
const DRAFT={id:'wu_1',project:'p',kind:'cv',title:'Lines for a CV',for_whom:'a bank',state:'waiting',why:'',text:'',plain:'',parts:[],facts:[{n:1,id:'name',text:'Fact name'},{n:2,id:'save:1',text:'Fact one',revision:1},{n:3,id:'task:t',text:'Fact t',task:'t'}],writer:'Claude Code on desk',left:0,edited:false};
const WRITTEN={...DRAFT,state:'written',text:'## Built\n- Baskets [2].\n- Loved by all.',plain:'## Built\n- Baskets.\n- Loved by all.',parts:[{head:2,item:false,says:[{text:'Built',n:[],plain:false}]},{head:0,item:true,says:[{text:'Baskets.',n:[2],plain:false}]},{head:0,item:true,says:[{text:'Loved by all.',n:[],plain:true}]}]};
(async()=>{
  const p=page(),box=p.nodes.box,answers={};p.env.answer_=(op,a)=>{const f=answers[op];return typeof f==='function'?f(a):f};p.run('auto=(op,a)=>answer_(op,a)');
  const press=async label=>{const b=p.button(box,label);assert(b&&!b.disabled,label+' in '+p.flat(box));p.fire(b,'click');await settle()},sent=op=>p.run(`calls.filter(c=>c[0]==='${op}').map(c=>JSON.parse(JSON.stringify(c[1])))`),last=()=>p.run('said[said.length-1]'),change=async(id,v)=>{const n=p.nodes[id];n.value=v;p.fire(n,'change');await settle()};
  const ticks=()=>box.querySelectorAll('.wu-facts').flatMap(u=>u.querySelectorAll('input'));
  answers.write_up_look=()=>LOOK;p.run("wuInto($('box'),'p')");await settle();
  let t=p.flat(box);assert.match(t,/5 of 6 go along/);assert.match(t,/<b>one<\/b>/);assert.match(t,/1 text looks like a secret and is left out. 3 more saves are not listed/);assert.match(t,/Always goes along/);
  same(ticks().map(c=>[c.checked,c.disabled]),[[true,true],[true,false],[true,false],[false,false],[true,false],[true,true]]);
  const c=ticks()[2];c.checked=false;c.onchange();assert.match(p.flat(box),/4 of 6 go along/);
  // Copied for a chat: the ids that are ticked, and what was typed.
  const whom=p.nodes['wu-whom'];whom.value='a bank';whom.oninput();answers.write_up_text=a=>({text:'T '+(a.form||'chat')});await press('Copy for any chat');same(p.run('copied'),['T chat']);same(sent('write_up_text')[0],{project_id:'p',kind:'cv',picked:['name','save:1','task:t','who'],for_whom:'a bank',length:'short',since:'',tz:'',utc_offset:0});
  // Another kind: what was typed and unticked by hand stays; a status update looks at the last month.
  await change('wu-kind','status');assert.match(sent('write_up_look').pop().since,/^\d{4}-\d\d-\d\d$/);assert.equal(p.nodes['wu-whom'].value,'a bank');await change('wu-kind','cv');assert.equal(ticks()[2].checked,false);
  await change('wu-since','revision');assert.match(p.flat(box),/Type the number/);const n=sent('write_up_look').length;await press('Write');assert.match(last()[0],/Type the number/);assert.equal(sent('write_up_write').length,0);
  await change('wu-from','2');assert.equal(sent('write_up_look').length,n+1);assert.equal(sent('write_up_look').pop().since,'2');answers.write_up_look=()=>{throw Error('This project has no revision 9')};await change('wu-from','9');assert.match(p.flat(box),/no revision 9/);answers.write_up_look=()=>LOOK;await change('wu-since','');
  // A slow answer for one kind does not replace the newer one.
  answers.write_up_look=()=>undefined;p.nodes['wu-kind'].value='status';p.fire(p.nodes['wu-kind'],'change');await settle();p.nodes['wu-kind'].value='cv';p.fire(p.nodes['wu-kind'],'change');await settle();
  const held=p.run('held.write_up_look');held[1].y(LOOK);await settle();held[0].y({...LOOK,facts:[F('late','built')]});await settle();assert(!/Fact late/.test(p.flat(box)));
  // Written: waiting, working, then the draft; asked for only while this is open.
  answers.write_up_look=()=>LOOK;answers.write_up_write=()=>DRAFT;answers.write_up_get=()=>({...DRAFT,state:'working'});await press('Write');same(sent('write_up_write')[0].writer,{computer:'pc',agent:'claude',model:''});assert.match(p.flat(box),/Waiting for Claude Code on desk/);
  await p.advance(3000);await settle();assert.match(p.flat(box),/is writing/);p.nodes['ptool-dialog'].open=false;const asked=sent('write_up_get').length;await p.advance(30000);await settle();assert.equal(sent('write_up_get').length,asked);p.nodes['ptool-dialog'].open=true;
  answers.write_up_look=()=>({...LOOK,drafts:[{id:'wu_1',title:'Lines for a CV',for_whom:'a bank',at:NOW,state:'writing',edited:false}]});answers.write_up_get=()=>WRITTEN;await press('Back to the facts');assert.match(p.flat(box),/For a bank · being written/);await press('Open');
  t=p.flat(box);assert.match(t,/1 sentence names no fact: check it/);same(box.querySelectorAll('.wu-text li').length,2);assert.equal(box.querySelectorAll('.wu-text h4').length,1);await press('2');assert.equal(box.querySelectorAll('.is-lit').length,1);
  await press('Copy');assert.equal(p.run('copied.pop()'),WRITTEN.plain);await press('Open the task');same(p.run('opened'),['t']);p.nodes['ptool-dialog'].open=true;
  // Left in the middle of a change: the words are there again; Cancel lets them go.
  await press('Edit');box.querySelector('textarea').value='Half way';box.querySelector('textarea').oninput();await press('Back to the facts');await press('Open');assert.equal(box.querySelector('textarea').value,'Half way');await press('Cancel');assert(!box.querySelector('textarea'));
  // Edit: refused keeps the words.
  await press('Edit');const ta=()=>box.querySelector('textarea');assert.equal(ta().value,WRITTEN.text);ta().value='Mine';answers.write_up_edit=()=>{throw Error('No such draft of yours')};box.querySelector('form').onsubmit({preventDefault(){}});await settle();assert.equal(ta().value,'Mine');assert(last()[1]);
  answers.write_up_edit=a=>({...WRITTEN,text:a.text,plain:a.text,edited:true});box.querySelector('form').onsubmit({preventDefault(){}});await settle();assert(!ta());assert.match(p.flat(box),/changed by you/);
  // Into the project: asked first; a file that is there is replaced only on a yes; a project whose changes wait gets a proposal.
  answers.get_project=()=>({revision:9,manifest:{'docs/write-ups/cv.md':'h'}});answers.patch_files=()=>({revision:10});p.run('answer=async()=>false');await press('Save in the project');assert.match(p.run('asked[asked.length-1].title'),/Replace/);assert.equal(sent('patch_files').length,0);
  p.run('answer=async()=>true');await press('Save in the project');const s=sent('patch_files')[0];same([s.base_revision,s.edits,s.summary,s.merge],[9,[{path:'docs/write-ups/cv.md',content:'Mine\n'}],'Write-up: Lines for a CV',false]);
  p.run("access.review='propose'");answers.propose_change=()=>({});await press('Save in the project');assert.equal(sent('propose_change').length,1);assert.equal(sent('patch_files').length,1);p.run('access.may_edit=false');await press('Save in the project');assert(last()[1]);
  // It did not work out; and with nobody to write.
  answers.write_up_get=()=>({...DRAFT,state:'failed',why:'No plan left'});await press('Back to the facts');await press('Open');assert.match(p.flat(box),/did not work out: No plan left/);answers.write_up_forget=()=>({});answers.write_up_look=()=>({...LOOK,writers:[]});await press('Delete');
  assert(!p.button(box,'Write'));assert.match(p.flat(box),/Copy for any chat works without one/);
  console.log('write it up: ok');
})().catch(e=>{console.error(e);process.exit(1)});
