/* Setup discovery and the routing preview (hub 1.142.0, hubstore/setup_discovery.py, docs/setup-discovery.md): Settings, General, Setup and
   routing. 1.144.0 adds "Let computers look for AI on themselves" (owners: on or off, Rescan, Forget and Hide per computer; hubstore/setup_found.py)
   and shows the GPUs and model services each computer found; 1.145.0 adds a Test per found model and model-size advice; 1.147.0 adds
   Get a model in a computer's own Ollama (Details, then Download after a confirm that shows license, size and memory; Remove for models the
   hub downloaded) and limits per computer (Pause, quiet hours, idle unload, largest download; hubstore/setup_models.py). Apart from those
   owner controls it is read-only: what this hub can use for AI work (computers, agents and models, leaders, hardware), what is still missing, and where each
   kind of work would go now, with the routes skipped and why and where the data goes. A sample setup (no AI, local CPU, GPU host, cloud only,
   mixed) can be shown instead of this hub. It sends nothing, tests no provider and changes nothing. Every top-level name starts with
   setupDiscovery or SETUP_DISCOVERY. 1.149.0 adds Rules for where work goes (hubstore/route_rules.py): the hub's and each project's
   rules the board keeps (where data may go, which computers, preferred routes per kind of work, daily and monthly caps) and a dry run. */
const SETUP_DISCOVERY_STATES=[['installed','Installed'],['reachable','Reachable'],['authenticated','Signed in'],['permitted','Allowed'],['ready','Ready']];
const SETUP_DISCOVERY_DEST={local:'Stays on that computer',network:'Goes to a server on your network',cloud:'Goes to a cloud service',none:'Stays in the hub'};
let setupDiscoverySeq=0,setupDiscoveryRulesRead=null,setupDiscoveryRules=null;   // the rules part, kept while a choice in it is not saved yet
function setupDiscoveryBuild(){
  if($('settings-setup-discovery')||!$('settings-pane-general'))return null;
  if(typeof portalMay==='function'&&!portalMay('setup_discovery'))return null;
  const p=settingsPanel('general','settings-setup-discovery','Setup and routing',
    'What this hub can use for AI work, what is still missing, and where each kind of work would go now. Looking here sends and tests nothing. The rules for where work goes are set here too.');
  const bar=el('div',undefined,'row-actions');
  const pick=el('select',undefined,'sm');pick.id='setup-discovery-source';pick.setAttribute('aria-label','Show');
  const live=el('option','This hub');live.value='';pick.append(live);
  pick.onchange=()=>setupDiscoveryLoad();
  const again=el('button','Look again','sm');again.type='button';again.onclick=busyHandler(again,()=>setupDiscoveryLoad());
  bar.append(pick,again);
  const body=el('div');body.id='setup-discovery-body';
  p.append(bar,body);
  return p;
}
function setupDiscoveryState(st){
  if(!st)return el('span','·','muted');
  const v=st.value,s=el('span',v===true?'yes':v===false?'no':'not known',v===true?'':v===false?'warn-text':'muted');
  if(st.why)s.title=st.why;
  return s;
}
function setupDiscoveryRoute(r,head){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  info.append(el('strong',(head?head+': ':'')+r.label));
  const bits=[SETUP_DISCOVERY_DEST[r.destination]||r.destination];
  if(r.model)bits.push('model '+r.model);
  if(r.last_seen!=null)bits.push('seen '+setupDiscoveryAgo(r.last_seen));
  if(r.left!=null)bits.push(Math.round(r.left)+'% usage left');
  info.append(el('small',' '+bits.join(' · ')));
  if(r.skipped)info.append(el('small',' · skipped: '+r.skipped,'warn-text'));
  if(r.next_action)info.append(el('small',' · next: '+r.next_action,'muted'));
  const st=el('span',undefined,'row-actions small-note');
  for(const [k,t] of SETUP_DISCOVERY_STATES)if(r.states&&r.states[k]){st.append(el('span',' '+t+' '),setupDiscoveryState(r.states[k]))}
  row.append(info,st);
  return row;
}
function setupDiscoveryAgo(sec){
  if(typeof fmtAgo==='function'&&sec>=0)return fmtAgo(Date.now()/1000-sec);   // hub 1.217.0: static/js/display.js
  if(sec<90)return 'just now';if(sec<5400)return Math.round(sec/60)+' minutes ago';if(sec<172800)return Math.round(sec/3600)+' hours ago';
  return Math.round(sec/86400)+' days ago';
}
function setupDiscoveryShow(v){
  const out=[];
  if(v.fixture)out.push(el('p',`Sample setup: ${v.fixture.title}. ${v.fixture.about} This is not your hub.`,'small-note warn-text'));
  out.push(el('p',v.complete?'Setup is complete: the board can break work down and hand it out.':'Setup is not complete yet: see what is missing below.',v.complete?'small-note':'small-note warn-text'));
  out.push(el('h4','Checklist'));
  const list=el('div',undefined,'rows');
  for(const i of v.checklist){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('strong',(i.ok?'Done: ':i.required?'Missing: ':'Optional: ')+i.text),el('small',' '+i.detail));
    if(!i.ok&&i.action)info.append(el('small',' · '+i.action,'muted'));
    row.append(info);list.append(row);
  }
  out.push(list,el('h4','Where work goes now'));
  const roles=el('div',undefined,'rows');
  for(const r of v.roles){
    const box=el('div',undefined,'rows');
    const head=el('p','','small-note');head.append(el('strong',r.title),el('span',' · '+r.about,'muted'));
    box.append(head);
    if(r.winner)box.append(setupDiscoveryRoute(r.winner,'Goes to'));
    else box.append(el('p',r.off?'Off.':'Nobody can take it now.','small-note warn-text'));
    if(r.note)box.append(el('p',r.note,'muted small-note'));
    const agree=v.agrees&&v.agrees[r.id];
    if(agree===false){
      const b=v.board&&v.board[r.id];
      box.append(el('p','The board itself would pick differently now'+(b&&b.entry?` (${b.agent||b.entry})`:b&&b.leader?` (${b.leader})`:'')+(b&&b.why?': '+b.why:'')+'. The board\'s pick is the one that counts.','small-note warn-text'));
    }else if(!r.winner&&v.board&&v.board[r.id]&&v.board[r.id].why)box.append(el('p','The board says: '+v.board[r.id].why,'muted small-note'));
    for(const f of r.fallbacks||[])box.append(setupDiscoveryRoute(f,'Then'));
    for(const s of r.skipped||[])box.append(setupDiscoveryRoute(s,'Skipped'));
    roles.append(box);
  }
  out.push(roles);
  if(!v.fixture&&setupDiscoveryMay('setup_route_rules')){   // 1.149.0
    let rules=setupDiscoveryRules;
    if(!rules?._unsaved?.()){rules=setupDiscoveryRules=el('div');rules.id='setup-discovery-rules';setupDiscoveryRulesRead=new Promise(r=>setTimeout(()=>r(setupDiscoveryRulesLoad(v)),0))}
    out.push(el('h4','Rules for where work goes'),rules);
  }
  out.push(el('h4','Computers and agents'));
  if(!v.fixture)out.push(...setupDiscoveryLook(v));
  const ms=el('div',undefined,'rows');
  for(const m of v.machines){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    const hw=[m.cpus!=null?m.cpus+' CPUs':'',m.memory_mb!=null?Math.round(m.memory_mb/1024)+' GB memory':'',m.gpu?'GPU '+(m.gpu.name||'')+(m.gpu.vram_mb?' '+Math.round(m.gpu.vram_mb/1024)+' GB':''):'GPU not reported'].filter(Boolean);
    info.append(el('strong',m.label),el('small',' '+[m.listening?'listening':'not listening',m.seen_ago!=null?'seen '+setupDiscoveryAgo(m.seen_ago):'',
      m.uptime!=null?'on '+Math.round(m.uptime*100)+'% of the time':'',m.client||'',...hw].filter(Boolean).join(' · ')));
    info.append(el('small',' · '+m.fit_text,'muted'));
    const ag=(m.agents||[]).map(g=>g.agent+(g.spent?' (out of usage)':g.unattended===false?' (not unattended)':'')+(g.models&&g.models.length?': '+g.models.slice(0,4).join(', ')+(g.models.length>4?'…':''):''));
    info.append(el('small',' · '+(ag.length?ag.join('; '):'no agents reported')));
    const found=setupDiscoveryFound(m);
    if(found)info.append(found);
    row.append(info);
    if(!v.fixture&&m.found&&setupDiscoveryMay('setup_found_forget'))row.append(setupDiscoveryForget(m));
    ms.append(row);
  }
  if(v.machines_hidden)ms.append(el('p',v.machines_hidden+' more computers not shown: the ones not heard from longest.','muted small-note'));
  if(!v.machines.length)ms.append(el('p','No computer reports to this hub yet. Install the AI Hub client on a computer (client/SETUP.md).','muted small-note'));
  out.push(ms);
  out.push(el('p',`${v.note} Looked in ${v.took_ms} ms.`,'muted small-note'));
  return out;
}
async function setupDiscoveryLoad(){
  if(!setupDiscoveryBuild()&&!$('settings-setup-discovery'))return;
  const body=$('setup-discovery-body'),pick=$('setup-discovery-source'),seq=++setupDiscoverySeq;
  const v=await api('setup_discovery',{fixture:pick.value}).catch(e=>({error:e.message}));
  if(seq!==setupDiscoverySeq)return;
  if(v.error){body.replaceChildren(el('p','Could not read the setup: '+v.error,'muted small-note'));return}
  if(pick.options.length===1)for(const f of v.fixtures){const o=el('option','Sample: '+f.title);o.value=f.id;o.title=f.about;pick.append(o)}
  setupDiscoveryRulesRead=null;body.replaceChildren(...setupDiscoveryShow(v));
  await setupDiscoveryRulesRead;   // 1.269.0: whoever waits for this panel waits for its rules too (openHubSettings in settings-page.js)
}
// ---- 1.144.0: computers look for AI on themselves (hubstore/setup_found.py, client/aihubclient/local_ai.py) ----
function setupDiscoveryMay(op){return typeof portalMay!=='function'||portalMay(op)}
function setupDiscoveryLook(v){
  const out=[],may=setupDiscoveryMay('setup_look_set');
  const p=el('p',v.look?'Computers look for AI on themselves: the GPUs their own tools list, whether Docker can hand a GPU to a container, and model services answering on their own address. They send no key, scan no network, and install or start nothing; finding something turns nothing on.'
    :'Computers do not look for AI on themselves.'+(may?' Turn it on to see their GPUs and local model services here (each computer needs AI Hub client aihub-1.72.0 or later; a computer can refuse in its agent.json).':''),'small-note muted');
  out.push(p);
  if(!may)return out;
  const bar=el('div',undefined,'row-actions');
  const turn=el('button',v.look?'Stop looking':'Let computers look','sm');turn.type='button';
  turn.onclick=busyHandler(turn,async()=>{
    if(v.look&&!await askYesNo({title:'Stop computers looking for AI on themselves?',text:'What they found is forgotten.',yes:'Stop looking',danger:true}))return;
    await api('setup_look_set',{on:!v.look});
    notice(v.look?'Computers no longer look for AI on themselves.':'Computers will look at their next check-in (about 10 minutes).');
    await setupDiscoveryLoad();
  });
  bar.append(turn);
  if(v.look){
    const again=el('button','Rescan','sm');again.type='button';again.title='Ask every computer to look again at its next check-in';
    again.onclick=busyHandler(again,async()=>{await api('setup_rescan',{});notice('Each computer looks again at its next check-in (about 10 minutes).')});
    bar.append(again);
  }
  out.push(bar);
  return out;
}
function setupDiscoveryFound(m){
  const f=m.found;if(!f)return null;
  const box=el('span');
  const gpus=(f.gpus||[]).map(g=>(g.name||g.vendor)+(g.memory_mb?' '+Math.round(g.memory_mb/1024)+' GB'+(g.shared?' shared':''):''));
  const bits=[gpus.length?'found '+gpus.join(', '):'found no GPU'];
  if(f.gpu_containers===true)bits.push('Docker can give a container a GPU');else if(f.gpu_containers===false&&gpus.length)bits.push('Docker cannot give a container a GPU yet');
  if(f.disk_free_gb!=null)bits.push(f.disk_free_gb+' GB free disk');
  bits.push('looked '+setupDiscoveryAgo(f.age||0));
  box.append(el('small',' · '+bits.join(' · '),f.stale?'warn-text':'muted'));
  if(m.size_advice)box.append(el('br'),el('small','Suits '+m.size_advice+'.','muted'));
  for(const s of m.found_services||[]){
    box.append(el('br'),el('small',(s.used?'In use: ':'Found: ')+s.text,s.used?'':'muted'));
    if(s.action)box.append(el('small',' · next: '+s.action,'muted'));
    const t=s.test;
    if(t)box.append(el('small',' · test of '+t.model+': '+(t.done_ago==null?"waiting for the computer's next check-in":
      t.ok?'answered in '+t.seconds+' s'+(t.tokens_per_second?' ('+t.tokens_per_second+' tokens a second)':'')+', '+setupDiscoveryAgo(t.done_ago):
      'failed: '+(t.error||'no answer')),t.ok?'':'warn-text'));
    if(setupDiscoveryMay('setup_test_request')&&(s.models||[]).length&&m.found&&!m.found.stale)box.append(' ',setupDiscoveryTest(m,s));
    if(s.kind==='ollama')box.append(...setupDiscoveryModels(m));
  }
  box.append(...setupDiscoveryLimits(m));
  if(!(m.found_services||[]).length)box.append(el('small',' · no local model service answered','muted'));
  return box;
}
function setupDiscoveryForget(m){
  const acts=el('span',undefined,'row-actions');
  const hide=el('button','Hide','sm');hide.type='button';hide.title='Keep what it found off this screen until it finds something new';
  hide.onclick=busyHandler(hide,async()=>{await api('setup_found_forget',{computer:m.id,hide:true});await setupDiscoveryLoad()});
  const forget=el('button','Forget','sm');forget.type='button';forget.title='Forget what this computer found; it looks again later while looking is on';
  forget.onclick=busyHandler(forget,async()=>{await api('setup_found_forget',{computer:m.id});await setupDiscoveryLoad()});
  acts.append(hide,forget);
  return acts;
}
function setupDiscoveryTest(m,s){
  // 1.145.0: one tiny fixed prompt to a model the service already lists, run by that computer on its own address; the answer is not kept
  const wrap=el('span');
  const pick=el('select',undefined,'sm');pick.setAttribute('aria-label','Model to test');
  for(const x of s.models){const o=el('option',x);o.value=x;pick.append(o)}
  const go=el('button','Test','sm');go.type='button';go.title='The computer sends this model one tiny prompt at its next check-in (about 10 minutes) and reports the time; the answer is not kept';
  go.onclick=busyHandler(go,async()=>{
    await api('setup_test_request',{computer:m.id,kind:s.kind,model:pick.value});
    notice('The computer tests it at its next check-in (about 10 minutes). Press Look again then.');
    await setupDiscoveryLoad();
  });
  if(s.models.length>1)wrap.append(pick,' ');
  wrap.append(go);
  return wrap;
}
// ---- 1.147.0: models in a computer's own Ollama, and limits per computer (hubstore/setup_models.py, client/aihubclient/local_ai.py) ----
function setupDiscoveryGb(b){return b==null?'size not known':(b/1073741824).toFixed(1)+' GB'}
function setupDiscoveryJob(m,j){
  const words={details:'Details of',pull:'Download of',remove:'Removal of'}[j.action]||j.action;
  const state=j.state==='asked'?"waits for the computer's next check-in":j.state==='running'?(j.percent!=null?j.percent+'% done':'under way'):
    j.state==='done'?'done '+setupDiscoveryAgo(j.done_ago||0):'stopped: '+(j.error||'no reason given');
  const line=el('span');
  line.append(el('br'),el('small',words+' '+j.model+': '+state,j.state==='failed'?'warn-text':'muted'));
  if(j.action==='details'&&j.state==='done'){
    const bits=[setupDiscoveryGb(j.size_bytes)+' download',j.memory_mb?'needs about '+Math.round(j.memory_mb/1024)+' GB memory to run':'',
      j.parameters?j.parameters+' parameters':'',j.quantization||'',j.license_name?'license: '+j.license_name:(j.license?'has a license':'no license found')].filter(Boolean);
    line.append(el('small',' · '+bits.join(' · '),'muted'));
    if(setupDiscoveryMay('setup_model_job')&&!(m.limits&&m.limits.paused))line.append(' ',setupDiscoveryDownload(m,j));
  }
  if(j.state==='asked'&&setupDiscoveryMay('setup_model_job')){
    const no=el('button','Cancel','sm');no.type='button';
    no.onclick=busyHandler(no,async()=>{await api('setup_model_job',{action:'cancel',job:j.id});await setupDiscoveryLoad()});
    line.append(' ',no);
  }
  return line;
}
function setupDiscoveryDownload(m,j){
  const go=el('button','Download','sm');go.type='button';go.title='Asks this computer\'s own Ollama to download the model, after you confirm';
  go.onclick=busyHandler(go,async()=>{
    const mem=m.memory_mb?Math.round(m.memory_mb/1024)+' GB':'not reported',free=m.found&&m.found.disk_free_gb!=null?m.found.disk_free_gb+' GB':'not reported';
    const text=`Download: ${setupDiscoveryGb(j.size_bytes)}. Free disk there: ${free}.\n`+
      `Memory to run it: about ${j.memory_mb?Math.round(j.memory_mb/1024)+' GB':'not known'}. Memory there: ${mem}.\n`+
      (j.parameters||j.quantization?`Model: ${[j.parameters,j.quantization,j.family].filter(Boolean).join(', ')}.\n`:'')+
      `License${j.license_name?' ('+j.license_name+')':''}: ${j.license?j.license.slice(0,500)+(j.license.length>=500?'…':''):'none found in the library; check it before you use the model.'}\n\n`+
      'The computer starts the download at its next check-in (about 10 minutes) and nothing else on it changes. You can remove the model here later.';
    if(!await askYesNo({title:`Download ${j.model} into Ollama on ${m.label}?`,text,yes:'Download model'}))return;
    await api('setup_model_job',{action:'pull',job:j.id,confirm:true});
    notice('The computer starts the download at its next check-in (about 10 minutes).');
    await setupDiscoveryLoad();
  });
  return go;
}
function setupDiscoveryModels(m){
  const out=[];
  for(const j of m.jobs||[])out.push(setupDiscoveryJob(m,j));
  for(const x of m.managed||[]){
    const line=el('span');line.append(el('br'),el('small','Downloaded by the hub: '+x.model+' ('+setupDiscoveryGb(x.size_bytes)+')','muted'));
    if(setupDiscoveryMay('setup_model_job')){
      const rm=el('button','Remove','sm');rm.type='button';
      rm.onclick=busyHandler(rm,async()=>{
        if(!await askYesNo({title:`Remove ${x.model} from Ollama on ${m.label}?`,text:'Anything set up to use it there stops working until it is downloaded again.',yes:'Remove model',danger:true}))return;
        await api('setup_model_job',{action:'remove',computer:m.id,model:x.model,confirm:true});
        notice('The computer removes it at its next check-in (about 10 minutes).');await setupDiscoveryLoad();
      });
      line.append(' ',rm);
    }
    out.push(line);
  }
  if(setupDiscoveryMay('setup_model_job')&&m.found&&!m.found.stale&&!(m.limits&&m.limits.paused)){
    const line=el('span');line.append(el('br'),el('small','Get a model: ','muted'));
    const name=el('input');name.className='sm';name.placeholder='llama3.2:3b';name.setAttribute('aria-label','Ollama model name');name.size=18;
    const go=el('button','Details','sm');go.type='button';go.title='The computer reads the model\'s size and license from the Ollama library; nothing is downloaded yet';
    go.onclick=busyHandler(go,async()=>{
      await api('setup_model_job',{action:'details',computer:m.id,model:name.value.trim()});
      notice('The computer reads the details at its next check-in (about 10 minutes). Press Look again then.');await setupDiscoveryLoad();
    });
    line.append(name,' ',go);out.push(line);
  }
  return out;
}
function setupDiscoveryHhmm(n){return n==null?'':String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')}
function setupDiscoveryLimits(m){
  const l=m.limits;if(!l||!m.found)return [];
  const bits=[l.paused?'paused':'',l.quiet_start!=null?'quiet '+setupDiscoveryHhmm(l.quiet_start)+' to '+setupDiscoveryHhmm(l.quiet_end):'',
    l.keep_alive_minutes?'unloads a model after '+l.keep_alive_minutes+' idle minutes':'',
    'downloads up to '+l.max_download_gb+' GB'].filter(Boolean);
  const line=el('span');line.append(el('br'),el('small','Local AI limits: '+bits.join(' · '),l.paused?'warn-text':'muted'));
  if(!setupDiscoveryMay('setup_limits_set'))return [line];
  const save=async(over)=>{
    await api('setup_limits_set',Object.assign({computer:m.id,paused:l.paused,quiet_start:setupDiscoveryHhmm(l.quiet_start),quiet_end:setupDiscoveryHhmm(l.quiet_end),
      keep_alive_minutes:l.keep_alive_minutes,max_download_gb:l.set?l.max_download_gb:0},over));
    await setupDiscoveryLoad();
  };
  const pause=el('button',l.paused?'Resume':'Pause','sm');pause.type='button';
  pause.title=l.paused?'Hand this computer tests and model jobs again':'Hand this computer no tests, no model jobs and no board work for its local models until you resume';
  pause.onclick=busyHandler(pause,()=>save({paused:!l.paused}));
  const edit=el('button','Limits','sm');edit.type='button';
  const form=el('span');form.hidden=true;
  const qs=el('input');qs.type='time';qs.value=setupDiscoveryHhmm(l.quiet_start);qs.setAttribute('aria-label','Quiet from');
  const qe=el('input');qe.type='time';qe.value=setupDiscoveryHhmm(l.quiet_end);qe.setAttribute('aria-label','Quiet until');
  const ka=el('input');ka.type='number';ka.min=0;ka.max=1440;ka.value=l.keep_alive_minutes||0;ka.setAttribute('aria-label','Unload after idle minutes (0: Ollama default)');
  const mx=el('input');mx.type='number';mx.min=0;mx.max=2000;mx.value=l.set?l.max_download_gb:0;mx.setAttribute('aria-label','Largest download in GB (0: 20 GB)');
  const ok=el('button','Save limits','sm');ok.type='button';
  ok.onclick=busyHandler(ok,()=>save({quiet_start:qs.value,quiet_end:qe.value,keep_alive_minutes:parseInt(ka.value||'0',10),max_download_gb:parseInt(mx.value||'0',10)}));
  form.append(el('br'),el('small','Quiet from ','muted'),qs,el('small',' until ','muted'),qe,el('small',' (the computer\'s own clock) · unload after idle minutes ','muted'),ka,
    el('small',' · largest download, GB ','muted'),mx,' ',ok);
  edit.onclick=()=>{form.hidden=!form.hidden};
  line.append(' ',pause,' ',edit,form);
  return [line];
}
// ---- 1.149.0: rules for where work goes (hubstore/route_rules.py, docs/setup-discovery.md "Rules for where work goes") ----
const SETUP_DISCOVERY_PREFER_ROLES=['simple','complex','review','documentation'];
let setupDiscoveryRulesScope='';
function setupDiscoveryCapText(caps,titles){
  const t=Object.fromEntries((titles||[]).map(x=>[x.id,x.title]));
  const bits=Object.entries(caps||{}).map(([k,n])=>((k.startsWith('spend_')||k==='reserve_usd')?fmtMoney(n,{min:0,max:4}):n)+' '+(t[k]||k).replace(' (USD)',''));
  return bits.length?bits.join(', '):'no caps';
}
async function setupDiscoveryRulesLoad(v){
  const box=$('setup-discovery-rules');if(!box)return;
  const scope=setupDiscoveryRulesScope;
  const r=await api('setup_route_rules',{project_id:scope}).catch(e=>({error:e.message}));
  if(!$('setup-discovery-rules')||scope!==setupDiscoveryRulesScope)return;
  box._unsaved=null;
  if(r.error){box.replaceChildren(el('p','Could not read the rules: '+r.error,'muted small-note'));return}
  const out=[el('p',"The board keeps these when it hands out work, and the preview above skips any route they bar. A project can only tighten the hub's rules; preferences only order the routes the rules allow. Days use UTC. Months follow the Usage and alerts time offset.",'small-note muted')];
  const pick=el('select',undefined,'sm');pick.setAttribute('aria-label','Rules for');
  const hubOpt=el('option','The hub (every project)');hubOpt.value='';pick.append(hubOpt);
  for(const p of (typeof projects!=='undefined'&&Array.isArray(projects)?projects:[])){const o=el('option',p.name||p.id);o.value=p.id;pick.append(o)}
  pick.value=scope;pick.onchange=()=>{setupDiscoveryRulesScope=pick.value;setupDiscoveryRulesLoad(v)};
  out.push(el('div',undefined,'row-actions'));out[out.length-1].append(el('small','Rules for ','muted'),pick);
  const e=r.effective;
  const comp=(e.computers||[]).map(id=>{const m=(v.machines||[]).find(x=>x.id===id);return m?m.label:id});
  const sum=el('p','','small-note');
  sum.append(el('strong',scope?'For this project: ':'For every project: '),
    el('span',`work ${e.data_text}; ${e.no_computer?'no computer is allowed':comp.length?'only on '+comp.join(', '):'on any computer'}; ${setupDiscoveryCapText(e.caps,r.caps)}.`));
  out.push(sum);
  for(const c of r.conflicts||[])out.push(el('p',c,'small-note warn-text'));
  const td=r.today||{};
  out.push(el('p',`Today so far${scope?' in this project':''}: ${td.requests||0} requests, ${td.tokens||0} tokens, ${td.minutes||0} minutes of work, ${fmtMoney(td.spend||0,{min:0,max:4})}`+(td.unpriced_tokens?` (${td.unpriced_tokens} tokens with no price)`:'')+'.','muted small-note'));
  for(const [label,u,caps] of [['Hub',scope?r.hub_today:td,r.hub?.caps],['Project',td,r.project_rules?.caps]]){
    const limit=caps?.spend_month;
    if(!limit||!u?.month)continue;
    const reserve=caps.reserve_usd||0,active=u.active_assignments||0,held=reserve*active;
    const left=Math.max(0,limit-u.month_spend-held);
    const reason=u.month_incomplete?'Usage records may have expired':u.month_unpriced?u.month_unpriced+' unpriced tokens':
      u.month_spend>=limit?'Limit reached':Number((u.month_spend+held+reserve).toFixed(10))>limit?'Insufficient funds for the next assignment':'';
    const status=reason?'New board work paused. '+reason:fmtMoney(left,{min:4,max:4})+' remaining';
    const detail=reserve?' $'+held.toFixed(4)+' held for '+active+' active.':'',apart=u.month_unpriced_apart?' Not in it: '+u.month_unpriced_apart+' tokens without a price of work that has a price limit. They stop no other work.':'';   // hub 1.257.0
    out.push(el('p',label+' ('+u.month+') $'+u.month_spend.toFixed(4)+' of $'+limit+' used.'+detail+' '+status+'.'+apart,reason?'small-note warn-text':'small-note'));
  }
  if(setupDiscoveryMay('setup_route_rules_set'))out.push(...setupDiscoveryRulesForm(v,r,scope,box));
  out.push(...setupDiscoveryDryRun(v,scope));
  box.replaceChildren(...out);
}
function setupDiscoveryRulesForm(v,r,scope,box){
  const mine=(scope?r.project_rules:r.hub)||{data:'',computers:[],roles:{},caps:{}};
  const open=el('button','Change the rules','sm');open.type='button';
  const form=el('div',undefined,'rows');form.hidden=true;
  open.onclick=()=>{form.hidden=!form.hidden};
  const data=el('select',undefined,'sm');data.setAttribute('aria-label','Where data may go');
  for(const [k,t] of [...(scope?[['','Same as the hub']]:[]),['anywhere','Anywhere, cloud services included'],['no_cloud','Never to a cloud service']]){const o=el('option',t);o.value=k;data.append(o)}
  data.value=mine.data||(scope?'':'anywhere');
  const dl=el('p','','small-note');dl.append(el('strong','Where data may go: '),data);form.append(dl);
  const cl=el('p','','small-note');cl.append(el('strong','Computers work may run on '),el('small','(none ticked: any)','muted'),el('br'));
  const ticks=[];
  for(const m of v.machines||[]){
    const lab=el('label','','sm');const cb=el('input');cb.type='checkbox';cb.value=m.id;cb.checked=(mine.computers||[]).includes(m.id);
    ticks.push(cb);lab.append(cb,' '+m.label+' ');cl.append(lab);
  }
  if(!(v.machines||[]).length)cl.append(el('small','No computer reports to this hub yet.','muted'));
  form.append(cl);
  const caps={};const capLine=el('p','','small-note');capLine.append(el('strong','Dispatch limits '),el('small','(0: no cap) ','muted'));
  for(const c of r.caps||[]){
    const n=el('input');n.type='number';n.min=0;n.step=(c.id.startsWith('spend_')||c.id==='reserve_usd')?'any':'1';n.value=(mine.caps||{})[c.id]||0;n.setAttribute('aria-label',c.title);n.style.width='7em';
    caps[c.id]=n;capLine.append(el('small',' '+c.title+' ','muted'),n);
  }
  form.append(capLine,el('p','Set a monthly limit to reserve a fixed USD estimate for each active assignment. The board checks available funds before new work, reviews and retries. Holds end when assignments finish. In-flight work and late reports can push spending over the limit. Unpriced tokens pause work until priced or outside the period.','muted small-note'));
  const roleIn={};
  for(const role of r.roles||[]){
    const line=el('p','','small-note');line.append(el('strong',role.title+': '));
    const cap=el('input');cap.type='number';cap.min=0;cap.style.width='6em';cap.setAttribute('aria-label',role.title+' requests a day');
    cap.value=(((mine.roles||{})[role.id]||{}).caps||{}).requests_day||0;
    line.append(el('small','requests a day ','muted'),cap);
    let pref=null;
    if(SETUP_DISCOVERY_PREFER_ROLES.includes(role.id)){
      const vr=(v.roles||[]).find(x=>x.id===role.id)||{};
      const routes=[vr.winner,...(vr.fallbacks||[]),...(vr.skipped||[])].filter(Boolean);
      pref=el('select',undefined,'sm');pref.multiple=true;pref.size=Math.min(4,Math.max(2,routes.length));pref.setAttribute('aria-label',role.title+': preferred routes, in order picked');
      const chosen=((mine.roles||{})[role.id]||{}).prefer||[];
      const ids=[...chosen,...routes.map(x=>x.id).filter(id=>id&&!chosen.includes(id))];
      for(const id of ids){const rt=routes.find(x=>x.id===id);const o=el('option',rt?rt.label:id);o.value=id;o.selected=chosen.includes(id);pref.append(o)}
      line.append(el('small',' · preferred routes ','muted'),pref);
    }else line.append(el('small'," · follows the board's leader order",'muted'));
    roleIn[role.id]={cap,pref};form.append(line);
  }
  const now=()=>JSON.stringify([data.value,ticks.map(t=>t.checked),Object.values(caps).map(n=>n.value),Object.values(roleIn).map(x=>[x.cap.value,x.pref?[...x.pref.options].map(o=>o.selected):0])]),was=now();
  box._unsaved=()=>now()!==was;
  const save=el('button','Save the rules','sm');save.type='button';
  save.onclick=busyHandler(save,async()=>{
    const roles={};
    for(const [id,x] of Object.entries(roleIn)){
      const prefer=x.pref?[...x.pref.options].filter(o=>o.selected).map(o=>o.value):[];
      const rq=parseInt(x.cap.value||'0',10)||0;
      if(prefer.length||rq)roles[id]={prefer,caps:rq?{requests_day:rq}:{}};
    }
    const cs={};for(const [k,n] of Object.entries(caps)){if(!n.checkValidity())throw Error('Check the limit for '+n.getAttribute('aria-label'));const f=Number(n.value||0);if(f)cs[k]=f}
    await api('setup_route_rules_set',{project_id:scope,data:data.value,computers:ticks.filter(t=>t.checked).map(t=>t.value),roles,caps:cs});
    notice('Saved. The board keeps the rules from its next look.');
    box._unsaved=null;await setupDiscoveryLoad();
  });
  const reset=el('button',scope?"Remove this project's rules":"Remove the hub's rules",'sm');reset.type='button';
  reset.onclick=busyHandler(reset,async()=>{
    if(!await askYesNo(scope?{title:"Remove this project's rules?",text:"The hub's rules still hold.",yes:'Remove rules',danger:true}:{title:"Remove the hub's rules?",text:'Projects keep their own.',yes:'Remove rules',danger:true}))return;
    await api('setup_route_rules_set',{project_id:scope,reset:true});box._unsaved=null;await setupDiscoveryLoad();
  });
  const acts=el('div',undefined,'row-actions');acts.append(save,' ',reset);form.append(acts);
  const bar=el('div',undefined,'row-actions');bar.append(open);
  return [bar,form];
}
function setupDiscoveryDryRun(v,scope){
  const bar=el('div',undefined,'row-actions'),out=el('div',undefined,'rows');
  const role=el('select',undefined,'sm');role.setAttribute('aria-label','Kind of work');
  for(const x of v.roles||[])if(x.id!=='summaries'){const o=el('option',x.title);o.value=x.id;role.append(o)}
  role.value='simple';
  const go=el('button','Dry run','sm');go.type='button';go.title='Where this kind of work would go now under the rules. Sends nothing.';
  go.onclick=busyHandler(go,async()=>{
    const d=await api('setup_route_dry_run',{project_id:scope,role:role.value}).catch(e=>({error:e.message}));
    if(d.error){out.replaceChildren(el('p','Could not run it: '+d.error,'muted small-note'));return}
    const rows=[el('p',d.winner?`${d.title} would go to ${d.winner.label} (${SETUP_DISCOVERY_DEST[d.winner.destination]||d.winner.destination}).`:`${d.title}: no route the rules allow can take it now, so the work would wait.`,d.winner?'small-note':'small-note warn-text')];
    if(d.fallback_order.length)rows.push(el('p','Then, in order: '+d.fallback_order.join(', ')+'.','small-note muted'));
    for(const r of d.routes){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('strong',(r.wins?'Goes to: ':r.skipped?'Skipped: ':'Then: ')+r.label));
      for(const l of r.layers)info.append(el('small',` · ${l.layer}: ${l.ok?'yes':'no'}${!l.ok&&l.why?' ('+l.why+')':''}`,l.ok?'muted':'warn-text'));
      row.append(info);rows.push(row);
    }
    if(d.last_success)rows.push(el('p',`Last finished here: ${d.last_success.task}${d.last_success.computer?' on '+d.last_success.computer:''}${d.last_success.model?' with '+d.last_success.model:''}.`,'muted small-note'));
    if(d.recommendation){   // hub 1.155.0: from comparable past work, a preview only
      const rec=d.recommendation;rows.push(el('p','From comparable past work'+(rec.scope==='hub'?' (every project)':'')+': '+rec.why+'.','small-note'));
      for(const x of rec.routes.slice(0,5))rows.push(el('small',`${x.label}: ${x.tasks} task${x.tasks===1?'':'s'}`+(x.reliability!=null?`, ${Math.round(x.reliability*100)}% first pass`:'')+
        (x.run_median_s!=null?`, median ${Math.round(x.run_median_s/6)/10} min`:'')+(x.cost!=null?`, ${fmtMoney(x.cost,{min:0,max:4})} reported`:'')+(x.low_sample?' (few samples)':''),'muted'),el('br'));
      rows.push(el('p',rec.preview_only,'muted small-note'));
    }
    rows.push(el('p',d.sends_nothing,'muted small-note'));
    out.replaceChildren(...rows);
  });
  bar.append(el('small','Dry run for ','muted'),role,' ',go);
  return [bar,out];
}
