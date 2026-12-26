/* Rename a project and edit its description (hub 1.218.0, audit Q-33; hubstore/projects.py project_rename).
   - "Edit name and description" sits by the project's heading and in its Settings tab (Name and description), for the people who may:
     the hub's owners, and on a hub for more than one person a maintainer of the project.
   - It opens a pop-up with the two fields. What is wrong is said in the pop-up, under the field, before anything is sent; the hub's own
     refusal is shown there too and what was typed stays.
   - After Save the heading, the tab's title, the list of projects, the resume prompt and the file explorer's first crumb change at once.
   The project's id never changes. Names are shown only as text. */
const PR_NAME_MAX=120,PR_DESCRIPTION_MAX=10000;
const prLength=s=>[...String(s)].length;   // characters as the hub counts them, so a name with emoji is judged the same on both sides
const prSame=s=>String(s||'').trim().split(/\s+/).join(' ').toLowerCase();
/* What the two fields would change and what is wrong with them. cur: {id, name, description}; others: the hub's projects (for the note about
   a name another project already has, which is allowed). Answers {ok, errors: {name, description}, args, changed, hint}. */
function prCheck(name,description,cur,others){
  const n=String(name==null?'':name).trim(),d=String(description==null?'':description),errors={},args={};
  if(!n)errors.name='Give the project a name.';
  else if(prLength(n)>PR_NAME_MAX)errors.name=`A name is at most ${PR_NAME_MAX} characters. This one has ${prLength(n)}.`;
  if(prLength(d)>PR_DESCRIPTION_MAX)errors.description=`A description is at most ${PR_DESCRIPTION_MAX.toLocaleString()} characters. This one has ${prLength(d).toLocaleString()}.`;
  if(n!==String(cur.name||''))args.name=n;
  if(d!==String(cur.description||''))args.description=d;
  let hint='';
  if(args.name&&!errors.name&&prSame(n)!==prSame(cur.name)&&(others||[]).some(p=>p&&p.id!==cur.id&&!p.archived&&prSame(p.name)===prSame(n)))
    hint='Another project already has this name. That is allowed: the two keep different ids.';
  return {ok:!errors.name&&!errors.description,errors,args,changed:Object.keys(args),hint};
}
/* Who sees the button. Owners (the hub's own account, a co-owner) always; another hub admin only when they are a maintainer of this project,
   which is what the hub checks for their call. who: portalWho()'s answer; members: project_members' list. */
function prMay(who,members){
  if(typeof portalMay!=='function'||portalMay('project_rename',who))return true;
  return !!(who&&who.user&&Array.isArray(members)&&members.some(m=>m&&m.user===who.user&&m.effective==='maintainer'&&!m.disabled));
}
function prSaid(was,p,changed){
  if(changed.includes('name'))return `Renamed ${was} to ${p.name}.`+(changed.includes('description')?' The description changed too.':'');
  return changed.length?'Description saved.':'Nothing changed.';
}
/* Everything on screen that shows the name or the description. p: the hub's answer. */
function prApply(p){
  if(typeof projects!=='undefined'&&Array.isArray(projects))for(const x of projects)if(x&&x.id===p.id){x.name=p.name;x.description=p.description}
  if(typeof current!=='undefined'&&current&&current.id===p.id){
    current.name=p.name;current.description=p.description;
    const h=$('project-name'),d=$('project-description'),r=$('resume');
    if(h)h.textContent=p.name;
    if(d){if(typeof projectAbout==='function')projectAbout(p.description);else d.textContent=p.description}
    if(r&&typeof resumeText==='function'){try{r.textContent=resumeText()}catch(e){}}
    if(typeof fxp!=='undefined'&&fxp&&typeof fxp.render==='function'){try{fxp.render()}catch(e){}}   // the file explorer's first crumb is the project's name
  }
  if(typeof polishTitle==='function'){try{polishTitle()}catch(e){}}                 // the tab's title
  if(typeof renderProjects==='function'){try{renderProjects(false)}catch(e){}}      // the Projects list, drawn again from what we hold
}
/* ---- The pop-up ---- */
let prBox=null,prFor=null,prTried=false;
function prField(label,input,id){
  const wrap=el('label',label),msg=el('p','','pr-msg');
  input.id=id;msg.id=id+'-msg';msg.hidden=true;input.setAttribute('aria-describedby',msg.id);
  wrap.append(input);
  return {wrap,input,msg};
}
function prDialog(){
  if(prBox)return prBox;
  const d=el('dialog',undefined,'pr-dialog'),form=el('form'),title=el('h2','Edit name and description');
  title.id='pr-title';d.setAttribute('aria-labelledby','pr-title');form.noValidate=true;   // our own words, shown in the pop-up, instead of the browser's bubble
  const nameIn=el('input');nameIn.maxLength=PR_NAME_MAX;nameIn.required=true;nameIn.autocomplete='off';
  const descIn=el('textarea');descIn.maxLength=PR_DESCRIPTION_MAX;descIn.rows=4;
  const name=prField('Name',nameIn,'pr-name'),desc=prField('Description',descIn,'pr-description');
  const hint=el('p','','muted small-note pr-hint');hint.hidden=true;hint.setAttribute('aria-live','polite');
  const keeps=el('p',undefined,'muted small-note pr-keeps'),idText=el('code','');
  keeps.append('The project keeps its id, ',idText,', so computers, links and deployments carry on. Folders on your computers and text that is already written, such as a README title or a sent alert, keep the old name.');
  const problem=el('p','','pr-problem');problem.hidden=true;problem.setAttribute('role','alert');
  const cancel=el('button','Cancel','ghost'),save=el('button','Save','primary');cancel.type='button';save.type='submit';
  const actions=el('div',undefined,'actions');actions.append(cancel,save);
  form.append(title,name.wrap,name.msg,hint,desc.wrap,desc.msg,keeps,problem,actions);d.append(form);if(typeof pgFields==='function')pgFields(keeps);   // 1.295.0: group, colour and mark (static/js/project-groups.js)
  cancel.onclick=()=>prClose();
  d.oncancel=e=>{if(e&&e.preventDefault)e.preventDefault();prClose()};            // Escape closes it the way the other pop-ups close
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return typeof withBusy==='function'?withBusy(save,prSave):prSave()};
  nameIn.oninput=descIn.oninput=()=>{problem.hidden=true;prShow(prRead())};
  document.body.append(d);
  prBox={d,form,name,desc,hint,idText,problem,cancel,save};
  return prBox;
}
function prRead(){return prCheck(prBox.name.input.value,prBox.desc.input.value,prFor,typeof projects!=='undefined'?projects:[])}
// Say what is wrong under each field. Before the first Save only a name that is too long or a note is shown, so an empty box is not scolded while it is typed in.
function prShow(got){
  for(const [key,f] of [['name',prBox.name],['description',prBox.desc]]){
    const text=got.errors[key]&&(prTried||key==='description'||prBox.name.input.value.trim())?got.errors[key]:'';
    f.msg.textContent=text;f.msg.hidden=!text;
    if(text)f.input.setAttribute('aria-invalid','true');else f.input.removeAttribute('aria-invalid');
  }
  prBox.hint.textContent=got.hint;prBox.hint.hidden=!got.hint;
  return got;
}
function prOpen(){
  if(typeof current==='undefined'||!current)return;
  const b=prDialog();
  prFor={id:current.id,name:current.name,description:current.description||''};prTried=false;
  b.name.input.value=prFor.name;b.desc.input.value=prFor.description;b.idText.textContent=prFor.id;if(typeof pgFields==='function')pgFields().fill(prFor.id);
  b.problem.hidden=true;b.problem.textContent='';
  prShow(prRead());
  if(typeof openDialog==='function')openDialog(b.d);else b.d.showModal();
  b.name.input.focus();if(typeof b.name.input.select==='function')b.name.input.select();
}
function prClose(){if(!prBox)return;if(typeof shut==='function')shut(prBox.d);else prBox.d.close()}
async function prSave(){
  const b=prBox,cur=prFor;prTried=true;
  const got=prShow(prRead());
  if(!got.ok){(got.errors.name?b.name.input:b.desc.input).focus();return false}
  const looks=typeof pgFields==='function'?pgFields():null,look=looks&&looks.changed();
  if(look&&!looks.ok())return false;
  if(!got.changed.length&&!look){prClose();notice('Nothing changed.');return true}
  let p;
  try{if(look)await pgFieldsSave(cur.id,look);if(!got.changed.length){prClose();notice('Saved.');return true}p=await api('project_rename',{project_id:cur.id,...got.args})}
  catch(e){
    // The hub said no, or could not be reached: say it here and keep what was typed. Saving the same text again is safe.
    b.problem.textContent=(e&&e.unreachable?'Not saved yet. ':'Not saved. ')+((e&&e.message)||'The hub did not answer.')+(e&&e.unreachable?' What you typed is kept: press Save again.':'');
    b.problem.hidden=false;
    return false;
  }
  prApply(p);prClose();
  notice(prSaid(cur.name,p,p.changed||got.changed));
  if(typeof refresh==='function')refresh().catch(()=>{});   // the list as the hub has it now
  return true;
}
/* ---- The buttons: by the heading and in the Settings tab ---- */
function prButton(id,cls){
  const b=el('button','Edit name and description',cls);b.type='button';b.id=id;b.hidden=true;b.onclick=()=>prOpen();
  return b;
}
function prPlace(){
  if($('project-edit'))return;
  const meta=document.querySelector('.project-heading .ph-meta');
  if(meta)meta.append(prButton('project-edit','sm'));   // from there projectMenu (static/js/actions.js) takes it into the header's More (hub 1.286.0)
  if(typeof projectMenu==='function')projectMenu();
  const danger=$('project-danger');
  if(danger&&!$('project-rename-panel')){
    const panel=el('article',undefined,'panel');panel.id='project-rename-panel';panel.hidden=true;
    const actions=el('div',undefined,'actions start');actions.append(prButton('settings-project-edit',''));
    panel.append(el('h3','Name and description'),el('p','Change what this project is called and how it is described. Its id, files, history and settings stay as they are.','muted small-note'),actions);
    danger.parentNode.insertBefore(panel,danger);
  }
}
let prSeq=0;
async function prSync(){
  prPlace();
  const seq=++prSeq,id=typeof current!=='undefined'&&current?current.id:null;
  const show=on=>{for(const x of ['project-edit','settings-project-edit','project-rename-panel']){const n=$(x);if(n)n.hidden=!on}};
  if(!id)return show(false);
  const who=typeof portalWho==='function'?await portalWho():null;
  if(seq!==prSeq)return;
  if(prMay(who))return show(true);
  show(false);
  if(!who||!who.user||who.mode!=='multi')return;
  let members=null;
  try{members=(await api('project_members',{project_id:id})).members}catch(e){}
  if(seq===prSeq)show(prMay(who,members));
}
function prStart(){
  if(typeof document==='undefined'||!$('project-name'))return;
  prPlace();
  const f=window.renderDetail;
  if(typeof f==='function')window.renderDetail=function(...args){const r=f.apply(this,args);prSync().catch(()=>{});return r};
}
if(typeof window!=='undefined'&&!window.projectRenameNoStart)prStart();
