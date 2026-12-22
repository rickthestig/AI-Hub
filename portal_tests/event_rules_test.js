// node portal_tests/event_rules_test.js (hub_tests/event_rules_cases.py runs it)
// Hub 1.233.0 (static/js/event-rules.js, me-event-rules.js): a project's "when this happens, do that" rules as sentences with a switch, Edit,
// Try it, Delete with Undo and the last runs; the form shows only what the chosen when and then need; a form being written stays when the list
// is read again; a late answer never lands under another project; a reader sees no controls; a person's own page uses its own calls.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const W=[['deploy_failed','A deploy of this project failed',['project','revision','error']],['needs_you','A board task or item went to Needs you',['project','task','error']],['saved','A save changed files that match',['project','revision']],
  ['routine_failed','A routine (scheduled task) failed',['project','task','error']],['quiet','Nothing was saved for some days',['project','revision']]];
const choices=(o={})=>({when:W.map(([id,name,places])=>({id,name,places,alert_places:places.filter(p=>p!=='error'),title_places:places.filter(p=>p==='project'||p==='revision'),title:'Title for '+id})),
  then:[{id:'board',name:'Add an item to the board',refused:o.work||''},{id:'routine',name:'Run a routine now',refused:o.work||''},{id:'alert',name:'Send an alert',refused:o.alert||''}],
  routines:o.routines||[{id:'r1',name:'Nightly',project:true,on:true},{id:'r2',name:'Weekly',project:false,on:false}],
  limits:{rules:o.max||20,title:160,text:4000,alert:280,cooldown:[1,10080,30],max_day:[1,100,10],days:[1,365,14]}});
const rule=(id,o={})=>({id,project:'A',when:'deploy_failed',then:'board',sentence:'When a deploy of this project fails, add an item to the board: "Fix it"',enabled:true,off_why:'',cooldown:30,max_day:10,paths:[],watch:'',days:14,
  title:'Fix it',text:'Find out why ({error})',routine:'',priority:2,by:'You (portal)',runs:[],ran_today:0,held_today:{},last_held:null,...o});
const got=(rules,o={})=>({project:o.project||'A',on:o.on!==false,mode:'single',rules,choices:choices(o)});
const J=x=>JSON.stringify(x);
const ids={'event-rules':'div','event-rules-panel':'article','settings-slot-event-rules-hub-panel':'div'};
const pre=`var undone=[];function undoOffer(t,g,after){undone.push([t,g,after])}function settingsSlot(id){return $('settings-slot-'+id)}var opened=[];async function openProject(id){opened.push(id)}function showPane(p){opened.push(p)}current={id:'A',selected_revision:1};`;
const start=(g,o={})=>{const p=env(['js/event-rules.js'],{pre:pre+(o.pre||''),ids});p.nodes['event-rules'].remove();const box=p.document.createElement('div');box.id='event-rules';p.main.append(box);p.run(`var answers={event_rules_get:${J(g)}};auto=op=>answers[op]&&JSON.parse(JSON.stringify(answers[op]))`);return p};
const fields=(p,root)=>p.walk(root).filter(n=>n.tag==='label'&&!n.hidden&&!n.className).map(n=>n.textContent.split('\n')[0]);
const label=(p,root,t)=>p.walk(root).find(n=>n.tag==='label'&&p.walk(n).some(x=>(x.textContent||'').startsWith(t)));
const control=(p,root,t)=>p.walk(label(p,root,t)).find(n=>['input','select','textarea'].includes(n.tag));
const last=p=>JSON.parse(p.run('JSON.stringify(calls[calls.length-1])'));
(async()=>{
  { // none yet; a rule, its runs, and why it turned itself off
    let p=start(got([]));p.run('renderEventRules()');await settle();
    assert.equal(p.nodes['event-rules-panel'].hidden,false);assert.match(p.flat('event-rules'),/No rules yet: nothing happens by itself here\./);
    const run=(state,i)=>({id:i,at:1766300000-i,what:'The deploy of revision '+i+' failed',state,detail:state==='failed'?'the <b>board</b> is out':'Added',made:''});
    p=start(got([rule('e1',{runs:[run('failed',3),run('done',2)],ran_today:2,held_today:{skipped:4,ignored:1},last_held:{...run('skipped',4),detail:'It ran less than 30 minutes ago (its cool-down)'}}),
      rule('e2',{enabled:false,off_why:'It turned itself off: it failed 3 times in a row, the last time: no'})]));
    p.run('renderEventRules()');await settle();
    const t=p.flat('event-rules');
    assert.match(t,/When a deploy of this project fails, add an item to the board: "Fix it"/);assert.match(t,/ran 2 times in 24 hours · 4 held back · 1 left alone, made by a rule · at most 10 in 24 hours, 30 minutes apart · by You/);
    assert.match(t,/Last 2 runs/);assert.match(t,/the <b>board<\/b> is out/);   // shown as text
    assert.match(t,/Last held back: It ran less than 30 minutes ago/);assert.match(t,/It turned itself off: it failed 3 times in a row/);
    assert(!p.walk(p.nodes['event-rules']).some(n=>n.tag==='b'));
  }
  { // the switch, and a switch that is refused goes back
    const p=start(got([rule('e1')]));p.run('renderEventRules()');await settle();
    const box=()=>p.walk(p.nodes['event-rules']).find(n=>n.type==='checkbox');
    let on=box();assert.equal(on.getAttribute('aria-label'),'On: '+rule('e1').sentence);on.checked=false;p.run('answers.event_rule_switch={}');on.onchange();await settle();
    assert(p.run('JSON.stringify(calls)').includes(J(['event_rule_switch',{project_id:'A',id:'e1',on:false}])));assert.match(p.run('toasts[0]'),/^Off/);
    p.run('auto=(op)=>{if(op==="event_rule_switch")throw Error("Only owners");return answers[op]}');on=box();on.checked=false;on.onchange();await settle();
    assert.equal(on.checked,true);assert.equal(p.run('toasts[toasts.length-1]'),'Only owners');
  }
  { // Try it starts nothing and shows the exact item
    const p=start(got([rule('e1')]));p.run('renderEventRules()');await settle();
    p.run(`answers.event_rule_try={shows:'board',title:'Fix the failed deploy of revision 12',text:'Find out why\\n\\n> ERROR: port 80',example:true,event:'x',would_run:true,why:''}`);
    p.button('event-rules','Try it').onclick();await settle();
    let t=p.flat('event-rules');assert.match(t,/It would add this item to the board/);assert.match(t,/made-up example/);assert.match(t,/Nothing was started or sent/);assert.match(t,/> ERROR: port 80/);assert.equal(last(p)[0],'event_rule_try');
    p.run(`answers.event_rule_try={shows:'routine',title:'Nightly',text:'',example:false,event:'Revision 3 failed',would_run:false,why:'This rule is off'}`);
    p.button('event-rules','Try it').onclick();await settle();t=p.flat('event-rules');
    assert.match(t,/It would not run now/);assert.match(t,/With the latest one: Revision 3 failed\. This rule is off\./);
  }
  { // delete at once, with Undo
    const p=start(got([rule('e1')]));p.run('renderEventRules()');await settle();p.run('answers.event_rule_delete={deleted:true,undo:"event_rule-1"}');
    p.button('event-rules','Delete').onclick();await settle();
    assert(p.run('JSON.stringify(calls)').includes(J(['event_rule_delete',{project_id:'A',id:'e1',undo:true}])));assert.equal(p.run('undone[0][1].undo'),'event_rule-1');assert.equal(p.run('asked.length'),0);
  }
  { // a new rule: only the fields it needs, and what is sent
    const p=start(got([]));p.run('renderEventRules()');await settle();
    const box=p.nodes['event-rules'],add=p.walk(box).find(n=>n.className==='event-rule-new');add.open=true;add.ontoggle();
    const form=add.querySelector('form'),shown=()=>p.walk(form).filter(n=>n.tag==='label'&&!n.hidden).map(n=>p.flat(n).split(' | ')[0]);
    assert.deepEqual(shown().slice(0,5),['When','Then','Title of the item','What to say','Priority']);
    const hint=()=>p.flat(form);
    assert.match(hint(),/You can write \{project\}, \{revision\}, \{error\} in the text, and \{project\} and \{revision\} in the title\./);assert.match(hint(),/marked as output/);assert.match(hint(),/can use paid agents/);
    const when=control(p,form,'When'),then=control(p,form,'Then');
    when.value='saved';when.onchange();assert(shown().includes('Files (one pattern per line)'));
    when.value='quiet';when.onchange();assert(shown().includes('Days without a save'));assert(!shown().includes('Files (one pattern per line)'));
    then.value='routine';then.onchange();assert(shown().includes('Which routine to run'));assert(!shown().includes('What to say'));
    then.value='alert';then.onchange();when.value='deploy_failed';when.onchange();assert(!/\{error\}/.test(hint()));assert.equal(control(p,form,'What to say').maxLength,280);
    when.value='saved';then.value='board';when.onchange();
    control(p,form,'Files').value='src/*\n\n *.md ';control(p,form,'Title').value='Look at it';control(p,form,'What to say').value='Check {revision}';control(p,form,'Minutes').value='45';
    p.run(`answers.event_rule_save=${J(rule('e9',{sentence:'When a save changes files'}))};calls.length=0`);
    let prevented=false;form.onsubmit({preventDefault(){prevented=true}});await settle();assert(prevented);
    assert.deepEqual(JSON.parse(p.run('JSON.stringify(calls[0])')),['event_rule_save',{project_id:'A',when:'saved',then:'board',cooldown:45,max_day:10,enabled:true,paths:['src/*','*.md'],title:'Look at it',priority:2,text:'Check {revision}'}]);
    assert.equal(p.run('toasts[0]'),'Saved. When a save changes files.');assert.equal(add.open,false);
  }
  { // Edit keeps its form, and a new one its words, when the list is read again; Cancel puts the row back
    const p=start(got([rule('e1'),rule('e2')]));p.run('renderEventRules()');await settle();
    const box=p.nodes['event-rules'];p.button('event-rules','Edit').onclick();
    const text=()=>control(p,p.walk(box).find(n=>n.classList&&n.classList.contains('event-rule-editing')),'What to say');text().value='half written';
    const add=p.walk(box).find(n=>n.className==='event-rule-new');add.open=true;add.ontoggle();const words=control(p,add,'What to say');words.value='begun';
    p.run('renderEventRules()');await settle();
    assert.equal(text().value,'half written');assert(p.walk(box).includes(words));assert.equal(p.walk(box).filter(n=>n.dataset&&n.dataset.rule).length,2);
    p.run(`answers.event_rule_save=${J(rule('e1'))};calls.length=0`);const editing=p.walk(box).find(n=>n.classList&&n.classList.contains('event-rule-editing'));
    editing.querySelector('form').onsubmit();await settle();const sent=JSON.parse(p.run('JSON.stringify(calls[0][1])'));assert.equal(sent.id,'e1');assert.equal(sent.text,'half written');
    p.button('event-rules','Edit').onclick();p.button(p.walk(box).find(n=>n.classList&&n.classList.contains('event-rule-editing')),'Cancel').onclick();
    assert.equal(p.walk(box).filter(n=>n.classList&&n.classList.contains('event-rule-editing')).length,0);
    // another project: nothing of the first stays
    p.run(`current={id:'B',selected_revision:1};answers.event_rules_get=${J(got([],{project:'B'}))};renderEventRules()`);await settle();
    assert(!p.walk(box).includes(words));assert.match(p.flat('event-rules'),/No rules yet/);
  }
  { // a late answer for the project before; an older hub; a reader; rules off; the most a project has
    let p=env(['js/event-rules.js'],{pre,ids});p.run('renderEventRules()');await settle();p.run(`current={id:'B',selected_revision:1};held.event_rules_get[0].y(${J(got([rule('e1')]))})`);await settle();
    assert.equal(p.flat('event-rules'),'');
    p=start(got([rule('e1')]));p.run('auto=()=>{throw Error("Unknown operation")};renderEventRules()');await settle();assert.equal(p.nodes['event-rules-panel'].hidden,true);
    p=start(got([rule('e1')],{on:false}),{pre:`portalMay=op=>op!=='event_rule_save';`});p.run('renderEventRules()');await settle();
    assert.deepEqual(p.walk(p.nodes['event-rules']).filter(n=>n.tag==='button').map(n=>n.textContent),['Try it']);assert.match(p.flat('event-rules'),/Rules are off for the whole hub/);
    p=start(got([rule('e1')],{max:1}));p.run('renderEventRules()');await settle();assert.match(p.flat('event-rules'),/up to 1 rules/);assert(!p.walk(p.nodes['event-rules']).some(n=>n.className==='event-rule-new'));
  }
  { // the hub's settings
    const p=start(got([]));p.run(`answers.event_rules_hub_get={on:true,work:'maintainers',mode:'multi',projects:[{id:'A',name:'Alpha',rules:2,on:1}]};eventRulesHubLoad()`);await settle();
    const slot=p.nodes['settings-slot-event-rules-hub-panel'];assert.match(p.flat(slot),/Alpha \| 2 rules, 1 on/);
    const on=p.walk(slot).find(n=>n.id==='event-rules-hub-on');on.checked=false;p.run('answers.event_rules_hub_set={}');on.onchange();await settle();
    assert(p.run('JSON.stringify(calls)').includes(J(['event_rules_hub_set',{on:false}])));
    const work=p.walk(slot).find(n=>n.id==='event-rules-hub-work');work.value='owners';work.onchange();await settle();assert(p.run('JSON.stringify(calls)').includes(J(['event_rules_hub_set',{work:'owners'}])));
    p.button(slot,'Open').onclick();await settle();assert.deepEqual(JSON.parse(p.run('JSON.stringify(opened)')),['A','settings']);
    p.run(`answers.event_rules_hub_get={on:true,work:'maintainers',mode:'single',projects:[]};eventRulesHubLoad()`);await settle();assert(!p.walk(slot).some(n=>n.id==='event-rules-hub-work'));
  }
  { // a person's own page: its own calls, only what they may start, and its own Undo
    const me={'me-rules-panel':'section','me-rules':'div','me-rules-project':'select','me-rules-undo':'div'};
    const p=env([],{ids:me,pre:`function act(b,fn){return async e=>{try{await fn(e)}catch(x){notice(x.message)}}}function when(){return 'then'}function button(t,c,fn){const b=el('button',t,c);b.type='button';b.onclick=act(b,fn);return b}`});
    p.nodes['me-rules-panel'].hidden=true;
    p.run(`var answers={me_event_rules:${J({projects:[{id:'A',name:'Alpha'},{id:'B',name:'Beta'}],...got([rule('e1',{runs:[{id:1,at:1,what:'x',state:'done',detail:'',made:''}]})],{work:'on this hub only the owners\' rules start work',routines:[]})})},me_event_rule_delete:{undo:'event_rule-7'},me_undo_restore:{}};auto=op=>answers[op]`);
    p.load('js/event-rules.js');p.load('js/me-event-rules.js');await settle();
    assert.equal(p.nodes['me-rules-panel'].hidden,false);assert.equal(p.nodes['me-rules-project'].hidden,false);
    const add=p.walk(p.nodes['me-rules']).find(n=>n.className==='event-rule-new');add.open=true;add.ontoggle();
    assert.deepEqual(control(p,add,'Then').children.map(o=>o.value),['alert']);   // what this hub keeps to its owners is not offered
    p.button('me-rules','Delete').onclick();await settle();assert(p.run('JSON.stringify(calls)').includes(J(['me_event_rule_delete',{project_id:'A',id:'e1',undo:true}])));
    p.button('me-rules-undo','Undo').onclick();await settle();assert(p.run('JSON.stringify(calls)').includes(J(['me_undo_restore',{id:'event_rule-7'}])));
    p.nodes['me-rules-project'].onchange({target:{value:'B'}});await settle();assert.deepEqual(last(p),['me_event_rules',{project_id:'B'}]);
    p.run(`answers.me_event_rules={projects:[],project:'',on:true,mode:'multi',rules:[],choices:null}`);p.nodes['me-rules-project'].onchange({target:{value:'B'}});await settle();assert.equal(p.nodes['me-rules-panel'].hidden,true);
  }
  console.log('ok: event rules, their form, Try it, Undo, the hub settings and a person\'s own page');
})().catch(e=>{console.error(e);process.exit(1)});
