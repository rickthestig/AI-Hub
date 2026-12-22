/* Signed provenance (hub 1.128.0, hubstore/provenance.py, docs/provenance.md). Every save carries a record of who made it (the key, its agent
   and person as the hub verified them, and apart from those the model, computer and session the caller reported), signed by the hub's own key
   and chained to the project's previous record; a computer and each of its agents can also sign the save request itself (client aihub-1.61.0).
   - Version history (static/js/history.js): a "signed" mark on each recorded revision, and a Provenance button that opens its record.
   - File history (static/js/files.js): the same mark on each version.
   - A project's Provenance dialog: its records, Check the chain, and Export as evidence (JSON that checks offline with ssh-keygen).
   - Settings, Security, Signed provenance: the hub's keys (rotate), the computers' signing keys (retire one), "require signed saves".
   What a record says the caller reported was written by agents: it is shown only as text. Every top-level name starts with provenance or
   PROVENANCE. */
const PROVENANCE_AGENT={verified:['signed by the agent','success'],'bad signature':['agent signature bad','danger'],'unknown key':['unknown signing key','warn'],'too old':['agent signature too old','warn']};
function provenanceButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function provenanceWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
/* The mark beside a revision or a file version: brief is {signed, agent_signed, agent} from get_project / file_history. */
function provenancePill(brief){
  if(!brief)return null;
  const a=PROVENANCE_AGENT[brief.agent_signed];
  const n=a?pill(a[0],a[1]):pill(brief.signed?'signed':'not signed',brief.signed?'info':'warn');
  n.title=brief.signed?'The hub signed a record of who made this save'+(brief.agent?` (agent ${brief.agent})`:'')+(a?'; '+a[0]:'')+'.':'This save has a record, but the hub could not sign it (its web token could not be read).';
  return n;
}
function provenanceDownload(out){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.text],{type:'application/json'}));a.download=out.name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  notice(`Exported ${out.count} ${out.count===1?'record':'records'} (file SHA-256 ${out.sha256})`+(out.cut?'. There were more than one file holds.':'.'),out.cut);
}
function provenanceCheckWords(k){
  if(!k)return '';
  if(k.ok)return 'Checks out: hash, hub signature'+(k.agent==='verified'?', agent signature':'')+(k.files==='match'?' and files':'')+' all match.';
  const bad=[];
  if(k.hash!=='ok'||!k.statement_matches)bad.push('the record was changed after it was signed');
  if(k.hub==='invalid')bad.push('the hub signature does not match');
  if(k.hub==='unsigned')bad.push('the hub could not sign it');
  if(k.hub==='unknown key')bad.push('it names a hub key this hub does not have');
  if(k.files==='differ')bad.push('the kept files no longer match it');
  return 'Does not check out: '+(bad.join('; ')||'see the details')+'.';
}
function provenanceRecordRow(r,projectId){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  const head=el('strong','Revision '+r.revision+' ');info.append(head);
  const brief={signed:r.check&&r.check.hub==='valid',agent_signed:r.agent_signature&&r.agent_signature.state,agent:r.who&&r.who.agent};
  const p=provenancePill(brief);if(p)info.append(p);
  const w=r.who||{};
  const verified=[w.key_label&&'key '+w.key_label,w.agent&&'agent '+w.agent,w.person&&'person '+w.person,w.via&&'by '+w.via].filter(Boolean).join(' · ');
  const reported=[w.model&&'model '+w.model,w.device&&'computer '+w.device,w.session&&'session '+w.session].filter(Boolean).join(' · ');
  info.append(el('small',' '+[provenanceWhen(r.at),verified].filter(Boolean).join(' · ')));
  if(reported)info.append(el('p','Reported by the caller: '+reported,'muted small-note'));
  if(r.summary)info.append(el('p',r.summary,'small-note'));
  const ch=r.changes||{};
  info.append(el('p',`${ch.added||0} added, ${ch.changed||0} changed, ${ch.removed||0} removed · `+provenanceCheckWords(r.check),r.check&&r.check.ok?'muted small-note':'error small-note'));
  if(r.agent_signature&&r.agent_signature.why)info.append(el('p',r.agent_signature.why,'muted small-note'));
  const h=el('p','','muted small-note');h.append(el('span','Record hash '),el('code',(r.hash||'').slice(0,16)),el('span',r.key?' · hub key '+r.key:''));info.append(h);
  row.append(info);
  if(projectId){
    const acts=el('div',undefined,'row-actions');
    acts.append(provenanceButton('Full record','',async()=>{
      const one=await api('provenance',{project_id:projectId,revision:r.revision});
      const pre=el('pre',JSON.stringify(one.record||one,null,1),'small-note');pre.style.whiteSpace='pre-wrap';pre.style.maxHeight='40vh';pre.style.overflow='auto';
      row.after(pre);
    }));
    row.append(acts);
  }
  return row;
}
/* A project's Provenance dialog, opened on one revision or on the newest records. */
async function provenanceShow(projectId,revision,from){
  const p=popupMake('provenance','Signed provenance','Who made each save, as the hub verified it, signed by the hub and chained to the save before it.');
  const body=p.body;body.replaceChildren(el('p','Loading...','muted small-note'));
  popupOpen('provenance',from);
  let before=null;
  const list=el('div',undefined,'rows'),chain=el('p','','small-note');
  const more=provenanceButton('Show older','',async()=>{await page()});
  async function page(){
    const g=await api('provenance',{project_id:projectId,...(before?{before}:{})});
    list.append(...g.records.map(r=>provenanceRecordRow(r,projectId)));
    before=g.before;more.hidden=!g.more;
    if(!g.records.length&&!list.childElementCount)list.append(el('p','This project has no provenance records yet: saves made before hub 1.128.0 have none.','muted small-note'));
  }
  const tools=el('div',undefined,'row-actions');
  tools.append(provenanceButton('Check the chain','',async()=>{
    const v=await api('provenance_verify',{project_id:projectId});
    chain.textContent=v.ok?`The chain holds: ${v.checked} ${v.checked===1?'record':'records'} checked, ${v.counts.agent_verified} also signed by the agent.`+(v.unrecorded_count?` ${v.unrecorded_count} later revision(s) have no record.`:'')
      :`The chain does not hold: `+v.problems.map(x=>`revision ${x.revision}: ${x.why}`).join('; ')+'.';
    chain.className=v.ok?'small-note':'small-note error';
  }));
  if(typeof portalMay!=='function'||portalMay('provenance_export',typeof portalWho==='function'?await portalWho():null))
    tools.append(provenanceButton('Export as evidence','',async()=>provenanceDownload(await api('provenance_export',{project_id:projectId}))));
  try{
    if(revision){
      const one=await api('provenance',{project_id:projectId,revision});
      body.replaceChildren(one.record?provenanceRecordRow(one.record,projectId):el('p',one.why||'No record.','muted small-note'),tools,chain,el('h4','Newest records'),list,more);
    }else body.replaceChildren(tools,chain,list,more);
    await page();
  }catch(x){body.replaceChildren(el('p',x.message,'error small-note'))}
}
/* ---- Settings, Security, Signed provenance ---- */
function provenanceBuild(){
  if($('settings-provenance')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-provenance','Signed provenance','Every save carries a record of who made it: the key and the agent and person it belongs to, as the hub verified them, and the model, computer and session the caller reported. The hub signs each record with its own key and chains it to the project\'s previous one, so a changed or removed record shows. Computers on client aihub-1.61.0 or later also sign their save requests with a key of their own for each agent. Each project\'s history has a Provenance button with the records, a chain check and an export that checks offline with ssh-keygen.');
  const body=el('div');body.id='provenance-body';p.append(body);
  return p;
}
async function provenanceLoad(){
  if(!provenanceBuild()&&!$('settings-provenance'))return;
  const p=$('settings-provenance'),body=$('provenance-body');
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('provenance_settings',w)){p.hidden=true;return}
  let s;try{s=await api('provenance_settings',{})}catch(x){p.hidden=true;return}
  p.hidden=false;
  const top=el('p','','small-note');
  top.append(el('strong',`${s.records} ${s.records===1?'record':'records'}`),el('span',`, ${s.signed} signed by the hub, ${s.agent_verified} also signed by the agent${s.since?', since '+provenanceWhen(s.since):''}.`+(s.can_sign?'':' The hub cannot sign right now: its web token could not be read.')));
  const keys=el('div',undefined,'rows');
  for(const k of s.hub_keys){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong',k===s.current||(s.current&&k.id===s.current.id)?'Hub key (signing now)':'Older hub key'),el('small',' made '+provenanceWhen(k.created)+(k.retired?', retired '+provenanceWhen(k.retired):'')));
    const f=el('p','','muted small-note');f.append(el('code',k.fingerprint));i.append(f);r.append(i);keys.append(r);
  }
  if(!s.hub_keys.length)keys.append(el('p','The hub makes its key with the first save it records.','muted small-note'));
  const tools=el('div',undefined,'row-actions');
  if(portalMay('provenance_key_rotate',w))tools.append(provenanceButton('Make a new hub key','',async()=>{
    if(!await askYesNo({title:'Make a new hub signing key?',text:'Records signed by the old key still check; new records use the new key.',yes:'Make new key'}))return;
    await api('provenance_key_rotate',{});notice('New hub signing key made.');await provenanceLoad();
  }));
  tools.append(provenanceButton('Copy allowed_signers','',async()=>{await navigator.clipboard.writeText(s.allowed_signers);notice('Copied the allowed_signers lines for ssh-keygen -Y verify.')}));
  const signers=el('div',undefined,'rows');
  const live=s.signers.filter(x=>!x.retired);
  for(const x of live){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong',x.computer+(x.agent?' · '+x.agent:' · the computer itself')),el('small',' registered '+provenanceWhen(x.created)));
    const f=el('p','','muted small-note');f.append(el('code',x.fingerprint));i.append(f);r.append(i);
    if(portalMay('provenance_signer_retire',w)){
      const a=el('div',undefined,'row-actions');
      a.append(provenanceButton('Retire','danger',async()=>{
        if(!await askYesNo({title:`Retire this signing key of ${x.computer}${x.agent?' ('+x.agent+')':''}?`,text:'Its saves then show an unknown key until that computer registers a new one (its client does at the next check-in).',yes:'Retire key',danger:true}))return;
        await api('provenance_signer_retire',{id:x.id});notice('Signing key retired.');await provenanceLoad();
      }));
      r.append(a);
    }
    signers.append(r);
  }
  if(!live.length)signers.append(el('p','No computer has registered a signing key yet. Clients from aihub-1.61.0 do it by themselves after aihub.py update.','muted small-note'));
  const req=el('input');req.type='checkbox';req.checked=!!s.require_signed;
  const lab=el('label','','small-note');lab.append(req,el('span',' Require signed saves: a computer that registered a signing key may only save with a good signature from it (an older client there, or its key used somewhere else, is refused). Computers that never registered one, apps and the portal are not affected.'));
  const may=portalMay('provenance_settings_set',w);req.disabled=!may;
  req.onchange=run(async()=>{await api('provenance_settings_set',{require_signed:req.checked});notice(req.checked?'Signed saves are now required from computers with a signing key.':'Unsigned saves are accepted again.');await provenanceLoad()});
  body.replaceChildren(top,el('h4','The hub\'s signing keys'),keys,tools,el('h4','Computers\' signing keys'),signers,lab,...(may?[]:[el('p','Only an owner changes this.','muted small-note')]));
}
