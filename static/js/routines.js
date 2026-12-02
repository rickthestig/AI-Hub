/* Routines and saved prompts on Connect devices: keep a task you send often and send it with one press (Send now), or have the hub send it on
   a schedule (every few hours, or at a time of day on chosen days, in this browser's time zone). Each run is an ordinary quick task from the
   web portal, so the computer there asks first unless its own agent.json lets that agent run tasks unattended. A routine's last run and its
   answer show on its row, its earlier runs under Runs, and every run is also in the quick tasks list. A new hub has no routines.
   prompt-handoffs.js loads this script, so both looks have it. The list refreshes every 20 s; a routine being edited keeps its form. */
const ROUTINE_DAYS=[['mon','Mon'],['tue','Tue'],['wed','Wed'],['thu','Thu'],['fri','Fri'],['sat','Sat'],['sun','Sun']];
const ROUTINE_SETS={daily:['mon','tue','wed','thu','fri','sat','sun'],weekdays:['mon','tue','wed','thu','fri'],weekends:['sat','sun']};
const RUN_STATUS={skipped:['skipped','neutral'],failed:['not sent','danger'],gone:['older than 30 days','neutral']};
let routineBusy=false;
function routinesPanel(){
  let box=$('routines');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='routines';box.hidden=true;   // shown once the hub answers (an older hub has no routines)
  box.append(el('h2','Routines and saved prompts'),
    el('p','Keep a task you send often and send it with one press, or have the hub send it on a schedule, such as nightly tests or a weekly memory tidy. Each run is a quick task from this portal: the computer there asks first unless it allows that agent to run unattended. Nothing runs until you add a routine.','muted small-note'));
  const list=el('div',undefined,'rows');list.id='routine-list';
  const add=document.createElement('details');add.id='routine-new';add.append(el('summary','New routine or saved prompt'));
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
  if(src&&src.options.length)for(const n of src.children)sel.append(n.cloneNode(true));
  else sel.append(new Option('Any computer or app',''),new Option('Auto: the hub picks (task inbox and routing)','auto'));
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
function routineForm(r,done){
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
  const days=ROUTINE_DAYS.map(([v,t])=>{const i=document.createElement('input');i.type='checkbox';i.value=v;i.checked=(plan.days||[]).includes(v);const l=el('label');l.append(i,' '+t);dayBox.append(l);return i});
  const everyL=el('span',undefined,'field-pair');everyL.append(routineField('Every',every),routineField('Unit',unit));
  const atL=el('span',undefined,'field-pair');atL.append(routineField('Time ('+(Intl.DateTimeFormat().resolvedOptions().timeZone||'this browser')+')',at));
  const show=()=>{everyL.hidden=kind.value!=='every';atL.hidden=dayBox.hidden=kind.value!=='at'};kind.onchange=show;show();
  const text=document.createElement('textarea');text.required=true;text.maxLength=20000;text.value=r?.prompt||'';text.placeholder='What should it do, and what should it answer with?';
  const on=document.createElement('input');on.type='checkbox';on.checked=r?r.enabled:true;const onL=el('label');onL.append(on,' On (scheduled runs happen)');
  const pair=el('div',undefined,'field-pair');pair.append(routineField('Name',name),routineField('Send to',to),routineField('Agent there (optional)',agent),needsL);
  const save=el('button',r?'Save routine':'Add routine','primary'),cancel=el('button','Cancel','sm ghost');cancel.type='button';cancel.onclick=finish;
  const actions=el('div',undefined,'row-actions');actions.append(save,cancel);
  form.append(pair,routineField('When',kind),everyL,atL,dayBox,routineField('Task',text),onL,actions);
  form.onsubmit=busyHandler(save,async()=>{
    const tags=to.value==='auto'?needs.value.split(',').map(t=>t.trim()).filter(Boolean).join(','):'';
    const saved=await api('routine_save',{id:r?.id||'',name:name.value,prompt:text.value,to:tags?'auto:'+tags:to.value,agent:agent.value.trim(),
      schedule:routineSchedule(kind.value,every,unit,at,days),tz:Intl.DateTimeFormat().resolvedOptions().timeZone||'',utc_offset:-new Date().getTimezoneOffset(),enabled:on.checked});
    notice(`Saved "${saved.name}": ${saved.when.toLowerCase()}`+(saved.note?'. '+saved.note:'.'));
    finish();await routinesRefresh(true);
  });
  return form;
}
function routineRunLine(x){
  const line=el('small',undefined,'muted'),[label,kind]=RUN_STATUS[x.status]||[PROMPT_STATUS[x.status]||x.status,PROMPT_PILL[x.status]];
  line.append(pill(label,kind),' ',timeEl(x.at),x.how==='now'?' · sent by you':' · on schedule');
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
  const state=!r.plan.kind?['saved prompt','neutral']:r.enabled?['scheduled','info']:['off','neutral'];
  head.append(el('strong',r.name),' ',pill(...state));
  const meta=el('small',undefined,'muted');
  meta.append(`${r.when} · → ${r.to_label}`+(r.agent?' · agent '+r.agent:''));
  if(r.next_run)meta.append(' · next ',timeEl(r.next_run));
  const task=el('small',r.prompt.length>200?r.prompt.slice(0,200)+'…':r.prompt,'muted');task.style.overflowWrap='anywhere';
  info.append(head,meta,task);
  if(r.note)info.append(el('small',r.note,'muted'));
  if(r.last_run){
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
  const send=el('button','Send now','sm');send.type='button';
  send.onclick=busyHandler(send,async()=>{
    const x=await api('routine_run',{id:r.id});
    notice(x.outcome==='failed'?'Not sent: '+x.detail:(x.detail||`Sent "${r.name}" to ${r.to_label}.`),x.outcome==='failed');
    await routinesRefresh(true);if(typeof promptRefresh==='function')await promptRefresh();
  });
  const edit=el('button','Edit','sm');edit.type='button';
  edit.onclick=()=>{row.classList.add('routine-editing');row.replaceChildren(routineForm(r,()=>{row.classList.remove('routine-editing');routinesRefresh(true)}))};
  const toggle=el('button',r.enabled?'Turn off':'Turn on','sm');toggle.type='button';toggle.hidden=!r.plan.kind;
  toggle.onclick=busyHandler(toggle,async()=>{
    await api('routine_save',{id:r.id,name:r.name,prompt:r.prompt,to:r.to,agent:r.agent,schedule:r.schedule,tz:r.tz,utc_offset:r.utc_offset,enabled:!r.enabled});
    notice(`"${r.name}" is ${r.enabled?'off: it runs only when you press Send now':'on'}.`);await routinesRefresh(true);
  });
  const del=el('button','Delete','sm');del.type='button';
  del.onclick=busyHandler(del,async()=>{if(!confirm(`Delete the routine "${r.name}"? Tasks it already sent stay in the quick tasks list.`))return;await api('routine_delete',{id:r.id});await routinesRefresh(true)});
  a.append(send,edit,toggle,del);row.append(a);
  return row;
}
async function routinesRefresh(full){
  if(routineBusy||document.hidden||currentView!=='connections')return;
  routineBusy=true;
  try{
    const box=routinesPanel(),got=await api('routines_list'),list=$('routine-list');
    const open=new Set([...list.querySelectorAll('details[open]')].map(d=>d.closest('[data-id]')?.dataset.id+'|'+d.firstChild.textContent.split(' ')[0]));
    const editing=new Map([...list.querySelectorAll('.routine-editing')].map(n=>[n.dataset.id,n]));   // a routine being edited keeps its form
    list.replaceChildren(...got.routines.map(r=>{
      if(editing.has(r.id))return editing.get(r.id);
      const row=routineRow(r);
      for(const d of row.querySelectorAll('details'))if(open.has(r.id+'|'+d.firstChild.textContent.split(' ')[0])){d.open=true}
      return row;
    }));
    if(!got.routines.length)list.append(emptyState('ill-inbox','No routines yet.','Add one below: a task you send often, or one the hub sends on a schedule.',true));
    fold(list,{keep:5,noun:'routines',key:'routine-list'});
    box.hidden=false;
  }catch(e){/* an older hub has no routines: show nothing */}
  finally{routineBusy=false}
}
setInterval(()=>routinesRefresh(false),20000);
document.addEventListener('visibilitychange',()=>routinesRefresh(false));
new MutationObserver(()=>routinesRefresh(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
routinesRefresh(true);
