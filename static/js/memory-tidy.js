/* Memory tidy-up queue (hub 1.37.0, hubstore/memory_tidy.py): on the Memories view, the memories worth a look and why: the same name with other
   text in another scope, text that looks like another memory's, not touched lately, or never found by an agent's search. Keep marks it still true
   (memory_review) so it leaves the queue until it is saved again or the stale period passes; Edit opens the memory; Delete removes it.
   Bodies are written by agents: rendered only as text. memories() in static/js/memories.js calls memoryTidyRefresh() after each load. */
const TIDY_WORDS={same_name:'Same name, other text',similar:'Looks like another',stale:'Not touched lately',never_found:'Never found by a search'};
const TIDY_KIND={same_name:'warn',similar:'warn',stale:'neutral',never_found:'neutral'};
let memoryTidySeq=0;
function memoryTidyFind(i){
  return memoryList.find(m=>m.name===i.name&&(i.hub_wide?m.hub_wide:!m.hub_wide&&m.project_id===i.project_id));
}
function memoryTidyWhy(i,reason,q){
  if(reason==='stale')return `Not saved, found by a search or marked still true since ${date(i.touched)} (more than ${q.stale_days} days)`;
  if(reason==='never_found')return `Saved ${date(i.updated)}; no agent's search has found it since`;
  return (i.related||[]).filter(r=>r.kind===reason).map(r=>r.name+' in '+r.project_name).join(', ');
}
function memoryTidySummary(q){
  if(!q.total)return 'Nothing to check: no memory is stale, unused or doubled up.';
  const parts=[];
  if(q.counts.same_name)parts.push(q.counts.same_name+' share a name with other text');
  if(q.counts.similar)parts.push(q.counts.similar+' look like another memory');
  if(q.counts.stale)parts.push(q.counts.stale+' not touched lately');
  if(q.counts.never_found)parts.push(q.counts.never_found+' never found by a search');
  return `${q.total} to check: ${parts.join(', ')}.`;
}
function memoryTidyRow(i,q){
  const row=el('div',undefined,'tidy-item');
  const top=el('div',undefined,'tidy-top');
  top.append(el('strong',i.name,'tidy-name'),el('span',i.hub_wide?'Hub-wide':i.project_name,'badge'+(i.hub_wide?' info':'')));
  for(const r of i.reasons){const p=pill(TIDY_WORDS[r]||r,TIDY_KIND[r]);p.title=memoryTidyWhy(i,r,q);top.append(p)}
  row.append(top);
  for(const r of i.related||[])row.append(el('small',`${r.why}: ${r.name} (${r.hub_wide?'hub-wide':r.project_name})`,'muted tidy-related'));
  if(i.snippet)row.append(el('p',i.snippet,'tidy-text'));
  const acts=el('div',undefined,'actions start tidy-actions');
  const keep=el('button','Keep','sm');keep.type='button';keep.title='Still true: leave it and take it off this list';
  keep.onclick=busyHandler(keep,async()=>{await api('memory_review',memoryArgs(i));notice('Kept '+i.name+'.');await memories()});
  const edit=el('button','Edit','sm');edit.type='button';edit.title='Open the memory to change its text';
  edit.onclick=run(async()=>{let m=memoryTidyFind(i);if(!m){await memories();m=memoryTidyFind(i)}if(!m)throw Error('That memory is no longer there.');showMemory(m)});
  const del=el('button','Delete','sm danger');del.type='button';
  del.onclick=busyHandler(del,async()=>{
    if(!confirm(`Delete memory "${i.name}"${i.hub_wide?'? Agents on every project lose it.':'?'}`))return;
    await api('memory_delete',memoryArgs(i));notice('Deleted '+i.name+'.');await memories();
  });
  acts.append(keep,edit,del);
  row.append(acts);
  return row;
}
async function memoryTidyRefresh(){
  const box=$('memory-tidy');if(!box)return;
  const mine=++memoryTidySeq,q=await api('memory_tidy',{limit:60});
  if(mine!==memoryTidySeq)return;   // a newer load came after this one
  box.replaceChildren(el('p',memoryTidySummary(q),'muted small-note tidy-summary'));
  if(!q.items.length)return;
  const list=el('div',undefined,'tidy-list');list.id='memory-tidy-list';
  list.append(...q.items.map(i=>memoryTidyRow(i,q)));
  box.append(list);
  fold(list,{keep:4,noun:'memories to check'});
  if(q.total>q.items.length)box.append(el('p',`Showing the first ${q.items.length}. Keep or delete some to see the rest.`,'muted small-note'));
}
