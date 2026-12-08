/* Removals need your yes (hub 1.36.0, hubstore/removal_guard.py): the project Settings tab's panel. When it is on, agents, computers and other
   people's keys cannot delete files or restore a revision in this project until you allow removals here for a while; what they asked for is
   listed so you can see why. The portal itself is never stopped. */
const REMOVAL_WINDOW_WORDS={15:'15 minutes',60:'1 hour',240:'4 hours'};
async function renderRemovalGuard(){
  const box=$('removal-guard'),panel=$('removal-guard-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('removal_guard_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('removal_guard_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  box.replaceChildren();
  const input=document.createElement('input');input.type='checkbox';input.checked=g.on;input.id='removal-guard-on';
  input.onchange=run(async()=>{input.disabled=true;try{await api('removal_guard_set',{project_id:project,on:input.checked})}catch(e){input.checked=!input.checked;throw e}finally{input.disabled=false}await renderRemovalGuard();if(typeof removalBulkLoad==='function')removalBulkLoad().catch(()=>{})});   // 1.75.0: the marks on the Projects page
  const row=el('label');row.append(input,' Ask me before agents and computers remove files or restore a revision');
  box.append(row);
  if(!g.on)return;
  if(typeof approvalsBuild==='function'){   // hub 1.43.0: a yes to one agent's removal, and every other request, in Settings, Approvals
    const n=el('p',undefined,'muted small-note'),go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    n.append('Say yes to one agent\'s removal, or see everything waiting for you: ',go,'.');box.append(n);
  }
  const act=el('div',undefined,'actions start removal-window');
  if(g.allowed_until){
    act.append(el('span','Removals are allowed until '+shortDate(g.allowed_until)+'.','muted'));
    const end=el('button','End now','sm');end.type='button';end.id='removal-end';
    end.onclick=busyHandler(end,async()=>{await api('removal_allow',{project_id:project,minutes:0});await renderRemovalGuard();notice('Removals need your yes again.')});
    act.append(end);
  }else{
    const pick=el('select',undefined,'sm');pick.id='removal-minutes';pick.setAttribute('aria-label','How long to allow removals');
    for(const m of g.windows){const o=el('option','for '+(REMOVAL_WINDOW_WORDS[m]||m+' minutes'));o.value=m;pick.append(o)}
    const allow=el('button','Allow removals','sm');allow.type='button';allow.id='removal-allow';
    allow.onclick=busyHandler(allow,async()=>{const r=await api('removal_allow',{project_id:project,minutes:+pick.value});await renderRemovalGuard();notice('Removals are allowed until '+new Date(r.allowed_until*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})+'.')});
    act.append(allow,pick);
  }
  box.append(act);
  const list=el('div',undefined,'removal-asks');
  if(!g.asks.length)list.append(el('p','Nobody has asked to remove anything since you last allowed it.','muted small-note'));
  for(const a of g.asks){
    const item=el('div',undefined,'removal-ask');
    item.append(el('strong',a.who),el('span',' asked to '+a.what+' · ','removal-what'),timeEl(a.at));
    list.append(item);
  }
  box.append(list);
  fold(list,{keep:3,noun:'asks'});
}
