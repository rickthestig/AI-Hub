/* Agent guardrails and the stop switch (hub 1.42.0, hubstore/guardrails.py): two panels on Settings, Security. "Stop every agent" pauses
   every key at once, or makes the hub read-only for agents, and lets them run again; this portal is never stopped. "Agent guardrails" sets
   what keys may do (save, deploy, handoff, publish; reading is always allowed) and how fast (calls a minute and an hour): the default for
   every key, each key's own rule and pause, and on a multi-user hub the default for other people's keys and each person's rule.
   settings-page.js calls guardrailsBuild and guardrailsLoad. Every top-level name here starts with guardrails or GUARDRAILS. */
const GUARDRAILS_ACTIONS=[['save','Save changes'],['deploy','Deploy to home computers'],['handoff','Hand work to other computers'],['publish','Publish skills and hub-wide memories']];
const GUARDRAILS_STOP=[['pause','Pause every key: agents are turned away'],['read_only','Read-only: agents read, but change nothing and take no new work']];
function guardrailsField(text,control){const l=el('label',text);l.append(control);return l}
function guardrailsNumber(id,placeholder){const i=document.createElement('input');i.type='number';i.min=0;i.max=1000000;i.step=1;i.id=id;i.placeholder=placeholder||'0';return i}
function guardrailsChecks(id,chosen){
  const box=el('span',undefined,'guardrails-checks');box.id=id;box.style.display='flex';box.style.flexWrap='wrap';box.style.gap='.4em 1.2em';
  for(const [v,t] of GUARDRAILS_ACTIONS){const i=document.createElement('input');i.type='checkbox';i.value=v;i.checked=chosen.includes(v);const l=el('label',undefined,'inline');l.append(i,t);box.append(l)}
  return box;
}
function guardrailsPicked(box){return [...box.querySelectorAll('input[type=checkbox]')].filter(i=>i.checked).map(i=>i.value)}
function guardrailsMay(actions){return ['read',...actions].join(', ')}
function guardrailsRate(n,unit){return n?`${n} a ${unit}`:'no limit a '+unit}
function guardrailsBuild(){
  if($('settings-guardrails')||!$('settings-pane-security'))return;
  const stop=settingsPanel('security','settings-agents-stop','Stop every agent','One press stops every agent at once, on every computer and app. Pause turns every key away; read-only lets agents read but change nothing, take no new work and run no deploy. This portal keeps working, so you can let them run again here.');
  const state=el('div');state.id='agents-stop-state';stop.append(state);
  const p=settingsPanel('security','settings-guardrails','Agent guardrails','What each key may do and how fast. Reading is always allowed, so a key with nothing ticked is read only. Rates count calls through the API and MCP tools, but not the AI Hub client\'s own check-ins and file transfers; 0 means no limit. Refused calls are in the audit trail below.');
  const defaults=el('div');defaults.id='guardrails-defaults';
  const people=el('div');people.id='guardrails-people';people.hidden=true;
  const keys=el('div',undefined,'rows');keys.id='guardrails-keys';
  p.append(defaults,people,el('h4','Keys'),keys);
  return p;
}
function guardrailsStopFill(s){
  const box=$('agents-stop-state');if(!box)return;
  if(s.stop){
    const words=s.stop.mode==='pause'?'Stopped: every key is paused':'Stopped: the hub is read-only for agents';
    const head=el('p');head.append(pill(words,'danger'),' ',el('small','since '+new Date(s.stop.since*1000).toLocaleString(),'muted'));
    const why=s.stop.reason?el('p','Reason shown to agents: '+s.stop.reason,'muted small-note'):null;
    const resume=el('button','Let agents run again','primary');resume.type='button';resume.id='agents-resume';
    resume.onclick=busyHandler(resume,async()=>{await api('agents_resume');notice('Agents can work again.');await guardrailsLoad()});
    const other=s.stop.mode==='pause'?'read_only':'pause';
    const swap=el('button',other==='pause'?'Pause every key instead':'Make it read-only instead');swap.type='button';swap.id='agents-stop-swap';
    swap.onclick=busyHandler(swap,async()=>{await api('agents_stop',{mode:other,reason:s.stop.reason||''});notice('Changed how agents are stopped.');await guardrailsLoad()});
    const acts=el('div',undefined,'actions start');acts.append(resume,swap);
    box.replaceChildren(...[head,why,acts].filter(Boolean));
    return;
  }
  const form=el('form');form.id='agents-stop-form';
  const mode=document.createElement('select');mode.id='agents-stop-mode';for(const [v,t] of GUARDRAILS_STOP){const o=el('option',t);o.value=v;mode.append(o)}
  const reason=document.createElement('input');reason.id='agents-stop-reason';reason.maxLength=(s.limits&&s.limits.reason)||200;reason.placeholder='For example: checking a leaked key';reason.autocomplete='off';
  const go=el('button','Stop every agent','danger');go.type='submit';go.id='agents-stop-go';
  const acts=el('div',undefined,'actions start');acts.append(go);
  form.append(el('p','Agents are running.','muted small-note'),guardrailsField('How',mode),guardrailsField('Reason shown to agents (optional)',reason),acts);
  form.onsubmit=busyHandler(go,async()=>{
    const how=mode.value,why=reason.value,pause=how==='pause';   // hub 1.226.0: read before the question, which no longer blocks the page
    if(!await askYesNo(pause?{title:`Pause all ${s.keys.length} key${s.keys.length===1?'':'s'}?`,text:'Every agent and computer is turned away until you let them run again here.',yes:'Pause every key',danger:true}
      :{title:'Make the hub read-only for agents?',text:'They can read, but nothing they send changes anything until you let them run again here.',yes:'Make it read-only',danger:true}))return;
    await api('agents_stop',{mode:how,reason:why});
    notice(pause?'Every agent is stopped: all keys are paused.':'Every agent is stopped: the hub is read-only for agents.');
    await guardrailsLoad();
  });
  box.replaceChildren(form);
}
function guardrailsRuleForm(id,limits,own,onSave,{follow,pause}={}){
  // A rule's form: what it may do and its two rates. With follow (a key or a person), each part can follow the default instead.
  const form=el('form',undefined,'guardrails-form');form.id=id;
  const ownActions=follow&&own&&own.actions!==undefined;
  const pick=document.createElement('select');pick.id=id+'-follow';
  if(follow){pick.append(new Option('Follow the default ('+guardrailsMay(follow.actions)+')','follow'),new Option('Its own choice','own'));pick.value=ownActions?'own':'follow'}
  const checks=guardrailsChecks(id+'-actions',follow&&!ownActions?follow.actions:limits.actions);
  const minute=guardrailsNumber(id+'-minute',follow?String(follow.per_minute):'0'),hour=guardrailsNumber(id+'-hour',follow?String(follow.per_hour):'0');
  const val=k=>follow?(own&&own[k]!==undefined?String(own[k]):''):String(limits[k]||0);
  minute.value=val('per_minute');hour.value=val('per_hour');
  const show=()=>{checks.hidden=follow&&pick.value==='follow'};if(follow){pick.onchange=show;show()}
  const save=el('button','Save','primary');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);
  if(pause){const p=el('button',pause.paused?'Let it work':'Pause this key',pause.paused?'':'danger-ghost');p.type='button';p.id=id+'-pause';p.onclick=busyHandler(p,()=>pause.toggle());acts.append(p)}
  const rates=el('div',undefined,'field-pair');rates.append(guardrailsField('Calls a minute'+(follow?' (empty: the default)':''),minute),guardrailsField('Calls an hour'+(follow?' (empty: the default)':''),hour));
  form.append(...(follow?[guardrailsField('What it may do besides reading',pick)]:[el('p','What it may do besides reading','muted small-note')]),checks,rates,acts);
  form.onsubmit=busyHandler(save,async()=>{
    const rate=i=>{const v=i.value.trim();if(v==='')return follow?null:0;const n=Number(v);if(!Number.isInteger(n)||n<0)throw new Error('A rate is a whole number, 0 for no limit');return n};
    const settings={per_minute:rate(minute),per_hour:rate(hour),actions:follow&&pick.value==='follow'?null:guardrailsPicked(checks)};
    await onSave(settings);
  });
  return form;
}
function guardrailsDefaultsFill(s){
  const box=$('guardrails-defaults');if(!box)return;
  const scopes=[['keys',s.mode==='multi'?'Default for your own keys and apps':'Default for every key and app']];
  if(s.defaults.people)scopes.push(['people','Default for other people\'s keys (the stricter of this and the one above applies)']);
  const parts=[];
  for(const [scope,title] of scopes){
    const d=s.defaults[scope];
    const head=el('h4',title);
    const form=guardrailsRuleForm('guardrails-default-'+scope,d,null,async settings=>{
      await api('guardrails_default_set',{scope,settings});notice('Saved the default.');await guardrailsLoad();
    });
    if((s.own_defaults[scope]||[]).length){
      const reset=el('button','Use the built-in default');reset.type='button';reset.id='guardrails-default-'+scope+'-reset';
      reset.onclick=busyHandler(reset,async()=>{await api('guardrails_default_set',{scope,settings:{actions:null,per_minute:null,per_hour:null}});notice('The default is the built-in one again.');await guardrailsLoad()});
      form.querySelector('.actions').append(reset);
    }
    parts.push(head,form);
  }
  box.replaceChildren(...parts);
}
function guardrailsRow(title,pills,line,form){
  const row=el('div',undefined,'token-row');
  const info=el('span',undefined,'row-info');const head=el('span',undefined,'row-title');head.append(el('strong',title),...pills.flatMap(p=>[' ',p]));
  info.append(head,el('small',line,'muted'));
  const edit=el('button','Change','sm');edit.type='button';
  const acts=el('span',undefined,'row-actions');acts.append(edit);
  form.hidden=true;info.append(form);
  edit.onclick=()=>{form.hidden=!form.hidden;edit.textContent=form.hidden?'Change':'Close'};
  row.append(info,acts);
  return row;
}
function guardrailsKeysFill(s){
  const box=$('guardrails-keys');if(!box)return;
  if(!s.keys.length){box.replaceChildren(el('p','No keys yet.','muted small-note'));return}
  box.replaceChildren(...s.keys.map(k=>{
    const pills=[];
    if(k.paused)pills.push(pill('paused','danger'));
    if(k.person)pills.push(pill(k.person+'\'s','neutral'));
    if(k.connector)pills.push(pill('app','neutral'));
    if(k.read_only)pills.push(pill('read only (Connections)','warn'));
    else if(!k.can_publish)pills.push(pill('no publishing (Connections)','neutral'));
    if(Object.keys(k.own).length)pills.push(pill('own rule','info'));
    const l=k.limits;
    const line=['may '+guardrailsMay(l.actions),guardrailsRate(l.per_minute,'minute')+' ('+k.use.minute+' now)',guardrailsRate(l.per_hour,'hour')+' ('+k.use.hour+' now)',k.last_seen?'seen '+ago(k.last_seen):'never seen'].join(' · ');
    const follow=s.defaults.keys;
    const form=guardrailsRuleForm('guardrails-key-'+k.id,l,k.own,async settings=>{
      await api('guardrail_key_set',{id:k.id,settings});notice('Saved the rule for '+k.label+'.');await guardrailsLoad();
    },{follow,pause:{paused:k.paused,toggle:async()=>{
      if(!k.paused&&!await askYesNo({title:'Pause '+k.label+'?',text:'It is turned away until you let it work again.',yes:'Pause key',danger:true}))return;
      await api('guardrail_key_set',{id:k.id,settings:{paused:!k.paused}});notice(k.paused?k.label+' can work again.':k.label+' is paused.');await guardrailsLoad();
    }}});
    return guardrailsRow(k.label,pills,line,form);
  }));
  fold(box,{keep:5,noun:'keys',key:'guardrails-keys'});
}
function guardrailsPeopleFill(s){
  const box=$('guardrails-people');if(!box)return;
  box.hidden=!s.people;
  if(!s.people)return;
  const rows=el('div',undefined,'rows');
  rows.append(...s.people.map(p=>{
    const pills=[];if(p.disabled)pills.push(pill('disabled','warn'));if(Object.keys(p.own).length)pills.push(pill('own rule','info'));
    const line=['may '+guardrailsMay(p.limits.actions),guardrailsRate(p.limits.per_minute,'minute'),guardrailsRate(p.limits.per_hour,'hour'),p.keys+' key'+(p.keys===1?'':'s')].join(' · ');
    const form=guardrailsRuleForm('guardrails-person-'+p.id,p.limits,p.own,async settings=>{
      await api('guardrail_person_set',{user:p.id,settings});notice('Saved the rule for '+p.name+'.');await guardrailsLoad();
    },{follow:s.defaults.people});
    return guardrailsRow(p.name,pills,line,form);
  }));
  if(!s.people.length)rows.append(el('p','Nobody else is on this hub yet (Settings, People).','muted small-note'));
  box.replaceChildren(el('h4','People'),el('p','A person\'s rule covers all their keys, with each key\'s own limits. To turn someone away altogether, disable them in Settings, People.','muted small-note'),rows);
}
async function guardrailsLoad(){
  if(!guardrailsBuild()&&!$('settings-guardrails'))return;
  const s=await api('guardrails_settings');
  guardrailsStopFill(s);guardrailsDefaultsFill(s);guardrailsPeopleFill(s);guardrailsKeysFill(s);
}
