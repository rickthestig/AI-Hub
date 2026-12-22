/* Agent keys (hub 1.115.0; hubstore/agent_keys.py, docs/agent-keys.md): the "Agent keys" panel on Settings, Security, Agent security. Each agent
   on a computer (Claude Code, Codex, OpenCode, ...) signs in with its own key, which that computer's AI Hub client asks for (aihub-1.56.0 and
   later). The panel lists them by computer, with each one's last use; Revoke turns one agent away at once and keeps it blocked there, and Allow
   again lets the computer give it a new key at its next start. No secret is ever shown here. settings-page.js calls agentKeysBuild and
   agentKeysLoad. Every top-level name here starts with agentKeys. Computer names are the owner's text, shown as text. */
let agentKeysSeq=0;
function agentKeysMay(op){return typeof portalMay!=='function'||portalMay(op)}
function agentKeysWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function agentKeysBuild(){
  if($('settings-agent-keys')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-agent-keys','Agent keys','Each agent on a computer signs in with its own key, made by that computer\'s AI Hub client. Revoke one agent here and only that agent is turned away; the computer and its other agents carry on. The audit trail names the agent from its key.');
  p.append(el('p','Agents that run as the same user on one computer can still read each other\'s keys and the computer\'s own, so this separates what each agent is recorded and revoked as. It does not wall agents off from each other.','muted small-note'));
  const body=el('div');body.id='agent-keys-body';body.setAttribute('aria-live','polite');p.append(body);
  return p;
}
async function agentKeysLoad(){
  if(!agentKeysBuild()&&!$('settings-agent-keys'))return;
  const seq=++agentKeysSeq,p=$('settings-agent-keys');
  if(!agentKeysMay('agent_keys_list')){p.hidden=true;return}
  const rows=await api('agent_keys_list').catch(()=>null);
  if(seq!==agentKeysSeq)return;
  p.hidden=!rows;if(rows)agentKeysRender(rows);
}
function agentKeysRender(rows){
  const body=$('agent-keys-body');if(!body)return;
  if(!rows.length){
    body.replaceChildren(el('p','No agent has its own key yet. A computer asks for them after aihub.py update (client aihub-1.56.0 or later); until then its agents use the computer\'s key.','muted'));
    return;
  }
  const groups=new Map();
  for(const r of rows){if(!groups.has(r.key))groups.set(r.key,{label:r.label,keys:[]});groups.get(r.key).keys.push(r)}
  const out=[];
  for(const g of groups.values()){
    const box=el('div',undefined,'agent-keys-computer');
    box.append(el('h4',g.label||'A computer'));
    const list=el('div',undefined,'rows');
    for(const k of g.keys){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
      head.append(el('strong',k.agent));
      if(k.state==='revoked')head.append(' ',pill('revoked','danger'));
      info.append(head,el('small',k.state==='revoked'?`Revoked ${agentKeysWhen(k.revoked)}${k.revoked_by?' by '+k.revoked_by:''}. The computer cannot give it a new key until you allow it again.`:`Made ${agentKeysWhen(k.created)} · last used ${agentKeysWhen(k.last_seen)}`,'muted'));
      const acts=el('span',undefined,'row-actions');
      if(k.state==='revoked'){
        if(agentKeysMay('agent_key_allow')){
          const ok=el('button','Allow again','sm');ok.type='button';ok.setAttribute('aria-label',`Allow ${k.agent} on ${g.label} again`);
          ok.onclick=busyHandler(ok,async()=>{await api('agent_key_allow',{id:k.id});notice(`${k.agent} may get a new key on ${g.label} at its next start.`);await agentKeysLoad()});
          acts.append(ok);
        }
      }else if(agentKeysMay('agent_key_revoke')){
        const rm=el('button','Revoke','sm danger');rm.type='button';rm.setAttribute('aria-label',`Revoke ${k.agent}'s key on ${g.label}`);
        rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Revoke ${k.agent}'s key on ${g.label}?`,text:`${k.agent} is turned away there at once and stays blocked until you allow it again. The computer and its other agents keep working.`,yes:'Revoke key',danger:true}))return;await api('agent_key_revoke',{id:k.id});notice(`${k.agent}'s key on ${g.label} was revoked.`);await agentKeysLoad()});
        acts.append(rm);
      }
      row.append(info,acts);list.append(row);
    }
    box.append(list);out.push(box);
  }
  body.replaceChildren(...out);
}
