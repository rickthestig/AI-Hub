/* Decide the small things of Approvals together (hub 1.263.0; hubstore/approvals_many.py, docs/decision-inbox.md): lessons, suggestions and changes to hub-wide
   memories. A tick in front of each, All shown, and one Keep or Drop for the ticked ones, in Settings, Approvals and in the Approvals panel on Home. Deploys,
   changes, removals and people have no tick: they are decided one by one. The hub decides each as it decides a single one and says which it left out. What is ticked
   is kept by id, so the look every 30 seconds does not untick it. One Undo brings back all that was dropped together. Every top-level name starts with approvalsMany. */
const APPROVALS_MANY_KINDS=['lesson','memory'],APPROVALS_MANY_MOST=100;
const approvalsManyTicked=new Map();   // id -> the item as it was when it was ticked
let approvalsManyBusy=false;
function approvalsManyFits(i){return APPROVALS_MANY_KINDS.includes(i.kind)&&(!i.decide||i.decide.includes('decline'))}
function approvalsManyMay(){return typeof portalMay!=='function'||(portalMay('approvals_keep_many')&&portalMay('approvals_drop_many'))}
function approvalsManyWords(i){return (i.name||i.what||'').slice(0,100)}
/* Put the ticks in front of the rows and the bar above them. rows: the elements, items: what each stands for; again() draws the list anew after a decision.
   Returns the bar, or null where fewer than two can be decided together. */
function approvalsManyBar(rows,items,again){
  const fits=items.filter(approvalsManyFits);
  for(const id of [...approvalsManyTicked.keys()])if(!fits.some(i=>i.id===id)&&!approvalsManyBusy&&items.length&&!items.partial)approvalsManyTicked.delete(id);
  if(fits.length<2||!approvalsManyMay())return null;
  const boxes=[],bar=el('div',undefined,'approvals-many'),said=el('span','','muted');said.setAttribute('role','status');bar.setAttribute('role','group');bar.setAttribute('aria-label','Decide several together');
  const all=document.createElement('input');all.type='checkbox';const allL=el('label');allL.append(all,' All shown ('+fits.length+')');
  const keep=el('button','Keep','sm'),drop=el('button','Drop','danger-ghost sm');keep.type=drop.type='button';
  const draw=()=>{
    const n=fits.filter(i=>approvalsManyTicked.has(i.id)).length;all.checked=n===fits.length;all.indeterminate=n>0&&n<fits.length;
    keep.hidden=drop.hidden=!n;keep.textContent=n?`Keep ${n}`:'Keep';drop.textContent=n?`Drop ${n}`:'Drop';said.textContent=n?'':'Tick several to keep or drop them together.';
    for(const [b,i] of boxes)b.checked=approvalsManyTicked.has(i.id);
  };
  items.forEach((i,k)=>{
    if(!approvalsManyFits(i)||!rows[k])return;
    const b=document.createElement('input');b.type='checkbox';b.className='approvals-many-tick';b.setAttribute('aria-label','Tick: '+approvalsManyWords(i));
    b.onchange=()=>{if(b.checked)approvalsManyTicked.set(i.id,i);else approvalsManyTicked.delete(i.id);draw()};
    boxes.push([b,i]);rows[k].prepend(b);rows[k].classList.add('approvals-can-tick');
  });
  all.onchange=()=>{for(const i of fits)if(all.checked)approvalsManyTicked.set(i.id,i);else approvalsManyTicked.delete(i.id);draw()};
  const go=yes=>async()=>{
    const picked=fits.filter(i=>approvalsManyTicked.has(i.id)).slice(0,APPROVALS_MANY_MOST);if(!picked.length)return;
    const mem=picked.filter(i=>i.kind==='memory').length;
    if(!yes&&mem&&!await askYesNo({title:`Drop ${picked.length}?`,text:`${countNoun(mem,'change')} to a hub-wide memory ${mem===1?'is':'are'} among them. Those can't be brought back; lessons and suggestions can, with Undo.`,yes:'Drop them',danger:true}))return;
    approvalsManyBusy=true;let got;
    try{got=await api(yes?'approvals_keep_many':'approvals_drop_many',{items:picked.map(i=>({id:i.id,at:i.at}))})}finally{approvalsManyBusy=false}
    for(const id of got.done)approvalsManyTicked.delete(id);
    approvalsManySay(yes,got,again);await again();
  };
  keep.onclick=busyHandler(keep,go(true));drop.onclick=busyHandler(drop,go(false));
  bar.append(allL,keep,drop,said);draw();
  return bar;
}
function approvalsManySay(yes,got,again){
  const n=got.done.length,left=got.failed.length,words=n?`${yes?'Kept':'Dropped'} ${n}.`:`Nothing was ${yes?'kept':'dropped'}.`;
  if(n&&got.undo)undoOffer(words,got,again);else notice(words,!n);
  if(!left)return;
  const lines=got.failed.map(f=>(f.what?f.what+': ':'')+f.why);
  if(typeof tell==='function')tell({title:left===1?'One is still there':`${left} are still there`,text:'These were left out. Look at each by itself.',lines});else notice(lines[0],true);
}
