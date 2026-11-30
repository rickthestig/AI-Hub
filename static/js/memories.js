/* Memories: hub-wide and per project. Bodies are written by agents: rendered only as text. */
/* ---- Memories: hub-wide (every project) and per project. Bodies are written by agents: rendered only as text. ---- */
let memoryList=[],openMemory=null;
function memoryScope(m){return m.hub_wide?'Hub-wide':(m.project_name||m.project_id)}
function memoryAuthor(m){return m.author==='web'?'portal':m.author}
function memoryArgs(m){return{project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide}}
function fillScopeSelects(){
  const opts=[...new Map(projects.map(p=>[p.id,p.name])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));
  for(const [id,keep] of [['memory-scope',2],['memory-new-scope',1]]){
    const s=$(id),was=s.value;while(s.options.length>keep)s.remove(keep);
    for(const [pid,name] of opts){const o=el('option',name);o.value=pid;s.append(o)}
    if([...s.options].some(o=>o.value===was))s.value=was;
  }
}
function renderMemories(animate){
  const q=$('memory-filter').value.trim().toLowerCase(),scope=$('memory-scope').value,list=$('memory-list');list.replaceChildren();
  const shown=memoryList.filter(m=>(scope==='*'||(scope===''?m.hub_wide:!m.hub_wide&&m.project_id===scope))&&(!q||(m.name+'\n'+m.body).toLowerCase().includes(q)));
  $('memory-count').textContent=shown.length===memoryList.length?memoryList.length+' memories':shown.length+' of '+memoryList.length;
  const cards=[];
  for(const m of shown){
    const card=el('button',undefined,'card');card.type='button';
    const top=el('div',undefined,'card-top');top.append(icon(m.hub_wide?'memory':'project','card-ico'),el('span',memoryScope(m),'badge'+(m.hub_wide?' info':'')));
    const meta=el('small',undefined,'card-foot');meta.append((m.author?memoryAuthor(m)+' · ':''),timeEl(m.updated));
    card.append(top,el('h2',m.name),el('p',m.body.length>220?m.body.slice(0,220)+'…':m.body),meta);
    card.onclick=()=>showMemory(m);
    cards.push(card);
  }
  list.append(...cards);
  if(animate)reveal(cards);
  if(!shown.length)list.append(memoryList.length?emptyState('ill-search','No memories match.','Try a shorter word, another scope, or clear the filter.'):emptyState('ill-skills','No memories yet.','Add one above, or let agents save them with memory_save.'));
}
// "Memories at a glance": counts by scope and the newest one. Missing on the saved classic page, which keeps its old panel.
function renderMemorySummary(){
  const box=$('memory-summary');if(!box)return;
  const hub=memoryList.filter(m=>m.hub_wide),per=new Map();
  for(const m of memoryList)if(!m.hub_wide)per.set(m.project_id,(per.get(m.project_id)||0)+1);
  const top=[...per.entries()].sort((a,b)=>b[1]-a[1])[0],newest=[...memoryList].sort((a,b)=>(b.updated||0)-(a.updated||0))[0];
  const name=id=>(memoryList.find(m=>m.project_id===id)||{}).project_name||projects.find(p=>p.id===id)?.name||id;
  const grid=el('div',undefined,'stats');
  grid.append(stat('memories',memoryList.length,'',{scope:'mem:'}),stat('hub-wide',hub.length,'',{scope:'mem:',sub:'read on every project'}),
    stat('projects with memories',per.size,'',{scope:'mem:',sub:top?`most: ${name(top[0])} (${top[1]})`:''}));
  const lines=[grid];
  if(newest){
    const b=el('button',undefined,'ghost sm memory-newest');b.type='button';
    b.append(el('span','Newest: ','muted'),el('strong',newest.name),el('span',' · '+memoryScope(newest)+' · '+ago(newest.updated),'muted'));
    b.onclick=()=>showMemory(newest);lines.push(b);
  }
  box.replaceChildren(...lines);
}
async function memories(){
  view('memories');if(!memoryList.length)$('memory-list').replaceChildren(...skelCards(4));
  const [rows,ps]=await Promise.all([api('memory_catalog'),projects.length?projects:api('list_projects')]);
  projects=ps;memoryList=rows;fillScopeSelects();renderMemories(true);renderMemorySummary();
}
function showMemory(m){
  openMemory=m;
  $('memory-title').textContent=m.name;
  $('memory-meta').textContent=`${memoryScope(m)}${m.hub_wide?' · seen by every project and agent':''} · ${m.author?memoryAuthor(m)+' · ':''}${date(m.updated)}`;
  $('memory-body').value=m.body;
  openDialog($('memory-dialog'));
}
$('memories-tab').onclick=run(memories);
$('memory-filter').oninput=()=>renderMemories(false);
$('memory-scope').onchange=()=>renderMemories(false);
$('close-memory').onclick=()=>shut($('memory-dialog'));
$('memory-edit').onsubmit=run(async()=>{if(!openMemory)return;await api('memory_save',{...memoryArgs(openMemory),body:$('memory-body').value});shut($('memory-dialog'));notice('Saved '+openMemory.name+'.');await memories()});
$('delete-memory').onclick=run(async()=>{
  if(!openMemory||!confirm(`Delete memory "${openMemory.name}"${openMemory.hub_wide?'? Agents on every project lose it.':'?'}`))return;
  await api('memory_delete',memoryArgs(openMemory));shut($('memory-dialog'));notice('Deleted '+openMemory.name+'.');await memories();
});
$('memory-form').onsubmit=run(async()=>{
  const pid=$('memory-new-scope').value,name=$('memory-new-name').value.trim();
  if(memoryList.some(m=>m.name===name&&(pid?m.project_id===pid&&!m.hub_wide:m.hub_wide))&&!confirm(`A memory named "${name}" already exists there. Replace its text?`))return;
  await api('memory_save',{project_id:pid,name,body:$('memory-new-body').value,hub_wide:!pid});
  $('memory-form').reset();notice('Saved '+name+'.');await memories();
});
