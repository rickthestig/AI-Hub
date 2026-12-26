/* Type it once (hub 1.305.0; docs/my-words.md): Use again on a finished task and on a quick task, Keep it as a saved prompt, which project a new task starts
   with, the tab a project opens on, and the mark on Overview when something there needs a look.
   What must hold here:
   - Use again only fills in the box that is there for it. Nothing goes out before Add or Send, and what stands in a box is replaced only after a yes.
   - Files go along as copies (request_files_again); the ones the hub no longer has are counted in the box's own line.
   - A new task's project: the one you are in, else the Board's filter, else the one you used last; a draft keeps its own. It stands beside Add in words.
   - An address decides: #project/<id> is Overview. Only a press opens the tab you used last, in this browser, for your account.
   Top-level names start with wd, as in drafts.js. */
const WD_LAST='aihub.add.project',WD_PANES='aihub.project.panes',WD_PANES_MOST=200;
let wdLinked=false;
/* ---- Use again: a task ---- */
async function wdFilesAgain(files){
  if(!files||!files.length)return {files:[],gone:0};
  return api('request_files_again',{files:files.map(f=>f.id)}).catch(e=>({files:[],gone:files.length,why:e.message}));
}
async function wdTaskAgain(t){
  const had=wdDraftGet('again:'+t.id),got=had?{files:[],gone:0}:await wdFilesAgain(t.files),settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
  boardAdd({given:{keep:'again:'+t.id,fresh:()=>wdTaskAgain(t),title:t.title,detail:t.detail||'',project:t.project||'',priority:t.priority,files:got.files,settings,
    note:'As it was the last time. Change what you like: nothing is made until you press Add.'+(got.gone?' '+countNoun(got.gone,'file')+' of it could not come along: add '+(got.gone===1?'it':'them')+' again.':''),
    send:sent=>api('board_task_add',sent),
    done:async n=>{notice(n.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');if(currentView==='board')await boardRefresh()}}});
}
/* ---- a quick task: back in the form (static/js/prompt-handoffs.js keeps the form's draft in wdPrompt) ---- */
let wdPrompt=null;   // {keep: wdDraft's answer, form, text}
function wdSentTo(h){   // the menu names an app by its name, the hub by label:<name>
  const to=String(h.to_device||''),src=$('prompt-to');if(to==='route'||to.startsWith('auto'))return 'auto';
  if(to.startsWith('label:')&&src)return ([...src.options].find(o=>'label:'+o.value.toLowerCase()===to)||{value:to}).value;
  return to;
}
function wdNeeds(h){return (h.route&&h.route.needs||[]).join(', ')}   // the tags it asked for: without them it could go to a computer it was not meant for
async function wdQuickAgain(h){
  if(!wdPrompt)return;
  if(wdPrompt.text.value.trim()&&!await askYesNo({title:'Replace what is in the box?',text:'It holds a task you have not sent.',yes:'Replace it'}))return;
  const whole=h.prompt_length>h.prompt.length?await api('prompt_handoff_read',{id:h.id}):h,got=await wdFilesAgain(h.files);
  if(wdPrompt.files){wdPrompt.files.clear();if(got.files.length)wdPrompt.files.have(got.files)}
  wdPrompt.keep.put({text:whole.prompt,to:wdSentTo(h),agent:h.agent||'',needs:wdNeeds(h)});const to=$('prompt-to'),lost=!!(to&&to.dataset&&to.dataset.want!==undefined);
  wdPrompt.form.scrollIntoView({block:'start'});wdPrompt.text.focus({preventScroll:true});
  notice('It is in the box again. Nothing is sent until you press Send task.'+(lost?' Where it went is not in the list now: choose where it goes.':'')+(got.gone?' '+countNoun(got.gone,'file')+' could not come along.':''));
}
/* Send it again and again: the form of a routine or saved prompt, filled in. */
async function wdPromptKeep(h){
  const whole=h.prompt_length>h.prompt.length?await api('prompt_handoff_read',{id:h.id}):h,add=$('routine-new');if(!add)throw Error('Routines are not here yet. Try again in a moment.');
  let form=add.querySelector('form');
  if(form&&form.wdKeep&&form.wdKeep.has()&&!await askYesNo({title:'Replace what is in the form?',text:'The new routine holds something you have not saved.',yes:'Replace it'}))return;
  if(!form){form=routineForm(null,()=>{add.open=false;add.querySelector('form')?.remove()});add.append(form);
    if(form.wdKeep&&form.wdKeep.has()&&!await askYesNo({title:'Replace what is in the form?',text:'The new routine holds something you have not saved.',yes:'Replace it'})){add.open=true;return}}
  add.open=true;if(form.wdKeep)form.wdKeep.put({text:whole.prompt,to:wdSentTo(h),agent:h.agent||'',needs:wdNeeds(h)});
  add.scrollIntoView({block:'start'});form.querySelector('input')?.focus({preventScroll:true});
}
/* ---- which project a new task starts with ---- */
function wdProject(){   // [id, why]; '' when none is known
  if(currentView==='detail'&&typeof current==='object'&&current&&current.id)return current.id;
  if(currentView==='board'&&typeof bfNow==='object'&&bfNow.project)return bfNow.project==='(none)'?'':bfNow.project;
  return typeof prefGet==='function'?String(prefGet(WD_LAST,'')||''):'';
}
function wdProjectUsed(id){if(typeof prefSet==='function'&&prefGet(WD_LAST,'')!==(id||''))prefSet(WD_LAST,id||'')}
/* Beside Add: where it goes, in words. home: a project must be chosen there. Gives {node, draw}. */
function wdGoes(proj,home){
  const node=el('span',undefined,'wd-goes small-note');node.setAttribute('role','status');
  const draw=()=>{const o=proj.options[proj.selectedIndex],name=proj.value&&o?o.textContent:'';
    node.replaceChildren();if(!name){node.textContent=home?'Choose a project':'In no project: what agents make is not saved in one';return}
    const b=el('strong',name);if(typeof pgBefore==='function')pgBefore(b,proj.value);node.append('In ',b)};
  draw();proj.addEventListener('change',draw);return {node,draw};
}
/* ---- the tab a project opens on ---- */
function wdPanes(){const v=typeof prefGet==='function'?prefGet(WD_PANES,null):null;return Array.isArray(v)?v.filter(x=>Array.isArray(x)&&x.length===2):[]}
function wdPane(id,revision){
  if(wdLinked||revision!==undefined)return 'overview';
  const got=wdPanes().find(x=>x[0]===id),b=got&&$('tab-'+got[1]);return b&&!b.hidden&&b.dataset.pane===got[1]?got[1]:'overview';
}
/* For a press that is about something on Overview (a failed deploy, work not saved). */
function wdOverview(id){wdLinked=true;try{return openProject(id)}finally{wdLinked=false}}
function wdPaneUsed(pane){   // a press on a tab of its page: static/js/detail.js
  if(typeof current!=='object'||!current||!current.id||typeof prefSet!=='function')return;
  const rest=wdPanes().filter(x=>x[0]!==current.id);prefSet(WD_PANES,[...(pane==='overview'?[]:[[current.id,pane]]),...rest].slice(0,WD_PANES_MOST));
}
/* ---- the mark on Overview ---- */
function wdLookDraw(){
  const tab=$('tab-overview');if(!tab)return;
  const here=id=>{const n=$(id);return !!n&&!n.hidden},un=$('unsaved-overview'),work=$('board-work-panel');
  const on=here('again-overview')||here('app-errors-overview')||!!un&&!un.hidden&&un.classList.contains('is-waiting')||!!work&&!work.hidden&&+(work.dataset.needs||0)>0;
  let m=tab.querySelector('.wd-look');if(on===!!m)return;
  if(!on)return m.remove();
  m=el('span',undefined,'wd-look');m.append(el('span',', something there needs a look','sr-only'));m.title='Something there needs a look';tab.append(m);if(typeof moveTabIndicator==='function')moveTabIndicator();
}
if(typeof MutationObserver==='function'&&typeof document.getElementById==='function'){
  const pane=document.getElementById('pane-overview');let later=0;
  if(pane)new MutationObserver(()=>{if(!later)later=setTimeout(()=>{later=0;wdLookDraw()},150)}).observe(pane,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden','class','data-needs']});
}
