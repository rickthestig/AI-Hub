/* Rules for agents (hub 1.263.0; hubstore/decision_memory.py, hubstore/agent_rules.py, docs/project-decisions.md): one project's rules and the ones for every
   project, in a project's Tools and among the Work Log's tools (there since 1.179.0 as Decisions; a search still finds that name). It says where a rule reaches
   and never that it is obeyed. agentRulesAdd opens the same box from elsewhere with words already in it, to be edited before they count. Every top-level name here
   starts with agentRules. Nothing here uses innerHTML. */
const AGENT_RULES_MAX=1000;
function agentRulesOwner(){return typeof portalWhoData==='undefined'||!portalWhoData||portalWhoData.hub_account||portalWhoData.role==='owner'}   // a rule for every project is the hub owner's to give
function agentRulesEvidence(x){
  x=String(x||'').trim();if(!x)return [];
  if(/^\d+$/.test(x))return [{kind:'revision',ref:x}];
  if(/[\/.]/.test(x)&&!/\s/.test(x))return [{kind:'file',ref:x}];
  return [{kind:'note',ref:x}];
}
function agentRulesFacts(d){
  const bits=[];
  if(d.state!=='active')bits.push({replaced:'Replaced',withdrawn:'Taken back',expired:'Ran out'}[d.state]||d.state);
  bits.push(d.created_by&&d.created_by!=='You (portal)'?'added by '+d.created_by:'by '+(d.owner||'you'));
  if(!d.all_projects&&d.revision)bits.push('since revision '+d.revision);
  if(d.expires)bits.push((d.state==='expired'?'ended ':'until ')+new Date(d.expires*1000).toLocaleDateString());
  if(d.evidence&&d.evidence.length)bits.push('because of '+d.evidence.map(e=>e.kind==='note'?e.ref:e.kind==='item'?'board task '+e.ref:e.kind+' '+e.ref).join(', '));
  if(d.note)bits.push(d.note);
  return bits.join(' · ');
}
function agentRulesRow(d,takeBack){
  const li=el('li',undefined,'agent-rule'),words=el('p',d.text,'agent-rule-text');
  li.append(words,el('small',agentRulesFacts(d),'muted'));
  if(d.state==='active'&&takeBack){const b=bButton('Take back','sm ghost',()=>takeBack(d));b.setAttribute('aria-label','Take back the rule: '+d.text.slice(0,80));li.append(' ',b)}
  return li;
}
/* The box for a new rule. pid: the project ('' offers only every project); given: {text, evidence, note}. done(rule) runs once it is saved. */
function agentRulesForm(pid,given,done,active){
  given=given||{};
  const box=el('div',undefined,'agent-rules-form'),text=bArea(given.text||'','For example: use the v2 orders API',AGENT_RULES_MAX);text.rows=3;
  const holds=bSelect([...(pid?[['here','This project']]:[]),...(agentRulesOwner()?[['all','Every project']]:[])],pid?'here':'all');
  const more=el('details'),ev=bInput('','A file, a revision number or a few words',300),days=bNum(0,0,3650);
  const repl=bSelect([['','Nothing']],''),inPlace=bField('In place of',repl);
  box._active=list=>{const was=repl.value;repl.replaceChildren(...[['','Nothing'],...(list||[]).map(d=>[d.id,d.text.slice(0,60)])].map(([v,t])=>new Option(t,v)));repl.value=(list||[]).some(d=>d.id===was)?was:'';inPlace.hidden=!(list||[]).length};
  more.append(el('summary','More: why, until when, in place of'),bField('Why it holds (optional)',ev),bField('Ends after this many days (0: never)',days),inPlace);box._active(active);
  holds.onchange=()=>{if(holds.value==='all')repl.value='';repl.disabled=holds.value==='all'};
  const add=bButton(given.button||'Add rule','primary sm',async()=>{
    if(!text.value.trim()){text.focus();throw Error('Write the rule first.')}
    const all=holds.value==='all';
    const got=await api('decision_add',{project_id:all?'':pid,text:text.value,evidence:given.evidence&&!ev.value.trim()?given.evidence:agentRulesEvidence(ev.value),expires_days:+days.value||0,replaces:all?'':repl.value});
    notice(all?'Added. It holds in every project.':'Added. Agents that start work from now on get it.');if(done)await done(got);
  });
  box.append(bField('Rule',text));
  if(pid&&agentRulesOwner())box.append(bField('Holds for',holds));
  box.append(more,add);box._text=text;
  return box;
}
async function agentRulesInto(out,pid,history){
  const read=h=>api('decisions_list',{project_id:pid,history:h}),live=v=>v.decisions.filter(d=>d.state==='active'),first=await read(!!history),nodes=[],lists=el('div');
  const [hl,hc]=bCheck('Show earlier ones too (replaced, taken back, ended)',!!history);
  /* Only the lists are drawn anew: a rule being written stays in its box, and the tick keeps the focus. */
  const again=async()=>{const h=hc.checked,v=await read(h);if(h===hc.checked){form._active(live(v));draw(v,h)}};
  nodes.push(el('p','Short instructions from you for whoever works on this project, such as "Never touch deploy/ without asking".','small-note'));
  const reach=el('details',undefined,'agent-rules-reach'),ul=el('ul');
  for(const t of ['Agents on the board, with their work.','Agents that ask the hub at the start of their work, on any computer.','Quick tasks, conversations and routines about this project.'])ul.append(el('li',t));
  reach.append(el('summary','Where a rule reaches'),ul,el('p','The ones that fit the task best come first. An agent that never asks the hub does not see them, and the hub cannot tell whether one follows them. A rule is never written into the project\'s files.','muted small-note'));
  const fresh=()=>agentRulesForm(pid,null,async()=>{const was=form;form=fresh();was.replaceWith(form);seen.replaceChildren();await again()});
  let form=fresh();nodes.push(reach,form,lists,hl);
  const takeBack=(id)=>async d=>{await api('decision_withdraw',{project_id:id,id:d.id});notice('Taken back. It stays in the history.');seen.replaceChildren();await again();if(document.activeElement===document.body)hc.focus({preventScroll:true})};   // its button went with it
  const list=(title,rows,empty,back)=>{const l=el('ul',undefined,'agent-rules-list');for(const d of rows)l.append(agentRulesRow(d,back));return [el('h4',title),rows.length?l:el('p',empty,'muted small-note')]};
  const draw=(v,h)=>lists.replaceChildren(...list(h?'This project, with earlier ones':'This project',v.decisions,'No rules yet. Write the first one above, or keep one from Approvals: what you ask for in a review is offered there.',takeBack(pid)),
    ...((v.for_all||[]).length?list('Every project',v.for_all,'',agentRulesOwner()?takeBack(''):null):[]));
  hc.onchange=run(again);
  const task=bInput('','What an agent would work on',300),seen=el('div');seen.setAttribute('role','status');
  const show=bButton('Show what it gets','sm ghost',async()=>{
    const p=await api('decision_packet',{project_id:pid,task:task.value});
    seen.replaceChildren(p.text?el('pre',p.text):el('p','Nothing: there are no rules yet.','muted small-note'),...(p.left_out?[el('p',countNoun(p.left_out,'more rule')+' did not fit. An agent can read all of them.','muted small-note')]:[]));
  });
  const tryBox=el('details');tryBox.append(el('summary','See what an agent gets'),bField('Task',task),show,seen);nodes.push(tryBox);
  form._active(live(first));draw(first,!!history);out.replaceChildren(...nodes);
}
/* The same box from somewhere else, in a pop-up: given as in agentRulesForm. */
function agentRulesAdd(pid,given,done){
  let d=$('agent-rules-add');
  if(!d){d=el('dialog');d.id='agent-rules-add';d.setAttribute('aria-labelledby','agent-rules-add-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const head=el('div',undefined,'dialog-head'),h=el('h2','Keep as a rule for agents');h.id='agent-rules-add-title';head.append(h);
  const body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');acts.append(bButton('Cancel','sm ghost',()=>shut(d)));
  const form=agentRulesForm(pid,given,async r=>{shut(d);if(done)await done(r)});
  body.append(el('p','Word it so that it also makes sense for the next task.','muted small-note'),form);d.replaceChildren(head,body,acts);openDialog(d);form._text.focus();
}
