/* Runs by itself (hub 1.276.0; hubstore/self_runs.py, hubweb/self_ops.py, docs/runs-by-itself.md): everything that starts without anybody pressing something, on one page:
   flows, routines, rules, addresses from outside, scheduled tests, dependency checks, the README refresh, work from Git and repeating board work, each with
   on or off, what starts it, its last run, the next one, Run now and Open. In a project it is under Tools (project-tools.js), with what may run (wlControl, board.js) below
   it; for the whole hub in Settings, Tasks and board. Every switch and button calls that part's own operation, and New opens the form each part has.
   Also here: the fields that say who does a person's step, for a flow (board.js recipeFlowOpen) and for a rule (event-rules.js). One name goes out: selfRuns. */
(()=>{
const SELF_STATES={ok:['ended well','success'],bad:['failed','danger'],going:['running','info'],next:['waiting','neutral'],held:['did not run','warn']};
const SELF_RUNS={flow:'Run now',test:'Run now',tester:'Run now',routine:'Run now',deps:'Check now',readme:'Refresh now',git:'Look now',job:'Run now'};
const SELF_MADE={flow:'New flow',routine:'New routine',rule:'New rule',address:'New address'};
const selfMay=(op,w)=>typeof portalMay!=='function'||portalMay(op,w);
const selfClock=()=>({tz:(()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(e){return ''}})(),utc_offset:-new Date().getTimezoneOffset()});
function selfButton(text,cls,fn,label){const b=el('button',text,('sm '+(cls||'')).trim());b.type='button';if(label)b.setAttribute('aria-label',label);b.onclick=busyHandler(b,fn);return b}
function selfLabel(text,input){const l=el('label',text);l.append(input);return l}
function selfOptions(pairs,value){const s=el('select');for(const [v,t] of pairs){const o=el('option',t);o.value=v;s.append(o)}s.value=value;return s}

/* ---- who does a person's step ---- */
/* {nodes, get}: v holds who, who_name, days and otherwise. people: [{id, name}]; ends: also ask what happens when they are late or can't. */
function selfPerson(v,people,multi,ends,change){
  const list=[['',multi?'The hub account':'You'],...(people||[]).map(p=>[p.id,p.name]),['name','Somebody without an account']];
  if(v.who&&!list.some(x=>x[0]===v.who))list.push([v.who,'Somebody who is not in this project now']);
  const who=selfOptions(list,v.who||''),name=el('input'),days=el('input'),nameL=selfLabel('Their name',name);
  name.type='text';name.maxLength=80;name.value=v.who_name||'';days.type='number';days.min=0;days.max=365;days.step=1;days.value=v.days===undefined||v.days===null?3:v.days;
  const other=selfOptions([['stop','Stop the flow and tell me'],['go','Go on without them']],v.otherwise||'stop'),pair=el('div',undefined,'field-pair');
  const sync=()=>{nameL.hidden=who.value!=='name';name.required=!nameL.hidden};
  const get=()=>({who:who.value,who_name:who.value==='name'?name.value.trim():'',days:days.value===''?3:Number(days.value),...(ends?{otherwise:other.value}:{}),tz:v.tz||selfClock().tz,utc_offset:v.utc_offset??selfClock().utc_offset});
  for(const i of [who,name,days,other])i.onchange=()=>{sync();if(change)change(get())};
  pair.append(selfLabel('Who does it',who),nameL,selfLabel('Days to do it (0 for no date)',days));if(ends)pair.append(selfLabel('Late, or they can\'t',other));
  sync();return {nodes:[pair],get};
}

/* ---- one row ---- */
async function selfPlace(r){   // where a part is set, when it has no form that opens here
  const goProject=async(panel,open)=>{
    const d=$('ptool-dialog');if(d&&d.open)shut(d);
    if(!current||current.id!==r.project)await openProject(r.project);
    showPane('settings');const n=$(panel);if(!n)return;
    for(let i=0;i<20&&n.hidden;i++)await new Promise(f=>setTimeout(f,150));   // its list is on the way
    if(n.hidden)return;
    if(typeof revealIn==='function')revealIn(n);n.scrollIntoView({block:'start'});if(open)open(n);
  };
  if(r.kind==='address')return goProject('outside-panel',r.fresh?n=>{const d=n.querySelector('.outside-new');if(d){d.open=true;d.scrollIntoView({block:'center'})}}:null);
  if(r.kind==='rule')return goProject('event-rules-panel');
  if(r.kind==='deps')return goProject('deps-panel');
  if(r.kind==='readme')return goProject('readme-refresh-panel');
  if(r.kind==='git')return goProject('git-link-panel',()=>{const n=$('git-work');if(n&&!n.hidden)n.scrollIntoView({block:'start'})});   // a part of the Git link's panel
  if(r.kind==='job'&&typeof openHubSettings==='function'){const d=$('ptool-dialog');if(d&&d.open)shut(d);return openHubSettings('plugins')}
  if(r.kind==='test'){if(!current||current.id!==r.project)await openProject(r.project);return ptOpen('tests')}
  if(r.kind==='tester'){if(!current||current.id!==r.project)await openProject(r.project);return ptOpen('tester')}   // hub 1.322.0 (static/js/app-tester.js)
}
function selfRuleIo(pid,done){   // the rule form's own calls, for a project that need not be the one on the page
  const names={save:'event_rule_save',switch:'event_rule_switch',delete:'event_rule_delete',try:'event_rule_try',history:'event_rule_history',why:'event_rule_decisions'};
  return {edit:true,past:selfMay('event_rule_history'),call:(op,a)=>api(names[op],{project_id:pid,...a}),again:done,wait:busyHandler,say:t=>notice(t),time:t=>timeEl(t),undone:(t,d)=>undoOffer(t,d,done)};
}
/* The form of a flow, a routine or a rule. host gets a routine's or rule's form; again reads the list anew; false: this kind is set elsewhere. */
async function selfForm(r,host,again){
  if(r.kind==='flow'){
    await recipeFlowOpen({id:r.id,name:r.name});const d=$('worklog-dialog');
    if(d)d.addEventListener('close',()=>again().catch(()=>{}),{once:true});return true;
  }
  if(r.kind==='routine'){
    const full=(await api('routines_list')).routines.find(x=>x.id===r.id);if(!full)throw Error('That routine was deleted. Look again.');
    host.replaceChildren(routineForm(full,()=>again()));return true;
  }
  if(r.kind==='rule'&&selfMay('event_rule_save')){
    const got=await api('event_rules_get',{project_id:r.project}),full=got.rules.find(x=>x.id===r.id);if(!full)throw Error('That rule was deleted. Look again.');
    host.replaceChildren(eventRuleForm(full,got,selfRuleIo(r.project,again),()=>again()));return true;
  }
  return false;
}
function selfLine(...parts){const s=el('small',undefined,'muted self-line');s.append(...parts);return s}
function selfRow(r,g,again,hub){
  const box=el('div',undefined,'token-row self-run'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),head=el('span',undefined,'row-title');
  box.dataset.self=r.kind+':'+r.id;head.append(el('strong',r.name));if(r.name.toLowerCase()!==String(g.kinds[r.kind]).toLowerCase())head.append(' ',pill(g.kinds[r.kind],'neutral'));if(hub&&r.project_name)head.append(' ',el('small',r.project_name,'muted'));
  info.append(head,selfLine(r.starts+'.',...(r.next?[' Next: ',timeEl(r.next),'.']:r.on&&r.next_says?[' Next: '+r.next_says.toLowerCase()+'.']:[])));
  const [word,tone]=SELF_STATES[r.last.state]||[];
  info.append(r.last.at?selfLine('Last: ',timeEl(r.last.at),' ',pill(word,tone),r.last.detail?' '+r.last.detail:''):selfLine('It has not run yet.'));
  if(r.held)info.append(el('small','It would not run now: '+r.held+'.','warn-text self-line'));
  if(!r.on&&r.off_why)info.append(el('small',r.off_why+'.','warn-text self-line'));
  if(r.by_hand)acts.append(el('small','By hand','muted'));
  else{
    const l=el('label',undefined,'inline'),i=el('input');i.type='checkbox';i.checked=r.on;i.disabled=!r.switch;i.setAttribute('aria-label','On: '+r.name);l.append(i,' On');
    if(r.switch)i.onchange=busyHandler(i,async()=>{
      try{await api(r.switch.op,r.switch.args)}catch(e){i.checked=r.on;throw e}
      notice(r.name+(r.on?' is off.':' is on.'));await again(r);
    });
    acts.append(l);
  }
  if(r.run&&SELF_RUNS[r.kind])acts.append(selfButton(SELF_RUNS[r.kind],'',async()=>{await api(r.run.op,r.run.args);notice(r.name+': started.');await again(r)},SELF_RUNS[r.kind]+': '+r.name));
  acts.append(selfButton('Open','ghost',async()=>{
    box.classList.add('self-editing');const was=[...box.children];
    try{if(await selfForm(r,box,()=>again(r,true))){if(r.kind==='flow')box.classList.remove('self-editing');return}}catch(e){box.classList.remove('self-editing');box.replaceChildren(...was);throw e}
    box.classList.remove('self-editing');await selfPlace(r);
  },'Open '+r.name));
  if(r.drop)acts.append(selfButton('Delete','danger-ghost',async()=>{
    if(!await askYesNo({title:'Delete the flow '+r.name+'?',text:'A run that is under way stops, and a person it waits for is not asked any more. Work already on the board stays there.',yes:'Delete the flow',danger:true}))return;
    const d=await api(r.drop.op,r.drop.args);undoOffer('Deleted '+r.name+'.',d,()=>again());await again();
  },'Delete '+r.name));
  box.append(info,acts);return box;
}

/* ---- New ---- */
function selfNewFlow(pid,got,host,again){
  const f=el('form',undefined,'self-new-form'),name=el('input'),first=el('input'),how=selfOptions([['task','An agent'],['person','A person']],'task'),more=el('div');let who=null;
  for(const [i,n,p] of [[name,80,'Launch a new version'],[first,200,'Write the announcement']]){i.type='text';i.maxLength=n;i.required=true;i.placeholder=p}
  const sync=()=>{who=how.value==='person'?selfPerson({},got.choices?.people||[],got.mode==='multi',true):null;more.replaceChildren(...(who?who.nodes:[]))};how.onchange=sync;sync();
  const go=el('button','Make the flow','primary sm'),no=selfButton('Cancel','',async()=>again()),acts=el('div',undefined,'actions start');acts.append(go,no);
  f.append(selfLabel('Name of the flow',name),selfLabel('First step: what is done',first),selfLabel('Who does the first step',how),more,el('p','Next you add the other steps. It runs when you press Run now, until you say when it starts by itself.','muted small-note'),acts);
  f.onsubmit=busyHandler(go,async()=>{
    const g=await api('flow_new',{project_id:pid,name:name.value.trim(),steps:[{id:'step-1',kind:how.value,title:first.value.trim(),detail:'',...(who?who.get():{})}]});
    notice('The flow is made. Add the steps that come after the first one.');await again();await selfForm({kind:'flow',id:g.routine,name:g.name},host,again);
  });
  host.replaceChildren(f);name.focus();
}
async function selfMake(kind,pid,host,again){
  if(kind==='address')return selfPlace({kind,project:pid,fresh:true});
  if(kind==='routine'){host.replaceChildren(el('p','Pick a recipe so that the routine belongs to this project. Without one it is a routine of the whole hub.','muted small-note'),routineForm(null,()=>again(),pid));return}
  const got=await api('event_rules_get',{project_id:pid});
  if(kind==='flow')return selfNewFlow(pid,got,host,again);
  if(got.rules.length>=got.choices.limits.rules)throw Error(`A project has up to ${got.choices.limits.rules} rules: delete one to add another.`);
  host.replaceChildren(eventRuleForm(null,got,selfRuleIo(pid,again),()=>again()));
}
function selfFresh(g,again){
  const box=el('details',undefined,'self-new'),bar=el('div',undefined,'actions start'),host=el('div');let pick=null;
  box.append(el('summary','New'));
  if(!g.project){
    pick=el('select');box.append(selfLabel('Project',pick));
    box.ontoggle=()=>{if(box.open&&!pick.options.length)api('list_projects').then(ps=>{for(const p of ps){const o=el('option',p.name);o.value=p.id;pick.append(o)}}).catch(e=>notice(e.message,true))};
    pick.onchange=()=>host.replaceChildren();
  }
  for(const k of g.new)bar.append(selfButton(SELF_MADE[k],'',async()=>{const pid=g.project||pick.value;if(!pid)throw Error('Make a project first.');await selfMake(k,pid,host,()=>{host.replaceChildren();return again()})}));
  box.append(bar,host);return box;
}

/* ---- the list ---- */
const selfSeqs=new WeakMap();
/* at: the row that was pressed, which gets the keyboard back. */
async function selfDraw(out,pid,at){
  const seq=(selfSeqs.get(out)||0)+1;selfSeqs.set(out,seq);
  const g=await api('self_runs',pid?{project_id:pid}:{});
  if(selfSeqs.get(out)!==seq)return;   // a later look is on its way
  const again=(r,back)=>{if(back)for(const n of editing())if(n.dataset.self===r.kind+':'+r.id)n.classList.remove('self-editing');return selfDraw(out,pid,r?r.kind+':'+r.id:'')},parts=[],had=document.activeElement;
  const editing=()=>[...out.querySelectorAll('.self-editing')],forms=new Map(editing().map(n=>[n.dataset.self,n])),news=[...out.querySelectorAll('.self-new')].find(n=>n.open);   // what somebody is writing stays
  for(const h of g.holds){const b=el('p',(h.project_name&&!pid?h.project_name+': ':'')+h.says+'.','banner banner-warn self-hold');b.setAttribute('role','status');parts.push(b)}
  const off=g.rows.filter(r=>!r.on&&!r.by_hand),on=g.rows.filter(r=>r.on&&!r.by_hand),hand=g.rows.filter(r=>r.by_hand);
  parts.push(el('p',on.length?`${countNoun(on.length,'thing')} ${on.length===1?'runs':'run'} by ${on.length===1?'itself':'themselves'} ${pid?'here':'on this hub'}.`:'Nothing runs by itself '+(pid?'here':'on this hub')+'.','self-sum'));
  if(g.failed.length)parts.push(el('p','The hub could not read: '+g.failed.map(k=>g.kinds[k].toLowerCase()).join(', ')+'. What runs there is not on this list.','warn-text small-note'));
  if(g.hidden.length)parts.push(el('p','Not shown, since only an owner sees it: '+g.hidden.map(k=>g.kinds[k].toLowerCase()).join(', ')+'.','muted small-note'));
  if(g.new.length)parts.push(news||selfFresh(g,again));
  for(const [title,list] of [['On',on],['When you press Run now',hand],['Off',off]])if(list.length){const box=el('div',undefined,'rows self-rows');box.append(...list.map(r=>forms.get(r.kind+':'+r.id)||selfRow(r,g,again,!pid)));parts.push(el('h4',`${title} (${list.length})`),box)}
  if(pid)parts.push(el('p','What is off here starts nothing. Routines that belong to no project are in Settings, Tasks and board.','muted small-note'));
  parts.push(selfButton('Look again','ghost',async()=>again()));
  out.replaceChildren(...parts);
  if(typeof fold==='function')out.querySelectorAll('.self-rows').forEach((b,i)=>fold(b,{keep:12,noun:'rows',key:'self-runs-'+(pid?'p':'h')+i}));
  if(at&&(!had||!had.isConnected||had===document.body)){const n=[...out.querySelectorAll('.self-run')].find(x=>x.dataset.self===at)?.querySelector('strong');if(n){n.tabIndex=-1;n.focus()}}
}
/* Tools, Runs by itself: the list, and below it what may run at all. */
async function selfTool(out,pid){
  const list=el('div'),rules=el('div');
  out.replaceChildren(list,el('h3','What may run by itself'),el('p','These limits hold for everything above that hands work to agents: which steps go ahead without you, when, and for how much money.','muted small-note'),rules);
  await Promise.all([selfDraw(list,pid),wlControl(rules,pid)]);
}
/* Settings, Tasks and board: the whole hub's. */
async function selfHub(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('self-runs');if(!slot)return;
  const w=typeof portalWho==='function'?await portalWho():null;if(!selfMay('self_runs',w)){slot.replaceChildren();return}
  let p=$('self-runs-hub');
  if(!p){p=el('article',undefined,'panel');p.id='self-runs-hub';const body=el('div');body.id='self-runs-body';
    p.append(el('h3','Runs by itself'),el('p','Everything on this hub that starts without anybody pressing something: what starts it, how its last run ended and when it runs next.','muted small-note'),body);slot.append(p)}
  if(p.querySelector('.self-editing, .self-new-form'))return;   // somebody writes in it
  try{await selfDraw($('self-runs-body'),'');p.hidden=false}catch(e){p.hidden=true}   // an older hub has none
}
window.selfRuns={tool:selfTool,hub:selfHub,person:selfPerson,draw:selfDraw};
})();
