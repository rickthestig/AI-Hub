/* Cloud agents on the board (hub 1.247.0; hubstore/cloud_agents.py, docs/cloud-agents.md): Codex Cloud and Claude Code in the cloud, on your own plan.

   - Cloud agents over the board (and beside Add an agent, and in Jump to): the switch with what leaves your computer, which computers can start one or
     what is missing there, the ones on the board's list, and which projects allow them.
   - A card whose task is in the cloud says so, with its page at the provider and Stop.
   - A task's own window: how its cloud run stands, the steps where you start it yourself, Bring its result back, and Give it to a cloud agent.
   What a provider or its agent said is set as text, and a link is one the hub checked. Globals start with ca. */
let caSeq=0,caState=null,caEditing=null,caWatch=0;
const caMay=op=>typeof portalMay!=='function'||portalMay(op);
const CA_RUN={sent:'info',starting:'info',running:'info',fetching:'info',wait_start:'warn',wait_result:'warn',back:'success',failed:'danger',stopped:'neutral',left:'neutral'};
const caIs=agent=>agent==='codex-cloud'||agent==='claude-cloud';
function caLink(text,url,cls='button sm'){   // only an https address goes in a link
  if(!/^https:\/\//.test(url||''))return el('span');
  const a=el('a',text,cls);a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';return a;
}
/* ---- the pop-up ---- */
function caDialog(){
  let d=$('cloud-agents');
  if(d)return d;
  d=el('dialog',undefined,'wide ca-dialog');d.id='cloud-agents';d.setAttribute('aria-labelledby','cloud-agents-title');
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{caSeq++;caEditing=null;clearTimeout(caWatch)});
  const head=el('div',undefined,'dialog-head'),h=el('h2','Cloud agents'),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');h.id='cloud-agents-title';
  head.append(h,el('p',"Hand a board task to Codex Cloud or Claude Code in the cloud, on your own plan. The work comes back as a change on the task and is reviewed like any other.",'muted small-note'));
  body.id='cloud-agents-body';const close=el('button','Close');close.type='button';close.onclick=()=>shut(d);acts.append(close);d.append(head,body,acts);document.body.append(d);
  return d;
}
async function caOpen(){
  const d=caDialog(),seq=++caSeq,got=await api('cloud_agents_get');
  if(seq!==caSeq)return;
  caEditing=null;caDraw(got);if(!d.open)openDialog(d);
}
async function caEdit(id){await caOpen();if(caState?.agents.some(a=>a.id===id)){caEditing=id;caDraw(caState);$('ca-agents')?.scrollIntoView?.({block:'nearest'})}}   // from Sub agents
async function caRead(){   // after an action: read again, and an older answer never wins over a newer one
  const seq=++caSeq,got=await api('cloud_agents_get');
  if(seq===caSeq)caDraw(got);
  if($('board-roster')&&typeof boardRoster==='function'&&!$('board-roster').hidden)boardRoster();
}
function caDraw(got){
  caState=got;const body=$('cloud-agents-body');if(!body)return;
  const part=(id,title,...rest)=>{const s=el('section',undefined,'ca-part');s.id=id;const h=el('h3',title);h.id=id+'-title';s.setAttribute('aria-labelledby',h.id);s.append(h,...rest);return s};
  body.replaceChildren(part('ca-switch','On this hub',...caSwitch(got)));
  if(!got.on){if(got.agents.length)body.append(el('p','The cloud agents on the board\'s list get no work while this is off.','muted small-note'));return}
  body.append(part('ca-computers','1. Your computers',caComputers(got)),part('ca-agents','2. On the board\'s list',caAgents(got)),part('ca-projects','3. Projects that allow them',...caProjects(got)),part('ca-rules','What happens with their work',...caRules(got)));
}
function caLeaves(got){const u=el('ul',undefined,'ca-leaves');for(const x of got.leaves)u.append(el('li',x));return u}
function caTerms(got){   // what a provider's own terms leave open, with their link, beside the switch and where you add that agent
  return got.providers.filter(p=>p.terms).map(p=>{const n=el('p',undefined,'small-note ca-terms');n.append(el('strong',p.name+'. '),p.terms.text+' ',caLink('Read '+p.terms.name,p.terms.url,''));return n});
}
function caSwitch(got){
  const out=[],may=caMay('cloud_agents_set'),line=el('p');
  line.append(pill(got.on?'On':'Off',got.on?'success':'neutral'),' '+(got.on?'A project still has to allow them, and an agent has to be on the board\'s list.':'Nothing goes to a cloud agent. Turning this on starts nothing by itself.'));
  out.push(line);
  if(got.on){const d=el('details');d.append(el('summary','What leaves your computer'),caLeaves(got));out.push(d,...caTerms(got))}
  else out.push(el('p','What leaves your computer when a task goes to one:','ca-lead'),caLeaves(got),el('p','The hub keeps no sign-in of a provider. Your computer starts the work with the sign-in it already has.','muted small-note'),...caTerms(got));
  if(may){
    const row=el('div',undefined,'actions start');
    row.append(got.on?bButton('Turn off','sm',async()=>{
      if(!await askYesNo({title:'Turn cloud agents off?',text:'No task goes to one from now on. Work that is in the cloud now goes on there, and its result can still come back.',yes:'Turn off'}))return;
      await api('cloud_agents_set',{on:false});notice('Cloud agents are off.');await caRead()}):
     bButton('Turn on','primary',async()=>{
      if(!got.agreed&&!await askYesNo({title:'Turn cloud agents on?',text:'This is what happens each time a task goes to one:',lines:[...got.leaves,...got.providers.filter(p=>p.terms).map(p=>p.name+'. '+p.terms.text)],yes:'Turn on'}))return;
      await api('cloud_agents_set',{on:true,...(got.agreed?{}:{agreed:true})});notice('Cloud agents are on. Next: a computer, an agent on the list, and a project.');await caRead();caLater()}));
    out.push(row);
  }
  return out;
}
/* The computers answer at their next check-in: look for that a while, and redraw only their part, so nothing you are typing is lost. */
function caLater(left=9){
  clearTimeout(caWatch);if(left<=0)return;
  caWatch=setTimeout(async()=>{
    const d=$('cloud-agents');if(!d||!d.open)return;
    const seq=caSeq,got=await api('cloud_agents_get').catch(()=>null);
    if(seq!==caSeq||!d.open)return;
    if(got&&got.on){caState=got;const s=$('ca-computers');if(s&&s.children[1])s.children[1].replaceWith(caComputers(got));if(!caEditing){const a=$('ca-agents');if(a&&a.children[1])a.children[1].replaceWith(caAgents(got))}}
    caLater(left-1);
  },10000);
}
function caComputers(got){
  const box=el('div',undefined,'rows');
  for(const c of got.computers){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',c.label),' ',pill(c.listening?'Listening':'Not there now',c.listening?'success':'neutral'));info.append(head);
    if(!c.reported)info.append(el('small',"It has not said yet what it can start. It does so at its next check-in, with AI Hub client aihub-1.95.0 or newer.",'muted'));
    else for(const p of got.providers){
      const why=c.can[p.id],l=el('small',undefined,why?'ca-missing':'muted');
      l.append(p.name+(c.versions[p.id]?' (version '+c.versions[p.id]+')':'')+': '+(why||(p.guided?'you start it on its page; this computer brings the result back':'ready')));info.append(l);
    }
    row.append(icon('device','row-ico'),info);box.append(row);
  }
  if(!got.computers.length)box.append(emptyState('ill-inbox','No computer of yours is connected.','Connect one under Connect devices. It starts the cloud task with the sign-in it already has.',true));
  else if(caMay('cloud_look_again')){
    const row=el('div',undefined,'actions start');row.append(bButton('Check again','sm',async()=>{await api('cloud_look_again');notice('Asked. Each computer looks at its next check-in, within a minute or so.');caLater()}));box.append(row);
  }
  return box;
}
function caAgents(got){
  const box=el('div',undefined,'rows');
  if(caEditing){box.append(caForm(got,caEditing==='new'?null:got.agents.find(a=>a.id===caEditing)||null));return box}
  const may=caMay('board_agent_set');
  for(const a of got.agents){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),acts=el('span',undefined,'row-actions'),pc=got.computers.find(c=>c.target===a.target);
    head.append(el('strong',a.label),' ',pill('Cloud','info'),' ',pill(!a.enabled?'Off':a.ready?'Can take work':'Not now',!a.enabled?'neutral':a.ready?'success':'warn'));
    info.append(head,el('small',[a.name,pc&&'started by '+pc.label,a.model&&'model '+a.model,`${a.running} of ${a.max_parallel} in the cloud`,a.usage_left==null?'plan usage left not known':Math.round(a.usage_left)+'% of the plan left',a.projects.length&&'only '+a.projects.length+' project'+(a.projects.length===1?'':'s')].filter(Boolean).join(' · '),'muted'));
    if(a.why)info.append(el('small',a.why[0].toUpperCase()+a.why.slice(1),'ca-missing'));
    if(may)acts.append(bButton('Edit','sm',async()=>{caEditing=a.id;caDraw(caState)}),bButton('Remove','sm',async()=>{
      if(!await askYesNo({title:'Take this cloud agent off the board?',text:a.running?'What it has in the cloud now goes on there. To bring that result back later, add the agent again.':'You can add it again at any time.',yes:'Remove agent',danger:true}))return;
      await api('board_agent_remove',{id:a.id});await caRead()}));
    row.append(icon('device','row-ico'),info,acts);box.append(row);
  }
  if(!got.agents.length)box.append(emptyState('ill-inbox','No cloud agent is on the list.','The board never picks one that you did not add here.',true));
  if(may&&got.computers.length){const row=el('div',undefined,'actions start');row.append(bButton('Add a cloud agent','sm primary',async()=>{caEditing='new';caDraw(caState);$('ca-agents')?.querySelector('select')?.focus()}));box.append(row)}
  return box;
}
function caForm(got,a){
  const f=el('form',undefined,'ca-form'),kind=bSelect(got.providers.map(p=>[p.id,p.name+' ('+p.plan+')']),a?a.agent:got.providers[0].id),pcs=got.computers.map(c=>[c.target,c.label]);
  if(a&&!pcs.some(x=>x[0]===a.target))pcs.push([a.target,'A computer that is not connected now']);
  const pc=bSelect(pcs,a?a.target:(got.computers.find(c=>!c.can[kind.value])||got.computers[0]).target),many=bNum(a?a.max_parallel:1,1,10),model=bInput(a?a.model:'','the one Codex is set to',100),name=bInput(a?a.own_label:'','a name for this entry (optional)',80);
  const list=bProjects(),only=bSelect(list,a?a.projects:[],true);only.size=Math.min(5,Math.max(2,list.length));const [onL,on]=bCheck('Takes work',a?a.enabled:true);
  const note=el('p','','muted small-note'),said=el('p','','ca-missing'),modelL=bField('Model',model),two=el('div',undefined,'field-pair'),more=el('div',undefined,'field-pair');
  kind.disabled=!!a;said.setAttribute('role','status');
  const terms=el('div');
  const show=()=>{
    const p=got.providers.find(x=>x.id===kind.value),c=got.computers.find(x=>x.target===pc.value),why=c&&c.can[p.id];
    terms.replaceChildren(...caTerms({providers:[p]}));
    modelL.hidden=p.guided;note.textContent=p.guided?'It takes only tasks you give it: open a task and press Give it. You start it on its page yourself, since Claude Code does not let a program start one on Anthropic\'s own machines.':'It takes tasks by itself, as a worker, from projects that allow it. Its place in the order is on Sub agents.';
    said.textContent=why?'Not yet on this computer: '+why+'.':'';said.hidden=!why;
  };
  kind.onchange=pc.onchange=show;show();
  two.append(bField('Agent',kind),bField('Started by',pc));more.append(bField('Tasks at once',many),modelL,bField('Label',name));
  const go=el('button',a?'Save':'Add','sm primary'),row=el('div',undefined,'actions start');go.type='submit';row.append(go,bButton('Cancel','sm',async()=>{caEditing=null;caDraw(caState)}));
  f.append(two,said,more,bField('Only these projects (none picked: any that allows cloud agents)',only),onL,note,terms,row);
  f.onsubmit=busyHandler(go,async()=>{
    await api('board_agent_set',{...(a?{id:a.id}:{}),target:pc.value,tier:a?a.tier:'worker',agent:kind.value,model:modelL.hidden?'':model.value.trim(),label:name.value.trim(),max_parallel:+many.value||1,projects:[...only.selectedOptions].map(o=>o.value),enabled:on.checked,...(a&&a.rank?{rank:a.rank}:{})});
    caEditing=null;notice(a?'Saved.':'Added to the board\'s list.');await caRead()});
  return f;
}
function caProjects(got){
  const out=[],fit=got.projects.filter(p=>!p.why||p.allowed),not=got.projects.filter(p=>p.why&&!p.allowed),rows=el('div',undefined,'rows');
  for(const p of fit)rows.append(caProject(p));
  if(!fit.length)rows.append(emptyState('ill-inbox','No project is linked to GitHub yet.','A cloud agent reads the code there. Link one in the project\'s Settings, under Git link.',true));
  out.push(rows);
  if(not.length){const d=el('details'),u=el('ul',undefined,'ca-leaves');for(const p of not)u.append(el('li',p.name+': '+p.why));d.append(el('summary',not.length===1?'1 project cannot use them yet':not.length+' projects cannot use them yet'),u);out.push(d)}
  return out;
}
function caProject(p){
  const row=el('div',undefined,'token-row ca-project'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),acts=el('span',undefined,'row-actions'),may=caMay('cloud_project_set');row.dataset.id=p.id;
  head.append(el('strong',p.name),' ',pill(p.allowed?'Allowed':'Not allowed',p.allowed?'success':'neutral'));
  info.append(head);if(p.repo)info.append(el('small',`${p.repo}, branch ${p.branch} · `+(p.behind?`GitHub is ${p.behind} revision${p.behind===1?'':'s'} behind the hub: its tasks wait until you push, or you start one from what GitHub has`:'GitHub has the hub\'s latest revision'),'muted'));
  if(p.why)info.append(el('small',p.why,'ca-missing'));
  const swap=async sent=>{const now=await api('cloud_project_set',{project_id:p.id,...sent});if(caState)caState.projects=caState.projects.map(x=>x.id===p.id?now:x);const next=caProject(now);if(row.parentNode)row.replaceWith(next);return next};
  if(may){
    acts.append(bButton(p.allowed?'Stop allowing':'Allow','sm'+(p.allowed?'':' primary'),async()=>{const n=await swap({allowed:!p.allowed});n.querySelector('.row-actions button')?.focus()}));
    if(p.allowed)acts.append(bButton('Codex environment','sm',async()=>{
      const v=await askText({title:'Codex environment',label:'Environment id',value:p.environment,hint:'Leave it empty and Codex finds the project by its GitHub repository. Set the id from the environment\'s page at Codex when you keep one with its own setup.',maxlength:80});
      if(v===null)return;await swap({environment:v.trim()});notice(v.trim()?'Saved.':'Codex finds the project by its repository.')}));
    if(p.allowed&&p.environment)info.append(el('small','Codex environment '+p.environment,'muted'));
  }
  row.append(icon('project','row-ico'),info,acts);return row;
}
function caRules(got){
  const may=caMay('cloud_agents_set'),merge=bSelect([['ask','Wait for my yes, always'],['board','Do as with other board work']],got.merge),out=[bField('A reviewed change from the cloud',merge)];
  merge.disabled=!may;merge.onchange=run(async()=>{const v=merge.value;try{await api('cloud_agents_set',{merge:v});if(caState)caState.merge=v;notice('Saved.')}catch(e){merge.value=caState?caState.merge:got.merge;throw e}});
  out.push(el('p','It is saved in the project on this hub only. A push to GitHub is still a step of its own.','muted small-note'));
  if(got.multi){
    const [l,i]=bCheck("My plan may also run tasks other people added",got.others);i.disabled=!may;
    i.onchange=run(async()=>{
      const on=i.checked;
      if(on&&!await askYesNo({title:"Run other people's tasks on your plan?",text:'Both providers sell a plan for one person\'s own use. Check your plan\'s terms first. Their tasks then use up your allowance, and what they wrote goes to the provider under your name.',yes:'Allow it'})){i.checked=false;return}
      try{await api('cloud_agents_set',{others:on});if(caState)caState.others=on;notice('Saved.')}catch(e){i.checked=!on;throw e}});
    out.push(l,el('p','Off: a plan runs only the tasks of the person it belongs to.','muted small-note'));
  }
  return out;
}
/* ---- on a card ---- */
function caChip(t){const r=t.cloud,s=el('small',undefined,'ca-chip');s.append(pill('In the cloud',CA_RUN[r.state]||'info'),' '+r.name+': '+r.words.toLowerCase());return s}
function caCardActs(t){   // beside the card, since a button can't hold a link
  const r=t.cloud,row=el('span',undefined,'ca-card-acts');
  row.append(caLink(r.own_page?'Its page':'Open '+(r.provider==='codex-cloud'?'Codex':'Claude'),r.url,'button sm ghost'));
  if(r.can_stop&&caMay('cloud_stop'))row.append(bButton('Stop','sm ghost',async()=>{if(await caStop(t.id,r))await boardRefresh()}));
  return row;
}
async function caStop(id,r){
  if(!await askYesNo({title:'Stop waiting for '+r.name+'?',text:r.stop_note||'Nothing was started there yet. The task waits in Needs you.',yes:'Stop waiting',no:'Keep waiting',danger:true}))return false;
  const t=await api('cloud_stop',{task:id});notice(r.stop_note&&t.cloud?'The hub no longer waits. Stop it on its page too.':'Stopped. The task is in Needs you.');return true;
}
/* ---- in a task's own window: t.cloud is {run, agents} ---- */
function caTaskPart(t,after){
  const out=[],r=t.cloud.run,may=caMay('cloud_give');
  if(r){
    const box=el('section',undefined,'ca-run'),line=el('p');box.setAttribute('aria-label','In the cloud');
    line.append(pill(r.words,CA_RUN[r.state]||'neutral'),' '+r.name+(r.computer?', started by '+r.computer:'')+(r.started?', since ':''));if(r.started)line.append(timeEl(r.started));
    box.append(line);
    if(r.note)box.append(el('p','It last said: '+r.note,'muted small-note ca-said'));
    box.append(el('p',`It works on ${r.repo}, from revision ${r.revision}, and leaves its work on the branch ${r.branch}.`+(r.tokens?` It reported ${r.tokens.toLocaleString()} tokens.`:''),'muted small-note'));
    if(r.state==='wait_start'&&r.prompt)box.append(caSteps(t,r,after,may));
    else{
      const row=el('div',undefined,'actions start');
      row.append(caLink(r.own_page?'Open its page':'Open '+r.name,r.url));if(r.pull)row.append(caLink('Open the pull request',r.pull));
      if(r.can_stop&&may)row.append(bButton('Stop waiting','sm danger-ghost',async()=>{if(await caStop(t.id,r))await after()}));
      box.append(row);
      if(r.can_fetch&&may)box.append(caBack(t,r,after,'When it is done, paste the link of its pull request or the name of its branch. Left empty, your computer looks for '+r.branch+'.'));
    }
    out.push(el('h3','In the cloud'),box);
  }
  if(t.cloud.agents.length&&may)out.push(el('h3','Give it to a cloud agent'),...t.cloud.agents.map(a=>caGive(t,a,after)),el('p','The project\'s GitHub repository is read there, the task\'s words go along, and it uses your plan\'s allowance.','muted small-note'));
  return out;
}
function caBack(t,r,after,text){
  const i=bInput('','https://github.com/'+r.repo+'/pull/12',1000),f=el('form',undefined,'ca-back'),go=el('button','Bring its result back','sm primary');go.type='submit';
  f.append(bField('Its pull request or branch',i),go,el('p',text,'muted small-note'));
  f.onsubmit=busyHandler(go,async()=>{const now=await api('cloud_result',{task:t.id,link:i.value.trim()});i.value='';notice(now.status==='underway'?'Your computer fetches it. The change then waits here for review.':'Kept: the task links to it now.');await after()});
  return f;
}
function caSteps(t,r,after,may){   // you start it: the text, the page, and what to bring back
  const ol=el('ol',undefined,'ca-steps'),step=(...x)=>{const li=el('li');li.append(...x);ol.append(li);return li},row=(...x)=>{const d=el('div',undefined,'actions start');d.append(...x);return d};
  const copy=bButton('Copy the text','sm',async()=>{if(await copyText(r.prompt))notice('Copied.');else throw Error('This browser does not let the portal copy. Open the text below and copy it by hand.')});
  const text=el('details');text.append(el('summary','The text'),bPre(r.prompt));
  step(el('span',r.filled?'Open the page. The repository and the text are filled in.':'Copy the text, open the page and paste it there. It is too long to go in the link.'),row(...(r.filled?[caLink('Open '+r.name,r.start,'button sm primary'),copy]:[copy,caLink('Open '+r.name,r.start,'button sm primary')])),text);
  step(el('span',`Check that it shows ${r.repo} and the branch it should start from, then start it there.`));
  if(may){
    const i=bInput('',r.url,1000),f=el('form',undefined,'ca-back'),go=el('button','Keep the link','sm');go.type='submit';f.append(bField('Address of the session',i),go);
    f.onsubmit=busyHandler(go,async()=>{if(!i.value.trim())throw Error('Paste the address of the session first.');await api('cloud_result',{task:t.id,link:i.value.trim()});i.value='';notice('Kept: the task links to it now.');await after()});
    step(el('span','Paste the address of the session here, so the task links to it (you can skip this).'),f);
    step(caBack(t,r,after,'When it is done, press Create PR there and paste the link, or leave this empty and your computer looks for the branch '+r.branch+'.'));
  }
  const box=el('div');box.append(ol);if(may)box.append(row(bButton('Do not start it','sm',async()=>{if(await caStop(t.id,r))await after()})));return box;
}
function caGive(t,a,after){
  const row=el('div',undefined,'token-row ca-give'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),same=a.label===a.name;
  info.append(el('strong',a.label));if(!same)info.append(el('small',a.name,'muted'));
  const give=(older)=>async()=>{const now=await api('cloud_give',{task:t.id,entry:a.id,older});notice(a.guided?'Ready for you to start: the steps are in the task.':now.cloud?.run?.open?'Given to '+a.name+'.':'Given to '+a.name+'. It starts at the board\'s next look.');await after()};
  if(a.why)info.append(el('small','Not now: '+a.why,'ca-missing'));
  else if(a.chosen){
    info.append(el('small',a.behind?'Given to it. '+a.behind:'Given to it. It starts when its turn comes.',a.behind?'ca-missing':'muted'));
    if(a.behind)acts.append(bButton('Start from what GitHub has','sm primary',give(true)));
  }else if(a.behind){
    info.append(el('small',a.behind,'ca-missing'));
    if(!a.guided)acts.append(bButton('Give it, and wait for GitHub','sm',give(false)));
    acts.append(bButton('Start from what GitHub has','sm',give(true)));
  }else{
    if(a.guided)info.append(el('small','You start it on its page: the task then shows the steps.','muted'));
    acts.append(bButton('Give it','sm primary',give(false)));
  }
  if(a.chosen)acts.append(bButton('Let any agent take it','sm',async()=>{await api('cloud_give',{task:t.id,entry:''});notice('Any agent on the list may take it again.');await after()}));
  row.append(icon('device','row-ico'),info,acts);return row;
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>caMay('cloud_agents_get')?[{label:'Cloud agents',hint:'Board',run:()=>{view('board');caOpen()}}]:[]);
