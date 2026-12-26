/* Deploy targets (hub 1.153.0, hubstore/deploy_targets.py, client/aihubclient/docker_deploy.py, docs/deploy-targets.md): Settings, Tasks and
   board, Deploy targets. Computers whose owner ran `aihub.py deploys docker on` report their Docker Compose stacks; here an owner picks, for a
   project, a new stack of its own or an existing stack to join on one of them. The computer checks the project's compose file before anything
   starts, and the project deploys at its next sync (Deploy now here, or a board deploy you approve). The board's Add box offers the same
   choices (deployTargetOptions). */
let deployTargetsSeq=0;
function deployTargetsBuild(){
  if($('settings-deploy-targets')||!$('settings-pane-tasks'))return null;
  if(typeof portalMay==='function'&&!portalMay('deploy_targets_list'))return null;
  const p=settingsPanel('tasks','settings-deploy-targets','Deploy targets',
    'Computers that allow Docker deploys list their Compose stacks here. Pick one for a project: a new stack of its own, or an existing stack to join. The computer checks the project\'s compose file first and refuses one that reaches outside the project\'s folder or the computer itself. Nothing starts until the project\'s next sync.');
  const bar=el('div',undefined,'row-actions');
  const again=el('button','Look again','sm');again.type='button';again.id='deploy-targets-rescan';
  again.onclick=busyHandler(again,async()=>{await api('deploy_rescan',{});notice('Each computer looks again at its next check-in (about 10 minutes).');await deployTargetsLoad()});
  bar.append(again);
  const body=el('div');body.id='deploy-targets-body';
  p.append(bar,body);
  return p;
}
/* One row for each computer (hub 1.312.6). A computer may have two keys, each with a report of its own, and one of them may be old or not allow deploys: the
   keys that offer something stand there; when none does, the newest report. */
function deployTargetsComputers(list){
  const by=new Map();for(const c of list){const k=c.computer||c.key;by.set(k,[...(by.get(k)||[]),c])}
  const out=new Set();
  for(const l of by.values()){const on=l.filter(c=>c.docker&&c.allowed&&!c.stale);for(const c of on.length?on:[l.reduce((a,b)=>(b.age??Infinity)<(a.age??Infinity)?b:a)])out.add(c)}
  return list.filter(c=>out.has(c));
}
function deployTargetsAge(sec){return sec==null?'':typeof fmtAgo==='function'&&sec>=0?fmtAgo(Date.now()/1000-sec):(sec<90?'just now':sec<5400?Math.round(sec/60)+' min ago':sec<129600?Math.round(sec/3600)+' h ago':Math.round(sec/86400)+' days ago')}
function deployTargetsProjects(){return (typeof projects!=='undefined'&&Array.isArray(projects)?projects:[]).filter(p=>!p.archived).map(p=>[p.id,p.name])}
async function deployTargetsLoad(){
  if(!deployTargetsBuild()&&!$('settings-deploy-targets'))return;
  const body=$('deploy-targets-body');if(!body)return;
  const seq=++deployTargetsSeq;
  const r=await api('deploy_targets_list',{});
  if(seq!==deployTargetsSeq)return;
  const rows=[];
  // The projects that have a target now.
  const chosen=el('div',undefined,'rows');
  for(const t of r.targets){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',t.project_name),' ',pill(t.mode==='new'?'own stack':'joins a stack','neutral'));
    const last=t.last?`${t.last.kind==='deploy_setup'?'setup':'last deploy'} ${t.last.status}${t.last.finished?' '+ago(t.last.finished):''}`:'not set up yet';
    info.append(head,el('small',`${t.name||t.computer}, stack ${t.stack} · ${last}`,'muted'));
    if(t.last&&t.last.status==='failed'&&t.last.result)info.append(el('small',t.last.result,'muted pre-wrap'));
    const acts=el('span',undefined,'row-actions');
    const now=el('button','Deploy now','sm');now.type='button';
    now.onclick=busyHandler(now,async()=>{
      if(!await askYesNo({title:`Deploy ${t.project_name} now?`,text:`Deploy the latest revision of ${t.project_name} into the stack ${t.stack} on ${t.name||t.computer}? It runs there at its next check-in.`,yes:'Deploy now'}))return;
      await api('task_create',{project_id:t.project,target:t.device,kind:'sync'});notice('Sent: the computer deploys it at its next check-in.');await deployTargetsLoad()});
    const stop=el('button','Stop using','sm');stop.type='button';
    stop.onclick=busyHandler(stop,async()=>{
      if(!await askYesNo({title:`Stop deploying ${t.project_name} to ${t.name||t.computer}?`,text:'What already runs there keeps running; nothing more is sent.',yes:'Stop deploying'}))return;
      await api('deploy_target_unset',{project_id:t.project});await deployTargetsLoad()});
    acts.append(now,stop);row.append(icon('device','row-ico'),info,acts);chosen.append(row);
  }
  if(r.targets.length)rows.push(el('h4','Projects with a deploy target'),chosen);
  // The computers and what they offer.
  const list=el('div',undefined,'rows');
  for(const c of deployTargetsComputers(r.computers)){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',c.name),' ',pill(!c.docker?'no Docker':!c.allowed?'deploys off':c.stale?'not seen lately':c.stacks.length+' stack'+(c.stacks.length===1?'':'s'),
      c.allowed&&c.docker&&!c.stale?'success':'neutral'));
    if(c.hidden)head.append(' ',pill('hidden','neutral'));
    info.append(head,el('small',`${c.computer}${c.key_label?' · '+c.key_label:''} · reported ${deployTargetsAge(c.age)}`,'muted'));
    if(c.docker&&!c.allowed)info.append(el('small','Docker deploys are off there. To allow them, run this on that computer: aihub.py deploys docker on','muted'));
    for(const s of c.stacks)info.append(el('small',`${s.name} (${s.status||'unknown'}): ${s.services.map(v=>v.name+(v.project?' ['+v.project+']':'')).join(', ')||'no services'}`,'muted'));
    const acts=el('span',undefined,'row-actions');
    if(c.candidates.length&&deployTargetsProjects().length){
      const use=el('button','Use for a project','sm');use.type='button';use.onclick=()=>deployTargetsPick(c);acts.append(use);
    }
    const hide=el('button',c.hidden?'Show':'Hide','sm');hide.type='button';
    hide.onclick=busyHandler(hide,async()=>{await api('deploy_found_forget',{computer:c.computer,hide:!c.hidden});await deployTargetsLoad()});
    const forget=el('button','Forget','sm');forget.type='button';
    forget.onclick=busyHandler(forget,async()=>{if(!await askYesNo({title:`Forget what ${c.name} reported?`,text:'It reports again at a later check-in.',yes:'Forget it'}))return;await api('deploy_found_forget',{computer:c.computer,hide:false});await deployTargetsLoad()});
    acts.append(hide,forget);row.append(icon('device','row-ico'),info,acts);list.append(row);
  }
  rows.push(el('h4','Computers'),r.computers.length?list:el('p','No computer has reported Docker yet. On a computer with Docker, update the AI Hub client (aihub-1.78.0 or newer) and run: aihub.py deploys docker on',
    'muted small-note'));
  if(r.homes.length)rows.push(el('h4','Home computers set up by hand'),el('p',r.homes.map(h=>`${h.project_name}: ${h.name}`).join(' · '),'muted small-note'));
  rows.push(el('p',`Computers look about every ${r.every_minutes} minutes while their owner allows it.`,'muted small-note'));
  body.replaceChildren(...rows);
}
function deployTargetsPick(c){
  let d=$('deploy-targets-dialog');
  if(!d){d=el('dialog');d.id='deploy-targets-dialog';d.setAttribute('aria-labelledby','deploy-targets-title');document.body.append(d)}
  const form=el('form'),h=el('h2','Deploy a project on '+c.name);h.id='deploy-targets-title';
  const proj=el('select'),cand=el('select');
  for(const [v,t] of deployTargetsProjects()){const o=el('option',t);o.value=v;proj.append(o)}
  const fill=()=>{cand.replaceChildren();for(const x of c.candidates){const o=el('option',x.mode==='new'?`A new stack of its own`:`Join ${x.stack}`);o.value=x.id;cand.append(o)}};fill();
  const lab=(t,i)=>{const l=el('label',t);l.append(i);return l};
  form.append(h,lab('Project',proj),lab('Where',cand),
    el('p','The computer makes a folder for the project, pulls it and checks its compose file. Nothing starts until its next sync (Deploy now, or a board deploy you approve).','muted small-note'));
  const acts=el('div',undefined,'actions'),cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>d.close();
  const go=el('button','Use it','primary');go.type='submit';acts.append(cancel,go);form.append(acts);
  form.onsubmit=run(()=>withBusy(go,async()=>{
    const r=await api('deploy_target_set',{project_id:proj.value,candidate:cand.value});d.close();
    notice(`${r.name} sets it up at its next check-in, in the stack ${r.stack}.`);await deployTargetsLoad()}));
  d.replaceChildren(form);openDialog(d);
}
/* The board's Add box (static/js/board.js): {options:[[value,label]], note}. An empty value keeps what the project has. */
async function deployTargetOptions(projectId){
  const r=await api('deploy_targets_list',{project_id:projectId});
  const options=[],t=r.targets[0];
  if(t)options.push(['',`As set: ${t.name||t.computer}, ${t.mode==='new'?'its own stack':'joins'} ${t.stack}`]);
  else if(r.homes.length)options.push(['','Its home computer: '+r.homes.map(h=>h.name).join(', ')]);
  for(const c of r.computers)if(!c.hidden)for(const x of c.candidates)if(!t||x.id!==t.candidate)options.push([x.id,x.label]);
  const note=options.length?'':'No computer offers Docker deploys yet. On a computer with Docker, run aihub.py deploys docker on (client aihub-1.78.0 or newer), then pick it here or in Settings, Tasks and board, Deploy targets.';
  return {options,note};
}
