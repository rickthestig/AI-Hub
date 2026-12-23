// node portal_tests/prompt_blanks_test.js (hub_tests/prompt_blanks_cases.py runs it)
// Hub 1.244.0: prompts with blanks (static/js/prompt-blanks.js) in the real routines.js, and task templates (static/js/task-templates.js) in the
// real board.js: the pop-up that asks, the finished text, the owner's editor, the Add box, the list, Save as template.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='connections'`,ids:{'board-view':'section','connections-view':'section','prompt-handoffs':'article','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.document.createTextNode=t=>{const n=p.document.createElement('#text');n.textContent=t;return n};
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}}),Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});Object.defineProperty(n,'value',{get(){const o=n.children.find(o=>o===n._pick&&n.children.includes(o))||n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){for(const o of n.children)o.selected=false;n._pick=n.children.find(o=>o.value===String(v))||null}})}return n};
  p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{};var PROMPT_STATUS={},PROMPT_PILL={},undone=[];function undoText(n){return "Deleted "+n}function undoOffer(t,g){undone.push([t,g.undo])}var Event=class{constructor(t){this.type=t;this.isTrusted=false}}');
  for(const f of ['send-later','prompt-blanks','routines','board','task-templates'])p.load('js/'+f+'.js');
  p.run(`var laterSent=[],routines=[],templates=[],last={},sent=[];projects=[{id:'p1',name:'Jobsite'},{id:'p2',name:'Greenhouse'}];
   auto=(op,a)=>{if(op==='routines_list')return {routines,limits:{}};if(op==='send_later'){laterSent.push(a);return {to_label:'any',at:a.at}}if(op==='later_options')return {resets:[]};if(op==='later_list')return {waiting:[],past:[]};if(op==='list_projects')return projects;if(op==='computers_list')return [{id:'pc-1',name:'laptop'},{id:'',name:'loose key'}];
    if(op==='recipe_choices')return {kinds:[],triggers:[],roles:[],quiet:[1,60],max_day:[1,9,3]};if(op==='routine_blanks_last'||op==='task_template_last')return {answers:last};
    if(/^routine_(run|run_filled|save|blanks_save)$/.test(op)){sent.push([op,a]);return {outcome:'sent',name:'N',when:'Only when you send it'}}
    if(op==='task_templates_list')return {templates,agents:[{id:'e1',label:'claude on laptop'}],limits:{}};
    if(/^task_template_(save|delete|use)$/.test(op)||op==='board_task_add'){sent.push([op,a]);return {id:'t9',name:a.name,kind:op==='board_task_add'?'product':'task',undo:'u1'}}
    if(op==='board_task_get')return {id:a.id,title:'Fix the login',detail:'In app.py',kind:'task',size:'big',priority:1,project:'p1',status:'todo',created_by_label:'me',depends:[],events:[],acceptance:{criteria:[{id:'c1',kind:'manual',text:'It logs in'}],total:1,met:0}};
    if(op==='board_list')return {items:[],columns:{todo:[],underway:[],review:[],needs_you:[]},counts:{},repeating:{jobs:[]}};return {}};
   boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' '),tick=async()=>{await p.advance(1);await settle();await settle()};
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,String(label));if(b.type==='submit'){let f=b;while(f&&f.tag!=='form')f=f.parentNode;if(!f)f=p.nodes['task-template-form'];await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const dialog=()=>p.walk(p.html).filter(n=>n.tag==='dialog'&&n.open).pop(),blank=(root,name)=>p.walk(root).find(n=>n.dataset&&n.dataset.blank===name),type=(n,v)=>{n.value=v;p.run('0');n.dispatchEvent({type:'input',isTrusted:true})};
  const label=(root,text)=>{const l=p.walk(root).find(n=>n.tag==='label'&&n.textContent===text);return l&&l.children[l.children.length-1]};

  // A saved prompt whose blanks are asked for: what you answered last, the finished text as you type, and nothing goes out half filled.
  p.run(`routines=[{id:'r1',name:'Check',prompt:'Look at {{file}} in {{project}} for {{goal}}',to:'',to_label:'any',agent:'',schedule:'',plan:{kind:'',days:[]},when:'Only when you send it',enabled:true,runs:0,blanks:[{name:'file',kind:'text',help:'With its folder'},{name:'project',kind:'project'},{name:'goal',kind:'list',choices:['speed','size'],default:'size'}]},
    {id:'r2',name:'Old',prompt:'Keep {{this}}',to:'',to_label:'any',agent:'',schedule:'',plan:{kind:'',days:[]},when:'Only when you send it',enabled:true,runs:0}];last={file:'app.py',goal:'gone'}`);
  p.run('routineBusy=false');await p.run('routinesRefresh(true)');await tick();const row=id=>p.walk(p.nodes['routine-list']).find(n=>n.dataset&&n.dataset.id===id);
  assert.match(flat(row('r1')),/Asks for file, project, goal/);assert(!/Asks for/.test(flat(row('r2'))));
  p.button(row('r1'),'Send now').onclick({preventDefault(){}});await tick();let d=dialog();assert(d,'it asks');
  assert.equal(blank(d,'file').value,'app.py');assert.equal(blank(d,'goal').value,'size','an answer that is off the list leaves the default');const said=()=>p.walk(d).find(n=>n.classList&&n.classList.contains('pb-preview')).children.map(n=>n.textContent).join('');
  assert.equal(said(),'Look at app.py in {{project}} for size');same(p.walk(d).filter(n=>n.tag==='mark').map(n=>n.textContent),['{{project}}']);
  await press(d,'Send now');assert.match(flat(d),/Fill in project first/);same(p.run('sent'),[]);
  blank(d,'project').value='p2';type(blank(d,'project'),'p2');type(blank(d,'file'),'a {{goal}}');assert.equal(said(),'Look at a {{goal}} in Greenhouse (p2) for size');
  await press(d,'Send now');await tick();same(p.run('sent'),[['routine_run_filled',{id:'r1',values:{file:'a {{goal}}',project:'p2',goal:'size'}}]]);
  p.button(row('r1'),'Send now').onclick({preventDefault(){}});await tick();await press(dialog(),'Cancel');await tick();assert.equal(p.run('sent.length'),1,'closed: nothing goes out');
  // Later: the blanks first, then when; the answers go with it, and Cancel keeps nothing.
  p.button(row('r1'),'Later…').onclick({preventDefault(){}});await tick();await press(dialog(),'Cancel');await tick();assert(!dialog());
  p.button(row('r1'),'Later…').onclick({preventDefault(){}});await tick();d=dialog();type(blank(d,'file'),'b.py');blank(d,'project').value='p1';type(blank(d,'project'),'p1');await press(d,'Choose when');await tick();
  assert.match(flat(dialog()),/with the finished text you just saw/);await press(dialog(),'Send later');await tick();same(p.run('laterSent.map(a=>[a.routine,a.values])'),[['r1',{file:'b.py',project:'p1',goal:'size'}]]);
  p.button(row('r2'),'Later…').onclick({preventDefault(){}});await tick();assert.match(flat(dialog()),/with the words the saved prompt has then/);await press(dialog(),'Cancel');await tick();
  p.button(row('r2'),'Send now').onclick({preventDefault(){}});await tick();same(p.run('sent[1]'),['routine_run',{id:'r2'}],'an older text goes out as it is, unasked');

  // The owner's side: an older text stays as it is until it is ticked; a new one ticks itself; what is set for a blank is kept while the text changes.
  p.button(row('r2'),'Edit').onclick({preventDefault(){}});await tick();let form=p.walk(p.nodes['routine-list']).find(n=>n.tag==='form'),area=p.walk(form).find(n=>n.tag==='textarea'),ed=p.walk(form).find(n=>n.classList&&n.classList.contains('pb-editor'));
  const on=()=>p.walk(ed).find(n=>n.tag==='input'&&n.type==='checkbox');assert.equal(on().checked,false);assert.match(flat(ed),/goes out with the brackets/);
  await form.onsubmit({preventDefault(){}});await tick();assert.equal(p.run('sent[2][0]'),'routine_blanks_save');assert.equal(p.run('sent[2][1].fields'),null);assert.equal(p.run('sent[2][1].routine.prompt'),'Keep {{this}}');
  p.nodes['routine-new'].open=true;p.nodes['routine-new'].ontoggle();await tick();form=p.walk(p.nodes['routine-new']).find(n=>n.tag==='form');area=p.walk(form).find(n=>n.tag==='textarea');ed=p.walk(form).find(n=>n.classList&&n.classList.contains('pb-editor'));
  assert(ed.hidden,'no blanks, nothing to see');type(area,'Do {{goal}} on {{pc}}');assert(!ed.hidden);assert(on().checked);const rows=()=>p.walk(ed).filter(n=>n.tag==='fieldset');assert.equal(rows().length,2);
  const [goal,pc]=rows();label(goal,'Kind').value='list';label(goal,'Kind').onchange();label(goal,'What to pick from').value='tests\ndocs\ntests';label(goal,'What to pick from').onchange();p.walk(goal).filter(n=>n.tag==='select')[1].value='docs';label(pc,'Kind').value='computer';label(pc,'Kind').onchange();await tick();
  type(area,'Do {{goal}} on {{pc}} by {{day}}');assert.equal(rows()[0],goal);assert.equal(rows().length,3);
  same(p.walk(pc).filter(n=>n.tag==='select')[1].children.map(o=>o.textContent),['Pick a computer','laptop'],'a key without a computer is not one');
  const when=label(form,'When');when.value='every';when.dispatchEvent({type:'change'});assert.match(flat(ed),/nobody is there to ask/);assert.match(flat(goal),/Runs with/);when.value='';when.dispatchEvent({type:'change'});when.onchange&&when.onchange();
  await form.onsubmit({preventDefault(){}});await tick();same(p.run('sent[3][1].fields'),[{name:'goal',kind:'list',choices:['tests','docs'],default:'docs'},{name:'pc',kind:'computer'},{name:'day',kind:'text'}]);
  p.nodes['routine-new'].open=true;p.nodes['routine-new'].ontoggle();await tick();form=p.walk(p.nodes['routine-new']).find(n=>n.tag==='form');type(p.walk(form).find(n=>n.tag==='textarea'),'Plain');await form.onsubmit({preventDefault(){}});await tick();assert.equal(p.run('sent[4][0]'),'routine_save','a text without blanks is saved as before');

  // Task templates: none yet, the Add box is as it was; then one that fills it, asks for its blanks and leaves your own words alone.
  p.run(`currentView='board';sent=[];last={}`);p.run('boardAdd()');await tick();const add=()=>p.nodes['board-add-dialog'],tt=()=>p.walk(add()).find(n=>n.classList&&n.classList.contains('tt-add'));assert(tt().hidden);
  const title=()=>label(add(),'Title'),detail=()=>label(add(),'Detail');title().value='By hand';await press(add(),'Add');assert.equal(p.run('sent[0][0]'),'board_task_add');assert(p.run('toasts').includes('Added: the leader breaks it into tasks.'));
  p.run(`templates=[{id:'tt1',name:'Bug',title:'Fix {{what}}',detail:'In {{project}}: {{what}}',how:'task',size:'small',priority:1,criteria:[{id:'c1',kind:'manual',text:'{{what}} is tested'}],agent:'e1',agent_label:'claude on laptop',agent_gone:false,project:'p1',project_name:'Jobsite',fields:[{name:'what',kind:'text'},{name:'project',kind:'project'}]},
     {id:'tt2',name:'Raw',title:'Keep {{this}}',detail:'',how:'item',size:'small',priority:2,criteria:[],agent:'',project:'',fields:null}]`);
  p.run('boardAdd()');await tick();assert(!tt().hidden);const pick=()=>label(add(),'Start from a template');same(pick().children.map(o=>o.textContent),['No template','Raw','Bug (Jobsite)']);
  pick().value='tt1';pick().onchange();await tick();assert.equal(title().value,'Fix {{what}}');assert.match(detail().value,/^In Jobsite \(p1\): /,'its own project fills the project blank');assert.match(flat(tt()),/One ready task, small\. It first goes to claude on laptop\. What done means: \{\{what\}\} is tested\./);
  assert(p.walk(add()).find(n=>n.tag==='label'&&/Request deployment/.test(flat(n))).hidden,'one ready task cannot ask for a deploy');
  await press(add(),'Add');assert.equal(p.run('sent.length'),1,'an open blank is asked for first');assert(p.run('toasts').some(t=>/Fill in what first/.test(t)));
  type(blank(add(),'what'),'login');assert.equal(title().value,'Fix login');type(title(),'My words');type(blank(add(),'what'),'signup');assert.equal(title().value,'My words');assert.match(detail().value,/signup/);
  await press(add(),"Use the template's words");assert.equal(title().value,'Fix signup');await press(add(),'Add');same(p.run('sent[1]'),['task_template_use',{id:'tt1',values:{what:'signup',project:'p1'},title:'Fix signup',detail:'In Jobsite (p1): signup',add:{project_id:'p1',priority:1,depends:[]}}]);assert(p.run('toasts').includes('Added as one ready task.'));
  p.run('boardAdd()');await tick();pick().value='tt1';pick().onchange();await tick();pick().value='tt2';pick().onchange();await tick();assert.equal(title().value,'Keep {{this}}','ordinary brackets stay');assert.equal(detail().value,'');pick().value='';pick().onchange();assert.equal(title().value,'');p.run(`shut($('board-add-dialog'))`);

  // The list: use, delete with Undo, a new one; and Save as template from a task.
  await p.run('ttOpen()');await tick();d=p.nodes['task-templates'];assert.match(flat(d),/Bug\s+Jobsite/);assert.match(flat(d),/asks for what, project/);
  p.button(d,'Use').onclick({preventDefault(){}});await tick();assert.equal(pick().value,'tt1');p.run(`shut($('board-add-dialog'))`);
  await p.run('ttOpen()');await tick();await press(d,'Delete');same(p.run('undone'),[['Deleted Bug','u1']]);
  await p.run(`boardOpen('t1')`);await tick();const acts=p.nodes['board-task-actions'];await press(acts,'Save as template');assert.match(flat(d),/New task template/);assert.equal(label(d,'Name').value,'Fix the login');assert.equal(label(d,'For').value,'p1');assert.equal(label(d,'How it is done').value,'big');assert.equal(label(d,'What done means').value,'It logs in');
  type(label(d,'Title of the task'),'Fix {{what}}');assert.equal(p.walk(d).filter(n=>n.tag==='fieldset').length,1);await press(d,'Add template');same(p.run('sent[sent.length-1]'),['task_template_save',{name:'Fix the login',title:'Fix {{what}}',detail:'In app.py',project_id:'p1',how:'task',size:'big',priority:1,criteria:[{text:'It logs in',kind:'manual'}],agent:'',fields:[{name:'what',kind:'text'}]}]);
  await p.run('ttEdit(null)');await tick();type(label(d,'What done means'),'text: {{file}} | {{word}} | it says so\ncheck: {{suite}} | it passes');same(p.walk(d).filter(n=>n.tag==='legend').map(n=>n.textContent),['file','word','suite'],'what is checked holds blanks too');
  p.run('templates=[]');await p.run('ttOpen()');await tick();assert.match(flat(d),/No task templates yet/);
  const jump=p.run('jumpToExtras.flatMap(f=>f()).map(x=>x.label)');assert(jump.includes('Task templates'));
  console.log('ok');
})().catch(e=>{console.error(e);process.exit(1)});
