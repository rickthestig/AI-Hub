/* Prompt handoffs on Connect devices: hand a task (a prompt alone, no project) to a computer or a connected app, and read its answer here.
   The portal sends as "Web portal". A computer with client aihub-1.15 or newer asks the person there (or runs it unattended where that computer
   allows it); an app such as Claude Duet sees it when it checks its AI Hub handoffs. The list refreshes every 20 s while this view shows.
   Both looks load this script. */
const PROMPT_PILL={pending:'warn',claimed:'info',answered:'success',failed:'danger',declined:'neutral',cancelled:'neutral',expired:'neutral'};
const PROMPT_STATUS={pending:'waiting',claimed:'working',answered:'answered',failed:'failed',declined:'declined',cancelled:'withdrawn',expired:'expired'};
function promptPanel(){
  let box=$('prompt-handoffs');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='prompt-handoffs';box.hidden=true;   // shown once the hub answers (an older hub has no prompt handoffs)
  box.append(el('h2','Hand a task to a computer or app'),
    el('p','A prompt alone, no project needed. A computer asks the person there first (client aihub-1.15 or newer); a connected app sees it when it checks its AI Hub handoffs. The answer comes back to this list.','muted small-note'));
  const form=document.createElement('form');form.id='prompt-form';
  const pair=el('div',undefined,'field-pair');
  const to=document.createElement('select');to.id='prompt-to';
  const agent=document.createElement('input');agent.id='prompt-agent';agent.maxLength=64;agent.placeholder='any';agent.autocomplete='off';agent.spellcheck=false;
  const needs=document.createElement('input');needs.id='prompt-needs';needs.maxLength=300;needs.placeholder='none';needs.autocomplete='off';needs.spellcheck=false;
  const l1=el('label','Send to');l1.append(to);
  const l2=el('label','Agent there (optional)');l2.append(agent);
  const l4=el('label','Needs tags (optional)');l4.append(needs);l4.hidden=true;   // Auto: only computers the owner tagged so take it
  to.onchange=()=>{l4.hidden=to.value!=='auto'};
  pair.append(l1,l2,l4);
  const text=document.createElement('textarea');text.id='prompt-text';text.required=true;text.maxLength=20000;text.placeholder='What should it do, and what should it answer with?';
  const l3=el('label','Task');l3.append(text);
  const send=el('button','Send task','primary');
  // hub 1.241.0: pictures and files go along (static/js/request-files.js), and a conversation is a press away (static/js/talk.js)
  const files=typeof rfBox==='function'&&(typeof portalMay!=='function'||portalMay('talk_file_put'))?rfBox({put:(name,data)=>api('talk_file_put',{name,data}),drop:id=>api('talk_file_drop',{id}),changed:()=>{if(typeof wdPrompt!=='undefined'&&wdPrompt?.keep)wdPrompt.keep.typed()}}):null;
  const line=el('div',undefined,'actions start');line.append(send);if(files){line.prepend(files.button);files.on(form,text)}
  form.append(pair,l3,...(files?[files.node]:[]),line);
  if(typeof talkNew==='function'){const p=el('p','To go back and forth with an agent, ','muted small-note'),b=el('button','start a conversation','link-button');b.type='button';b.onclick=()=>talkNew();p.append(b,'.');form.append(p)}
  if(typeof laterAttach==='function')laterAttach(form,()=>({prompt:text.value,to:to.value==='auto'&&needs.value.trim()?'auto:'+needs.value.split(',').map(t=>t.trim()).filter(Boolean).join(','):to.value,agent:agent.value.trim()}),()=>{text.value='';keep?.sent()});   // hub 1.242.0 (static/js/send-later.js)
  const keep=typeof wdDraft==='function'?wdDraft({key:'quick',fields:{text,to,agent,needs},into:form,files}):null;if(typeof wdPrompt!=='undefined')wdPrompt={keep,form,text,files};   // 1.305.0: static/js/drafts.js, use-again.js
  const list=el('div',undefined,'rows');list.id='prompt-list';
  box.append(form,list);
  form.onsubmit=busyHandler(send,async()=>{
    const tags=to.value==='auto'?needs.value.split(',').map(t=>t.trim()).filter(Boolean).join(','):'';
    if(files&&files.busy())throw Error('A file is still being added. Send again in a moment.');
    const ids=files?files.ids():[];
    const made=await api('prompt_handoff_send',{prompt:text.value,to:tags?'auto:'+tags:to.value,agent:agent.value.trim(),...(ids.length?{files:ids}:{})});
    text.value='';if(files)files.clear();keep?.sent();
    // A warning (an old client, a receiver that is not running) stays until closed: the task waits until that is fixed (hub 1.53.0).
    if(made.warning)notice('Task sent to '+made.to_label+', but it cannot be taken yet. '+made.warning,true);
    else notice(made.note||'Task sent to '+made.to_label+'.');
    await promptRefresh();
  });
  const apps=$('apps-panel');   // the classic look has no Apps panel: the end of the Connections view
  if(apps&&apps.closest('.columns'))apps.closest('.columns').after(box);else $('connections-view').append(box);
  return box;
}
// A client older than aihub-1.15 cannot take tasks: say so in the Send to list (olderVersion: static/js/connections.js).
const promptTooOld=c=>!c.client||(typeof olderVersion==='function'&&olderVersion(c.client,'aihub-1.15.0'));
function promptTargets(computers){
  const sel=$('prompt-to'),keep=sel.value,old=' · update its client to take tasks';
  sel.replaceChildren(new Option('Any computer or app',''),new Option('Auto: the hub picks (task inbox and routing)','auto'));
  const apps=new Set();
  for(const pc of computers){
    if(!pc.id){
      for(const c of pc.clients){if(c.id.startsWith('oc_'))apps.add(c.label);else sel.append(new Option(c.label+' (not bound to a computer yet)',c.id))}
      continue;
    }
    const group=document.createElement('optgroup');group.label=pc.name;
    const clients=pc.clients.filter(c=>!c.id.startsWith('oc_'));
    group.append(new Option(`${pc.name} (whole computer)`+(clients.length&&clients.every(promptTooOld)?old:''),pc.id));
    for(const c of pc.clients)group.append(new Option('only '+c.label+(promptTooOld(c)?old:''),c.id));
    sel.append(group);
  }
  if(apps.size){
    const group=document.createElement('optgroup');group.label='Apps';
    // Every approval of an app makes a new key with the same name: sending to the name reaches whichever of them checks first.
    for(const name of [...apps].sort())group.append(new Option(name.replace(/^Connector: /,''),name));
    sel.append(group);
  }
  if([...sel.options].some(o=>o.value===keep))sel.value=keep;else if(typeof wdPut==='function')wdPut(sel,keep);   // 1.305.0: never another computer than the one that was chosen
  if(typeof wdWant==='function')wdWant(sel);   // 1.305.0: the choice of before, now that it is in the list
  $('prompt-needs').parentElement.hidden=sel.value!=='auto';
}
function promptAnswer(h){
  const text=el('p',h.reply||'','note');text.style.whiteSpace='pre-wrap';text.style.overflowWrap='anywhere';
  const box=document.createElement('details');box.append(el('summary',h.status==='failed'?'Why it failed':'Answer'),text);
  if(h.reply_length>(h.reply||'').length){
    let loaded=false;
    box.ontoggle=run(async()=>{if(!box.open||loaded)return;loaded=true;text.textContent=(await api('prompt_handoff_read',{id:h.id})).reply||''});
  }
  return box;
}
function promptRow(h){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong','→ '+h.to_label),' ',pill(PROMPT_STATUS[h.status]||h.status,PROMPT_PILL[h.status]));
  const meta=el('small',undefined,'muted');meta.append(`from ${h.from_label} · `,timeEl(h.created));
  const bits=[];
  if(h.routine)bits.push('routine '+h.routine);
  if(h.agent)bits.push('agent '+h.agent);
  if(h.claimed_label)bits.push((h.status==='declined'?'declined by ':'taken by ')+h.claimed_label);
  // shown with a detail: the computer could not ask anyone (no desktop); the hint below says it in full.
  if(h.progress&&(h.status==='pending'||h.status==='claimed'))bits.push(h.progress==='shown'?(h.detail?'nobody there to ask':'asking the person there'):'running'+(h.detail?': '+h.detail:''));
  if(bits.length)meta.append(' · '+bits.join(' · '));
  const task=el('small',h.prompt,'muted');task.style.overflowWrap='anywhere';
  info.append(head,meta,task);
  if(h.caution&&typeof plantedCaution==='function')info.append(plantedCaution(h.caution));   // 1.234.0 (static/js/planted.js)
  if(h.hint){const why=el('p',h.hint,'small-note warn-text prompt-hint');why.style.overflowWrap='anywhere';info.append(why)}   // why it still waits (hub 1.53.0)
  const files=typeof rfShown==='function'?rfShown(h.files,id=>api('talk_file_read',{id})):null;if(files)info.append(files);   // hub 1.241.0
  if(h.reply)info.append(promptAnswer(h));
  row.append(icon('handoff','row-ico'),info);
  const on=promptContinue(h);if(on){const a=el('span',undefined,'row-actions');a.append(on);row.append(a);
    const keep=!h.talk&&typeof suggestButton==='function'&&(typeof portalMay!=='function'||portalMay('suggestion_look'))?suggestButton({task:h.id,client:h.claimed_by},'sm'):null;if(keep)a.append(' ',keep)}   // hub 1.253.0: what is worth keeping from it (static/js/suggestions.js)
  if(h.status==='pending'||h.status==='claimed'){
    const c=el('button','Withdraw','sm');c.type='button';
    c.onclick=busyHandler(c,async()=>{if(!await askYesNo({title:'Withdraw this task?',yes:'Withdraw task'}))return;await api('prompt_handoff_cancel',{handoff_id:h.id});await promptRefresh()});
    const a=el('span',undefined,'row-actions');a.append(c);row.append(a);
  }else if(typeof wdPrompt!=='undefined'&&wdPrompt&&wdPrompt.keep&&!h.talk&&(typeof portalMay!=='function'||portalMay('prompt_handoff_send'))){   // 1.305.0: static/js/use-again.js
    let a=row.querySelector('.row-actions');if(!a){a=el('span',undefined,'row-actions');row.append(a)}
    const b=(label,fn)=>{const x=el('button',label,'sm');x.type='button';x.onclick=busyHandler(x,()=>fn(h));return x};
    rowMore(a,'prompt-more-'+h.id,'this task',b('Use again',wdQuickAgain),...(portalMay('routine_save')?[b('Keep as a saved prompt',wdPromptKeep)]:[]));
  }
  return row;
}
/* hub 1.241.0: go on from a finished quick task (goes_on), or open the conversation it is a message of (talk); null when neither. */
function promptContinue(h){
  if(typeof talkOpen!=='function'||!(h.talk||h.goes_on)||(typeof portalMay==='function'&&!portalMay('talk_send')))return null;
  const b=el('button',h.talk?'Open conversation':'Continue','sm');b.type='button';b.title=h.talk?'It is a message of a conversation':'Write back: the agent goes on from its answer';
  b.onclick=busyHandler(b,()=>h.talk?talkOpen(h.talk):talkFromTask(h.id));return b;
}
let promptBusy=false;
async function promptRefresh(full){
  if(promptBusy||document.hidden||currentView!=='connections')return;
  if(!full&&$('prompt-list')?.querySelector('.hc-menu:not([hidden])'))return;   // 1.305.0: a row's menu is open
  promptBusy=true;
  try{
    const box=promptPanel();
    const [rows,computers]=await Promise.all([api('prompt_handoffs_list',{limit:listWant('prompt-list',20,200),waiting_first:true}),full||!$('prompt-to').options.length?api('computers_list'):null]);
    if(computers)promptTargets(computers);
    panelNote(box,null);
    const list=$('prompt-list'),open=new Set([...list.querySelectorAll('details[open]')].map(d=>d.closest('[data-id]')?.dataset.id));
    list.replaceChildren(...rows.slice(0,listN('prompt-list',20)).map(h=>{const r=promptRow(h);r.dataset.id=h.id;if(open.has(h.id)){const d=r.querySelector('details');if(d)d.open=true}return r}));
    if(!rows.length)list.append(emptyState('ill-inbox','No tasks sent yet.','Write one above: the answer shows up here.',true));
    fold(list,{keep:4,noun:'tasks',key:'prompt-list'});
    listEnd(list,{key:'prompt-list',start:20,cap:200,got:rows.length,noun:'tasks',foldKey:'prompt-list',load:async()=>{for(let i=0;i<50&&promptBusy;i++)await new Promise(r=>setTimeout(r,100));await promptRefresh()}});   // 1.231.0: the ones that wait come first, whatever their age
    box.hidden=false;
  }catch(e){panelNote(promptPanel(),e,'the quick tasks',()=>promptRefresh(true))}   // quiet on an older hub (static/js/helpers.js)
  finally{promptBusy=false}
}
setInterval(()=>promptRefresh(false),20000);
document.addEventListener('visibilitychange',()=>promptRefresh(false));
new MutationObserver(()=>promptRefresh(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
// Task inbox and routing, and routines and saved prompts, have their own scripts beside this one; loading them from here gives both looks
// the panels without a change to either page (skipped when bundled).
if(!window.__AIHUB_BUNDLED)for(const f of ['task-inbox.js','routines.js']){const s=document.createElement('script');s.src=new URL(f,document.currentScript.src).href;s.async=false;document.head.append(s)}
