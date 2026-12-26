// node portal_tests/agent_rules_test.js (hub_tests/agent_rules_cases.py runs it)
// Hub 1.263.0: the Rules for agents page (static/js/agent-rules.js), the lessons seen once (lessons.js) and several of Approvals decided together (approvals-many.js).
const assert=require('node:assert/strict'),fs=require('node:fs');
const {env,settle}=require('./portal_data_env.js');
const src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8'),cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
const helpers=cut('function bField(','function bButton(')+`function bButton(t,c,f){const b=el('button',t,c);b.type='button';b.onclick=busyHandler(b,f);return b}`;
(async()=>{
  let p=env(['js/agent-rules.js'],{pre:helpers+`var opened=null;function openDialog(d){opened=d}function shut(){opened=null}var portalWhoData=null;`,ids:{out:'div'}});
  p.run(`var rules=[],every=[],auto2=(op,a)=>op==='decisions_list'?{decisions:rules.filter(r=>a.history||r.state==='active'),for_all:every,active:rules.length,total:rules.length}:op==='decision_add'?(rules=[...rules,{id:'d'+rules.length,text:a.text,state:'active',owner:'You',created_by:'You (portal)',evidence:a.evidence,revision:3}],rules.at(-1)):op==='decision_packet'?{text:'Rules',left_out:2}:{};auto=auto2`);
  const out=()=>p.nodes.out,flat=()=>p.flat(out()),last=op=>JSON.parse(p.run(`JSON.stringify(calls.filter(c=>c[0]==='${op}').pop()[1])`)),area=()=>p.walk(out()).find(n=>n.tag==='textarea');
  await p.run(`agentRulesInto(document.getElementById('out'),'P')`);
  assert.match(flat(),/No rules yet\. Write the first one above/);assert.match(flat(),/Agents on the board/);assert.match(flat(),/the hub cannot tell whether one follows them/);
  p.button(out(),'Add rule').onclick();await settle();assert(!p.run(`calls.some(c=>c[0]==='decision_add')`));   // nothing written: nothing sent
  area().value='Never touch deploy/';const why=p.walk(out()).find(n=>n.placeholder==='A file, a revision number or a few words');why.value='docs/deploy.md';
  p.button(out(),'Add rule').onclick();await settle();
  assert.deepEqual(last('decision_add'),{project_id:'P',text:'Never touch deploy/',evidence:[{kind:'file',ref:'docs/deploy.md'}],expires_days:0,replaces:''});assert.match(flat(),/Never touch deploy/);
  p.button(out(),'Take back').onclick();await settle();assert.deepEqual(last('decision_withdraw'),{project_id:'P',id:'d0'});
  // Seeing earlier ones, and taking one back, draw only the lists: a rule being written stays, and the tick keeps the focus.
  {const all=()=>p.walk(out()),tick=all().find(n=>n.type==='checkbox'),box=area(),hold=all().find(n=>n.tag==='select'),place=all().filter(n=>n.tag==='select')[1],end=all().find(n=>n.type==='number'),reason=all().find(n=>n.placeholder==='A file, a revision number or a few words');
  p.run(`rules=[{id:'a1',text:'Use tabs',state:'active',owner:'You',created_by:'You (portal)',evidence:[]},{id:'a2',text:'Use spaces',state:'withdrawn',owner:'You',created_by:'You (portal)',evidence:[]}]`);
  box.value='Half a ru';hold.value='all';end.value='7';reason.value='because';let away=0;for(let n=tick;n!==out().parentNode;n=n.parentNode){let up=n.parentNode;Object.defineProperty(n,'parentNode',{configurable:true,get:()=>up,set:v=>{up=v;if(!v)away++}})}
  p.document.activeElement=tick;tick.checked=true;await tick.onchange();await settle();assert.equal(last('decisions_list').history,true);assert.match(flat(),/Use spaces/);assert.match(flat(),/with earlier ones/);
  const kept=()=>assert.deepEqual([area()===box,box.value,hold.value,end.value,reason.value,p.walk(out()).includes(tick),away],[true,'Half a ru','all','7','because',true,0]);kept();assert(p.document.activeElement===tick);
  assert.deepEqual(place.children.map(o=>o.value),['','a1']);assert.equal(place.parentNode.hidden,false);place.value='a1';
  p.run(`rules=[{...rules[0],state:'withdrawn'},rules[1]]`);p.document.activeElement=p.document.body;p.button(out(),'Take back').onclick();await settle();kept();assert(!p.button(out(),'Take back'));
  assert.deepEqual([place.children.length,place.value,place.parentNode.hidden],[1,'',true],'one taken back cannot be replaced');assert(p.document.activeElement===tick);
  tick.checked=false;await tick.onchange();await settle();assert.doesNotMatch(flat(),/Use spaces/);kept()}
  // For every project: the owner may, somebody else reads them and gets no button.
  p.run(`every=[{id:'x',text:'Say what you did',state:'active',owner:'You',created_by:'Codex on laptop',evidence:[],all_projects:true}]`);await p.run(`agentRulesInto(document.getElementById('out'),'P')`);
  assert.match(flat(),/Every project/);assert.match(flat(),/added by Codex on laptop/);const holds=p.walk(out()).find(n=>n.tag==='select');holds.value='all';holds.onchange();area().value='Be short';
  p.button(out(),'Add rule').onclick();await settle();assert.equal(last('decision_add').project_id,'');
  p.run(`portalWhoData={role:'auditor',hub_account:false};rules=[]`);await p.run(`agentRulesInto(document.getElementById('out'),'P')`);assert(!p.walk(out()).some(n=>n.tag==='button'&&n.textContent==='Take back'));
  // The box from elsewhere has the words in it and its own evidence.
  p.run(`portalWhoData=null;agentRulesAdd('P',{text:'Use UTC',evidence:[{kind:'item',ref:'bt_1'}],button:'Keep as a rule'},()=>{var done=1})`);
  const box=p.run('opened');assert.equal(p.walk(box).find(n=>n.tag==='textarea').value,'Use UTC');p.button(box,'Keep as a rule').onclick();await settle();assert.deepEqual(last('decision_add').evidence,[{kind:'item',ref:'bt_1'}]);assert.equal(p.run('opened'),null);

  // Several of Approvals together.
  p=env(['js/approvals-many.js'],{pre:`var may=true,offers=[],told=[],yes=true;function portalMay(){return may}function undoOffer(t,g){offers.push([t,g.undo])}function askYesNo(){return Promise.resolve(yes)}function tell(o){told.push(o)}`,ids:{list:'div'}});
  p.run(`var I=(id,kind,more)=>({id:kind+':'+id,kind,at:5,name:'N'+id,decide:['approve','decline'],...more}),drawn=0,items=[I(1,'lesson'),I(2,'deploy'),I(3,'memory'),I(4,'lesson')],
    paint=()=>{drawn++;const rows=items.map(i=>el('div',i.name)),bar=approvalsManyBar(rows,items,async()=>paint());document.getElementById('list').replaceChildren(...(bar?[bar]:[]),...rows)};
    auto=(op,a)=>op==='approvals_drop_many'?{done:['lesson:1'],failed:[],undo:'many-1'}:op==='approvals_keep_many'?{done:['lesson:4'],failed:[{id:'memory:3',what:'N3',why:'It is marked'}]}:undefined;paint()`);
  const list=()=>p.nodes.list,ticks=()=>p.walk(list()).filter(n=>n.className&&String(n.className).includes('approvals-many-tick')),shown=t=>p.walk(list()).find(n=>n.tag==='button'&&n.textContent.startsWith(t));
  assert.equal(ticks().length,3);assert.equal(ticks()[0].getAttribute('aria-label'),'Tick: N1');assert.equal(shown('Keep').hidden,true);   // a deploy has no tick
  ticks()[0].checked=true;ticks()[0].onchange();assert.equal(shown('Drop').textContent,'Drop 1');p.run('paint()');assert.equal(ticks()[0].checked,true);   // the look every 30 seconds keeps it
  shown('Drop').onclick();await settle();assert.deepEqual(JSON.parse(p.run(`JSON.stringify(calls.at(-1))`)),['approvals_drop_many',{items:[{id:'lesson:1',at:5}]}]);assert.deepEqual(JSON.parse(p.run('JSON.stringify(offers)')),[['Dropped 1.','many-1']]);
  const all=p.walk(list()).find(n=>n.type==='checkbox'&&!String(n.className).includes('tick'));all.checked=true;all.onchange();assert.equal(shown('Keep').textContent,'Keep 3');
  p.run('yes=false');shown('Drop').onclick();await settle();assert.equal(p.run(`calls.filter(c=>c[0]==='approvals_drop_many').length`),1);   // a memory change among them is asked about first
  shown('Keep').onclick();await settle();assert.match(p.run('JSON.stringify(told)'),/N3: It is marked/);assert.equal(ticks().filter(t=>t.checked).length,2);
  p.run('may=false;paint()');assert.equal(ticks().length,0);p.run(`may=true;items=[I(1,'lesson'),I(2,'deploy')];paint()`);assert.equal(ticks().length,0);   // one alone has its own buttons

  // Seen once.
  p=env([],{pre:`currentView='board';function undoOffer(){}function undoText(a){return a}`+helpers,ids:{'board-view':'div'}});p.run('window=globalThis');p.load('js/lessons.js');
  p.run(`var L=(i,more)=>({id:'l'+i,name:'L'+i,text:'t',target:'rule',project:'P',project_name:'P',examples:[],source:'review',seen:1,skill:'',...more}),once=[L(1)],S={on:true,review:true,owner:true,person:true,failure:false,in_prompts:true,choices:{auto:['off']},auto:'off',ranges:{min_seen:[1,5]},min_seen:2};
    auto=(op,a)=>op==='board_lessons'?(a.state?{lessons:[]}:{lessons:[],once,counts:{offered:0,gathering:1},settings:S,skills:[]}):{}`);
  await p.run('lessonsRefresh(true)');await settle();const o=p.nodes['lessons-once'];assert.equal(o.hidden,false);assert.match(p.flat(o),/Seen once \(1\)/);assert.match(p.flat(o),/A rule for agents in this project/);
  p.run('once=[]');await p.run('lessonsRefresh(true)');await settle();assert.equal(o.hidden,true);
  p.button('lessons-settings','Save settings').onclick();await settle();assert.equal(p.run(`calls.filter(c=>c[0]==='board_lessons_set').pop()[1].person`),true);
  console.log('rules for agents: ok');
})().catch(e=>{console.error(e);process.exit(1)});
