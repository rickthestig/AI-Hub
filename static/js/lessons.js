/* The lessons loop (hub 1.119.0, hubstore/lessons.py, docs/lessons.md): Board, Lessons. What board reviews keep asking agents to fix waits
   here as a lesson to keep (as it is, or edited) as a memory of its project, a hub-wide memory or a "Lessons from reviews" section of a
   skill, or to drop. Nothing is kept by itself unless the setting "Keep by themselves" says so (off by default). Owners decide and change
   the settings (a fresh sign-in); auditors and security admins read. Every top-level name starts with lessons or LESSONS. */
const LESSONS_TARGETS=[['rule','A rule for agents in this project'],['memory',"This project's memories"],['hub_memory','Every project (a hub-wide memory)'],['skill','A skill in the skill store']];
const LESSONS_AUTO={off:'Off: a person keeps or drops each one',project_memories:"Project memories only: a lesson for a project's memories is kept by itself",
  memories_and_skills:'Memories and skills: every lesson is kept by itself where it was suggested'};
const LESSONS_SOURCE={review:'a review',owner:'your own fix',person:'your words in a review',failure:'a failed try'};
let lessonsBusy=false,lessonsFocusId='';
function lessonsButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function lessonsPanel(){
  let box=$('board-lessons');
  if(box)return box;
  const view=$('board-view');if(!view)return null;
  box=el('article',undefined,'panel');box.id='board-lessons';box.hidden=true;
  const head=el('div',undefined,'panel-heading'),t=el('div');
  t.append(el('h2','Lessons and suggestions'),el('p','When reviews keep asking agents to fix the same thing, it waits here as a lesson. What you ask for yourself in a review waits here at once. Keep it as a rule for agents, as a memory or in a skill so agents stop repeating the mistake, edit it first, or drop it. Kept lessons are also named in the board\'s prompts for that project. Nothing is kept by itself unless you turn that on below.','muted small-note'));
  const acts=el('div',undefined,'actions');acts.append(lessonsButton('Look now','',()=>lessonsRefresh(true)));
  head.append(t,acts);
  const sum=el('p','','muted small-note');sum.id='lessons-summary';
  const list=el('div',undefined,'rows');list.id='lessons-list';list.setAttribute('role','list');
  const settings=document.createElement('details');settings.id='lessons-settings';settings.append(el('summary','Settings'),el('div'));
  const sug=el('section');sug.id='suggestions';sug.setAttribute('aria-label','Suggestions from finished sessions');   // hub 1.253.0 (static/js/suggestions.js)
  const once=document.createElement('details');once.id='lessons-once';once.hidden=true;once.append(el('summary','Seen once'),el('div',undefined,'rows'));   // 1.263.0: what a review asked for too few times to be offered yet
  const recent=document.createElement('details');recent.id='lessons-recent';recent.append(el('summary','Kept and dropped'),el('div'));
  box.append(head,sum,list,once,recent,settings,sug);view.append(box);
  let wasOff=true;
  new MutationObserver(()=>{const off=box.classList.contains('tab-off');if(wasOff&&!off)setTimeout(()=>lessonsRefresh(),0);wasOff=off}).observe(box,{attributes:true,attributeFilter:['class']});
  return box;
}
function lessonsFacts(o){
  const bits=[o.project_name,'from '+(LESSONS_SOURCE[o.source]||o.source)+(o.who?' ('+o.who+')':''),o.seen>1?`asked for ${o.seen} times`:'asked for once'];
  if(o.state==='accepted'&&o.again)bits.push(`asked for again ${o.again} time${o.again===1?'':'s'} since it was kept`);
  return bits.filter(Boolean).join(' · ');
}
function lessonsExamples(o){
  const d=document.createElement('details');d.append(el('summary',`What the review${o.examples.length>1?'s':''} said`));
  for(const x of o.examples||[]){const p=el('p',undefined,'small-note');p.append(el('strong',x.title||'A task'),' ',typeof timeEl==='function'?timeEl(x.at):'',el('br'),x.notes||'');d.append(p)}
  return d;
}
function lessonsRow(o,s,skills,edit){
  const row=el('div',undefined,'board-result lesson-row');row.dataset.lesson=o.id;row.setAttribute('role','listitem');row._server=JSON.stringify([o,skills,!!edit]);row._said=JSON.stringify([o.name,o.text,o.target,o.skill]);
  const name=bInput(o.name,'Name',160),text=bArea(o.text,'The lesson',4800);text.rows=3;
  const target=bSelect(LESSONS_TARGETS.filter(([k])=>!['memory','rule'].includes(k)||o.project),o.target);
  const skill=bSelect([['','Pick a skill'],...skills.map(n=>[n,n])],o.skill);
  const skillField=bField('Skill',skill);skillField.hidden=target.value!=='skill';
  target.onchange=()=>{skillField.hidden=target.value!=='skill'};
  const now=()=>JSON.stringify([name.value,text.value,target.value,skill.value]),drawn=now();
  row._dirty=()=>edit&&!row._done&&now()!==drawn;row._text=()=>name.value+'\n\n'+text.value;   // 1.231.0: edited and not kept or dropped yet
  row.append(el('strong',o.name),' ',el('small',lessonsFacts(o),'muted'),bField('Name',name),bField('Lesson',text),bField('Keep it in',target),skillField,lessonsExamples(o));
  if(edit){
    const acts=el('div',undefined,'actions start');
    acts.append(lessonsButton('Keep','primary',async()=>{
      if(target.value==='skill'&&!skill.value)throw Error('Pick the skill to add it to first.');
      const got=await api('board_lesson_accept',{id:o.id,name:name.value,text:text.value,target:target.value,skill:target.value==='skill'?skill.value:''});row._done=true;
      notice('Kept: '+got.result+(got.secrets&&got.secrets.length?'. The secret checks flagged something in it: look at it again.':'.'));await lessonsRefresh(true);
    }),lessonsButton('Drop','danger-ghost',async()=>{   // 1.214.0: with Undo for ten seconds (static/js/undo.js)
      const got=await api('board_lesson_decline',{id:o.id,undo:true});row._done=true;
      undoOffer(undoText(o.name,'Dropped')+' Fixes like it stay dropped.',got,()=>lessonsRefresh(true));await lessonsRefresh(true);
    }));
    row._acts=acts;row.append(acts);
  }else for(const i of row.querySelectorAll('input,select,textarea'))i.disabled=true;
  return row;
}
/* The rows for the lessons that wait now (hub 1.231.0): a row whose lesson did not change stays as it is, open parts included, and so does one
   you are editing: keeping one lesson, or the look every 30 seconds, no longer throws away the words typed in another. */
function lessonsRows(list,got,edit){
  const have=new Map([...list.children].filter(r=>r.dataset.lesson).map(r=>[r.dataset.lesson,r])),out=[];
  const say=(r,text)=>{let n=r.querySelector('.lesson-moved');if(!text){n?.remove();return}if(!n){n=el('p',undefined,'note small-note lesson-moved');n.setAttribute('role','status');r.append(n)}n.textContent=text};
  for(const o of got.lessons){
    const old=have.get(o.id);have.delete(o.id);
    if(old&&!old._gone&&old._server===JSON.stringify([o,got.skills,!!edit])){out.push(old);continue}
    if(!old||!old._dirty()){out.push(lessonsRow(o,got.settings,got.skills,edit));continue}
    if(old._gone){old._gone=false;old.querySelector('.lesson-gone')?.remove();old._acts.hidden=false}
    say(old,old._said===JSON.stringify([o.name,o.text,o.target,o.skill])?'':'The review asked for it again in other words since you began. Your text is kept.');out.push(old);
  }
  for(const [id,old] of have){   // no longer waiting (kept, dropped or merged elsewhere) while you were editing it
    if(!old._dirty())continue;
    if(!old._gone){
      old._gone=true;old._acts.hidden=true;say(old,'');
      const acts=el('div',undefined,'actions start lesson-gone');
      acts.append(el('p','This lesson no longer waits: it was kept or dropped somewhere else. Your text is still here to copy.','note small-note'),
        lessonsButton('Copy my text','',async()=>{await navigator.clipboard.writeText(old._text());notice('Copied.')}),lessonsButton('Remove it','ghost',async()=>{old._done=true;await lessonsRefresh(true)}));
      old.append(acts);
    }
    out.push(old);
  }
  return out;
}
function lessonsSettings(s,edit){
  const box=$('lessons-settings')?.lastElementChild;if(!box)return;
  if(box._now&&box._now()!==box._drawn)return;   // 1.231.0: a choice changed and not saved yet stays
  const [onL,onC]=bCheck('Offer lessons from board work',s.on);
  const [rL,rC]=bCheck('From reviews that ask for a fix',s.review);
  const [oL,oC]=bCheck('From fixes you send back yourself',s.owner);
  const [wL,wC]=bCheck('From what you ask for in a review of a change (Request changes, notes on lines)',s.person!==false);
  const [fL,fC]=bCheck('From failed tries (their reports can be noisy)',s.failure);
  const [pL,pC]=bCheck("Name kept lessons in the board's prompts for their project",s.in_prompts);
  const auto=bSelect(s.choices.auto.map(k=>[k,LESSONS_AUTO[k]||k]),s.auto),seen=bNum(s.min_seen,...s.ranges.min_seen);
  const parts=[onL,rL,oL,wL,fL,pL,bField('Keep by themselves (never rules)',auto),bField("Offer what agents' reviews ask for once they asked this many times (your own words count at once)",seen)];
  if(edit)parts.push(lessonsButton('Save settings','primary',async()=>{
    if(auto.value!=='off'&&!await askYesNo({title:'Keep lessons with no one checking?',text:'Lessons will become memories'+(auto.value==='memories_and_skills'?' and skill changes':'')+' with no one checking them first. Turn that on?',yes:'Turn it on'}))return;
    await api('board_lessons_set',{on:onC.checked,review:rC.checked,owner:oC.checked,...(s.person===undefined?{}:{person:wC.checked}),failure:fC.checked,in_prompts:pC.checked,auto:auto.value,min_seen:+seen.value});box._now=null;
    notice('Lesson settings saved.');await lessonsRefresh(true);
  }));
  else for(const n of parts)for(const i of n.querySelectorAll?.('input,select')||[])i.disabled=true;
  box.replaceChildren(...parts);
  box._now=()=>JSON.stringify([onC.checked,rC.checked,oC.checked,wC.checked,fC.checked,pC.checked,auto.value,seen.value]);box._drawn=box._now();
}
/* 1.263.0: lessons a review asked for fewer times than the setting says. They wait for nobody; one can still be kept or dropped here. */
function lessonsOnce(got,edit){
  const box=$('lessons-once');if(!box)return;
  const once=got.once||[],most=got.settings.min_seen;box.hidden=!once.length;if(!once.length){box.lastElementChild.replaceChildren();return}
  box.firstElementChild.textContent=(most===2?'Seen once':`Seen fewer than ${most} times`)+` (${once.length})`;
  const list=box.lastElementChild,rows=lessonsRows(list,{...got,lessons:once},edit);
  if(rows.length!==list.children.length||rows.some((r,i)=>r!==list.children[i]))list.replaceChildren(...rows);
}
async function lessonsRecent(){
  const box=$('lessons-recent')?.lastElementChild;if(!box)return;
  const [kept,dropped]=await Promise.all([api('board_lessons',{state:'accepted',limit:10}).catch(()=>null),api('board_lessons',{state:'declined',limit:10}).catch(()=>null)]);
  const rows=[...(kept?.lessons||[]),...(dropped?.lessons||[])].sort((a,b)=>(b.decided||0)-(a.decided||0)).slice(0,15);
  box.replaceChildren(...(rows.length?rows.map(o=>{const p=el('p',undefined,'small-note');p.append(pill(o.state==='accepted'?'Kept':'Dropped',o.state==='accepted'?'success':'neutral'),' ',el('strong',o.name),' ',
    el('span',[o.result,o.decided_by?'by '+o.decided_by:'',lessonsFacts(o)].filter(Boolean).join(' · '),'muted'));return p}):[el('p','None yet.','muted small-note')]));
}
async function lessonsRefresh(force){
  if(lessonsBusy||(!force&&(document.hidden||currentView!=='board')))return;
  const box=lessonsPanel();if(!box)return;
  lessonsBusy=true;
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    if(typeof portalMay==='function'&&!portalMay('board_lessons',w)){box.hidden=true;return}
    if(typeof suggestionsRefresh==='function'&&(typeof portalMay!=='function'||portalMay('suggestions',w)))suggestionsRefresh();   // hub 1.253.0
    const list=$('lessons-list');
    if(!force&&list.contains(document.activeElement))return;   // a lesson being edited stays as it is
    let failed=null;   // 1.231.0: a read that fails says so and what is there stays, edits with it (static/js/helpers.js)
    const got=await api('board_lessons',{}).catch(e=>{failed=e;return null});
    if(typeof panelNote==='function')panelNote(box,failed,'the lessons',()=>lessonsRefresh(true));
    if(!got)return;
    box.hidden=false;
    const edit=typeof portalMay!=='function'||portalMay('board_lesson_accept',w),c=got.counts;
    $('lessons-summary').textContent=[c.offered?`${c.offered} waiting for you`:'Nothing waiting',c.gathering?`${c.gathering} seen too few times yet`:'',c.accepted?`${c.accepted} kept`:'',got.settings.on?'':'Offers are off'].filter(Boolean).join(' · ');
    const rows=lessonsRows(list,got,edit),same=rows.length&&rows.length===list.children.length&&rows.every((r,i)=>r===list.children[i]);
    if(!same)list.replaceChildren(...(rows.length?rows:[el('p','No lessons waiting. They show up here when reviews ask agents to fix something.','muted small-note')]));
    lessonsOnce(got,edit);
    lessonsSettings(got.settings,edit&&(typeof portalMay!=='function'||portalMay('board_lessons_set',w)));
    await lessonsRecent();
    if(lessonsFocusId){const r=list.querySelector(`[data-lesson="${CSS.escape(lessonsFocusId)}"]`);lessonsFocusId='';if(r){r.scrollIntoView({block:'center'});r.querySelector('textarea')?.focus()}}
  }finally{lessonsBusy=false}
}
/* Approvals' Edit button: the Board's Lessons tab, at that lesson. */
async function lessonsFocus(id){
  if(/^sg_/.test(id)&&typeof suggestionsFocus==='function')return suggestionsFocus(id);   // hub 1.253.0: a suggestion from a finished session
  lessonsFocusId=id;view('board');lessonsPanel();
  if(typeof viewTabSets==='object'&&viewTabSets.board)viewTabSets.board.select('lessons');
  await lessonsRefresh(true);
}
setInterval(()=>lessonsRefresh(),30000);
new MutationObserver(()=>{if(document.body.dataset.view==='board'){lessonsPanel();lessonsRefresh()}}).observe(document.body,{attributes:true,attributeFilter:['data-view']});
