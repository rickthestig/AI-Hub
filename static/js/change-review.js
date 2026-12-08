/* Changes wait for review (hub 1.93.0, hubstore/proposals.py, docs/proposed-changes.md): the project Settings tab's panel. When it is on, the
   keys, computers, agents, people and groups whose rule is "Propose for review" cannot save here: they send their change with propose_change,
   and it lands as a new revision under their name only after a yes in Settings, Approvals (which shows what it would change). Any key may
   propose whether or not this is on. The portal itself is never stopped. Who may change it: the hub's own account, its co-owners and security
   admins; an auditor reads it. Every top-level name here starts with changeReview or CHANGE_REVIEW. */
const CHANGE_REVIEW_ACTIONS=[['save','Save directly'],['propose','Propose for review']];
function changeReviewSelect(id,value,label){
  const s=el('select',undefined,'sm');if(id)s.id=id;if(label)s.setAttribute('aria-label',label);
  for(const [v,t] of CHANGE_REVIEW_ACTIONS){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}
  return s;
}
function changeReviewField(text,control){const l=el('label',text);l.append(control);return l}
async function renderChangeReview(){
  const box=$('change-review'),panel=$('change-review-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('change_review_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('change_review_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('change_review_set',w);
  box.replaceChildren();
  const input=document.createElement('input');input.type='checkbox';input.checked=g.on;input.id='change-review-on';input.disabled=!edit;
  input.onchange=run(async()=>{input.disabled=true;try{await api('change_review_set',{project_id:project,on:input.checked})}catch(e){input.checked=!input.checked;throw e}finally{input.disabled=false}
    await renderChangeReview();notice(input.checked?'On. Saves from your keys and agents now wait for review here.':'Off. Saves land directly again; changes already waiting still wait.')});
  const row=el('label');row.append(input,' Changes from agents and computers wait for review before they land');
  box.append(row);
  if(g.waiting.length){
    const n=el('p',undefined,'muted small-note'),go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    n.append(`${g.waiting.length} change${g.waiting.length===1?'':'s'} wait${g.waiting.length===1?'s':''} here: see and decide ${g.waiting.length===1?'it':'them'} in `,go,'.');box.append(n);
  }
  if(!g.on){box.append(el('p','Off: saves land as usual. Agents may still propose a change for review (propose_change), and it waits in Settings, Approvals.','muted small-note'));return}
  const multi=g.mode==='multi',s=g.settings,ch=g.choices||{};
  box.append(el('p','Propose for review: a save from there is turned away, and the agent sends the same change with propose_change instead. It lands as a new revision under its name once you say yes in Settings, Approvals, where you can see what it changes. The computers\' own sync from those keys waits too, so keep your own computers on Save directly unless you want that. The strictest rule that matches wins; the portal is never stopped.','muted small-note'));
  const owner=changeReviewSelect('change-review-owner',s.owner),people=multi?changeReviewSelect('change-review-people',s.people):null;
  const defaults=el('div',undefined,multi?'field-pair':'');defaults.append(changeReviewField(multi?'Your keys':'Every key and agent',owner));if(people)defaults.append(changeReviewField('Other people\'s keys',people));
  box.append(defaults);
  const rules=(s.rules||[]).map(r=>({...r}));
  const labels={};for(const k of ['keys','computers','agents','people','groups'])for(const o of ch[k]||[])labels[o.subject]=o.label;
  const list=el('div',undefined,'rows');list.id='change-review-rules';
  const draw=()=>{
    list.replaceChildren();
    if(!rules.length)list.append(el('p','No rules for single keys, computers or agents yet.','muted small-note'));
    rules.forEach((r,i)=>{
      const item=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
      const [kind]=r.subject.split(':');
      info.append(el('strong',labels[r.subject]||r.subject.slice(kind.length+1)),el('small',' '+kind+(r.note?' · '+r.note:''),'muted'));
      const pick=changeReviewSelect('',r.action,'What it may do');pick.disabled=!edit;pick.onchange=()=>{r.action=pick.value};
      acts.append(pick);
      if(edit){const x=el('button','Remove','danger-ghost sm');x.type='button';x.onclick=()=>{rules.splice(i,1);draw()};acts.append(x)}
      item.append(info,acts);list.append(item);
    });
  };
  draw();box.append(list);
  if(!edit){owner.disabled=true;if(people)people.disabled=true;return}
  const who=el('select',undefined,'sm');who.id='change-review-subject';who.setAttribute('aria-label','Who the rule is for');
  for(const [k,name] of Object.entries({keys:'Keys',computers:'Computers',agents:'Agents',people:'People',groups:'Groups'})){
    const items=ch[k]||[];if(!items.length)continue;
    const og=document.createElement('optgroup');og.label=name;for(const o of items)og.append(new Option(o.label,o.subject));who.append(og);
  }
  const agent=document.createElement('input');agent.type='text';agent.id='change-review-agent';agent.maxLength=64;agent.autocomplete='off';agent.spellcheck=false;agent.placeholder='or an agent\'s name';
  const what=changeReviewSelect('change-review-action','propose','What it may do');
  const add=el('button','Add rule','sm');add.type='button';add.id='change-review-add';
  add.onclick=run(()=>{
    const subject=agent.value.trim()?'agent:'+agent.value.trim():who.value;
    if(!subject)throw Error('Pick who the rule is for.');
    const had=rules.find(r=>r.subject===subject);if(had)had.action=what.value;else rules.push({subject,action:what.value});
    if(agent.value.trim())labels[subject]=agent.value.trim();
    agent.value='';draw();
  });
  const addRow=el('div',undefined,'actions start');addRow.append(who,agent,what,add);
  const save=el('button','Save who must propose','primary sm');save.type='button';save.id='change-review-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={owner:owner.value,rules:rules.map(r=>({subject:r.subject,action:r.action,...(r.note?{note:r.note}:{})}))};
    if(people)settings.people=people.value;
    await api('change_review_set',{project_id:project,settings});await renderChangeReview();notice('Saved. It applies to the next save.');
  });
  const act=el('div',undefined,'actions start');act.append(save);
  box.append(addRow,act);
}
