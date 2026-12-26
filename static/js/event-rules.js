/* "When this happens, do that" (hub 1.233.0, hubstore/event_rules.py, docs/event-rules.md): a project's event rules, in its Settings tab, and the
   hub's settings for them in Settings, Projects. Each rule is one plain sentence with an on/off switch, Edit, Try it (shows what it would do,
   starts nothing), Delete with Undo and its last 10 runs. A person's own page draws the same list for the projects they maintain
   (static/js/me-event-rules.js), so eventRulesDraw takes what differs in `io`: call(name,args) (save, switch, delete, try), again() to read the
   list again, wait(button,fn), say(text), undone(text,answer), edit, past (whether it may be tried over the past, static/js/rule-tries.js). Text from events, tasks and agents is only ever set as text. Every
   top-level name starts with eventRule, EVENT_RULE or renderEventRules. */
const EVENT_RULE_STATES={done:['done','success'],failed:['failed','danger'],running:['running','info'],unknown:['not known','warn'],skipped:['held back','neutral'],ignored:['made by a rule','neutral']};
const EVENT_RULE_PRIORITY=[['2','Normal'],['1','First'],['3','Later']];
function eventRuleNode(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n}
function eventRuleField(text,control){const l=eventRuleNode('label',text);l.append(control);return l}
function eventRuleSelect(pairs,value){const s=eventRuleNode('select');for(const [v,t] of pairs){const o=eventRuleNode('option',t);o.value=v;s.append(o)}s.value=value;return s}
function eventRuleInput(value,max,type){const i=eventRuleNode('input');i.type=type||'text';if(max)i.maxLength=max;i.value=value===undefined||value===null?'':String(value);i.autocomplete='off';return i}
function eventRuleArea(value,max,rows,placeholder){const a=eventRuleNode('textarea');a.maxLength=max;a.rows=rows;a.value=value||'';if(placeholder)a.placeholder=placeholder;return a}
function eventRuleButton(text,cls,io,fn){const b=eventRuleNode('button',text,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=io.wait(b,fn);return b}
function eventRulePill(state){const [t,k]=EVENT_RULE_STATES[state]||[state,'neutral'];return eventRuleNode('span',t,'pill pill-'+k)}
function eventRulePlaces(list){return list.map(p=>'{'+p+'}').join(list.length>2?', ':' and ')}
/* The form for one rule: r is the rule, or null for a new one. done() closes it. */
function eventRuleForm(r,got,io,done){
  const ch=got.choices,lim=ch.limits,form=eventRuleNode('form',undefined,'event-rule-form');
  const when=eventRuleSelect(ch.when.map(w=>[w.id,w.name]),r?r.when:ch.when[0].id);
  const open=ch.then.filter(t=>(!t.refused||t.id==='alert'||(r&&r.then===t.id))&&(t.id!=='person'||window.selfRuns)),then=eventRuleSelect(open.map(t=>[t.id,t.name]),r?r.then:open[0].id);
  const paths=eventRuleArea((r&&r.paths||[]).join('\n'),4000,2,'One per line, like src/* or *.md');paths.spellcheck=false;
  const routines=ch.routines.map(x=>[x.id,x.name+(x.on?'':' (off)')]);
  const watch=eventRuleSelect([['','Any routine with a recipe for this project']].concat(routines),r?r.watch:'');
  const days=eventRuleInput(r?r.days:lim.days[2],0,'number');days.min=lim.days[0];days.max=lim.days[1];
  const title=eventRuleInput(r&&r.then==='board'?r.title:'',lim.title),what=eventRuleInput(r&&r.then==='person'?r.title:'',lim.title),text=eventRuleArea(r?r.text:'',lim.text,4),priority=eventRuleSelect(EVENT_RULE_PRIORITY,String(r?r.priority:2));
  const routine=eventRuleSelect(routines,r&&r.routine||(routines[0]||[''])[0]);
  const cool=eventRuleInput(r?r.cooldown:lim.cooldown[2],0,'number'),cap=eventRuleInput(r?r.max_day:lim.max_day[2],0,'number');
  cool.min=lim.cooldown[0];cool.max=lim.cooldown[1];cap.min=lim.max_day[0];cap.max=lim.max_day[1];
  const hint=eventRuleNode('p','','muted small-note'),warn=eventRuleNode('p','','muted small-note');
  const flows=(ch.flows||[]).map(x=>[x.id,x.name+(x.on?'':' (its routine is off)')]),flow=eventRuleSelect(flows,r&&r.flow||(flows[0]||[''])[0]);   // hub 1.242.0
  const who=ch.then.some(t=>t.id==='person')&&window.selfRuns?window.selfRuns.person(r&&r.person||{},ch.people,got.mode==='multi'):null;   // hub 1.276.0: who gets the task (static/js/self-runs.js)
  const f={flow:eventRuleField('Which flow to start',flow),paths:eventRuleField('Files (one pattern per line)',paths),watch:eventRuleField('Which routine',watch),days:eventRuleField('Days without a save',days),
    title:eventRuleField('Title of the item',title),what:eventRuleField('What is there to do',what),text:eventRuleField('What to say',text),priority:eventRuleField('Priority',priority),routine:eventRuleField('Which routine to run',routine)};
  const sync=()=>{
    const w=ch.when.find(x=>x.id===when.value),t=ch.then.find(x=>x.id===then.value);
    f.paths.hidden=when.value!=='saved';f.watch.hidden=when.value!=='routine_failed';f.days.hidden=when.value!=='quiet';
    f.priority.hidden=then.value!=='board';f.title.hidden=then.value!=='board';f.what.hidden=then.value!=='person';if(who)who.nodes[0].hidden=then.value!=='person';f.text.hidden=then.value==='routine'||then.value==='flow';f.routine.hidden=then.value!=='routine';f.flow.hidden=then.value!=='flow';
    paths.required=!f.paths.hidden;text.required=!f.text.hidden&&then.value!=='person';   // 1.258.1: the browser says it at the empty field and goes there
    title.placeholder=what.placeholder=w.title;text.maxLength=then.value==='alert'?lim.alert:lim.text;
    text.placeholder=then.value==='alert'?'A short line for your phone or chat':then.value==='person'?'More for the person (optional)':'What should be done about it?';
    hint.textContent=then.value==='flow'?(flows.length?'It starts one run of the flow, with its own approvals and step limit. What a flow made never starts it. If its last run is still going, or it reached its limit in 24 hours, this time is left out.':'This project has no flow yet: Connect devices, Routines and saved prompts, a recipe\'s Flow.'):
      then.value==='routine'?(routines.length?'The routine runs as it is; nothing about the event is added to it. If it is still running, this time is left out.':'There is no routine to run yet: Connect devices, Routines and saved prompts.'):
      then.value==='person'?'It is an ordinary task for a person: they are told, reminded, and tick it off. What happened is added under your text. No other rule starts on a task a rule gave.':
      then.value==='alert'?`You can write ${eventRulePlaces(w.alert_places)} in it.`:
      `You can write ${eventRulePlaces(w.places)} in the text`+(w.places.join()===w.title_places.join()?'.':`, and ${eventRulePlaces(w.title_places)} in the title.`)+' What happened is added under your text as a quote, marked as output, so no agent takes it for an instruction. The board starts the item like any other: that can use paid agents.';
    warn.textContent=t&&t.refused||'';warn.hidden=!warn.textContent;
  };
  when.onchange=then.onchange=sync;
  const more=eventRuleNode('details'),pair=eventRuleNode('div',undefined,'field-pair');
  pair.append(eventRuleField('Minutes between two runs',cool),eventRuleField('Most runs in 24 hours',cap));
  more.append(eventRuleNode('summary','Limits'),pair,eventRuleNode('p','Always on, with two more: once for each thing that happens, and never on something a rule made. A rule that fails three times in a row turns itself off.','muted small-note'));
  const past=eventRuleNode('div'),save=eventRuleNode('button',r?'Save rule':'Add rule','primary sm'),cancel=eventRuleNode('button','Cancel','sm'),acts=eventRuleNode('div',undefined,'actions start');
  save.type='submit';cancel.type='button';cancel.onclick=()=>done();acts.append(save,cancel);
  form.append(eventRuleField('When',when),f.paths,f.watch,f.days,eventRuleField('Then',then),...(who?[...who.nodes,f.what]:[]),f.title,f.text,f.priority,f.routine,f.flow,hint,warn,more,acts,past);
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return submit()};
  const settings=()=>{
    const a={when:when.value,then:then.value,cooldown:Number(cool.value),max_day:Number(cap.value),enabled:r?r.enabled:true};
    if(r)a.id=r.id;
    if(a.when==='saved')a.paths=paths.value.split('\n').map(x=>x.trim()).filter(Boolean);
    if(a.when==='routine_failed')a.watch=watch.value;
    if(a.when==='quiet')a.days=Number(days.value);
    if(a.then==='board'){a.title=title.value.trim();a.priority=Number(priority.value)}
    if(a.then==='person'){a.title=what.value.trim();a.person=who.get()}
    if(a.then==='routine')a.routine=routine.value;else if(a.then==='flow')a.flow=flow.value;else a.text=text.value;
    return a;
  };
  if(typeof ruleTryControls==='function'&&io.past)acts.append(ruleTryControls(io,()=>{if(paths.required&&!paths.value.trim()&&paths.reportValidity){paths.reportValidity();return null}const {enabled,...a}=settings();return a},past));   // hub 1.242.0 (static/js/rule-tries.js)
  const submit=io.wait(save,async()=>{
    const a=settings();
    const saved=await io.call('save',a);
    done();io.say((saved.enabled?'Saved. ':'Saved, and off. ')+saved.sentence+'.');await io.again();
  });
  sync();return form;
}
function eventRuleRun(x,io){
  const p=eventRuleNode('p',undefined,'small-note event-rule-run');
  p.append(eventRulePill(x.state),' ',io.time(x.at),' · '+x.what+(x.detail?'. '+x.detail:''));return p;
}
/* What Try it answers: words first, then the exact item or alert. */
function eventRuleTried(t){
  const box=eventRuleNode('div',undefined,'note event-rule-try');box.setAttribute('role','status');
  const what=t.shows==='board'?'add this item to the board':t.shows==='alert'?'send this alert':t.shows==='person'?'give a person this task':t.shows==='flow'?`start the flow of "${t.title}"`:`run the routine "${t.title}"`;
  box.append(eventRuleNode('strong',t.would_run?`It would ${what}`:'It would not run now'),
    eventRuleNode('p',(t.example?'With a made-up example, since nothing like it has happened lately':'With the latest one: '+t.event)+'. '+(t.would_run?'':t.why+'. '+(t.shows==='routine'||t.shows==='flow'?'':`Otherwise it would ${what}. `))+'Nothing was started or sent.','muted small-note'));
  if(t.shows!=='routine'&&t.shows!=='flow')box.append(eventRuleNode('pre',t.title+'\n\n'+t.text));
  return box;
}
function eventRuleRow(r,got,io){
  const row=eventRuleNode('div',undefined,'token-row event-rule'),info=eventRuleNode('span',undefined,'row-info'),acts=eventRuleNode('span',undefined,'row-actions');
  row.dataset.rule=r.id;
  info.append(eventRuleNode('strong',r.sentence));
  const held=(r.held_today.skipped||0),own=(r.held_today.ignored||0);
  info.append(eventRuleNode('small',[r.enabled?'':'Off',r.ran_today?`ran ${r.ran_today===1?'once':r.ran_today+' times'} in 24 hours`:r.runs.length?'':'not run yet',held?`${held} held back`:'',own?`${own} left alone, made by a rule`:'',
    `at most ${r.max_day} in 24 hours, ${r.cooldown} minutes apart`,r.by?'by '+r.by:''].filter(Boolean).join(' · '),'muted'));
  if(r.off_why)info.append(eventRuleNode('p',r.off_why+'.','event-rule-off small-note'));
  if(held&&r.last_held)info.append(eventRuleNode('small','Last held back: '+r.last_held.detail+'.','muted'));
  if(r.runs.length){
    const d=eventRuleNode('details');d.append(eventRuleNode('summary',r.runs.length===1?'Last run':`Last ${r.runs.length} runs`),...r.runs.map(x=>eventRuleRun(x,io)));info.append(d);
  }
  const tried=eventRuleNode('div');info.append(tried);
  acts.append(eventRuleButton('Try it','',io,async()=>{tried.replaceChildren(eventRuleTried(await io.call('try',{id:r.id})))}));
  if(typeof ruleTryControls==='function'&&io.past)acts.append(eventRuleButton('Why','',io,async()=>{tried.replaceChildren(ruleTryWhy(await io.call('why',{id:r.id}),io))}),ruleTryControls(io,()=>({id:r.id}),tried));   // hub 1.242.0
  if(io.edit){
    const on=eventRuleNode('input');on.type='checkbox';on.checked=r.enabled;on.setAttribute('aria-label','On: '+r.sentence);
    on.onchange=io.wait(on,async()=>{
      try{await io.call('switch',{id:r.id,on:on.checked})}catch(e){on.checked=r.enabled;throw e}
      io.say(on.checked?'On. It looks at what happens from now on.':'Off.');await io.again();
    });
    const onl=eventRuleNode('label',undefined,'inline');onl.append(on,' On');
    const edit=eventRuleNode('button','Edit','sm');edit.type='button';
    edit.onclick=()=>{row.classList.add('event-rule-editing');row.replaceChildren(eventRuleForm(r,got,io,()=>{row.classList.remove('event-rule-editing');row.replaceWith(eventRuleRow(r,got,io))}))};
    acts.prepend(onl);
    acts.append(edit,eventRuleButton('Delete','danger-ghost',io,async()=>{const d=await io.call('delete',{id:r.id,undo:true});io.undone('Deleted the rule. What it added or sent stays.',d);await io.again()}));
  }
  row.append(info,acts);return row;
}
/* Draw the rules of one project into box. A rule being edited, and a new one being written, keep their form when the list is read again. */
function eventRulesDraw(box,got,io){
  const same=box.dataset.project===got.project,list=eventRuleNode('div',undefined,'rows event-rule-list'),keep=new Map(),opened=new Set();
  if(same)for(const n of box.querySelectorAll('[data-rule]')){if(n.classList.contains('event-rule-editing'))keep.set(n.dataset.rule,n);else if(n.querySelector('details[open]'))opened.add(n.dataset.rule)}
  const adding=same?box.querySelector('.event-rule-new'):null;
  box.dataset.project=got.project;
  const top=eventRuleNode('p',got.on?(got.rules.length?'':'No rules yet: nothing happens by itself here.'):'Rules are off for the whole hub (Settings, Projects): nothing here runs.',got.on?'muted small-note':'event-rule-off small-note');top.hidden=!top.textContent;
  list.append(...got.rules.map(r=>keep.get(r.id)||eventRuleRow(r,got,io)));
  for(const n of list.children)if(n.dataset&&opened.has(n.dataset.rule)){const d=n.querySelector('details');if(d)d.open=true}
  const parts=[top,list];
  if(io.edit){
    let add=adding&&adding.open?adding:null;
    if(!add){
      add=eventRuleNode('details',undefined,'event-rule-new');add.append(eventRuleNode('summary','New rule'));
      add.ontoggle=()=>{if(add.open&&!add.querySelector('form'))add.append(eventRuleForm(null,got,io,()=>{add.open=false;add.querySelector('form')?.remove()}))};
    }
    if(got.rules.length<got.choices.limits.rules)parts.push(add);else parts.push(eventRuleNode('p',`A project has up to ${got.choices.limits.rules} rules: delete one to add another.`,'muted small-note'));
  }
  box.replaceChildren(...parts);
}
async function renderEventRules(){
  const box=$('event-rules'),panel=$('event-rules-panel');
  if(!box||!current)return;
  const project=current.id,w=typeof portalWho==='function'?await portalWho():null;
  const g=typeof portalMay==='function'&&!portalMay('event_rules_get',w)?null:await api('event_rules_get',{project_id:project}).catch(()=>null);   // an older hub has none
  if(!current||current.id!==project)return;
  if(panel)panel.hidden=!g;
  if(!g){box.replaceChildren();delete box.dataset.project;return}
  const names={save:'event_rule_save',switch:'event_rule_switch',delete:'event_rule_delete',try:'event_rule_try',history:'event_rule_history',why:'event_rule_decisions'};
  eventRulesDraw(box,g,{edit:typeof portalMay!=='function'||portalMay('event_rule_save',w),past:typeof portalMay!=='function'||portalMay('event_rule_history',w),call:(op,a)=>api(names[op],{project_id:project,...a}),again:()=>current&&current.id===project?renderEventRules():undefined,
    wait:busyHandler,say:t=>notice(t),time:t=>timeEl(t),undone:(t,d)=>undoOffer(t,d,()=>renderEventRules())});
}
/* Settings, Projects: rules on or off for the whole hub, whose rules may start work, and which projects have some. */
async function eventRulesHubLoad(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('event-rules-hub-panel');if(!slot)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  const g=typeof portalMay==='function'&&!portalMay('event_rules_hub_get',w)?null:await api('event_rules_hub_get').catch(()=>null);
  if(!g){slot.replaceChildren();return}
  const box=eventRuleNode('article',undefined,'panel'),edit=typeof portalMay!=='function'||portalMay('event_rules_hub_set',w);box.id='event-rules-hub-panel';
  box.append(eventRuleNode('h3','When this happens, do that'),eventRuleNode('p','A project can have rules such as "when a deploy fails, add an item to the board". They are made in the project\'s own Settings tab; no agent or key can make one. A hub starts with none.','muted small-note'));
  const on=eventRuleNode('input');on.type='checkbox';on.checked=g.on;on.disabled=!edit;on.id='event-rules-hub-on';
  on.onchange=busyHandler(on,async()=>{
    try{await api('event_rules_hub_set',{on:on.checked})}catch(e){on.checked=g.on;throw e}
    notice(on.checked?'Rules are on. They look at what happens from now on.':'Rules are off everywhere. They are kept, and nothing runs.');await eventRulesHubLoad();
  });
  const l=eventRuleNode('label',undefined,'inline');l.append(on,' Rules may run on this hub');box.append(l);
  if(g.mode==='multi'){
    const work=eventRuleSelect([['maintainers','Owners and the project\'s maintainers'],['owners','Only owners']],g.work);work.disabled=!edit;work.id='event-rules-hub-work';
    work.onchange=busyHandler(work,async()=>{try{await api('event_rules_hub_set',{work:work.value})}catch(e){work.value=g.work;throw e}notice('Saved.');await eventRulesHubLoad()});
    box.append(eventRuleField('Whose rules may start work (add to the board, run a routine)',work),eventRuleNode('p','Maintainers make rules on their own page. With "Only owners" theirs can still send alerts.','muted small-note'));
  }
  if(g.projects.length){
    const rows=eventRuleNode('div',undefined,'rows');
    for(const p of g.projects){
      const row=eventRuleNode('div',undefined,'token-row'),info=eventRuleNode('span',undefined,'row-info'),acts=eventRuleNode('span',undefined,'row-actions'),go=eventRuleNode('button','Open','sm');
      go.type='button';go.setAttribute('aria-label','Open '+p.name);go.onclick=run(async()=>{await openProject(p.id);showPane('settings')});
      info.append(eventRuleNode('strong',p.name),eventRuleNode('small',`${p.rules} rule${p.rules===1?'':'s'}, ${p.on} on`,'muted'));acts.append(go);row.append(info,acts);rows.append(row);
    }
    box.append(rows);
  }
  slot.replaceChildren(box);
}
