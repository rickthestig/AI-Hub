/* Task templates (hub 1.244.0; hubstore/task_templates.py, docs/prompt-blanks.md): board tasks kept for later.

   - Templates over the board lists them: use one, change it, delete it (with Undo), or write a new one. Jump to has it too, and each template.
   - The Add box starts from one (board.js boardAdd calls ttAddBox): it fills Title and Detail, asks for its blanks and sets project and priority.
     What you wrote yourself is not written over; "Use the template's words" does that when you want it.
   - Save as template, in a task's own window, starts a new template from that task.
   Everything people wrote is set as text. Globals start with tt. */
let ttGot=null,ttWanted='';
const TT_HOW=[['item','The leader breaks it into tasks'],['small','One ready task, small'],['big','One ready task, big']];
const ttMay=op=>typeof portalMay!=='function'||portalMay(op);
const ttHow=t=>TT_HOW.find(x=>x[0]===(t.how==='task'?t.size:'item'))[1];
async function ttLoad(){ttGot=await api('task_templates_list');return ttGot}
function ttFull(t){return [t.title,t.detail,...t.criteria.flatMap(x=>[x.text,x.path,x.contains,x.check])].filter(Boolean).join('\n')}
function ttDialog(title,text){
  let d=$('task-templates');
  if(!d){d=el('dialog',undefined,'wide tt-dialog');d.id='task-templates';d.setAttribute('aria-labelledby','task-templates-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const head=el('div',undefined,'dialog-head'),h=el('h2',title);h.id='task-templates-title';head.append(h,el('p',text,'muted small-note'));
  const body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');d.replaceChildren(head,body,acts);
  return {d,body,acts,show:()=>{if(!d.open)openDialog(d);else if(!d.contains(document.activeElement)){const b=d.querySelector('button');if(b)b.focus()}}};
}
/* ---- the list ---- */
async function ttOpen(){
  const got=await ttLoad(),x=ttDialog('Task templates','Tasks you add often, kept with their detail, size, priority, what done means and who gets them first. Words such as {{file}} are asked for when you use one.');
  const rows=el('div',undefined,'rows');
  for(const t of got.templates)rows.append(ttRow(t));
  if(!got.templates.length)rows.append(emptyState('ill-inbox','No task templates yet.','Write one here, or open a task on the board and press Save as template.',true));
  x.body.append(rows);
  const no=bButton('Close','',async()=>shut(x.d));x.acts.append(no);
  if(ttMay('task_template_save'))x.acts.append(bButton('New template','primary',async()=>ttEdit(null)));
  x.show();
}
function ttRow(t){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),acts=el('span',undefined,'row-actions');
  head.append(el('strong',t.name),' ',pill(t.project?t.project_name||'A project':'Every project','neutral'));
  info.append(head,el('small',t.title,'muted'),el('small',[ttHow(t),t.priority!==2&&'priority: '+(BOARD_PRIORITY.find(x=>x[0]===String(t.priority))||['',''])[1].toLowerCase(),t.criteria.length&&t.criteria.length+' acceptance criteri'+(t.criteria.length===1?'on':'a'),t.agent&&(t.agent_gone?'its first agent is off the board\'s list':'first goes to '+t.agent_label),t.fields&&'asks for '+t.fields.map(f=>f.name).join(', ')].filter(Boolean).join(' · '),'muted'));
  if(ttMay('task_template_use'))acts.append(bButton('Use','sm primary',async()=>{shut($('task-templates'));ttUse(t.id)}));
  if(ttMay('task_template_save'))acts.append(bButton('Edit','sm',async()=>ttEdit(t)),bButton('Delete','sm',async()=>{
    const got=await api('task_template_delete',{id:t.id,undo:true});undoOffer(undoText(t.name),got,async()=>{await ttLoad();if($('task-templates')?.open)await ttOpen()});await ttOpen()}));
  row.append(icon('check','row-ico'),info,acts);return row;
}
function ttUse(id){ttWanted=id;boardAdd()}
/* ---- write one: t is a template to change, or what a new one starts with (Save as template) ---- */
async function ttEdit(t){
  const got=ttGot||await ttLoad(),old=t&&t.id,v=t||{criteria:[],priority:2},x=ttDialog(old?'Change the template':'New task template',old?'Tasks added from it before stay as they are.':'Write {{file}} or {{goal}} where something differs each time: you are asked for it when you use the template.');
  const form=el('form'),name=bInput(v.name,'Bug fix',80),title=bInput(v.title,'Fix {{what}} in {{file}}',200),detail=bArea(v.detail,'What to do, what it is for, what to look at first',8000);
  const where=bSelect([['','Every project'],...bProjects()],v.project||'');if(v.project&&where.value!==v.project){where.append(new Option(v.project_name||v.project,v.project));where.value=v.project}
  const how=bSelect(TT_HOW,v.how==='task'?v.size:'item'),prio=bSelect(BOARD_PRIORITY,String(v.priority||2));
  const agent=bSelect([['','The board picks'],...got.agents.map(a=>[a.id,a.label])],v.agent||'');if(v.agent&&agent.value!==v.agent){agent.append(new Option('An agent that is off the list',v.agent));agent.value=v.agent}
  const marks=bArea(acLines(v.criteria||[]),'One a line, for example: the login page is covered by a test',4000);
  name.required=title.required=true;
  const lines=()=>marks.value.split('\n').map(s=>s.trim()).filter(Boolean).map(acRead);
  const blanks=pbEditor({text:()=>ttFull({title:title.value,detail:detail.value,criteria:lines()}),fields:v.fields||undefined,fresh:!old});
  for(const i of [title,detail,marks])i.addEventListener('input',blanks.sync);
  const pair=el('div',undefined,'field-pair'),two=el('div',undefined,'field-pair');pair.append(bField('Name',name),bField('For',where));two.append(bField('How it is done',how),bField('Priority',prio),bField('First goes to',agent));
  form.append(pair,bField('Title of the task',title),bField('Detail',detail),two,el('p','When that agent cannot take it, another one does. Your routing rules, limits and pauses still decide.','muted small-note'),bField('What done means',marks),blanks.box);
  x.body.append(form);
  const go=el('button',old?'Save template':'Add template','primary');go.type='submit';go.setAttribute('form','task-template-form');form.id='task-template-form';
  const back=bButton('Back','',async()=>ttOpen());x.acts.append(back,go);
  form.onsubmit=busyHandler(go,async()=>{
    const s=await api('task_template_save',{...(old?{id:old}:{}),name:name.value,title:title.value,detail:detail.value,project_id:where.value,how:how.value==='item'?'item':'task',size:how.value==='item'?'small':how.value,
      priority:+prio.value,criteria:lines(),agent:agent.value,fields:blanks.any()?blanks.fields():null});
    notice(`Saved the template "${s.name}". Use it from Add on the board.`);await ttOpen();
  });
  x.show();name.focus();
}
/* ---- the Add box: {box, on(), add(sent), oneTask(fn)}; at holds its title, detail, proj and prio inputs ---- */
function ttAddBox(at){
  const box=el('div',undefined,'tt-add'),pick=document.createElement('select'),info=el('p','','muted small-note'),ask=el('div'),own=el('p',undefined,'muted small-note');
  const line=bField('Start from a template',pick);box.append(line,ask,info,own);box.hidden=true;own.hidden=true;info.hidden=true;
  let now=null,form=null,one=()=>{};const auto={title:'',detail:''};
  if(!ttMay('task_template_use'))return {box,on:()=>false,oneTask(){}};
  const mine=k=>at[k].value===''||at[k].value===auto[k];
  const words=(over)=>{   // the template's words with the blanks as they are now; a box with your own words in it is left alone
    if(!now)return;const w=form?form.words():new Map();
    for(const k of ['title','detail'])if(over||mine(k))at[k].value=auto[k]=pbFill(now[k],w);
    own.hidden=mine('title')&&mine('detail');
  };
  const take=t=>{
    for(const k of ['title','detail']){if(at[k].value===auto[k])at[k].value='';auto[k]=''}   // the words of the one before go, yours stay
    now=t;form=null;ask.replaceChildren();info.hidden=!t;own.hidden=true;one(!!t&&t.how==='task');
    if(!t)return;
    if(t.project&&[...at.proj.options].some(o=>o.value===t.project)&&at.proj.value!==t.project){at.proj.value=t.project;if(at.proj.onchange)at.proj.onchange()}
    at.prio.value=String(t.priority);
    if(t.fields){
      form=pbForm(t.fields,{},()=>words());ask.append(form.box);const f=form,id=t.id;
      Promise.all([api('task_template_last',{id}).catch(()=>({answers:{}})),f.ready()]).then(([a])=>{if(form!==f)return;f.set(a.answers||{});if(at.proj.value)f.put('project',at.proj.value);words()});
    }
    info.replaceChildren(ttHow(t)+'.'+(t.agent&&!t.agent_gone?' It first goes to '+t.agent_label+'.':t.agent_gone?' The agent it first went to is off the board\'s list, so the board picks.':'')+(t.criteria.length?' What done means: '+t.criteria.map(x=>x.text).join('; ')+'.':''));
    words();
  };
  own.append('You changed the text, so the blanks no longer fill it in. ');{const b=el('button',"Use the template's words",'link-button');b.type='button';b.onclick=()=>{words(true);own.hidden=true};own.append(b)}
  for(const k of ['title','detail'])at[k].addEventListener('input',()=>{own.hidden=!now||mine('title')&&mine('detail')});
  pick.onchange=()=>take((ttGot?.templates||[]).find(t=>t.id===pick.value)||null);
  const want=ttWanted;ttWanted='';
  ttLoad().then(got=>{
    const hub=got.templates.filter(t=>!t.project),by=new Map();for(const t of got.templates)if(t.project)by.set(t.project_name,[...(by.get(t.project_name)||[]),t]);
    pick.replaceChildren(new Option('No template',''),...hub.map(t=>new Option(t.name,t.id)),...[...by].flatMap(([p,l])=>l.map(t=>new Option(t.name+' ('+p+')',t.id))));
    box.hidden=!got.templates.length;
    if(want&&got.templates.some(t=>t.id===want)){pick.value=want;take(got.templates.find(t=>t.id===want));if(form)form.focus()}
  }).catch(()=>{});   // without them the box adds a task as it always did
  return {box,on:()=>!!now,oneTask:fn=>{one=fn;fn(!!now&&now.how==='task')},add:async sent=>{
    const open=form?form.missing():[];if(open.length){form.focus(open[0]);throw Error('Fill in '+open.join(', ')+' first.')}
    const {title,detail,kind,...more}=sent;
    return api('task_template_use',{id:now.id,values:form?form.values():{},title,detail,add:more});
  }};
}
/* ---- Save as template, in a task's own window ---- */
if(typeof window.boardOpen==='function'){
  const f=window.boardOpen;
  window.boardOpen=async function(id,...rest){
    const got=await f.call(this,id,...rest),acts=$('board-task-actions');
    if(got===false||boardWanted!==id||!acts||!ttMay('task_template_save')||acts.querySelector('.tt-save'))return got;
    acts.append(bButton('Save as template','tt-save',async()=>{
      const t=await api('board_task_get',{id});
      await ttEdit({name:Array.from(t.title).slice(0,80).join(''),title:t.title,detail:t.detail||'',project:t.project||'',project_name:(bProjects().find(p=>p[0]===t.project)||[])[1],how:t.kind==='product'?'item':'task',size:t.size||'small',
        priority:t.priority||2,criteria:t.acceptance?.criteria||[],fields:undefined});
    }));
    return got;
  };
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>ttMay('task_templates_list')?[{label:'Task templates',hint:'Board',run:()=>{view('board');ttOpen()}},
  ...(ttMay('task_template_use')?(ttGot?.templates||[]).map(t=>({label:'New task from: '+t.name,hint:'Task template',run:()=>{view('board');ttUse(t.id)}})):[])]:[]);
