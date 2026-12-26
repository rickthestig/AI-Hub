/* Waiting for you: at most N (hub 1.273.0; hubstore/look_limit.py, docs/waiting-for-you.md): while that many things of a project wait for you, agents start nothing new
   there. The line on top of the board and on both Homes with Show them, why a waiting task waits with Send it now, the number for the hub in Settings (Tasks and board)
   and for one project (Tools, Automation, and a maintainer's own page). Every top-level name here starts with lookMost. */
const LOOK_MOST_ABOUT='While this many things wait for you, agents start nothing new there. They finish and repair what is open. Each thing you decide frees one place.';
function lookMostMay(op){return typeof portalMay!=='function'||portalMay(op)}
function lookMostN(n,one,many){return n+' '+(n===1?one:many||one+'s')}
function lookMostWords(x){
  const where=x.project?'In '+x.name+' ':'Without a project ',wait=x.waiting?`${lookMostN(x.waiting,'thing waits','things wait')} for you`:'',work=x.working&&x.waiting<x.most?`${lookMostN(x.working,'thing is','things are')} being worked on`:'';
  return where+[wait,work].filter(Boolean).join(' and ')+` (at most ${x.most}). `+(x.held?`${lookMostN(x.held,'task waits','tasks wait')} for a place.`:'Agents start nothing new there.');
}
/* One line for each project that is full, null when none is. */
function lookMostStrip(list){
  if(!list?.length)return null;
  const box=el('div',undefined,'look-most'),line=x=>{
    const p=el('p',lookMostWords(x)+' ');
    if(x.waiting&&lookMostMay('look_waiting')){const b=el('button','Show them','link-button');b.type='button';b.setAttribute('aria-label','Show what waits for you'+(x.project?' in '+x.name:' without a project'));b.onclick=run(()=>lookMostOpen(x.project,x.name));p.append(b)}
    return p;
  };
  box.append(...list.slice(0,3).map(line));
  if(list.length>3){const more=el('details');more.append(el('summary',list.length-3+' more projects'),...list.slice(3).map(line));box.append(more)}
  return box;
}
function lookMostBoard(list){
  const at=$('board-summary');if(!at)return;
  let box=$('board-look-most');if(!box){box=el('div');box.id='board-look-most';at.after(box)}
  const s=lookMostStrip(list),was=box.dataset.said||'',now=JSON.stringify(list||[]);if(was===now)return;   // drawn every few seconds: a button you are on stays
  box.dataset.said=now;box.replaceChildren(...(s?[s]:[]));
}
const LOOK_MOST_KINDS={task:'Task',plan:'Plan',circle:'Goes in circles',change:'Change',clash:'Clash',deploy:'Deploy'};
/* What waits there, each with a link to it. */
async function lookMostOpen(project,name){
  const got=await api('look_waiting',{project_id:project});
  let d=$('look-most-dialog');
  if(!d){d=el('dialog',undefined,'wide');d.id='look-most-dialog';d.setAttribute('aria-labelledby','look-most-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const h=el('h2','Waiting for you'+(project?' in '+(name||project):''));h.id='look-most-title';
  const list=el('ul',undefined,'look-most-list'),close=el('button','Close');close.type='button';close.onclick=()=>shut(d);
  for(const x of got.items){
    const li=el('li'),a=el('a',x.title);a.href=x.open;a.addEventListener('click',()=>shut(d));
    li.append(pill(LOOK_MOST_KINDS[x.kind]||x.kind,'warn'),' ',a,...(x.at?[' ',el('span',undefined,'muted')]:[]));if(x.at)li.lastElementChild.append(timeEl(x.at));list.append(li);
  }
  const acts=el('div',undefined,'actions');acts.append(close);
  d.replaceChildren(h,got.items.length?el('p','Oldest first. Decide one, and one waiting task goes out.','muted small-note'):el('p','Nothing waits for you there now.'),...(got.items.length?[list]:[]),
    ...(got.total>got.items.length?[el('p',got.total-got.items.length+' more','muted small-note')]:[]),acts);
  if(!d.open)openDialog(d);
}
/* In a task's pop-up, while it waits for a place. after: draws it again. */
function lookMostTaskPart(t,after){
  if(t.held!=='look')return [];
  const acts=el('div',undefined,'actions start');
  if(lookMostMay('look_waiting'))acts.append(bButton('Show what waits','sm',()=>lookMostOpen(t.project,typeof bvProject==='function'?bvProject(t):'')));
  if(lookMostMay('board_task_go'))acts.append(bButton('Send it now','sm',async()=>{await api('board_task_go',{id:t.id});notice('It goes out at the next look, as soon as an agent is free.');await after()}));
  return [el('h3','Waits for a place'),el('p',(t.note||'').replace(/^Waits: (\d)/,'$1')+'. It goes out by itself once you have decided one, or send it now.'),acts];
}
/* ---- the number ---- */
/* The choice as nodes, on the portal and on a person's own page. v: what look_limit_get said; hub: this is the hub's own number. {box, get(), changed()} */
let lookMostIds=0;
function lookMostChoice(v,hub,edit=true){
  const n=++lookMostIds,pick=document.createElement('select'),num=document.createElement('input'),box=el('div',undefined,'look-most-set'),l1=el('label','Waiting for you'),l2=el('label','At most');
  const own=hub?v.most||0:v.own,opts=[...(hub?[]:[['hub','As the hub: '+(v.hub?'at most '+v.hub:'no limit')]]),['none','No limit'],['most','At most ...']];
  for(const [k,t] of opts){const o=document.createElement('option');o.value=k;o.textContent=t;pick.append(o)}
  pick.value=own==null?'hub':own?'most':'none';pick.id='look-most-pick-'+n;num.type='number';num.min=1;num.max=v.range[1];num.step=1;num.value=own||v.hub||5;num.id='look-most-num-'+n;
  l1.append(pick);l2.append(num);pick.disabled=num.disabled=!edit;const show=()=>{l2.hidden=pick.value!=='most'};pick.onchange=show;show();
  box.append(l1,l2,el('p',LOOK_MOST_ABOUT+' '+(hub?'It holds for every project that has no number of its own.':`Now ${lookMostN(v.waiting,'thing waits','things wait')} and ${lookMostN(v.working,'is','are')} being worked on.`),'muted small-note'));
  const get=()=>{if(pick.value==='hub')return null;if(pick.value==='none')return 0;const x=Number(num.value);if(!Number.isInteger(x)||x<1||x>v.range[1])throw Error('Pick a whole number from 1 to '+v.range[1]+'.');return x};
  const first=JSON.stringify([pick.value,num.value]);
  return {box,get,changed:()=>JSON.stringify([pick.value,num.value])!==first};
}
/* Board settings: the hub's number, saved with the others. null when it cannot be read. */
async function lookMostSetting(edit){
  if(!lookMostMay('look_limit_get'))return null;
  const v=await api('look_limit_get',{}).catch(()=>null);if(!v)return null;
  const c=lookMostChoice(v,true,edit&&lookMostMay('look_limit_set')),box=el('div',undefined,'look-most-setting');box.id='look-most-setting';box.append(el('h3','Waiting for you: at most'),c.box);
  return {box,save:async()=>{if(c.changed())await api('look_limit_set',{most:c.get()})}};
}
/* A project's own number (Tools, Automation), drawn into box. */
async function lookMostProject(box,project){
  if(!lookMostMay('look_limit_get'))return;
  const v=await api('look_limit_get',{project_id:project}).catch(()=>null);if(!v)return;
  const may=lookMostMay('look_limit_set'),c=lookMostChoice(v,false,may),parts=[el('h5','Waiting for you: at most'),c.box];
  if(may)parts.push(bButton('Save the number','sm',async()=>{await api('look_limit_set',{project_id:project,most:c.get()});notice('Saved. It holds from the next look at the board.');await lookMostProject(box,project)}));
  box.replaceChildren(...parts);
}
