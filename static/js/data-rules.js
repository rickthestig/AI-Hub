/* Retention, legal holds and data export (hubstore/data_rules.py and hubstore/holds.py, hub 1.55.0): the Settings page's Data tab.
   Retention: how many days the hub keeps quick-task and handoff prompts, replies (and deploy task output), agent activity and audit trail
   entries, with the other things it keeps for a while and where those are set. Legal holds: place one on a project or (more than one person)
   a person, end it with a reason, and clear the copies kept for ended holds. Export or delete: one project's or one person's data as a JSON
   file, or deleted after a preview and the typed name. Owners change everything; a security admin places holds and exports; an auditor reads.
   The hub refuses what a role may not do anyway. Every top-level name here starts with dataRules or DATA_RULES. Names and reasons are
   people's own text, shown only as text. */
const DATA_RULES_SCOPES={project:'A project',person:'A person'};
const DATA_RULES_COUNTS={revisions:['revision','revisions'],memories:['memory','memories'],handoffs:['handoff','handoffs'],tasks:['task','tasks'],
  scratchpad:['scratchpad entry','scratchpad entries'],locks:['lock','locks'],members:['member or group','members and groups'],
  token_reports:['token report','token reports'],agents_now:['Agents now row','Agents now rows'],memberships:['project membership','project memberships'],
  groups:['group','groups'],sign_in_links:['sign-in link','sign-in links'],alert_destinations:['alert destination','alert destinations'],
  quick_tasks:['quick task','quick tasks'],budgets_and_quotas:['budget or quota','budgets and quotas'],usage_alerts:['usage alert','usage alerts']};
let dataRulesLast=null;
function dataRulesRole(){   // static/js/admins.js (hub 1.45.0): the hub account and co-owners are owners
  if(typeof adminsWho==='undefined'||!adminsWho||adminsWho.hub_account)return 'owner';
  return adminsWho.role||'owner';
}
function dataRulesOwner(){return dataRulesRole()==='owner'}
function dataRulesCanHold(){return ['owner','security'].includes(dataRulesRole())}
function dataRulesWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function dataRulesDays(n){return n===1?'1 day':n.toLocaleString()+' days'}
function dataRulesCounts(counts){
  const parts=[];
  for(const [k,n] of Object.entries(counts||{})){if(!n)continue;const w=DATA_RULES_COUNTS[k]||[k.replace(/_/g,' '),k.replace(/_/g,' ')];parts.push(n.toLocaleString()+' '+(n===1?w[0]:w[1]))}
  return parts.length?parts.join(', '):'nothing else';
}
function dataRulesSelect(id,label){const s=document.createElement('select');s.id=id;s.setAttribute('aria-label',label);return s}
function dataRulesDownload(out){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.content],{type:out.mime}));a.download=out.filename;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  const cut=(out.truncated||[]).length;
  notice(`Exported ${out.count.toLocaleString()} ${out.count===1?'record':'records'}`+(cut?`. Some lists stop at their limit: ${out.truncated.join(', ')}.`:'.'),!!cut);
}
function dataRulesBuild(){
  if($('settings-data-retention')||!$('settings-pane-data'))return false;
  // Retention
  const r=settingsPanel('data','settings-data-retention','Retention','How long the hub keeps these records. Leave a box empty for the built-in time. A shorter time applies within the hour. Nothing a legal hold covers is removed, whatever the time.');
  const form=el('form');form.id='data-retention-form';
  const box=el('div',undefined,'field-pair');box.id='data-retention-fields';
  const save=el('button','Save','primary');save.type='submit';save.id='data-retention-save';
  const acts=el('div',undefined,'actions start');acts.append(save);
  const note=el('p','','muted small-note');note.id='data-retention-note';
  form.append(box,note,acts);
  form.onsubmit=busyHandler(save,async()=>{
    const s=dataRulesLast;if(!s)return;
    const changed={};
    for(const k of s.retention){
      const i=$('data-retention-'+k.kind);if(!i)continue;
      const v=i.value.trim(),was=k.kind==='audit'?(k.days===k.builtin?'':String(k.days)):(k.days==null?'':String(k.days));
      if(v===was)continue;
      if(v===''){changed[k.kind]=0;continue}
      const n=Number(v);
      if(!Number.isInteger(n)||n<s.limits[0]||n>s.limits[1])throw Error(`${k.label}: a whole number of days from ${s.limits[0]} to ${s.limits[1]}, or empty for the built-in ${k.builtin}.`);
      changed[k.kind]=n;
    }
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    const shorter=s.retention.filter(k=>k.kind in changed&&(changed[k.kind]||k.builtin)<k.keeps);
    if(shorter.length&&!await askYesNo({title:'Keep these records for less time?',text:`Keep ${shorter.map(k=>k.label.toLowerCase()+' for '+dataRulesDays(changed[k.kind]||k.builtin)).join('; ')}? Older records go within the hour, except what a legal hold covers. This cannot be undone.`,yes:'Save shorter times',danger:true}))return;
    dataRulesFill(await api('data_retention_set',changed),true);notice('Saved the retention times.');
  });
  const also=el('div');also.id='data-retention-also';
  r.append(form,el('h4','Also kept for a while'),also);
  // Legal holds
  const h=settingsPanel('data','settings-data-holds','Legal holds','A hold keeps everything in a project, or about a person, until an owner ends it. The tidies skip it, history pruning and deleting are refused, and anything that is still removed (a revoked key\'s quick tasks, a memory written over) is copied first. Say why: a matter, a request or a ticket.');
  const place=el('form');place.id='data-hold-form';
  const scope=dataRulesSelect('data-hold-scope','What the hold covers'),target=dataRulesSelect('data-hold-target','Which one');
  scope.onchange=()=>dataRulesTargets();
  const reason=document.createElement('input');reason.id='data-hold-reason';reason.maxLength=300;reason.autocomplete='off';reason.placeholder='Matter, request or ticket';
  const pair=el('div',undefined,'field-pair');
  const sf=settingsField('Hold',scope);sf.id='data-hold-scope-field';
  pair.append(sf,settingsField('On',target));
  const go=el('button','Place hold','primary');go.type='submit';go.id='data-hold-place';
  const pacts=el('div',undefined,'actions start');pacts.append(go);
  place.append(pair,settingsField('Reason',reason),pacts);
  place.onsubmit=busyHandler(go,async()=>{
    if(!target.value)throw Error('Choose what the hold covers.');
    if(!reason.value.trim())throw Error('Say why: a matter, a request or a ticket.');
    const v=await api('legal_hold_place',{scope:scope.value,target:target.value,reason:reason.value});
    reason.value='';
    notice(v.already?`${v.name} is already under a legal hold.`:`Placed a legal hold on ${v.name}.`);await dataRulesLoad();
  });
  const open=el('div',undefined,'rows');open.id='data-holds-open';
  const ended=el('div',undefined,'rows');ended.id='data-holds-ended';
  const copies=el('div',undefined,'actions start');copies.id='data-holds-copies';
  h.append(place,el('h4','Open holds'),open,copies,el('h4','Ended holds'),ended);
  // Export or delete
  const x=settingsPanel('data','settings-data-export','Export or delete data','Everything the hub keeps about one project or one person, as a JSON file: history, memories, handoffs, tasks, scratchpad, locks, members, token reports, audit trail entries and holds. A project\'s files themselves are its ZIP download. A security admin\'s file leaves out what only owners may read, and says so. Deleting cannot be undone, and a project or person under a legal hold cannot be deleted.');
  const prow=el('div',undefined,'actions start data-rules-row');prow.id='data-export-project-row';
  const pick=dataRulesSelect('data-export-project','Project');
  const pexp=el('button','Export data','sm');pexp.type='button';pexp.id='data-export-project-go';
  pexp.onclick=busyHandler(pexp,async()=>{if(!pick.value)throw Error('Choose a project.');dataRulesDownload(await api('project_export',{project_id:pick.value}))});
  const pdel=el('button','Delete project and data','sm danger-ghost');pdel.type='button';pdel.id='data-delete-project';
  pdel.onclick=busyHandler(pdel,()=>dataRulesDeleteProject(pick.value));
  prow.append(settingsField('Project',pick),pexp,pdel);
  const urow=el('div',undefined,'actions start data-rules-row');urow.id='data-export-person-row';
  const who=dataRulesSelect('data-export-person','Person');
  const uexp=el('button','Export data','sm');uexp.type='button';uexp.id='data-export-person-go';
  uexp.onclick=busyHandler(uexp,async()=>{if(!who.value)throw Error('Choose a person.');dataRulesDownload(await api('person_export',{user:who.value}))});
  const udel=el('button','Delete person and data','sm danger-ghost');udel.type='button';udel.id='data-delete-person';
  udel.onclick=busyHandler(udel,()=>dataRulesDeletePerson(who.value));
  urow.append(settingsField('Person',who),uexp,udel);
  const unote=el('p','A person is deleted after they are offboarded (Settings, People). What they made in projects stays, under their keys\' names, and their audit trail entries stay for the trail\'s kept days.','muted small-note');unote.id='data-export-person-note';
  x.append(prow,urow,unote);
  return true;
}
function dataRulesFill(s,saved=false){
  refreshDraftForm($('data-retention-form'),()=>dataRulesFillFields(s),saved);
}
function dataRulesFillFields(s){
  if(!s||!$('data-retention-form'))return;
  dataRulesLast=s;
  const owner=dataRulesOwner(),hold=dataRulesCanHold(),multi=s.mode==='multi';
  // Retention
  $('data-retention-fields').replaceChildren(...s.retention.map(k=>{
    const i=document.createElement('input');i.type='number';i.min=s.limits[0];i.max=s.limits[1];i.step=1;i.id='data-retention-'+k.kind;
    i.placeholder='built-in: '+dataRulesDays(k.builtin);i.disabled=!owner;
    const own=k.kind==='audit'?k.days!==k.builtin:k.days!=null;
    i.value=own?String(k.days):'';
    const f=settingsField(k.label+' (days)',i);f.id='data-retention-field-'+k.kind;
    if(k.kind==='replies')f.append(el('small',`Deploy task output: ${dataRulesDays(k.tasks)}${k.days==null?' (its own built-in)':''}.`,'muted'));
    if(k.kind==='audit')f.append(el('small',`At most ${k.max_rows.toLocaleString()} entries. The same setting as the audit trail's in Settings, Security.`,'muted'));
    return f;
  }));
  $('data-retention-save').hidden=!owner;
  $('data-retention-note').textContent=owner?'Now kept: '+s.retention.map(k=>k.label.toLowerCase()+' '+dataRulesDays(k.keeps)).join('; ')+'.':'Only an owner changes these.';
  $('data-retention-also').replaceChildren(...s.also.map(a=>{
    const p=el('p','','muted small-note');p.append(el('strong',a.what+': '),(a.keeps?dataRulesDays(a.keeps):a.text)+(a.where?'. Set in '+a.where:'')+'.');return p;
  }));
  // Legal holds
  const scope=$('data-hold-scope'),was=scope.value;
  scope.replaceChildren(...s.scopes.map(k=>new Option(DATA_RULES_SCOPES[k],k)));
  if(s.scopes.includes(was))scope.value=was;
  $('data-hold-scope-field').hidden=s.scopes.length<2;
  dataRulesTargets();
  $('data-hold-form').hidden=!hold;
  const open=$('data-holds-open');
  open.replaceChildren(...s.holds.map(dataRulesHoldRow));
  if(!s.holds.length)open.append(el('p','No legal hold is open: the retention times apply everywhere.','muted small-note'));
  const ended=$('data-holds-ended');
  ended.replaceChildren(...s.ended.map(dataRulesHoldRow));
  if(!s.ended.length)ended.append(el('p','None yet.','muted small-note'));
  else fold(ended,{keep:3,noun:'holds',key:'data-holds-ended'});
  const c=s.copies,cbox=$('data-holds-copies');
  const line=el('span',c.total?`${c.total.toLocaleString()} ${c.total===1?'copy':'copies'} kept`+(c.clearable?`, ${c.clearable.toLocaleString()} for holds that have ended.`:', all for open holds.'):'No copies kept.','muted small-note');
  cbox.replaceChildren(line);
  if(owner&&c.clearable){
    const b=el('button','Clear copies of ended holds','sm danger-ghost');b.type='button';b.id='data-holds-clear';
    b.onclick=busyHandler(b,async()=>{
      if(!await askYesNo({title:'Delete the copies of ended holds?',text:`Delete the ${c.clearable.toLocaleString()} ${c.clearable===1?'copy':'copies'} kept for legal holds that have ended? Copies an open hold covers stay. This cannot be undone.`,yes:'Delete copies',danger:true}))return;
      const r=await api('legal_hold_copies_clear');notice(`Deleted ${r.cleared.toLocaleString()} kept ${r.cleared===1?'copy':'copies'}.`);await dataRulesLoad();
    });
    cbox.append(b);
  }
  // Export or delete
  const pick=$('data-export-project'),keep=pick.value;
  const label=p=>p.name+(p.bin?' (in the bin)':'')+(p.archived?' (archived)':'')+(p.held?' (on hold)':'');
  pick.replaceChildren(new Option('Choose a project',''),...s.projects.filter(p=>!p.archived).concat(s.projects.filter(p=>p.archived)).map(p=>new Option(label(p),p.id)));
  if([...pick.options].some(o=>o.value===keep))pick.value=keep;
  const exp=dataRulesCanHold();
  $('data-export-project-go').hidden=!exp;$('data-delete-project').hidden=!owner;
  $('data-export-project-row').hidden=!exp&&!owner||!s.projects.length;
  const who=$('data-export-person'),kw=who.value;
  who.replaceChildren(new Option('Choose a person',''),...s.people.map(u=>new Option(u.name+(u.disabled?' (offboarded)':'')+(u.held?' (on hold)':''),u.id)));
  if([...who.options].some(o=>o.value===kw))who.value=kw;
  $('data-export-person-go').hidden=!exp;$('data-delete-person').hidden=!owner;
  $('data-export-person-row').hidden=!multi||!s.people.length||(!exp&&!owner);
  $('data-export-person-note').hidden=$('data-export-person-row').hidden;
}
function dataRulesTargets(){
  const s=dataRulesLast,t=$('data-hold-target');if(!s||!t)return;
  const keep=t.value,scope=$('data-hold-scope').value||'project';
  const list=scope==='person'?s.people.filter(u=>!u.held).map(u=>new Option(u.name+(u.disabled?' (offboarded)':''),u.id)):
    s.projects.filter(p=>!p.held).map(p=>new Option(p.name+(p.bin?' (in the bin)':'')+(p.archived?' (archived)':''),p.id));
  t.replaceChildren(...list);
  if([...t.options].some(o=>o.value===keep))t.value=keep;
  $('data-hold-place').disabled=!list.length;
}
function dataRulesHoldRow(h){
  const row=el('div',undefined,'token-row data-rules-hold'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  head.append(pill(h.scope==='person'?'Person':'Project',h.open?'warn':'neutral'),' ',el('strong',h.name));
  if(h.gone)head.append(' ',pill(h.scope==='person'?'person deleted':'project deleted','neutral'));
  const meta=['placed '+dataRulesWhen(h.placed)+(h.placed_by?' by '+h.placed_by:'')];
  if(!h.open)meta.push('ended '+dataRulesWhen(h.ended)+(h.ended_by?' by '+h.ended_by:''));
  if(h.kept)meta.push(h.kept.toLocaleString()+' '+(h.kept===1?'copy':'copies')+' kept');
  info.append(head,el('small','Reason: '+h.reason),el('small',meta.join(' · '),'muted'));
  if(!h.open&&h.end_reason)info.append(el('small','Why it ended: '+h.end_reason));
  row.append(info);
  if(h.open&&dataRulesOwner()){
    const b=el('button','End hold','sm');b.type='button';b.dataset.hold=h.id;
    b.onclick=busyHandler(b,async()=>{
      const why=await askText({title:`End the legal hold on ${h.name}?`,text:'What it covered follows the retention times again, so older records may go within the hour.',label:'Why is it ending?',hint:'A matter closed, a request withdrawn.',required:true,yes:'End hold',danger:true});
      if(why===null)return;
      if(!why.trim())throw Error('Say why the hold is ending; nothing changed.');
      await api('legal_hold_end',{id:h.id,reason:why});notice(`Ended the legal hold on ${h.name}.`);await dataRulesLoad();
    });
    actions.append(b);row.append(actions);
  }
  return row;
}
async function dataRulesDeleteProject(id){
  if(!id)throw Error('Choose a project.');
  const p=await api('project_data_delete',{project_id:id});
  if(p.held)throw Error(p.warnings[0]||'A legal hold covers this project, so it cannot be deleted.');
  // hub 1.211.0: the question and the name to type are one pop-up (static/js/ask.js); the project's id is still taken too
  if(!await askTyped({title:`Delete "${p.name}"?`,text:`This permanently deletes "${p.name}" and everything the hub keeps about it: ${dataRulesCounts(p.counts)}. Its ${p.audit_kept.toLocaleString()} audit trail ${p.audit_kept===1?'entry stays':'entries stay'} for the trail's kept days. Export it first if you may need it. This cannot be undone.`,
    expect:p.name,accept:[p.id],expectLabel:"Type the project's name to delete it: ",label:"The project's name",mismatch:'The typed name does not match, so nothing was deleted.',yes:'Delete project'}))return;
  const r=await api('project_data_delete',{project_id:id,confirm:p.name});
  if(typeof current!=='undefined'&&current&&current.id===id)current=null;
  if(typeof refresh==='function')await refresh().catch(()=>{});
  notice(`Deleted ${r.name} and its data.`);await dataRulesLoad();
}
async function dataRulesDeletePerson(user){
  if(!user)throw Error('Choose a person.');
  const p=await api('person_data_delete',{user});
  if(p.blocked.length)throw Error(p.blocked.join(' '));
  if(!await askTyped({title:`Delete ${p.name}?`,text:`This permanently deletes ${p.name} and their personal records: ${dataRulesCounts(p.counts)}. What they made in projects stays, and their ${p.audit_kept.toLocaleString()} audit trail ${p.audit_kept===1?'entry stays':'entries stay'} for the trail's kept days. Export their data first if you may need it. This cannot be undone.`,
    expect:p.name,expectLabel:'Type their name to delete them: ',label:'Their name',mismatch:'The typed name does not match, so nothing was deleted.',yes:'Delete person'}))return;
  const r=await api('person_data_delete',{user,confirm:p.name});
  notice(`Deleted ${r.name} and their personal records.`);await dataRulesLoad();
}
async function dataRulesLoad(){
  if(!dataRulesBuild()&&!$('settings-data-retention'))return;
  dataRulesFill(await api('data_settings'));
}
