/* Task inbox and routing: tasks sent to "Auto" wait on Connect devices until the hub routes them, and the owner sets how it routes (on Settings,
   Tasks and board since 1.74.0):
   options, each computer's or app's mode, tags, priority and open-task limit, and ordered rules (the first that matches a task applies).
   prompt-handoffs.js loads this script, so both looks have it. The inbox refreshes with the task list; settings redraw on opening the view
   and after a save, so an edit in progress is never wiped. */
const ROUTE_OPTIONS={enabled:'Route tasks sent to Auto',route_anyone:'Also route tasks sent to "Any computer or app"',
  apps:'Connected apps may take routed tasks',usage_everywhere:'An agent out of usage is out for everyone on this hub (for a plan every computer shares)',
  prefer_success:'Break ties using completion rates over the last 30 days (at least three finished tasks)',
  usage_per_computer:'An agent out of usage is out only on the computer that hit the limit (a plan per computer)',
  online_minutes:'Listening means its client looked within (minutes)',reroute_minutes:'Offer it elsewhere when not taken within (minutes)',
  max_open:'Open tasks per computer (0: no limit)',usage_hours:'A usage report with no reset time counts for (hours)'};
const ROUTE_MODES=[['','Follow the options'],['on','Always a candidate'],['off','Never']];
let routeState=null,inboxBusy=false;
function routeField(label,input){const l=el('label',label);l.append(input);return l}
function routeText(value,ph,max=200){const i=document.createElement('input');i.value=value||'';i.placeholder=ph||'';i.maxLength=max;i.autocomplete='off';i.spellcheck=false;return i}
function routeNum(value,min,max){const i=document.createElement('input');i.type='number';i.min=min;i.max=max;i.step=1;i.value=value??'';return i}
function routeCheck(label,checked){const i=document.createElement('input');i.type='checkbox';i.checked=!!checked;const l=el('label');l.append(i,' '+label);return [l,i]}
function inboxPanel(){
  let box=$('task-inbox');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='task-inbox';box.hidden=true;   // shown once the hub answers (an older hub has no task routing)
  box.append(el('h2','Task inbox and routing'),
    el('p','Send a task to "Auto" and the hub picks who takes it. A task nobody can take waits here.','muted small-note'));
  const how=document.createElement('details');how.className='panel-how';   // hub 1.291.0
  how.append(el('summary','How the hub picks'),el('p','It picks a computer whose AI Hub client is listening, with the tags and agent the task needs, usage left and room for another task. Your rules come first. A task that is declined or runs out of usage goes to the next.','muted small-note'));
  const list=el('div',undefined,'rows');list.id='inbox-list';
  const parts=[['inbox-receivers','Computers and apps'],['inbox-options','Options'],['inbox-rules','Rules']].map(([id,title])=>{
    const d=document.createElement('details');d.id=id;d.append(el('summary',title),el('div'));return d});
  box.append(list,how);
  // 1.74.0: how the hub routes (computers and apps, options, rules) is on Settings, Tasks and board; the waiting tasks stay here. An older page
  // keeps the three in this panel.
  const slot=typeof settingsSlot==='function'&&settingsSlot('task-routing');
  if(slot){
    const r=el('article',undefined,'panel');r.id='task-routing';r.hidden=true;
    r.append(el('h3','Task routing'),el('p','Who may take tasks sent to "Auto", and how the hub picks one. Your rules come first; the waiting tasks are on Connect devices, Tasks.','muted small-note'),...parts);
    slot.append(r);
    const note=el('p',undefined,'muted small-note moved-note');note.id='inbox-moved';
    const go=el('button','Settings, Tasks and board','link-button');go.type='button';go.dataset.settingsLink='tasks';
    note.append('To change it: ',go,'.');how.append(note);
  }else box.append(...parts);
  const after=typeof promptPanel==='function'?promptPanel():$('prompt-handoffs');   // right under the quick tasks panel, made first if need be
  if(after)after.after(box);else $('connections-view').append(box);
  return box;
}
function goalText(g){
  if(!g||g==='web'||g.startsWith('tag:'))return g||'';
  const r=routeState?.receivers||[],key=r.find(x=>x.id===g);
  const unique=name=>name&&r.filter(x=>x.label.toLowerCase()===name.toLowerCase()||x.hostname.toLowerCase()===name.toLowerCase()).length<=1;
  if(key)return unique(key.label)?key.label:g;
  if(g.startsWith('pc-')){const host=r.find(x=>x.pc===g&&x.hostname)?.hostname;return host&&new Set(r.filter(x=>x.hostname===host).map(x=>x.pc)).size===1?host:g}
  return g.startsWith('label:')?g.slice(6):g;
}
function inboxRow(h){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),r=h.route||{};
  head.append(el('strong',h.to_label),' ',pill(PROMPT_STATUS[h.status]||h.status,PROMPT_PILL[h.status]));
  const meta=el('small',undefined,'muted');meta.append(`from ${h.from_label} · `,timeEl(h.created));
  const bits=[r.needs?.length&&'needs '+r.needs.join(', '),h.agent&&'agent '+h.agent,r.tries&&`passed on ${r.tries}×`].filter(Boolean);
  if(bits.length)meta.append(' · '+bits.join(' · '));
  info.append(head,meta,el('small',r.note||'','muted'),el('small',h.prompt,'muted'));
  row.append(icon('handoff','row-ico'),info);
  const a=el('span',undefined,'row-actions');
  if(h.status==='pending'){
    const to=document.createElement('select');to.append(new Option('Assign to…',''));
    for(const x of routeState?.receivers||[])if(x.id!==h.from_device)to.append(new Option(x.label+(x.listening?'':' (not listening)'),x.id));
    to.onchange=run(async()=>{if(!to.value)return;await api('task_inbox_assign',{handoff_id:h.id,to:to.value});await inboxRefresh()});
    const again=el('button','Route again','sm');again.type='button';
    again.onclick=busyHandler(again,async()=>{await api('task_inbox_route',{handoff_id:h.id});await inboxRefresh()});
    a.append(to,again);
  }
  const w=el('button','Withdraw','sm');w.type='button';
  w.onclick=busyHandler(w,async()=>{if(!await askYesNo({title:'Withdraw this task?',yes:'Withdraw task'}))return;await api('prompt_handoff_cancel',{handoff_id:h.id});await inboxRefresh()});
  a.append(w);row.append(a);
  return row;
}
function receiverRow(x){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',x.label),' ',pill(x.listening?'listening':'not listening',x.listening?'success':'neutral'));
  const bits=[x.hostname,x.agents.length&&'agents '+x.agents.join(', '),x.open&&x.open+' open',x.spent.length&&'out of usage: '+x.spent.join(', ')].filter(Boolean);
  info.append(head,el('small',[...bits,x.ready==='ready'?'can take a task now':x.ready].join(' · '),'muted'));
  const mode=document.createElement('select');for(const [v,t] of ROUTE_MODES)mode.append(new Option(t,v));mode.value=x.mode;
  const tags=routeText(x.tags.join(', '),'tags',300),prio=routeNum(x.priority,-100,100),cap=routeNum(x.max_open,0,50);cap.placeholder='hub';
  const save=el('button','Save','sm');save.type='button';
  save.onclick=busyHandler(save,async()=>{
    await api('routing_receiver_set',{device_id:x.id,mode:mode.value,tags:tags.value,priority:Number(prio.value||0),max_open:cap.value===''?null:Number(cap.value)});
    notice('Saved for '+x.label+'.');await inboxRefresh(true);
  });
  const grid=el('span',undefined,'field-pair');grid.append(routeField('Mode',mode),routeField('Tags',tags),routeField('Priority',prio),routeField('Open tasks at most',cap));
  info.append(grid);row.append(icon('device','row-ico'),info);
  const a=el('span',undefined,'row-actions');a.append(save);row.append(a);
  return row;
}
function optionsForm(box){
  const form=document.createElement('form'),inputs={};
  for(const [k,label] of Object.entries(ROUTE_OPTIONS)){
    if(!(k in routeState.options))continue;
    const lim=routeState.limits[k],v=routeState.options[k];
    if(typeof v==='boolean'){const [l,i]=routeCheck(label,v);inputs[k]=i;form.append(l)}
    else{inputs[k]=routeNum(v,lim.range[0],lim.range[1]);form.append(routeField(`${label} (default ${lim.default})`,inputs[k]))}
  }
  const save=el('button','Save options','primary');form.append(save);
  form.onsubmit=busyHandler(save,async()=>{
    const options=Object.fromEntries(Object.entries(inputs).map(([k,i])=>[k,i.type==='checkbox'?i.checked:Number(i.value)]));
    await api('routing_set',{options});notice('Routing options saved.');await inboxRefresh(true);
  });
  box.replaceChildren(form);
}
function ruleRow(u){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),w=u.when||{};
  const f={name:routeText(u.name,'name',60),words:routeText((w.words||[]).join(', '),'any of these words, comma-separated',1700),sender:routeText(goalText(w.sender),'computer, client or app; web for this portal'),
    asks:routeText(w.agent,'agent',64),needs:routeText(w.needs,'tag',32),prefer:routeText((u.prefer||[]).map(goalText).join(', '),'computers, clients, apps or tag:name, best first',600),agent:routeText(u.agent,'agent',64)};
  const [onlyL,only]=routeCheck('Only these',u.only),[holdL,hold]=routeCheck('Hold it here for me to assign',u.hold);
  const when=el('span',undefined,'field-pair');when.append(routeField('Name',f.name),routeField('Task mentions',f.words),routeField('Sent from',f.sender),routeField('Asks for agent',f.asks),routeField('Needs tag',f.needs));
  const then=el('span',undefined,'field-pair');then.append(routeField('Send to',f.prefer),routeField('Agent to ask for (when none was asked)',f.agent));
  info.append(when,then,onlyL,holdL);
  row.read=()=>({name:f.name.value,when:{words:f.words.value,sender:f.sender.value,agent:f.asks.value.trim(),needs:f.needs.value},
    prefer:f.prefer.value.split(',').map(s=>s.trim()).filter(Boolean),only:only.checked,agent:f.agent.value.trim(),hold:hold.checked});
  const a=el('span',undefined,'row-actions');
  for(const [label,move] of [['↑',-1],['↓',1],['Remove',0]]){
    const b=el('button',label,'sm');b.type='button';
    b.onclick=()=>{if(!move){row.remove();return}const s=move<0?row.previousElementSibling:row.nextElementSibling;if(s)move<0?s.before(row):s.after(row)};
    a.append(b);
  }
  row.append(info,a);
  return row;
}
function rulesEditor(box){
  const list=el('div',undefined,'rows');
  for(const u of routeState.rules)list.append(ruleRow(u));
  const add=el('button','Add rule','sm');add.type='button';add.onclick=()=>list.append(ruleRow({name:'Rule '+(list.children.length+1)}));
  const save=el('button','Save rules','primary');save.type='button';
  save.onclick=busyHandler(save,async()=>{await api('routing_set',{rules:[...list.children].map(r=>r.read())});notice('Routing rules saved.');await inboxRefresh(true)});
  box.replaceChildren(el('p','The first rule that matches a task applies. Computers and clients are saved by id, so renaming one keeps its rules.','muted small-note'),list,add,save);
}
// Showing: the inbox on Connect devices, or the routing settings on Settings, Tasks and board (1.74.0).
function inboxShowing(){
  if(currentView==='connections')return true;
  const slot=typeof settingsSlot==='function'&&settingsSlot('task-routing'),pane=slot&&slot.closest('.pane');
  return currentView==='settings'&&!!pane&&!pane.hidden;
}
async function inboxRefresh(full){
  if(inboxBusy||document.hidden||!inboxShowing())return;
  inboxBusy=true;
  try{
    const box=inboxPanel();
    const [rows,got]=await Promise.all([api('task_inbox_list',{limit:50}),full||!routeState?api('routing_get'):null]);
    if(got){
      routeState=got;
      const recv=$('inbox-receivers').lastElementChild;recv.replaceChildren(...got.receivers.map(receiverRow));fold(recv,{keep:6,noun:'computers and apps',key:'inbox-receivers'});
      optionsForm($('inbox-options').lastElementChild);rulesEditor($('inbox-rules').lastElementChild);
      if($('task-routing'))$('task-routing').hidden=false;
    }
    const list=$('inbox-list');list.replaceChildren(...rows.map(inboxRow));
    panelNote(box,null);panelNote($('task-routing'),null);
    if(!rows.length)list.append(el('p','No routed tasks waiting.','muted'));
    fold(list,{keep:4,noun:'tasks',key:'inbox-list'});
    box.hidden=false;
  }catch(e){panelNote(currentView==='settings'?$('task-routing'):inboxPanel(),e,currentView==='settings'?'the task routing':'the task inbox',()=>inboxRefresh(true))}   // quiet on an older hub (static/js/helpers.js)
  finally{inboxBusy=false}
}
setInterval(()=>inboxRefresh(false),20000);
document.addEventListener('visibilitychange',()=>inboxRefresh(false));
new MutationObserver(()=>inboxRefresh(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
inboxRefresh(true);
