/* The bin for deleted projects (hub 1.328.0; hubstore/project_bin.py, docs/project-bin.md), for the hub's owners: Projects, More, Bin.
   - Delete project puts a project there, and its message has Undo (projectBinDelete, called by actions.js).
   - The box lists what is in the bin: when and by whom it was deleted, how long it stays, what it holds. Bring back, or Remove for good.
   - Bringing one back says in the message what is paused, what name it has now and what could not come along (projectBinSaid).
   An answer that comes after the box was opened again, or for a list read since, changes nothing. Every top-level name starts with projectBin.
   Names are shown only as text. */
const projectBin={box:null,seq:0};
function projectBinMay(op){return typeof portalMay!=='function'||portalMay(op)}
function projectBinLeft(until){const d=Math.ceil((until-Date.now()/1000)/86400-.02);return d>1?d+' days left':d===1?'Last day':'Goes within the hour'}
function projectBinList(words){return words.length<2?words.join(''):words.slice(0,-1).join(', ')+' and '+words[words.length-1]}
function projectBinSaid(got){   // what to know about a project that is back
  const said=[got.renamed?`It is back as ${got.name}, because another project has its name now.`:`${got.name} is back.`];
  if(got.paused&&got.paused.length)said.push(`Off until you switch it on under Runs by itself: ${projectBinList(got.paused)}.`);
  if(got.left_out)said.push('What belonged to computers or people that are gone, or was waiting to start, stayed out.');
  return said.join(' ');
}
async function projectBinBack(id,open){
  const got=await api('project_bin_back',{project_id:id});
  if(typeof refresh==='function')await refresh().catch(()=>{});
  notice(projectBinSaid(got),false,open?{ms:20000,action:{label:'Open',run:()=>{if(projectBin.box)shut(projectBin.box.d);return openProject(got.id)}}}:undefined);
  return got;
}
/* Delete project, from its Settings tab. False when nothing was deleted. */
async function projectBinDelete(id,name){
  if(!await askTyped({title:`Delete "${name}"?`,text:'It goes to the bin and stays there for 30 days. Until then you can bring it back with its files, history, memories and board. Nothing runs for it there, and its links stop working.',expect:name,accept:[id],
    expectLabel:"Type the project's name to delete it: ",label:"The project's name",mismatch:'The typed name does not match, so nothing was deleted.',yes:'Delete project'}))return false;
  await api('project_delete',{project_id:id,confirm:id,bin:true});return true;
}
function projectBinGone(id,name){   // the message after it, with Undo
  notice(`${name} is in the bin for 30 days: Projects, More, Bin.`,false,{ms:20000,action:{label:'Undo',run:async()=>{
    const got=await projectBinBack(id);if(typeof currentView!=='string'||currentView==='projects')await openProject(got.id)}}});
}
/* ---- the box ---- */
function projectBinBox(){
  if(projectBin.box)return projectBin.box;
  const d=el('dialog',undefined,'wide project-bin'),head=el('div',undefined,'dialog-head'),h=el('h2','Bin'),say=el('p','','muted'),body=el('div',undefined,'dialog-body'),list=el('div',undefined,'project-bin-list'),acts=el('div',undefined,'actions'),
    x=el('button','Close','ghost'),all=el('button','Empty the bin','danger-ghost');
  h.id='project-bin-title';d.setAttribute('aria-labelledby',h.id);list.setAttribute('aria-live','polite');x.type=all.type='button';all.id='project-bin-empty';all.hidden=true;
  x.onclick=()=>shut(d);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});all.onclick=busyHandler(all,projectBinEmpty);
  head.append(h,say);body.append(list);acts.append(all,x);d.append(head,body,acts);document.body.append(d);
  return projectBin.box={d,h,say,list,all,close:x,rows:[]};
}
async function projectBinOpen(){const b=projectBinBox();b.rows=[];b.all.hidden=true;b.say.textContent='';b.list.replaceChildren(el('p','Looking …','muted'));openDialog(b.d);await projectBinDraw()}
async function projectBinDraw(){
  const b=projectBin.box,mine=++projectBin.seq;let got;
  try{got=await api('project_bin_list')}
  catch(e){
    if(mine!==projectBin.seq)return;
    const again=el('button','Retry','sm');again.type='button';again.onclick=busyHandler(again,projectBinDraw);b.rows=[];b.all.hidden=true;b.list.replaceChildren(el('p',"Couldn't load the bin. "+(e&&e.message||'')),again);return;
  }
  if(mine!==projectBin.seq)return;
  b.rows=got.projects;b.say.textContent=`A deleted project stays here for ${got.days} days. Then it goes for good.`;b.all.hidden=!projectBinMay('project_bin_remove')||b.rows.filter(p=>!p.held).length<2;
  b.list.replaceChildren(...(b.rows.length?b.rows.map(projectBinRow):[el('p','The bin is empty.','muted')]));
}
function projectBinRow(p){
  const row=el('div',undefined,'project-bin-row'),info=el('div',undefined,'project-bin-info'),top=el('div',undefined,'project-bin-name'),when=el('small',undefined,'muted'),acts=el('div',undefined,'row-actions'),back=el('button','Bring back','sm'),gone=el('button','Remove for good','sm danger-ghost');
  const has=[countNoun(p.revisions,'revision')];if(p.memories)has.push(countNoun(p.memories,'memory','memories'));if(p.tasks)has.push(countNoun(p.tasks,'board task'));has.push(fmtBytes(p.bytes));
  top.append(el('strong',p.name),pill(p.held?'Kept by a legal hold':projectBinLeft(p.until),p.held?'warn':'neutral'));when.append('Deleted ',timeEl(p.deleted),p.by&&p.by!=='the hub account'?' by '+p.by:'',' · '+has.join(' · '));info.append(top,when);
  back.type=gone.type='button';back.setAttribute('aria-label','Bring back '+p.name);gone.setAttribute('aria-label',`Remove ${p.name} for good`);
  back.onclick=busyHandler(back,async()=>{const at=projectBinAt(p);await projectBinBack(p.id,true);await projectBinDraw();projectBinFocus(at)});
  gone.onclick=busyHandler(gone,async()=>{
    if(!await askYesNo({title:`Remove "${p.name}" for good?`,text:`Its files, ${countNoun(p.revisions,'revision')} and everything else the bin holds of it go. This cannot be undone.`,yes:'Remove for good',danger:true}))return;
    const at=projectBinAt(p);await projectBinRemove([p]);projectBinFocus(at);
  });
  acts.append(back);if(projectBinMay('project_bin_remove')&&!p.held)acts.append(gone);row.append(info,acts);return row;
}
const projectBinAt=p=>projectBin.box.rows.findIndex(x=>x.id===p.id);
function projectBinFocus(at){const b=projectBin.box,rows=[...b.list.querySelectorAll('.project-bin-row')],row=rows[Math.min(Math.max(at,0),rows.length-1)];(row&&row.querySelector('button')||b.close).focus()}
async function projectBinRemove(list){
  const got=await api('project_bin_remove',{project_ids:list.map(p=>p.id)}),n=got.removed.length;
  if(n)notice(`Removed ${n===1?got.removed[0]:n+' projects'} for good.`+(got.bytes?` ${fmtBytes(got.bytes)} freed.`:''));
  if(got.left.length)notice(got.left.map(x=>`${x.name} stays: ${x.why}.`).join(' '),true);
  await projectBinDraw();
}
async function projectBinEmpty(){   // the ones on show, never one that came in since
  const list=projectBin.box.rows.filter(p=>!p.held),kept=projectBin.box.rows.length-list.length;if(!list.length)return;
  if(!await askYesNo({title:'Empty the bin?',text:`${countNoun(list.length,'project')} and everything the bin holds of them go for good. This cannot be undone.`+(kept?` ${kept===1?'One':kept} under a legal hold stays.`:''),lines:list.map(p=>p.name),yes:'Remove for good',danger:true}))return;
  await projectBinRemove(list);projectBinFocus(0);
}
