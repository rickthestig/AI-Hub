/* Routines and saved prompts on Connect devices: keep a task you send often and send it with one press (Send now), or have the hub send it on
   a schedule (every few hours, or at a time of day on chosen days, in this browser's time zone). Each run is an ordinary quick task from the
   web portal, so the computer there asks first unless its own agent.json lets that agent run tasks unattended. A routine's last run and its
   answer show on its row, its earlier runs under Runs, and every run is also in the quick tasks list. A new hub has no routines.
   prompt-handoffs.js loads this script, so both looks have it. The list refreshes every 20 s; a routine being edited keeps its form.
   1.150.0: a routine can carry an automation recipe (docs/recipes.md): a project status (no AI), a summary, a README or release notes
   proposal, a failed-check summary, board duplicates or triage, run on its schedule, after a save once the project is quiet, or when checks
   fail. Preview shows what a run would read and send without sending; a README or release notes answer goes for review only when you press
   Send for review (or by itself in review mode), and Undo takes back a proposal that still waits. */
const ROUTINE_DAYS=[['mon','Mon'],['tue','Tue'],['wed','Wed'],['thu','Thu'],['fri','Fri'],['sat','Sat'],['sun','Sun']];
const ROUTINE_SETS={daily:['mon','tue','wed','thu','fri','sat','sun'],weekdays:['mon','tue','wed','thu','fri'],weekends:['sat','sun']};
const RUN_STATUS={skipped:['skipped','neutral'],failed:['not sent','danger'],gone:['older than 30 days','neutral']};
let routineBusy=false,recipeKinds=null,recipeProjects=null;
async function recipeSetup(){
  if(!recipeKinds)[recipeKinds,recipeProjects]=await Promise.all([api('recipe_choices'),api('list_projects')]);
  return recipeKinds;
}
function recipeFields(r,project_id){   // project_id (1.276.0): a new routine for this project (static/js/self-runs.js)
  // The recipe part of the routine form: empty kind means an ordinary routine. Returns {box, get(), kind}.
  const x=r?.recipe||(project_id?{project:project_id}:{}),box=document.createElement('details');box.className='recipe-fields';box.open=!!x.kind||!!project_id;
  box.append(el('summary','Automation recipe (optional)'),el('p','Have this routine do a set job on one project instead of a free-form task. Recipes marked no AI run inside the Hub. For AI recipes, preview what the selected agent will receive before saving.','muted small-note'));
  const kind=document.createElement('select'),project=document.createElement('select'),trigger=document.createElement('select');
  const approval=document.createElement('select'),dest=document.createElement('select'),role=document.createElement('select');
  const paths=routineInput((x.paths||[]).join(', '),'all files (or src/*, *.md)',2000),exclude=routineInput((x.exclude||[]).join(', '),'none',2000);
  const output=routineInput(x.output||'','README.md',200);
  const num=(v,lo,hi)=>{const i=document.createElement('input');i.type='number';i.min=lo;i.max=hi;i.step=1;i.value=v;return i};
  const fields=el('div',undefined,'field-pair'),more=el('div',undefined,'field-pair'),preview=el('div');
  let quiet,maxDay;
  const fill=c=>{
    kind.replaceChildren(new Option('None: an ordinary routine',''),...c.kinds.map(k=>new Option(k.name,k.id)));kind.value=x.kind||'';
    project.replaceChildren(...(recipeProjects||[]).map(p=>new Option(p.name,p.id)));if(x.project)project.value=x.project;
    approval.append(new Option('I press Send for review','propose'),new Option('Sent for review by itself','review'));approval.value=x.approval||'propose';
    dest.append(new Option('Kept on the routine','runs'),new Option('Also sent to my alerts','alert'));dest.value=x.destination||'runs';
    role.append(new Option('The kind\'s usual role',''),...c.roles.map(k=>new Option(k.name,k.id)));role.value=x.role&&x.role!==({summary:'documentation',readme:'documentation',release_notes:'documentation',triage:'review'})[x.kind]?x.role:'';
    quiet=num(x.quiet||10,c.quiet[0],c.quiet[1]);maxDay=num(x.max_day||c.max_day[2],c.max_day[0],c.max_day[1]);
    fields.append(routineField('Recipe',kind),routineField('Project',project),routineField('Runs',trigger));
    more.append(routineField('Only when these change',paths),routineField('Leave out',exclude),routineField('File it proposes for',output),
      routineField('Answer goes for review',approval),routineField('Result',dest),routineField('Role (routing rules)',role),
      routineField('Quiet minutes after a save',quiet),routineField('Most runs a day',maxDay));
    const maintenance=el('p','Reviews recorded checks, dependency scans and README status. No tests, scans or agent calls start automatically. Identical scheduled reports are skipped.','muted small-note');
    fields.append(maintenance);
    const sync=()=>{
      maintenance.hidden=kind.value!=='maintenance';
      const k=c.kinds.find(k=>k.id===kind.value),keep=trigger.value||x.trigger;
      trigger.replaceChildren(...(k?k.triggers:[]).map(t=>new Option(c.triggers.find(n=>n.id===t).name,t)));
      if(k&&k.triggers.includes(keep))trigger.value=keep;
      fields.querySelectorAll('label').forEach((l,i)=>{if(i)l.hidden=!k});more.hidden=!k;
      output.closest('label').hidden=!k?.output;approval.closest('label').hidden=!k?.output;output.placeholder=k?.output||'';
      role.closest('label').hidden=!k?.ai;quiet.closest('label').hidden=trigger.value!=='save';
      paths.closest('label').hidden=trigger.value!=='save';
      exclude.closest('label').hidden=kind.value==='maintenance'&&trigger.value!=='save';
    };
    kind.onchange=sync;trigger.onchange=sync;sync();
  };
  const ready=recipeSetup().then(fill).catch(()=>{box.hidden=true});   // an older hub has no recipes
  const get=()=>{
    if(!kind.value)return r?.recipe?{}:null;   // {} takes a recipe off; null leaves an ordinary routine as it is
    const list=v=>v.split(',').map(t=>t.trim()).filter(Boolean);
    return {kind:kind.value,project:project.value,trigger:trigger.value,paths:list(paths.value),exclude:list(exclude.value),role:role.value,
      approval:approval.value,destination:dest.value,output:output.value.trim(),max_day:Number(maxDay.value),quiet:Number(quiet.value)};
  };
  const show=el('button','Preview','sm');show.type='button';
  show.onclick=busyHandler(show,async()=>{
    const rec=get();if(!rec||!rec.kind)throw Error('Pick a recipe first.');
    const p=await api('recipe_preview',{id:'',recipe:rec,prompt:box.closest('form')?.querySelector('textarea')?.value||'',name:'Preview',to:box.closest('form')?.querySelector('select')?.value||''});
    preview.replaceChildren(recipePreview(p));
  });
  box.append(fields,more,show,preview);
  return {box,get,ready,kind};
}
function recipePreview(p){
  const d=el('div',undefined,'note');
  d.append(el('strong',p.would_skip?'It would not run now: '+p.would_skip:p.ai?`It would send this to the agent (revisions ${p.since} to ${p.source})`:`It would write this (revision ${p.source})`));
  if(p.included?.length)d.append(el('p','Files it shows: '+p.included.join(', '),'muted small-note'));
  if(p.left_out?.length)d.append(el('p','Left out: '+p.left_out.map(i=>`${i.path} (${i.why})`).join('; '),'muted small-note'));
  const pre=el('pre',(p.prompt||p.text||'').slice(0,6000));pre.style.whiteSpace='pre-wrap';pre.style.maxHeight='22em';pre.style.overflow='auto';d.append(pre);
  return d;
}
async function recipeMaintenancePlan(r,x){
  const p=await api('recipe_preview',{id:r.id});
  if(p.kind!=='maintenance'||!p.snapshot||p.snapshot!==x.snapshot||p.project!==r.recipe.project||p.source!==x.source)
    throw Error('The project or findings changed. Run the maintenance review again.');
  if(!p.goals?.length)throw Error('No current repair suggestions.');
  const detail=['Review maintenance findings for revision '+p.source+'.',...p.goals,
    'Draft only. Verify findings first, avoid duplicate tasks, and include tests and human approval. Do not edit files or deploy.'].join('\n');
  if(!await askYesNo({title:'Request a plan from the board controller?',text:detail+'\n\nThis may use provider credits. No proposed steps will run.',yes:'Request plan'}))return;
  const task=await api('board_task_add',{project_id:p.project,kind:'item',plan_only:true,use_tools:false,
    title:'Maintenance plan for revision '+p.source,detail});
  notice('Planning request '+task.id+' saved. Review the result under Flow, then Plan with the controller.');
}
function recipeRun(r,x){
  const d=el('div'),line=el('small',undefined,'muted');
  const tone={failed:'danger',stale:'danger',answered:'info',proposed:'info',done:'success'}[x.state]||'neutral';
  line.append(pill(x.state_text,tone),' ',timeEl(x.at),x.source?` · revision ${x.source}`:'',x.how==='now'?' · sent by you':x.how==='trigger'?' · after a save or check':x.how==='rule'?' · by an event rule':' · on schedule');
  if(x.detail)line.append(' · '+x.detail);
  d.append(line);
  if(x.text){const pre=el('pre',x.text.slice(0,8000));pre.style.whiteSpace='pre-wrap';pre.style.maxHeight='18em';pre.style.overflow='auto';d.append(pre)}
  const acts=el('span',undefined,'row-actions');
  if(x.repair_available&&x.snapshot&&r.recipe?.kind==='maintenance'&&r.recipe.last?.id===x.id&&portalMay('board_task_add')){
    const b=el('button','Request repair plan','sm');b.type='button';
    b.onclick=busyHandler(b,()=>recipeMaintenancePlan(r,x));acts.append(b);
  }
  if(x.state==='answered'){
    const b=el('button','Send for review','sm primary');b.type='button';
    b.onclick=busyHandler(b,async()=>{await api('recipe_propose',{id:r.id,run:x.id});notice('Sent for review: it lands only on a yes in Settings, Approvals.');await routinesRefresh(true)});
    acts.append(b);
  }
  if(x.state==='proposed'){
    const b=el('button','Undo','sm');b.type='button';
    b.onclick=busyHandler(b,async()=>{await api('recipe_undo',{id:r.id,run:x.id});notice('Taken back: the proposed change was withdrawn.');await routinesRefresh(true)});
    acts.append(b);
  }
  if(acts.childNodes.length)d.append(acts);
  return d;
}
function routinesPanel(){
  let box=$('routines');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='routines';box.hidden=true;   // shown once the hub answers (an older hub has no routines)
  box.append(el('h2','Routines and saved prompts'),
    el('p','Keep a task you send often and send it with one press, or have the hub send it on a schedule. Nothing runs until you add one.','muted small-note'));
  const list=el('div',undefined,'rows');list.id='routine-list';
  const add=document.createElement('details');add.id='routine-new';add.append(el('summary','New routine or saved prompt'),el('p','For example nightly tests or a weekly memory tidy. Each run is a quick task from this portal: the computer there asks first unless it allows that agent to run unattended.','muted small-note'));
  add.ontoggle=()=>{if(add.open&&!add.querySelector('form'))add.append(routineForm(null,()=>{add.open=false;add.querySelector('form')?.remove()}))};
  box.append(list,add);
  const after=$('task-inbox')||(typeof promptPanel==='function'?promptPanel():$('prompt-handoffs'));   // under the quick tasks and task inbox panels
  if(after)after.after(box);else $('connections-view').append(box);
  return box;
}
function routineField(label,input){const l=el('label',label);l.append(input);return l}
function routineInput(value,ph,max){const i=document.createElement('input');i.value=value||'';i.placeholder=ph||'';if(max)i.maxLength=max;i.autocomplete='off';i.spellcheck=false;return i}
function routineTargets(r){
  // The quick task form's own list of computers, clients and apps; a routine's saved target that is not in it (an app saved by name) is added.
  const sel=document.createElement('select'),src=$('prompt-to');
  if(src)for(const n of src.children)if(!n.dataset?.wdGone)sel.append(n.cloneNode(true));   // wdGone: what the form itself lost sight of (static/js/drafts.js)
  if(!sel.children.length)sel.append(new Option('Any computer or app',''),new Option('Auto: the hub picks (task inbox and routing)','auto'));
  const to=r?.to||'',value=to.startsWith('auto')?'auto':to;
  if(![...sel.options].some(o=>o.value===value))sel.append(new Option(r.to_label||value,value));
  sel.value=value;
  return sel;
}
function routineSchedule(kind,every,unit,at,days){
  if(kind==='every'){const n=Math.round(Number(every.value));if(!(n>0))throw Error('How often? Give a number.');return `every ${n}${unit.value}`}
  if(kind==='at'){
    const picked=days.filter(d=>d.checked).map(d=>d.value);
    if(!picked.length)throw Error('Pick at least one day.');
    if(!at.value)throw Error('Pick a time of day.');
    const word=Object.keys(ROUTINE_SETS).find(k=>ROUTINE_SETS[k].join()===picked.join())||picked.join(',');
    return `${word} ${at.value}`;
  }
  return '';
}
function routineForm(r,done,project_id){
  const finish=()=>done();
  const form=document.createElement('form'),plan=r?.plan||{kind:'',days:ROUTINE_SETS.daily};
  const name=routineInput(r?.name,'Nightly tests',80),to=routineTargets(r),agent=routineInput(r?.agent,'any',64);
  const needs=routineInput(r?.to?.startsWith('auto:')?r.to.slice(5):'','none',300);
  const needsL=routineField('Needs tags (optional)',needs);needsL.hidden=to.value!=='auto';to.addEventListener('change',()=>{needsL.hidden=to.value!=='auto'});
  const kind=document.createElement('select');
  kind.append(new Option('Only when I press Send now',''),new Option('Every so often','every'),new Option('At a time of day','at'));kind.value=plan.kind||'';
  const m=plan.minutes||360,unitOf=m%1440===0?['d',m/1440]:m%60===0?['h',m/60]:['m',m];
  const every=document.createElement('input');every.type='number';every.min=1;every.max=10080;every.step=1;every.value=unitOf[1];
  const unit=document.createElement('select');unit.append(new Option('minutes','m'),new Option('hours','h'),new Option('days','d'));unit.value=unitOf[0];
  const at=document.createElement('input');at.type='time';at.value=plan.at||'02:00';
  const dayBox=el('span',undefined,'routine-days');dayBox.style.display='flex';dayBox.style.flexWrap='wrap';dayBox.style.gap='.6em';
  const days=(typeof weekOrder==='function'?weekOrder().map(n=>ROUTINE_DAYS[n]):ROUTINE_DAYS).map(([v,t])=>{const i=document.createElement('input');i.type='checkbox';i.value=v;i.checked=(plan.days||[]).includes(v);const l=el('label');l.append(i,' '+t);dayBox.append(l);return i});
  const everyL=el('span',undefined,'field-pair');everyL.append(routineField('Every',every),routineField('Unit',unit));
  const atL=el('span',undefined,'field-pair');atL.append(routineField('Time ('+(Intl.DateTimeFormat().resolvedOptions().timeZone||'this browser')+')',at));
  const show=()=>{everyL.hidden=kind.value!=='every';atL.hidden=dayBox.hidden=kind.value!=='at'};kind.onchange=show;show();
  const text=document.createElement('textarea');text.required=!r?.recipe;text.maxLength=20000;text.value=r?.prompt||'';text.className='routine-text';text.placeholder='What should it do, and what should it answer with?';
  const on=document.createElement('input');on.type='checkbox';on.checked=r?r.enabled:true;const onL=el('label');onL.append(on,' On (scheduled runs happen)');
  const pair=el('div',undefined,'field-pair');pair.append(routineField('Name',name),routineField('Send to',to),routineField('Agent there (optional)',agent),needsL);
  const save=el('button',r?'Save routine':'Add routine','primary'),cancel=el('button','Cancel','sm ghost');cancel.type='button';cancel.onclick=finish;
  const actions=el('div',undefined,'row-actions');actions.append(save,cancel);
  const recipe=recipeFields(r,project_id);recipe.kind.addEventListener('change',()=>{text.required=!recipe.kind.value});
  const whose=project_id&&!r?el('p',undefined,'small-note routine-whose'):null;   // 1.312.6: made inside a project, it is the project's only with a recipe: said where it is added
  if(whose){whose.setAttribute('role','status');const say=()=>{whose.textContent=recipe.kind.value?'It belongs to the project chosen above.':'Without a recipe it belongs to the whole hub, not to this project: pausing the project does not hold it.';save.textContent=recipe.kind.value?'Add routine':'Add routine for the whole hub'};recipe.kind.addEventListener('change',say);say()}
  const blanks=typeof pbEditor==='function'?pbEditor({text:()=>text.value,fields:r?.blanks,fresh:!r,alone:()=>!!kind.value}):null;   // 1.244.0: blanks such as {{goal}} (static/js/prompt-blanks.js)
  if(blanks){text.addEventListener('input',blanks.sync);kind.addEventListener('change',blanks.sync)}
  const room=typeof roomRoutineField==='function'?roomRoutineField(r):null;   // hub 1.274.0: when there is room (static/js/plan-room.js)
  if(room){const show=()=>{room.box.hidden=!kind.value};kind.addEventListener('change',show);show()}
  form.append(pair,routineField('When',kind),everyL,atL,dayBox,routineField('Task',text),...(blanks?[blanks.box]:[]),recipe.box,onL,...(room?[room.box]:[]),...(whose?[whose]:[]),actions);
  const draft=typeof wdDraft==='function'?wdDraft({key:'routine:'+(r?.id||'new'+(project_id?':'+project_id:'')),fields:{text,name,to,agent,needs,kind,every,unit,at,on,...Object.fromEntries(days.map(i=>['day_'+i.value,i]))},into:form,old:!!r,left:()=>recipe.kind.options?.length&&recipe.kind.value!==(r?.recipe?.kind||'')||room?.box.querySelector?.('input')?.checked!==(room?!!r?.room:undefined)?'Choose its recipe and whether it waits for room again.':''}):null;form.wdKeep=draft;if(draft)form.addEventListener('change',()=>draft.typed());   // 1.305.0: static/js/drafts.js
  form.onsubmit=busyHandler(save,async()=>{
    const tags=to.value==='auto'?needs.value.split(',').map(t=>t.trim()).filter(Boolean).join(','):'';
    const sent={id:r?.id||'',name:name.value,prompt:text.value,to:tags?'auto:'+tags:to.value,agent:agent.value.trim(),
      schedule:routineSchedule(kind.value,every,unit,at,days),tz:Intl.DateTimeFormat().resolvedOptions().timeZone||'',utc_offset:-new Date().getTimezoneOffset(),enabled:on.checked,
      ...(recipe.get()!==null?{recipe:recipe.get()}:{})};
    const saved=await (blanks?.any()?api('routine_blanks_save',{routine:sent,fields:blanks.fields()}):api('routine_save',sent));draft?.sent();
    try{await room?.save(saved.id,!!kind.value)}catch(e){notice(`Saved "${saved.name}", but it does not wait for room: ${e.message}`,true);finish();await routinesRefresh(true);return}   // saved already: a second press must not add it twice
    notice(`Saved "${saved.name}": ${saved.when.toLowerCase()}`+(saved.note?'. '+saved.note:'.'));
    finish();await routinesRefresh(true);
  });
  return form;
}
function routineRunLine(x){
  const line=el('small',undefined,'muted'),[label,kind]=RUN_STATUS[x.status]||[PROMPT_STATUS[x.status]||x.status,PROMPT_PILL[x.status]];
  line.append(pill(label,kind),' ',timeEl(x.at),x.how==='now'?' · sent by you':x.how==='rule'?' · by an event rule':' · on schedule');
  if(x.claimed_label)line.append(' · '+(x.status==='declined'?'declined by ':'taken by ')+x.claimed_label);
  if(x.detail)line.append(' · '+x.detail);
  return line;
}
function routineAnswer(x){
  if(!x.reply)return null;
  return typeof promptAnswer==='function'?promptAnswer({id:x.handoff,reply:x.reply,reply_length:x.reply_length,status:x.status}):el('p',x.reply,'note');
}
function routineRow(r){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  row.dataset.id=r.id;
  const rec=r.recipe,auto=rec&&rec.trigger!=='schedule';
  const state=!r.enabled&&(r.plan.kind||auto)?['off','neutral']:auto?['automatic','info']:!r.plan.kind?['saved prompt','neutral']:['scheduled','info'];
  head.append(el('strong',r.name),' ',pill(...state));
  const meta=el('small',undefined,'muted');
  meta.append(`${r.when} · → ${r.to_label}`+(r.agent?' · agent '+r.agent:''));
  if(r.next_run)meta.append(' · next ',timeEl(r.next_run));
  const task=el('small',r.prompt.length>200?r.prompt.slice(0,200)+'…':r.prompt,'muted');task.style.overflowWrap='anywhere';
  info.append(head,meta);
  if(rec){
    info.append(el('small',`Recipe: ${rec.kind_name} for ${rec.project_name||'a deleted project'} · ${rec.trigger_name}`+(rec.ai?' · role '+rec.role:' · no AI'),'muted'));
    if(rec.paused_why)info.append(el('small',rec.paused_why,'muted'));
    if(rec.waiting_for)info.append(el('small',`Waiting for the project to be quiet (revision ${rec.waiting_for})`,'muted'));
    if(r.prompt)info.append(task);
    const runs=document.createElement('details'),box=el('div',undefined,'rows');runs.append(el('summary','Recipe runs'),box);
    runs.ontoggle=run(async()=>{if(runs.open)box.replaceChildren(...(await api('recipe_runs',{id:r.id,limit:20})).map(x=>recipeRun(r,x)))});
    if(rec.last){const last=el('span');last.append(el('small','Last run: ','muted'),recipeRun(r,rec.last));info.append(last)}
    info.append(runs);
    if(typeof recipeFlowOpen==='function'){const f=el('button','Flow','link-button');f.type='button';f.onclick=run(()=>recipeFlowOpen(r));info.append(f);if(r.flow_starts)info.append(el('small',' starts by itself: '+r.flow_starts,'muted'))}   // hub 1.157.0: steps, approvals and recovery
  }else info.append(task);
  if(r.blanks)info.append(el('small','Asks for '+r.blanks.map(f=>f.name).join(', '),'muted'));   // 1.244.0
  if(r.note)info.append(el('small',r.note,'muted'));
  const roomed=typeof roomRoutineLine==='function'?roomRoutineLine(r):null;if(roomed)info.append(roomed);   // hub 1.274.0
  if(r.last_run&&!rec){
    const last=el('span');last.append(el('small','Last run: ','muted'),routineRunLine(r.last_run));info.append(last);
    const ans=routineAnswer(r.last_run);if(ans)info.append(ans);
  }
  if(r.runs>1){
    const runs=document.createElement('details'),box=el('div',undefined,'rows');runs.append(el('summary',`Runs (${r.runs})`),box);
    runs.ontoggle=run(async()=>{
      if(!runs.open)return;
      const got=await api('routine_runs',{id:r.id,limit:20});
      box.replaceChildren(...got.map(x=>{const d=el('div');d.append(routineRunLine(x));const a=routineAnswer(x);if(a)d.append(a);return d}));
    });
    info.append(runs);
  }
  row.append(icon('handoff','row-ico'),info);
  const a=el('span',undefined,'row-actions');
  const send=el('button',rec?'Run now':'Send now','sm');send.type='button';
  send.onclick=busyHandler(send,async()=>{
    const values=r.blanks&&typeof pbAsk==='function'?await pbAsk({title:(rec?'Run ':'Send ')+'"'+r.name+'"',fields:r.blanks,answers:()=>api('routine_blanks_last',{id:r.id}),texts:[['What goes out',r.prompt]],yes:rec?'Run now':'Send now'}):undefined;   // 1.244.0
    if(values===null)return;
    const x=values?await api('routine_run_filled',{id:r.id,values}):await api('routine_run',{id:r.id});
    notice(x.outcome==='failed'?'Not sent: '+x.detail:x.outcome==='done'?`"${r.name}" ran: see Recipe runs.`:x.outcome==='skipped'?x.detail:(x.detail||`Sent "${r.name}" to ${r.to_label}.`),x.outcome==='failed');
    await routinesRefresh(true);if(typeof promptRefresh==='function')await promptRefresh();
  });
  const edit=el('button','Edit','sm');edit.type='button';
  edit.onclick=()=>{row.classList.add('routine-editing');row.replaceChildren(routineForm(r,()=>{row.classList.remove('routine-editing');routinesRefresh(true)}))};
  const toggle=el('button',r.enabled?(rec?'Pause':'Turn off'):(rec?'Resume':'Turn on'),'sm');toggle.type='button';toggle.hidden=!r.plan.kind&&!auto;
  toggle.onclick=busyHandler(toggle,async()=>{
    await api('routine_save',{id:r.id,name:r.name,prompt:r.prompt,to:r.to,agent:r.agent,schedule:r.schedule,tz:r.tz,utc_offset:r.utc_offset,enabled:!r.enabled});
    notice(`"${r.name}" is ${r.enabled?'off: it runs only when you press Send now':'on'}.`);await routinesRefresh(true);
  });
  const del=el('button','Delete','sm');del.type='button';
  del.title='Tasks it already sent stay in the quick tasks list';
  del.onclick=busyHandler(del,async()=>{   // 1.214.0: at once, with Undo for ten seconds (static/js/undo.js)
    const got=await api('routine_delete',{id:r.id,undo:true});undoOffer(undoText(r.name),got,()=>routinesRefresh(true));await routinesRefresh(true);
  });
  a.append(send);if(typeof laterRoutine==='function')a.append(laterRoutine(r));   // hub 1.242.0: once, later (static/js/send-later.js)
  a.append(edit,toggle,del);row.append(a);
  return row;
}
async function routinesRefresh(full){
  if(routineBusy||document.hidden||currentView!=='connections')return;
  routineBusy=true;
  try{
    const box=routinesPanel(),got=await api('routines_list'),list=$('routine-list');
    const open=new Set([...list.querySelectorAll('details[open]')].map(d=>d.closest('[data-id]')?.dataset.id+'|'+d.firstChild.textContent.split(' ')[0]));
    const editing=new Map([...list.querySelectorAll('.routine-editing')].map(n=>[n.dataset.id,n]));   // a routine being edited keeps its form
    panelNote(box,null);
    list.replaceChildren(...got.routines.map(r=>{
      if(editing.has(r.id))return editing.get(r.id);
      const row=routineRow(r);
      for(const d of row.querySelectorAll('details'))if(open.has(r.id+'|'+d.firstChild.textContent.split(' ')[0])){d.open=true}
      return row;
    }));
    if(!got.routines.length)list.append(el('p','No routines yet.','muted'));
    fold(list,{keep:5,noun:'routines',key:'routine-list'});
    box.hidden=false;
  }catch(e){panelNote(routinesPanel(),e,'the routines',()=>routinesRefresh(true))}   // quiet on an older hub (static/js/helpers.js)
  finally{routineBusy=false}
}
setInterval(()=>routinesRefresh(false),20000);
document.addEventListener('visibilitychange',()=>routinesRefresh(false));
new MutationObserver(()=>routinesRefresh(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
routinesRefresh(true);
