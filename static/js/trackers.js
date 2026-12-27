/* Settings, Integrations, Issue trackers (hub 1.66.0; hubstore/trackers.py, hubweb/tracker_web.py, docs/trackers.md). Work starts from a Jira
   or Linear issue or an Azure Boards work item (1.330.0; its trigger label, a comment command, or Start from an issue here) and how it ended is posted back to the issue.
   Each link shows its state, whether its token and webhook secret open (never the values), the webhook address to paste into the tracker
   and its last issues. The add and change form keeps the options of a one-person hub apart from those a hub for more than one person adds
   (who the link acts as, and that work waits for a yes in the approvals inbox). A Jira webhook secret the hub makes is shown once.
   settings-page.js calls trackersBuild and trackersLoad. Every top-level name here starts with trackers or TRACKERS. Link, rule and issue
   names are the owner's or the tracker's text: always textContent. */
const TRACKERS_STATES={new:'Reading the issue',waiting_yes:'Waits for a yes',queued:'Held by the stop switch',started:'Started',finished:'Posting back',done:'Done',cancelled:'Cancelled'};
let trackersSeq=0;
function trackersWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function trackersMay(op){return typeof portalMay!=='function'||portalMay(op)}
function trackersInput(id,type,max,value){const i=document.createElement('input');i.id=id;i.type=type||'text';if(max)i.maxLength=max;i.autocomplete=type==='password'?'new-password':'off';i.spellcheck=false;if(value!=null)i.value=String(value);return i}
function trackersField(text,control,note){const l=el('label',text);l.append(control);if(note)l.append(el('small',note,'muted'));return l}
function trackersTick(id,text,on){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;const l=el('label',undefined,'inline'),row=el('div');l.append(i,' '+text);row.append(l);return row}
function trackersSelect(id,choices,value){const s=document.createElement('select');s.id=id;for(const [v,t] of choices){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}return s}
function trackersLines(text){return text.split(/[\n,]/).map(x=>x.trim()).filter(Boolean)}
function trackersBuild(){
  if($('settings-trackers')||!$('settings-pane-integrations'))return;
  const p=settingsPanel('integrations','settings-trackers','Issue trackers','Start a quick task, a project handoff or a board task from a Jira or Linear issue or an Azure Boards work item, and get the answer back on the issue as a comment. Add a label (ai-hub unless you choose another) or comment the command, and the hub reads the issue with the link\'s own token: what the tracker sends is only a nudge. Tokens are sealed and never shown again. Setup for Jira Cloud, Jira Server, Linear and Azure Boards: docs/trackers.md.');
  const body=el('div');body.id='trackers-body';p.append(body);
}
async function trackersLoad(){
  trackersBuild();
  const p=$('settings-trackers');if(!p)return;
  if(!trackersMay('tracker_links_list')){p.hidden=true;return}
  const seq=++trackersSeq;
  const s=await api('tracker_links_list').catch(()=>null);
  if(seq!==trackersSeq)return;
  p.hidden=!s;if(s)trackersRender(s);
}
function trackersRender(s,shown){
  const body=$('trackers-body');if(!body)return;
  const kids=[el('p',s.multi?'Hub for more than one person: a link acts as the hub account or as one person (their projects, rights, guardrails and stop switch apply), and new links wait for a yes in the approvals inbox and post only how the work ended until you choose otherwise.':'One-person hub: work from an issue is the hub account\'s and starts at once, unless you ask for a yes first. When the hub is for more than one person, links can act as one person and wait for a yes.','muted small-note')];
  if(shown)kids.push(shown);
  const list=el('div',undefined,'rows');
  for(const l of s.links)list.append(trackersRow(l,s));
  if(!s.links.length)list.append(el('p','No issue tracker link yet.','muted small-note'));
  kids.push(list);
  const add=el('div');add.id='trackers-add';kids.push(add);
  body.replaceChildren(...kids);
  trackersAddButton(s);
}
function trackersRow(l,s){
  const wrap=el('div'),row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  const st=l.settings;
  head.append(pill(l.kind_name,'info'),' ',el('strong',l.name),' ',st.paused?pill('Paused','warn'):l.state==='ok'?pill('On','success'):pill('Needs you','danger'));
  if(l.token_set&&!l.token_ok)head.append(' ',pill('Token does not open: enter it again','danger'));
  if(l.hook_set&&!l.hook_ok)head.append(' ',pill('Webhook secret does not open: enter it again','danger'));
  const where=l.kind==='jira'?`${l.site} (${l.deployment==='cloud'?'Cloud':'Server or Data Center'})`:l.kind==='azure'?l.site:'Linear workspace';
  const acct=l.account.name||l.account.email?` · signed in as ${l.account.name||l.account.email}`:'';
  info.append(head,el('small',where+acct,'muted'));
  const how=[`label ${st.label}`+(st.scope.length?' in '+st.scope.join(', '):''),st.command?`comment ${st.command}`:'no comment command',st.poll_minutes?`looks every ${st.poll_minutes} min`:'no polling',
    'posts '+(s.choices.posts[st.post]||st.post),st.needs_yes?'waits for a yes':'starts at once'];
  if(s.multi)how.push(st.act_as==='owner'?'acts as the hub account':'acts as '+(l.act_as_name||'a person'));
  if(st.authors.length)how.push(`only ${st.authors.length} tracker account${st.authors.length===1?'':'s'} may start work`);
  info.append(el('small',how.join(' · '),'muted'));
  const hook=el('small',undefined,'muted');
  if(l.hook_set){hook.append('Webhook address: ',el('code',new URL(l.hook_path,document.baseURI).href),' · last heard '+trackersWhen(l.last_hook))}
  else hook.append(l.kind!=='linear'?'No webhook secret: the hub finds labelled issues by polling only, and comment commands are off.':'No webhook secret: add Linear\'s signing secret to start work at once and to take comment commands.');
  info.append(hook);
  const state=[`last looked ${trackersWhen(l.last_poll)}`];
  if(l.next_poll)state.push('next '+trackersWhen(l.next_poll));
  if(l.open)state.push(`${l.open} open`);
  if(l.error)state.push(l.error);
  info.append(el('small',state.join(' · '),l.error?'':'muted'));
  const acts=el('span',undefined,'row-actions');
  if(trackersMay('tracker_link_check')){
    const chk=el('button','Check','sm');chk.type='button';
    chk.onclick=busyHandler(chk,async()=>{const r=await api('tracker_link_check',{id:l.id});notice(`${l.kind_name} took the token (${r.account.name||r.account.email||'its account'}): ${r.labelled} open issue${r.labelled===1?'':'s'} carry the label ${r.label}.`);await trackersLoad()});
    acts.append(chk);
  }
  if(trackersMay('tracker_poll_now')&&!st.authors.length){
    const poll=el('button','Look now','sm');poll.type='button';
    poll.onclick=busyHandler(poll,async()=>{const r=await api('tracker_poll_now',{id:l.id});notice(r.found?`Found ${r.found} new labelled issue${r.found===1?'':'s'}.`:'No new labelled issue.');await trackersLoad()});
    acts.append(poll);
  }
  if(trackersMay('tracker_link_set')){
    const pause=el('button',st.paused?'Resume':'Pause','sm');pause.type='button';
    pause.onclick=busyHandler(pause,async()=>{await api('tracker_link_set',{id:l.id,settings:{paused:!st.paused}});notice(st.paused?`${l.name} resumed.`:`${l.name} is paused: new issues are not picked up; work already started still posts back.`);await trackersLoad()});
    const edit=el('button','Change','sm');edit.type='button';edit.onclick=()=>trackersForm(s,l);
    acts.append(pause,edit);
  }
  if(trackersMay('tracker_link_remove')){
    const rm=el('button','Remove','sm danger-ghost');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove the link ${l.name}?`,text:`Its token and record of issues go; work already started goes on, and nothing more is posted to ${l.kind_name}.`,yes:'Remove link',danger:true}))return;await api('tracker_link_remove',{id:l.id});notice('Link removed.');await trackersLoad()});
    acts.append(rm);
  }
  row.append(icon('handoff','row-ico'),info,acts);
  wrap.append(row);
  if(trackersMay('tracker_start')&&!st.paused)wrap.append(trackersStartForm(l));
  if(l.items.length)wrap.append(trackersItems(l));
  return wrap;
}
function trackersStartForm(l){
  const f=el('form',undefined,'actions start');
  const key=trackersInput('trackers-start-'+l.id,'text',64);key.placeholder=l.kind==='azure'?'123':'ENG-12';key.setAttribute('aria-label','Issue key to start work from');key.required=true;
  const go=el('button','Start from an issue','sm');go.type='submit';
  f.append(key,go);
  f.onsubmit=busyHandler(go,async()=>{
    const r=await api('tracker_start',{id:l.id,issue:key.value.trim()});
    notice(r.state==='started'?`Started ${r.work==='board'?'a board task':r.work==='handoff'?'a project handoff':'a quick task'} from ${r.issue_key}.`:r.state==='done'?`${r.issue_key} did not start: see its line below.`:`${r.issue_key}: ${TRACKERS_STATES[r.state]||r.state}.`,r.state==='done');
    await trackersLoad();
  });
  return f;
}
function trackersItems(l){
  const d=el('details'),sum=el('summary',`Last ${l.items.length} issue${l.items.length===1?'':'s'}`,'small-note');d.append(sum);
  for(const i of l.items){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',i.issue_key||'(reading)'),' ',el('span',i.title||''));
    const bits=[TRACKERS_STATES[i.state]||i.state];
    if(i.outcome&&i.outcome!==i.state)bits.push(i.outcome);
    if(i.who)bits.push(i.who);
    bits.push('by '+(i.by||'the tracker')+' via '+i.via);
    if(i.decided_by)bits.push('yes from '+i.decided_by);
    if(i.posted)bits.push(i.posted==='posted'?'posted back':i.posted==='gave_up'?'could not post back':'not posted ('+i.posted+')');
    bits.push(trackersWhen(i.updated));
    info.append(head,el('small',bits.join(' · '),'muted'));
    if(i.error)info.append(el('small',i.error));
    const acts=el('span',undefined,'row-actions');
    if(typeof i.url==='string'&&/^https?:\/\//.test(i.url)){const a=el('a','Open it','button sm ghost');a.href=i.url;a.target='_blank';a.rel='noopener noreferrer';acts.append(a)}
    if(['new','waiting_yes','queued'].includes(i.state)&&trackersMay('tracker_item_cancel')){
      const x=el('button','Drop','sm danger-ghost');x.type='button';
      x.onclick=busyHandler(x,async()=>{await api('tracker_item_cancel',{id:i.id});notice(`${i.issue_key} dropped: nothing starts from it.`);await trackersLoad()});
      acts.append(x);
    }
    row.append(info,acts);d.append(row);
  }
  return d;
}
function trackersAddButton(s){
  const box=$('trackers-add');if(!box)return;
  if(!trackersMay('tracker_link_set')){box.replaceChildren();return}
  const b=el('button','Add an issue tracker link');b.type='button';b.disabled=s.links.length>=s.limits.links;b.onclick=()=>trackersForm(s,null);
  const acts=el('div',undefined,'actions start');acts.append(b);box.replaceChildren(acts);
}
function trackersRuleRow(s,kind,r,n){
  const box=el('fieldset',undefined,'trackers-rule');box.append(el('legend',n===0?'Rule (the first whose label the issue has; one rule may have no label)':'Rule'));
  const label=trackersInput('','text',60,r.label);label.placeholder='no label: the default';
  const work=trackersSelect('',Object.entries(s.choices.work),r.work);
  const proj=trackersSelect('',[['','(none)'],...s.projects.map(p=>[p.id,p.name])],r.project);
  const to=trackersInput('','text',100,r.to);to.placeholder='a computer, a connector, auto or empty for anyone';
  const agent=trackersInput('','text',64,r.agent);agent.placeholder='claude, codex…';
  const model=trackersInput('','text',100,r.model);
  const size=trackersSelect('',s.choices.sizes.map(x=>[x,x]),r.size);
  const instr=document.createElement('textarea');instr.maxLength=2000;instr.rows=2;instr.value=r.instructions||'';
  const rm=el('button','Remove this rule','sm danger-ghost');rm.type='button';rm.onclick=()=>box.remove();
  box.append(trackersField('Issue label that picks this rule',label),trackersField('Start',work),trackersField('Project',proj,'A project handoff needs one; a board task or quick task may name one.'),
    trackersField('Send a quick task to',to),trackersField('Agent',agent),trackersField('Model',model),trackersField('Board task size',size),trackersField('Extra instructions for the agent',instr),rm);
  box.trackersRule=()=>({label:label.value.trim(),work:work.value,project:proj.value,to:to.value.trim(),agent:agent.value.trim(),model:model.value.trim(),size:size.value,instructions:instr.value.trim()});
  return box;
}
function trackersForm(s,l){
  const box=$('trackers-add');if(!box)return;
  const st=l?l.settings:s.defaults,f=el('form');
  const kind=trackersSelect('trackers-kind',Object.entries(s.choices.kinds),l?l.kind:'jira');kind.disabled=!!l;
  const name=trackersInput('trackers-name','text',60,l?l.name:'');name.required=true;name.placeholder='Engineering Jira';
  const site=trackersInput('trackers-site','url',300,l?l.site:'');site.placeholder='https://your-site.atlassian.net';
  const dep=trackersSelect('trackers-deployment',Object.entries(s.choices.deployments),l?l.deployment:'cloud');
  const email=trackersInput('trackers-email','email',200,l?l.email:'');
  const org=trackersInput('trackers-org','url',300,l?l.site:'');org.placeholder='https://dev.azure.com/your-organization';
  const token=trackersInput('trackers-token','password',2000);token.placeholder=l&&l.token_set?'Saved: leave empty to keep it':'';
  const local=trackersTick('trackers-local','My Jira Server is on my own network (a private address or plain http)',l?l.allow_local:false);
  const jiraHook=trackersTick('trackers-jira-hook',l&&l.hook_set?'Make a new webhook secret (the old one stops at once)':'Make a webhook secret for Jira',!l);
  const azHook=trackersTick('trackers-azure-hook',l&&l.hook_set?'Make a new webhook password (the old one stops at once)':'Make a webhook password for Azure DevOps',!l);
  const azLocal=trackersTick('trackers-azure-local','My Azure DevOps Server is on my own network (a private address or plain http)',l?l.allow_local:false);
  const linHook=trackersInput('trackers-linear-hook','password',200);linHook.placeholder=l&&l.hook_set?'Saved: leave empty to keep it':'Signing secret from the webhook in Linear';
  const hookOff=l&&l.hook_set?trackersTick('trackers-hook-off','Remove the webhook secret (the webhook address then answers 404)',false):null;
  const jiraPart=el('div'),linPart=el('div'),azPart=el('div');
  jiraPart.append(trackersField('Jira address',site),trackersField('Kind of Jira',dep),trackersField('Atlassian account email (Jira Cloud)',email),local,jiraHook);
  linPart.append(trackersField('Webhook signing secret',linHook));
  azPart.append(trackersField('Address of your organization, or of the collection on your own server',org),azLocal,azHook);
  const tokenNote=()=>kind.value==='jira'?(dep.value==='cloud'?'An API token of the account the link acts with (id.atlassian.com, Security, API tokens).':'A personal access token (your profile, Personal Access Tokens).'):kind.value==='azure'?'A personal access token for the one organization, with Work Items: Read & write (User settings, Personal access tokens).':'A personal API key (Linear, Settings, Security and access).';
  const tokenLabel=trackersField('Token',token,tokenNote());
  const shape=()=>{jiraPart.hidden=kind.value!=='jira';linPart.hidden=kind.value!=='linear';azPart.hidden=kind.value!=='azure';email.parentElement.hidden=kind.value!=='jira'||dep.value!=='cloud';tokenLabel.querySelector('small').textContent=tokenNote()};
  kind.onchange=dep.onchange=shape;
  // What starts work
  const label=trackersInput('trackers-label','text',60,st.label);label.required=true;
  const scope=trackersInput('trackers-scope','text',400,st.scope.join(', '));scope.placeholder='ENG, OPS (empty: every project or team the token sees)';
  const command=trackersInput('trackers-command','text',31,st.command);
  const poll=trackersInput('trackers-poll','number',3,st.poll_minutes);poll.min='0';poll.max='120';
  const rules=el('div');rules.id='trackers-rules';
  const addRule=el('button','Add a rule','sm');addRule.type='button';
  const ruleRows=()=>[...rules.children].filter(n=>n.trackersRule);
  addRule.onclick=()=>{if(ruleRows().length<s.limits.rules)rules.append(trackersRuleRow(s,kind.value,{label:'',work:'task',to:'',agent:'',model:'',project:'',size:'small',instructions:''},ruleRows().length))};
  st.rules.forEach((r,n)=>rules.append(trackersRuleRow(s,kind.value,r,n)));
  // What goes back
  const post=trackersSelect('trackers-post',Object.entries(s.choices.posts).map(([v,t])=>[v,v==='result'?'The answer itself':v==='status'?'Only how it ended':'Nothing']),st.post);
  const replyMax=trackersInput('trackers-reply-max','number',5,st.reply_max);replyMax.min=String(s.limits.reply_min);replyMax.max=String(s.limits.reply_max);
  const ack=trackersTick('trackers-ack','Also comment when work starts',st.ack);
  const rmLabel=trackersTick('trackers-remove-label','Take the trigger label off when it ends (add it again to start new work)',st.remove_label);
  const doneLabel=trackersInput('trackers-done-label','text',60,st.done_label);doneLabel.placeholder='empty: none';
  // Who may start work, and who decides
  const authors=document.createElement('textarea');authors.id='trackers-authors';authors.rows=2;authors.value=st.authors.join('\n');
  const needsYes=trackersTick('trackers-needs-yes',s.multi?'Work waits for a yes in the approvals inbox':'Ask me first: work waits for my yes in the approvals inbox',st.needs_yes);
  const startPart=el('fieldset');startPart.append(el('legend','What starts work'),trackersField('Trigger label (a tag in Azure Boards)',label),trackersField('Only these projects (Jira keys or Azure DevOps names) or Linear team keys',scope),
    trackersField('Comment command (webhook only; empty for none)',command),trackersField('Look for labelled issues every (minutes, 0 for never)',poll,'Polling suits a Jira Server without signed webhooks, or a hub the tracker cannot reach.'),rules,addRule);
  const backPart=el('fieldset');backPart.append(el('legend','What goes back to the issue'),trackersField('Comment',post),trackersField('Longest answer (characters)',replyMax),ack,rmLabel,trackersField('Label to add when the work ran',doneLabel));
  const whoPart=el('fieldset');whoPart.append(el('legend','Who may start work'),trackersField('Only these tracker accounts (account id, email or name, one a line; empty for anyone who can label the issue)',authors,'A link that names accounts uses its webhook only, so set polling to 0.'));
  let actAs=null;
  const teamPart=el('fieldset');
  if(s.multi){
    actAs=trackersSelect('trackers-act-as',[['owner','The hub account'],...s.people.map(p=>[p.id,p.name])],st.act_as);
    teamPart.append(el('legend','On this hub for more than one person'),trackersField('The link acts as',actAs,'As a person, work goes out under their portal key: their projects, rights, guardrails, stop switch and rates apply.'),needsYes,
      el('small','A yes comes from hub admins who decide approvals, or from maintainers of the rule\'s project on their own page.','muted'));
  }else{
    teamPart.append(el('legend','On this one-person hub'),needsYes,el('small','The link acts as the hub account. When the hub is for more than one person, you can choose a person here.','muted'));
  }
  const save=el('button',l?'Save changes':'Add the link','primary');save.type='submit';
  const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>trackersAddButton(s);
  const acts=el('div',undefined,'actions start');acts.append(save,cancel);
  const paused=l?null:trackersTick('trackers-paused','Start paused (nothing is picked up until you resume it)',false);
  f.append(el('h4',l?'Change '+l.name:'Add an issue tracker link'),trackersField('Tracker',kind),trackersField('Name',name),jiraPart,linPart,azPart,tokenLabel,...(hookOff?[hookOff]:[]),startPart,backPart,whoPart,teamPart,...(paused?[paused]:[]),acts);
  shape();
  f.onsubmit=busyHandler(save,async()=>{
    const settings={label:label.value.trim(),scope:trackersLines(scope.value),command:command.value.trim(),poll_minutes:Number(poll.value||0),rules:ruleRows().map(n=>n.trackersRule()),
      post:post.value,reply_max:Number(replyMax.value||s.defaults.reply_max),ack:ack.querySelector('input').checked,remove_label:rmLabel.querySelector('input').checked,done_label:doneLabel.value.trim(),
      authors:authors.value.split('\n').map(x=>x.trim()).filter(Boolean),needs_yes:needsYes.querySelector('input').checked};
    if(!settings.rules.length)throw Error('Keep at least one rule.');
    if(actAs)settings.act_as=actAs.value;
    if(paused)settings.paused=paused.querySelector('input').checked;
    const args={name:name.value.trim(),settings};
    if(l)args.id=l.id;else args.kind=kind.value;
    if(kind.value==='jira'){args.site=site.value.trim();args.deployment=dep.value;args.email=email.value.trim();args.allow_local=local.querySelector('input').checked;if(jiraHook.querySelector('input').checked)args.hook_secret='new'}
    else if(kind.value==='azure'){args.site=org.value.trim();args.allow_local=azLocal.querySelector('input').checked;if(azHook.querySelector('input').checked)args.hook_secret='new'}
    else if(linHook.value.trim())args.hook_secret=linHook.value.trim();
    if(hookOff&&hookOff.querySelector('input').checked)args.hook_secret='';
    if(token.value.trim())args.token=token.value.trim();
    const r=await api('tracker_link_set',args);
    const fresh=await api('tracker_links_list');
    let shown=null;
    if(r.hook_secret){
      shown=el('div');
      const pre=el('pre',r.hook_secret,'admins-code');pre.setAttribute('aria-label','Webhook secret');
      const addr=el('p','','small-note');addr.append(`Webhook address for ${r.kind==='azure'?'Azure DevOps':'Jira'}: `,el('code',new URL(r.hook_path,document.baseURI).href));
      const done=el('button','I copied it: hide it','sm');done.type='button';done.onclick=()=>shown.remove();
      shown.append(el('p',r.kind==='azure'?`The webhook password for ${r.name}. It is shown only this once: in Azure DevOps (Project settings, Service hooks) make a Web Hooks subscription for each of Work item created, updated and commented on, with the address below, any user name (such as aihub) and this as its password.`:`The webhook secret for ${r.name}. It is shown only this once: in Jira (System, WebHooks) make a webhook to the address below with this as its Secret, for issue updated and comment created events.`,'banner banner-warn'),pre,addr,done);
    }
    trackersRender(fresh,shown);
    notice(l?'Link saved.':r.hook_secret?'Link added. Copy its webhook secret now.':'Link added.');
  });
  box.replaceChildren(f);name.focus();
}
