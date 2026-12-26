/* Copy this project (hub 1.255.0; hubstore/project_copy.py, docs/copy-a-project.md), beside Edit name and description, for the hub's owners.
   - The box asks for a name, the revision and whether the memories go along, and says in two short lists what comes along and what starts empty or off.
     The hub works both out (project_copy_plan); nothing is made until Copy is pressed.
   - One request id for what the box says now (projectCopy.ask): a double press, or a press after an answer that got lost, makes one copy.
   - Cancel while the copy is on its way closes the box and moves nobody: a message says what became of it, with Undo.
   - Then the copy opens, with Undo in the message. Under its title: "A copy of Thesis, revision 41."
   Every top-level name starts with projectCopy. Names are shown only as text. */
const projectCopy={box:null,plan:null,ask:'',seq:0,note:0,opens:0};
function projectCopyId(){const a=new Uint8Array(12);crypto.getRandomValues(a);return 'copy-'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
function projectCopyMay(op,who){return typeof portalMay!=='function'||portalMay(op,who)}
function projectCopyBox(){
  if(projectCopy.box)return projectCopy.box;
  const d=el('dialog',undefined,'pr-dialog project-copy'),form=el('form'),h=el('h2','Copy this project'),name=el('input'),rev=el('select'),mem=el('input'),memL=el('label',undefined,'project-copy-tick'),memT=el('span');
  h.id='project-copy-title';d.setAttribute('aria-labelledby',h.id);form.noValidate=true;name.maxLength=120;name.autocomplete='off';name.id='project-copy-name';rev.id='project-copy-revision';mem.type='checkbox';mem.checked=true;
  const nameL=el('label','Name'),revL=el('label','Revision'),said=el('p','','pr-msg'),lists=el('div',undefined,'project-copy-lists'),problem=el('p','','pr-problem'),acts=el('div',undefined,'actions'),cancel=el('button','Cancel','ghost'),go=el('button','Copy','primary');
  said.id='project-copy-said';said.hidden=true;name.setAttribute('aria-describedby',said.id);lists.setAttribute('aria-live','polite');problem.hidden=true;problem.setAttribute('role','alert');
  nameL.append(name);revL.append(rev);memL.append(mem,memT);cancel.type='button';go.type='submit';acts.append(cancel,go);
  form.append(h,nameL,said,revL,memL,lists,problem,acts);d.append(form);
  const changed=()=>{projectCopy.ask=projectCopyId();problem.hidden=true};
  name.oninput=()=>{changed();said.hidden=true;name.removeAttribute('aria-invalid')};mem.onchange=changed;
  rev.onchange=()=>{changed();projectCopyPlan(+rev.value).catch(e=>projectCopyWrong(e.message))};
  cancel.onclick=()=>shut(d);d.oncancel=e=>{if(e&&e.preventDefault)e.preventDefault();shut(d)};
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return withBusy(go,projectCopySend)};
  document.body.append(d);
  return projectCopy.box={d,name,rev,mem,memL,memT,said,lists,problem,go};
}
function projectCopyWrong(text){const b=projectCopy.box;b.problem.textContent=text;b.problem.hidden=false}
async function projectCopyOpen(){
  if(!current)return;
  const id=current.id,at=current.selected_revision,plan=await api('project_copy_plan',{project_id:id,revision:at});
  if(!current||current.id!==id)return;
  const b=projectCopyBox();++projectCopy.seq;++projectCopy.opens;b.go.disabled=false;projectCopy.ask=projectCopyId();b.name.value=plan.name;b.mem.checked=true;b.problem.hidden=true;b.said.hidden=true;b.name.removeAttribute('aria-invalid');
  b.rev.replaceChildren(...plan.revisions.map(r=>new Option(r.revision+(r.revision===plan.latest?', the latest':'')+(r.name?': '+r.name:r.summary?': '+r.summary:''),String(r.revision))));b.rev.value=String(plan.revision);
  projectCopyDraw(plan);openDialog(b.d);b.name.focus();if(typeof b.name.select==='function')b.name.select();
}
async function projectCopyPlan(revision){   // another revision: what comes along may be another number of files
  const mine=++projectCopy.seq,plan=await api('project_copy_plan',{project_id:projectCopy.plan.project,revision});
  if(mine===projectCopy.seq)projectCopyDraw(plan);
}
function projectCopyDraw(plan){
  const b=projectCopy.box,part=(title,rows)=>{const box=el('div'),ul=el('ul');ul.append(...rows.map(x=>el('li',x)));box.append(el('h3',title),ul);return box};
  projectCopy.plan=plan;b.memL.hidden=!plan.memories;b.memT.textContent=`Its memories, ${plan.memories}`;
  b.lists.replaceChildren(part('Comes along',plan.along),part('Starts empty or off',plan.starts),...plan.notes.map(t=>el('p',t,'muted small-note')));
}
async function projectCopySend(){
  const b=projectCopy.box,plan=projectCopy.plan,name=b.name.value.trim();b.problem.hidden=true;
  if(!name){b.said.textContent='Give the copy a name.';b.said.hidden=false;b.name.setAttribute('aria-invalid','true');b.name.focus();return}
  let got;const mine=projectCopy.opens,here=()=>b.d.open&&mine===projectCopy.opens;   // false once Cancel was pressed, or the box was opened again
  try{got=await api('project_copy',{project_id:plan.project,name,revision:+b.rev.value,memories:b.mem.checked&&!!plan.memories,request_id:projectCopy.ask})}
  catch(e){
    if(here())projectCopyWrong(e&&e.unreachable?'The hub did not answer. Press Copy again: it makes one copy, not two.':'Not copied. '+(e&&e.message||'The hub did not say why.'));
    else notice(e&&e.unreachable?`The hub did not answer. Look under Projects whether ${name} was made.`:`${name} was not made. `+(e&&e.message||'The hub did not say why.'),true);
    return;
  }
  const stay=!here();if(!stay)shut(b.d);
  notice(stay?`${got.name} was made before you cancelled. It is under Projects.`:`Made ${got.name}, a copy of revision ${got.source_revision}.`,false,got.undo?{ms:typeof UNDO_MS==='number'?UNDO_MS:10000,action:{label:'Undo',run:()=>projectCopyUndo(got,plan.project)}}:undefined);
  if(!stay)await openProject(got.id);if(typeof refresh==='function')refresh().catch(()=>{});
}
async function projectCopyUndo(got,source){
  await api('undo_restore',{id:got.undo});notice(`${got.name} is gone again.`);
  if(currentView==='detail'&&current&&current.id===got.id)await openProject(source);
  if(typeof refresh==='function')refresh().catch(()=>{});
}
/* ---- the buttons, and the line under a copy's title ---- */
function projectCopyPlace(){
  if($('project-copy'))return;
  const make=(id,cls)=>{const b=el('button','Copy this project',cls);b.type='button';b.id=id;b.hidden=true;b.onclick=busyHandler(b,projectCopyOpen);return b};
  const edit=$('project-edit'),meta=document.querySelector('.project-heading .ph-meta'),more=$('settings-project-edit');
  if(edit)edit.after(make('project-copy','sm'));else if(meta)meta.append(make('project-copy','sm'));
  if(more)more.after(make('settings-project-copy',''));
  if(typeof projectMenu==='function')projectMenu();   // into the header's More
}
async function renderProjectCopy(){   // with the rest of a project's page (static/js/handoffs.js renderDetailExtras)
  if(!current||!$('project-description'))return;
  projectCopyPlace();
  const mine=++projectCopy.note,id=current.id,show=on=>{for(const x of ['project-copy','settings-project-copy']){const n=$(x);if(n)n.hidden=!on}};let line=$('project-copied-from');
  if(line&&line.dataset.project!==id)line.hidden=true;show(false);
  const who=typeof portalWho==='function'?await portalWho():null;if(mine!==projectCopy.note||!current||current.id!==id)return;
  show(projectCopyMay('project_copy',who)&&current.revision>0);
  const from=projectCopyMay('project_copy_of',who)?await api('project_copy_of',{project_id:id}).catch(()=>null):null;if(mine!==projectCopy.note||!current||current.id!==id)return;
  if(!from){show(false);if(line)line.hidden=true;return}   // an older hub, or a person who may not
  if(!from.copy){if(line)line.hidden=true;return}
  if(!line){line=el('p',undefined,'muted small-note');line.id='project-copied-from';$('project-description').after(line)}
  line.dataset.project=id;line.hidden=false;
  let name=from.hidden?'a project you are not a member of':'a project that was deleted since';if(from.source){name=el('a',from.source_name);name.href='#project/'+encodeURIComponent(from.source)}
  line.replaceChildren('A copy of ',name,`, revision ${from.source_revision}. Changes here do not go back by themselves.`);
}
