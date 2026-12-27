/* Project detail: handoffs. */
/* ---- Project detail: handoffs ---- */
function handoffRow(h,showProject){
  const row=el('div',undefined,'token-row');
  const info=el('span',undefined,'row-info');
  const title=(showProject?h.project_name+' · ':'')+`revision ${h.revision} → ${h.to_label}`;
  const head=el('span',undefined,'row-title');head.append(el('strong',title),' ',pill(h.status));
  info.append(head);
  const meta=el('small',undefined,'muted');
  meta.append(`from ${h.from_label} · `,timeEl(h.created));
  const bits=[];
  if(h.agent)bits.push('agent '+h.agent);
  if(h.claimed_label)bits.push('picked up by '+h.claimed_label);
  if(bits.length)meta.append(' · '+bits.join(' · '));
  info.append(meta);
  for(const report of h.reports||[]){
    info.append(el('small',[report.label,report.state,report.detail].filter(Boolean).join(' · '),'muted'));
  }
  if(h.note)info.append(el('small',h.note,'note'));
  if(h.caution&&typeof plantedCaution==='function')info.append(plantedCaution(h.caution));   // 1.234.0 (static/js/planted.js)
  const conv=h.conversation;   // a conversation that came with it, sealed for the receiving computer (docs/conversation-carry.md)
  if(conv){
    const kib=Math.max(1,Math.round((conv.size||0)/1024));
    const said={waiting:'waiting to be fetched',fetched:'fetched',expired:'expired, deleted',superseded:'deleted (handoff replaced)',cancelled:'deleted (handoff cancelled)',withdrawn:'withdrawn, deleted'}[conv.state]||conv.state;
    info.append(el('small',`with the ${conv.agent} conversation (${kib} KiB, sealed for ${(conv.recipients||[]).join(', ')||'the receiving computer'}): ${said}`,'muted'));
  }
  row.append(icon('handoff','row-ico'),info);
  if(h.status==='pending'){
    const c=el('button','Cancel','sm');c.type='button';
    c.onclick=busyHandler(c,async()=>{
      if(!await askYesNo({title:'Cancel this pending handoff?',yes:'Cancel handoff',no:'Keep it',danger:true}))return;
      await api('handoff_cancel',{handoff_id:h.id});
      if(!$('status-view').hidden)await statusAgain();
      else await refreshHandoffs();
    });
    const a=el('span',undefined,'row-actions');a.append(c);
    if(conv&&conv.state==='waiting'&&(typeof portalMay!=='function'||portalMay('conversation_carry_withdraw'))){
      const w=el('button','Withdraw conversation','sm');w.type='button';
      w.onclick=busyHandler(w,async()=>{await api('conversation_carry_withdraw',{handoff_id:h.id});notice('The conversation is deleted from the hub; the handoff still waits.');if(!$('status-view').hidden)await statusAgain();else await refreshHandoffs()});
      a.append(w);
    }
    row.append(a);
  }
  return row;
}
async function refreshHandoffs(){
  if(!current)return;
  const still=projectStill(),key='handoffs:'+current.id,rows=await api('handoffs_list',{project_id:current.id,limit:listWant(key,10,200)});
  if(!still())return;   // 1.231.0: another project was opened meanwhile
  const box=$('handoff-list');
  box.replaceChildren();
  for(const h of rows.slice(0,listN(key,10)))box.append(handoffRow(h,false));
  if(!rows.length)box.append(emptyState('ill-inbox','No handoffs for this project yet.','Send one to continue on another computer.',true));
  fold(box,{keep:2,noun:'handoffs',key:'handoff-list'});
  listEnd(box,{key,start:10,cap:200,got:rows.length,noun:'handoffs',foldKey:'handoff-list',load:refreshHandoffs});
  const pending=rows.filter(h=>h.status==='pending').length;
  setCount('count-handoff',pending,pending>0);
}
async function renderHandoffForm(){
  const sel=$('handoff-device');
  const keep=sel.value;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  const canAccess=typeof portalMay!=='function'||(portalMay('access_list',w)&&portalMay('access_settings',w));
  const [computers,access,rule,settings]=await Promise.all([
    api('computers_list').catch(()=>null),   // 1.231.0: a refused list of computers no longer keeps the rest away
    canAccess?api('access_list',{project_id:project}).catch(()=>null):null,
    canAccess?api('project_rule',{project_id:project}).catch(()=>null):null,
    canAccess?api('access_settings').catch(()=>null):null
  ]);
  if(!current||current.id!==project)return;
  const box=$('project-access'),panel=$('project-access-panel');
  box.replaceChildren();
  if(access&&rule&&settings){
    if(panel)panel.hidden=false;
    function toggle(label,checked,save){
      const input=document.createElement('input');input.type='checkbox';input.checked=checked;
      input.onchange=run(async()=>{input.disabled=true;try{await save(input.checked)}catch(e){input.checked=!input.checked;throw e}finally{input.disabled=false}});
      const row=el('label');row.append(input,' '+label);box.append(row);
    }
    toggle('Automatic retention (latest 30 revisions plus one per older week)',access.retention,enabled=>api('retention_set',{project_id:project,enabled}));
    toggle('Protect this project',access.protected.includes(project),protectedValue=>api('project_protect',{project_id:project,protected:protectedValue}));
    toggle('No file size limit (per-project rule; others keep the default)',rule.no_file_limit,noLimit=>api('project_limit',{project_id:project,no_file_limit:noLimit}));
    // How saves reach this project's home computers: the hub-wide Access setting, or this project's own choice (connections.js has the choices).
    const hubDeploy=(DEPLOY_CHOICES.find(([v])=>v===settings.deploys)||['',settings.deploys])[1].toLowerCase();
    const deployRow=el('label','Saves reach home computers ');
    deployRow.append(choiceSelect([['','Hub setting ('+hubDeploy+')'],...DEPLOY_CHOICES],settings.deploy_rules[project]||'',async mode=>{await api('deploy_rule_set',{project_id:project,mode});await renderHandoffForm()}));
    box.append(deployRow);
    // Off by default: a handoff of this project may take the sending computer's conversation along, sealed for the receiving computer.
    if(typeof portalMay!=='function'||portalMay('conversation_carry_set',w)){
      const carry=await api('conversation_carry_get',{project_id:project}).catch(()=>null);
      if(carry&&current&&current.id===project)toggle("Handoffs may carry the sending computer's agent conversation (transcripts can hold secrets; cleaned and sealed, docs/conversation-carry.md)",
        !!(carry.projects[0]&&carry.projects[0].allowed),allowed=>api('conversation_carry_set',{project_id:project,allowed}));
      if(!current||current.id!==project)return;   // 1.231.0: this box is another project's now
    }
    if(!computers){
      const again=el('button','Retry','sm');again.type='button';again.onclick=busyHandler(again,renderHandoffForm);
      const line=el('p',"Couldn't load your computers, so which of them may open this project is not shown. ",'note small-note');line.append(again);box.append(line);
    }
    for(const pc of computers||[])for(const c of pc.clients){
      toggle('Grant access to '+c.label,access.grants.some(g=>g.device===c.id),granted=>api('access_grant',{project_id:project,device_id:c.id,granted}));
    }
  }else if(panel){
    panel.hidden=true;
  }
  if(computers)sel.replaceChildren(new Option('Any device',''));
  // A computer reaches every client enrolled under its signature; a single client can still be picked beneath it.
  for(const pc of computers||[]){
    if(!pc.id){for(const c of pc.clients)sel.append(new Option(c.label+' (not bound to a computer yet)',c.id));continue}
    const group=document.createElement('optgroup');group.label=pc.name;
    group.append(new Option(`${pc.name} — whole computer (${pc.clients.length} client${pc.clients.length===1?'':'s'})`,pc.id));
    for(const c of pc.clients)group.append(new Option('only '+c.label+(c.agents.length?' ('+c.agents.map(a=>c.launch?.[a]?a+' ('+c.launch[a]+')':a).join(', ')+')':''),c.id));
    sel.append(group);
  }
  if([...sel.options].some(o=>o.value===keep))sel.value=keep;
  await refreshHandoffs();
}
$('handoff-send').onclick=busyHandler($('handoff-send'),async()=>{
  if(!current.revision)throw Error('Nothing to hand off yet: save a checkpoint first.');
  const id=current.id,note=$('handoff-note').value,still=projectStill(),sent=await api('handoff_send',{project_id:current.id,to:$('handoff-device').value,note:$('handoff-note').value,agent:$('handoff-agent').value.trim()});
  if(still()){$('handoff-note').value='';if(typeof polishDraftKeep==='function')polishDraftKeep();await refreshHandoffs()}else projectDraftSent(id,{'handoff-note':note});   // 1.231.0: a note begun on another project meanwhile stays
  notice(sent.warning||'Handoff sent. On the receiving computer run: python modelswitch.py pickup');
});
async function renderDetailExtras(){
  renderHistory();
  renderProjectActions();
  resetPrune();
  const still=projectStill(),parts=await Promise.allSettled([renderStats(),renderHandoffForm(),typeof renderProjectState==='function'?renderProjectState():null,typeof renderRemovalGuard==='function'?renderRemovalGuard():null,typeof renderChangeReview==='function'?renderChangeReview():null,typeof renderGitLink==='function'?renderGitLink():null,typeof renderPeerHubs==='function'?renderPeerHubs():null,typeof renderShareLinks==='function'?renderShareLinks():null,typeof renderProgressPages==='function'?renderProgressPages():null,typeof renderOnlinePages==='function'?renderOnlinePages():null,typeof renderReadmeRefresh==='function'?renderReadmeRefresh():null,typeof renderDeps==='function'?renderDeps():null,typeof renderLiveChecks==='function'?renderLiveChecks():null,typeof renderEventRules==='function'?renderEventRules():null,typeof renderOutside==='function'?renderOutside():null,typeof renderProjectTemplates==='function'?renderProjectTemplates():null,typeof renderProjectSecrets==='function'?renderProjectSecrets():null,typeof renderSecretChecksProject==='function'?renderSecretChecksProject():null,typeof renderBoardWork==='function'?renderBoardWork():null,typeof renderImpact==='function'?renderImpact():null,typeof renderAgain==='function'?renderAgain():null,typeof renderProjectReady==='function'?renderProjectReady():null,typeof renderUnsaved==='function'?renderUnsaved():null,typeof renderAppErrors==='function'?renderAppErrors():null,typeof renderProjectCopy==='function'?renderProjectCopy():null]);   // 1.89.0: renderBoardWork (static/js/board.js); 1.124.0: renderImpact (static/js/impact.js); 1.233.0: renderEventRules (static/js/event-rules.js); 1.261.0: renderOutside (static/js/outside.js)
  // 1.231.0: one part that fails no longer stops the others, and is said once (a sign-in that ended says so itself).
  const why=[...new Set(parts.filter(p=>p.status==='rejected'&&!p.reason?.signedOut).map(p=>p.reason?.message||String(p.reason)))];
  if(why.length&&still())notice('Part of this project did not load: '+why.join(' '),true);
}
// Project state panel (static/js/state.js), loaded from here so the portal pages need no change (skipped when bundled).
if(!window.__AIHUB_BUNDLED){const s=document.createElement('script');s.src=new URL('state.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
