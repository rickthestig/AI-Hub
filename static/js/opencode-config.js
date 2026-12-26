/* OpenCode for board workers (hub 1.131.0, hubstore/opencode_setup.py, docs/opencode-config.md). Settings, Infrastructure:
   - The OpenCode config the hub's OpenCode workers use (MCP servers, instructions, agents, formatters and the like), for all board work or
     for one project: typed or pasted, opened from a file, or built by the AI setup on a free model OpenCode offers. Each save is a
     numbered version; any version can be put back in use.
   - Key files the config reads as {file:/run/aihub-keys/NAME}: kept in versions, sealed on the hub and never shown again; a worker gets
     them only for board work its computer holds.
   - Hub 1.136.0: every version is tested before it is used (hubstore/opencode_config_test.py): a failing one stays a draft with its
     reasons and the version in use stays; a new key file version is tried with the configs that read it. Also the Docker worker updates
     panel (hubstore/worker_deploy.py): whether worker computers update their client, stack files and worker image by themselves.
   Owners only. What a config or an AI answer says is shown only as text. Every top-level name starts with openCode or OPENCODE_. */
const OPENCODE_STATE={project:'',data:null,polling:''};
function openCodeButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function openCodeWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function openCodeArgs(extra){return {...(OPENCODE_STATE.project?{project_id:OPENCODE_STATE.project}:{}),...(extra||{})}}
function openCodeCheckView(k,box){
  box.replaceChildren();
  if(!k)return;
  if(k.problems&&k.problems.length){for(const p of k.problems)box.append(el('p',p,'error small-note'));return}
  const kept=new Set(((OPENCODE_STATE.data||{}).keys||[]).map(x=>x.name));
  box.append(el('p','Looks right: the workers get this config.','small-note'));
  if(k.keys&&k.keys.length){
    const p=el('p','','small-note');p.append(el('span','Key files it reads: '));
    for(const n of k.keys)p.append(pill(n+(kept.has(n)?'':' (not added yet)'),kept.has(n)?'info':'warn'),el('span',' '));
    box.append(p);
  }
  for(const w of k.warnings||[])box.append(el('p',w,'muted small-note'));
}
function openCodeTestView(t,box){
  box.replaceChildren();
  if(!t)return;
  box.append(el('p',t.ok?'Passed the test: a worker can use this config.':'Failed the test, so workers do not get it:',t.ok?'small-note':'error small-note'));
  for(const p of t.problems||[])box.append(el('p',p,'error small-note'));
  for(const c of t.checks||[])box.append(el('p',`MCP server ${c.server} (${c.host}): ${c.ok?'answered':'did not take the request'}${c.status?' ('+c.status+')':''}`,'muted small-note'));
  for(const w of t.warnings||[])box.append(el('p',w,'muted small-note'));
}
function openCodeTestPill(t){return t?pill(t.ok?'test passed':'test failed',t.ok?'success':'danger'):pill('not tested','neutral')}
function openCodeVersionRow(v,active){
  const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
  i.append(el('strong','Version '+v.version+' '),el('small',[openCodeWhen(v.created),{typed:'typed',upload:'from a file',ai:'AI setup'}[v.source]||v.source,v.state==='draft'?'draft':''].filter(Boolean).join(' · ')));
  if(v.version===active)i.append(el('span',' '),pill('in use','success'));
  i.append(el('span',' '),openCodeTestPill(v.test));
  if(v.test&&!v.test.ok&&v.test.problems&&v.test.problems.length)i.append(el('p',v.test.problems[0],'error small-note'));
  if(v.note)i.append(el('p',v.note,'small-note'));
  const a=el('div',undefined,'row-actions');
  a.append(openCodeButton('View','',async()=>{
    const g=await api('opencode_config_read',openCodeArgs({version:v.version}));
    $('opencode-text').value=g.text;openCodeCheckView(g.check,$('opencode-check'));openCodeTestView(g.test,$('opencode-test'));$('opencode-text').scrollIntoView({block:'nearest'});
  }),openCodeButton('Test','',async()=>{
    const t=await api('opencode_config_test',openCodeArgs({version:v.version}));
    OPENCODE_STATE.data=await api('opencode_config_get',openCodeArgs());openCodeFill();openCodeTestView(t,$('opencode-test'));
    notice(t.ok?`Version ${v.version} passed its test.`:`Version ${v.version} failed its test.`,!t.ok);
  }));
  if(v.version!==active)a.append(openCodeButton(v.state==='draft'?'Use this draft':'Use this version','',async()=>{
    OPENCODE_STATE.data=await api('opencode_config_use',openCodeArgs({version:v.version}));notice(`Version ${v.version} is in use.`);openCodeFill();
  }));
  r.append(i,a);return r;
}
function openCodeKeyRow(k){
  const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
  i.append(el('strong',k.name+' '),el('small',`version ${k.in_use} in use`+(k.pinned?' (pinned)':' (the newest)')+` · ${k.versions.length} ${k.versions.length===1?'version':'versions'} kept`));
  i.append(el('p',k.last_used?`Last given to a worker ${openCodeWhen(k.last_used.at)} (version ${k.last_used.version})`:'Not given to a worker yet','muted small-note'));
  if(k.held_until)i.append(el('p',`A board task holds this sign-in now (one at a time, until ${openCodeWhen(k.held_until)} at the latest)`,'muted small-note'));   // hub 1.137.0
  if(k.ended)i.append(el('p',`Ended: sign in again. Version ${k.ended.version} was turned away on ${openCodeWhen(k.ended.at)}, so workers do not get it. `+(k.name==='CODEX_AUTH_JSON'?'Use the button under Codex sign-in for the workers.':'Run claude setup-token and add the token it prints as a new version.'),'error small-note'));   // hub 1.323.0
  for(const v of k.versions)if(v.note)i.append(el('p',`Version ${v.version}: ${v.note}`,'muted small-note'));
  for(const v of k.versions)if(v.test&&v.test.ok===false)i.append(el('p',`Version ${v.version} failed its test, so workers do not get it: ${(v.test.problems||[])[0]||'an MCP server turned it away'}`,'error small-note'));
  const pick=el('select');pick.append(new Option('Always the newest','0'));
  for(const v of k.versions)pick.append(new Option(`Version ${v.version} (${openCodeWhen(v.created)}, ${v.size} bytes)`,String(v.version)));
  pick.value=String(k.pinned||0);
  pick.onchange=run(async()=>{const d=await api('opencode_key_use',{name:k.name,version:Number(pick.value)});OPENCODE_STATE.data.keys=d.keys;notice(`${k.name}: ${pick.value==='0'?'the newest version':'version '+pick.value} from now on.`);openCodeKeys()});
  const a=el('div',undefined,'row-actions');
  a.append(pick,openCodeButton('New version','',async()=>{$('opencode-key-name').value=k.name;$('opencode-key-value').focus()}),
    openCodeButton('Remove','danger',async()=>{
      const v=Number(pick.value);
      if(!await askYesNo(v?{title:`Remove version ${v} of ${k.name}?`,text:'Workers then get the newest version left.',yes:'Remove version',danger:true}:{title:`Remove ${k.name} and every version of it?`,text:'Configs that read it get an empty file.',yes:'Remove every version',danger:true}))return;
      const d=await api('opencode_key_remove',{name:k.name,version:v});OPENCODE_STATE.data.keys=d.keys;notice(`Removed ${d.removed} ${d.removed===1?'version':'versions'} of ${k.name}.`);openCodeKeys();
    }));
  r.append(i,a);return r;
}
function openCodeKeys(){
  const list=$('opencode-keys');if(!list)return;
  const keys=(OPENCODE_STATE.data||{}).keys||[];
  list.replaceChildren(...keys.map(openCodeKeyRow));
  if(!keys.length)list.append(el('p','No key files yet.','muted small-note'));
}
function openCodeSetupView(s){
  const box=$('opencode-setup-result');box.replaceChildren();
  if(!s)return;
  if(s.status==='waiting'){box.append(el('p',`Waiting for the computer${s.progress?': '+s.progress:''}. You can leave this page; the draft is kept.`,'muted small-note'));return}
  if(s.status==='failed'){box.append(el('p',s.error||'The setup did not finish.','error small-note'));return}
  box.append(el('p',`Saved as draft version ${s.version}. Look it over, then put it in use.`,'small-note'));
  const pre=el('pre',s.text||'');pre.className='code-block';box.append(pre);
  const c=el('div');openCodeCheckView(s.check,c);box.append(c);
  const tb=el('div');openCodeTestView(s.test,tb);box.append(tb);
  box.append(openCodeButton('Use this draft','primary',async()=>{
    OPENCODE_STATE.data=await api('opencode_config_use',openCodeArgs({version:s.version}));notice(`Version ${s.version} is in use.`);openCodeFill();box.replaceChildren();
  }));
}
async function openCodePoll(id){
  OPENCODE_STATE.polling=id;
  for(let n=0;n<180&&OPENCODE_STATE.polling===id;n++){
    const s=await api('opencode_setup_get',{id}).catch(e=>({status:'failed',error:e.message}));
    openCodeSetupView(s);
    if(s.status!=='waiting'){OPENCODE_STATE.polling='';if(s.status==='ready')await openCodeLoad();openCodeSetupView(s);return}
    await new Promise(r=>setTimeout(r,5000));
  }
}
function openCodeFill(){
  const d=OPENCODE_STATE.data;if(!d)return;
  $('opencode-text').value=d.text||'';openCodeCheckView(d.check,$('opencode-check'));
  $('opencode-active').textContent=d.active?`Version ${d.active} is in use${OPENCODE_STATE.project?' for this project':' for all board work'}.`:(OPENCODE_STATE.project?'This project uses the hub\'s config.':'No config is in use: workers run OpenCode with the hub\'s settings only.');
  const vl=$('opencode-versions');vl.replaceChildren(...d.versions.map(v=>openCodeVersionRow(v,d.active)));
  if(!d.versions.length)vl.append(el('p','No versions saved yet.','muted small-note'));
  const comp=$('opencode-setup-computer');comp.replaceChildren(new Option('Any of my computers with OpenCode',''));
  for(const c of d.computers)comp.append(new Option(c.label+(c.free_model?'':' (no free model reported)'),c.id));
  openCodeSetupModels();
  $('opencode-setup-none').hidden=d.computers.length>0;
  openCodeKeys();
  const last=(d.runs||[])[0];
  if(last&&last.status==='waiting'&&OPENCODE_STATE.polling!==last.id)openCodePoll(last.id);
}
/* Hub 1.216.0: the model the AI setup runs on: a free one the chosen computer reports for OpenCode, or one of its models you pick. */
function openCodeSetupModels(){
  const pick=$('opencode-setup-model'),comp=$('opencode-setup-computer');if(!pick||!comp)return;
  const list=(OPENCODE_STATE.data||{}).computers||[],c=list.find(x=>x.id===comp.value)||(comp.value?null:list.find(x=>x.free_model)||list[0]);
  const was=pick.value;
  pick.replaceChildren(new Option(c&&c.setup_model?'A free model it reports ('+c.setup_model+')':'Pick a model (it reports no free one)',''));
  if(comp.value&&c)for(const m of c.models||[])pick.append(new Option(m,m));
  pick.value=[...pick.options].some(o=>o.value===was)?was:'';
}
/* ---- Settings, Infrastructure, OpenCode for board workers ---- */
function openCodeBuild(){
  if($('settings-opencode')||!$('settings-pane-infrastructure'))return null;
  const p=settingsPanel('infrastructure','settings-opencode','OpenCode for board workers','The OpenCode config the hub\'s OpenCode workers use: MCP servers for the services you use, instructions, agents and formatters. Type it, open a file, or have AI set it up on a free model OpenCode offers. Keys go in key files, which are kept sealed and given to a worker only for the board work its computer holds. The hub\'s own tools never go into a worker.');
  const body=el('div');body.id='opencode-body';p.append(body);
  return p;
}
async function openCodeLoad(){
  if(!openCodeBuild()&&!$('settings-opencode'))return;
  const p=$('settings-opencode'),body=$('opencode-body');
  if(typeof portalMay==='function'&&!portalMay('opencode_config_get')){p.hidden=true;return}
  p.hidden=false;
  if(!$('opencode-text')){
    const scope=el('select');scope.id='opencode-scope';
    scope.onchange=run(async()=>{OPENCODE_STATE.project=scope.value;await openCodeLoad()});
    const active=el('p','','small-note');active.id='opencode-active';
    const text=el('textarea');text.id='opencode-text';text.rows=12;text.spellcheck=false;
    text.placeholder='{\n  "mcp": {\n    "github": {"type": "remote", "url": "https://api.githubcopilot.com/mcp/",\n      "headers": {"Authorization": "Bearer {file:/run/aihub-keys/GITHUB_TOKEN}"}}\n  }\n}';
    const file=el('input');file.type='file';file.accept='.json,.jsonc,application/json';
    file.onchange=run(async()=>{const f=file.files[0];if(!f)return;if(f.size>64*1024)throw new Error('An OpenCode config is at most 64 KB.');text.value=await f.text();OPENCODE_STATE.from='upload'});
    const note=el('input');note.type='text';note.maxLength=200;note.placeholder='Note (kept with the version)';note.id='opencode-note';
    const check=el('div');check.id='opencode-check';
    const acts=el('div',undefined,'row-actions');
    const testBox=el('div');testBox.id='opencode-test';
    acts.append(file,note,openCodeButton('Check','',async()=>openCodeCheckView(await api('opencode_config_check',{text:text.value}),check)),
      openCodeButton('Test','',async()=>openCodeTestView(await api('opencode_config_test',openCodeArgs({text:text.value})),testBox)),
      openCodeButton('Save and use','primary',async()=>{
        OPENCODE_STATE.data=await api('opencode_config_save',openCodeArgs({text:text.value,note:note.value,use:true}));
        const d=OPENCODE_STATE.data;note.value='';openCodeFill();openCodeTestView(d.test,$('opencode-test'));
        notice(d.used?`Saved as version ${d.saved}; it passed its test and is in use.`:`Saved as draft version ${d.saved}: it failed its test, so ${d.active?'version '+d.active+' stays in use':'no config is in use'}.`,!d.used);
      }),openCodeButton('Save as a draft','',async()=>{
        OPENCODE_STATE.data=await api('opencode_config_save',openCodeArgs({text:text.value,note:note.value,use:false}));
        const d=OPENCODE_STATE.data;note.value='';openCodeFill();openCodeTestView(d.test,$('opencode-test'));
        notice(`Saved as draft version ${d.saved}${d.test?(d.test.ok?' (it passed its test)':' (it failed its test)'):''}.`);
      }),openCodeButton('Use no config','ghost',async()=>{
        if(!await askYesNo(OPENCODE_STATE.project?{title:'Stop using a config of this project\'s own?',text:'Its tasks then use the hub\'s config.',yes:'Use no config'}:{title:'Stop using a config?',text:'Workers then run OpenCode with the hub\'s settings only. Every version stays kept.',yes:'Use no config'}))return;
        OPENCODE_STATE.data=await api('opencode_config_use',openCodeArgs({version:0}));openCodeFill();
      }));
    const services=el('textarea');services.id='opencode-services';services.rows=3;services.maxLength=2000;
    services.placeholder='The services you use, in your own words: "GitHub for code, Sentry for errors, Linear for issues and Postgres"';
    const comp=el('select');comp.id='opencode-setup-computer';comp.setAttribute('aria-label','Computer that writes the config');
    const model=el('select');model.id='opencode-setup-model';comp.onchange=openCodeSetupModels;   // hub 1.216.0
    const modelField=el('label','Model the setup runs on');modelField.append(model);
    const none=el('p','None of the hub account\'s computers reports OpenCode yet. Install it there and update the AI Hub client (aihub.py update).','muted small-note');none.id='opencode-setup-none';
    const setup=el('div',undefined,'row-actions');
    setup.append(comp,openCodeButton('Set it up with AI','primary',async()=>{
      const s=await api('opencode_setup_start',openCodeArgs({services:services.value,computer:comp.value,...(model.value?{model:model.value}:{})}));
      notice(`Sent to ${s.computer}${s.model?' on '+s.model:''}.`+(s.warning?' '+s.warning:''));
      openCodePoll(s.id);
    }));
    const setupResult=el('div');setupResult.id='opencode-setup-result';
    const versions=el('div',undefined,'rows');versions.id='opencode-versions';
    const kname=el('input');kname.id='opencode-key-name';kname.placeholder='NAME, like GITHUB_TOKEN';kname.maxLength=64;kname.autocomplete='off';
    const kval=el('textarea');kval.id='opencode-key-value';kval.rows=2;kval.placeholder='The key, token or file text (kept sealed, never shown again)';kval.spellcheck=false;kval.autocomplete='off';
    const kfile=el('input');kfile.type='file';
    kfile.onchange=run(async()=>{const f=kfile.files[0];if(!f)return;if(f.size>64*1024)throw new Error('A key file is at most 64 KB.');kval.value=await f.text();kfile.value='';if(!kname.value)kname.value=f.name.toUpperCase().replace(/[^A-Z0-9_]/g,'_').replace(/^[^A-Z]+/,'').slice(0,64)});
    const knote=el('input');knote.type='text';knote.maxLength=200;knote.placeholder='Note (like where it came from or when it expires)';
    const kacts=el('div',undefined,'row-actions');
    kacts.append(kfile,knote,openCodeButton('Add the key file','primary',async()=>{
      const out=await api('opencode_key_put',{name:kname.value.trim(),value:kval.value,note:knote.value});
      kval.value='';knote.value='';OPENCODE_STATE.data.keys=out.keys;openCodeKeys();
      const t=out.test||{};
      notice(t.ok===false?`${out.name} version ${out.version} added, but it failed its test, so workers keep the version that works. ${(t.problems||[])[0]||''}`
        :t.ok?`${out.name} version ${out.version} added and tried with ${t.tried} ${t.tried===1?'config':'configs'} in use: it works.`
        :`${out.name} version ${out.version} added. No config in use reads it yet, so it was not tried.`,t.ok===false);
    }));
    const keys=el('div',undefined,'rows');keys.id='opencode-keys';
    const planLogin=el('div');planLogin.id='opencode-plan-login';
    body.replaceChildren(settingsField('Config for ',scope),active,
      el('h4','The config'),text,acts,check,testBox,
      el('p','Test sends each remote MCP server a start request from the hub with the key files it names (never shown), and checks the fields, models and the project\'s internet allow list. A config that fails stays a draft.','muted small-note'),
      el('h4','Set it up with AI'),el('p','Name the services you use. One of your computers with OpenCode writes the config on a free model it reports for OpenCode (or the model you pick, at that model\'s cost) and it comes back here as a draft. It gets no keys: it names the key files to add.','muted small-note'),services,none,modelField,setup,setupResult,
      el('h4','Versions'),versions,
      el('h4','Key files'),el('p','A config reads one as {file:/run/aihub-keys/NAME}. Adding one again makes a new version; pick a version to pin it.','muted small-note'),
      el('p','Codex and Claude Code on your own plan: CODEX_AUTH_JSON is the ChatGPT sign-in Codex uses (best made with the button below, so the workers have a sign-in of their own; Codex renews it and the renewed one comes back here as a new version), CLAUDE_CODE_OAUTH_TOKEN is the token claude setup-token prints. OPENAI_API_KEY and ANTHROPIC_API_KEY are used only when the plan\'s file is not here.','muted small-note'),kname,kval,kacts,keys,
      el('h4','Codex sign-in for the workers'),
      el('p','One of your Docker worker computers signs Codex in with a device code: open the link it shows on any device, sign in to ChatGPT and type the code. The sign-in is the workers\' own, so signing in or out of Codex on your other computers no longer breaks it. Allow device code login in ChatGPT first (Settings, Security).','muted small-note'),
      planLogin);
  }
  const scope=$('opencode-scope'),keep=OPENCODE_STATE.project;
  const list=projects.length?projects:await api('list_projects').catch(()=>[]);
  scope.replaceChildren(new Option('All board work',''),...list.map(x=>new Option('Project: '+(x.name||x.id),x.id)));scope.value=keep;
  OPENCODE_STATE.data=await api('opencode_config_get',openCodeArgs());
  openCodeFill();
  await openCodeLoginLoad().catch(e=>notice(e.message,true));
  await openCodeWorkerUpdates().catch(e=>notice(e.message,true));
}
/* ---- Codex sign-in of the workers' own, by device code (hub 1.140.0, hubstore/plan_signins.py, docs/plan-signins.md) ---- */
async function openCodeLoginLoad(){
  if(!$('opencode-plan-login'))return;
  if(typeof portalMay==='function'&&!portalMay('plan_signin_login_get')){$('opencode-plan-login').hidden=true;return}
  const d=await api('plan_signin_login_get',{});openCodeLoginView(d);
  const l=d.login;if(l&&(l.state==='queued'||l.state==='waiting')&&OPENCODE_STATE.loginPolling!==l.id)openCodeLoginPoll(l.id);
}
function openCodeLoginView(d){
  const box=$('opencode-plan-login');if(!box)return;box.replaceChildren();
  const comps=(d&&d.computers)||[],l=d&&d.login,open=l&&(l.state==='queued'||l.state==='waiting'),over=d&&d.ended;
  if(over&&!open)box.append(el('p',`Ended: sign in again. ChatGPT turned the sign-in away on ${openCodeWhen(over.at)}, and workers use the other models until then.`,'error small-note'));   // hub 1.323.0
  if(l&&!(over&&l.state==='done')){
    const p=el('p','','small-note'),where=l.computer||'the computer';
    if(l.state==='queued')p.append(el('span',`Waiting for ${where} to start Codex. It picks the request up within a minute when its AI Hub receiver runs.`));
    else if(l.state==='waiting'){
      const a=document.createElement('a');a.href=l.url;a.textContent=l.url;a.target='_blank';a.rel='noopener noreferrer';
      const code=el('strong',l.code);code.id='opencode-plan-login-code';
      p.append(el('span','Open '),a,el('span',' on any device, sign in to ChatGPT and enter this code: '),code,el('span',' (it lasts 15 minutes).'));
    }
    else if(l.state==='done')p.append(el('span',`Signed in on ${where}. Workers use CODEX_AUTH_JSON version ${l.version} from now on.`));
    else p.append(el('span',(l.state==='failed'?'The sign-in did not finish: ':l.state==='expired'?'':'Stopped: ')+(l.message||l.state)));
    if(l.state==='failed')p.className='error small-note';
    box.append(p);
  }
  if(open){box.append(openCodeButton('Stop the sign-in','',async()=>{await api('plan_signin_login_cancel',{id:l.id});OPENCODE_STATE.loginPolling='';await openCodeLoginLoad()}));return}
  if(!comps.length){box.append(el('p','None of the hub account\'s computers reports a Docker worker yet (aihub.py docker-host --setup on that computer).','muted small-note'));return}
  const pick=el('select');pick.id='opencode-plan-login-computer';
  for(const c of comps)pick.append(new Option(c.label,c.id));
  const acts=el('div',undefined,'row-actions');
  acts.append(pick,openCodeButton('Sign in Codex with a device code','primary',async()=>{
    const s=await api('plan_signin_login_start',{engine:'codex',computer:pick.value});
    notice(`Asked ${s.computer} to start the Codex sign-in. The link and code show here in a moment.`);
    openCodeLoginView({login:s,computers:comps});openCodeLoginPoll(s.id);
  }));
  box.append(acts);
}
async function openCodeLoginPoll(id){
  OPENCODE_STATE.loginPolling=id;
  for(let n=0;n<300&&OPENCODE_STATE.loginPolling===id&&$('opencode-plan-login');n++){
    await new Promise(r=>setTimeout(r,4000));
    if(OPENCODE_STATE.loginPolling!==id)return;
    const d=await api('plan_signin_login_get',{id}).catch(()=>null);if(!d)continue;
    openCodeLoginView(d);
    if(!d.login||(d.login.state!=='queued'&&d.login.state!=='waiting')){
      OPENCODE_STATE.loginPolling='';
      if(d.login&&d.login.state==='done'){const k=await api('opencode_config_get',openCodeArgs()).catch(()=>null);if(k){OPENCODE_STATE.data=k;openCodeKeys()}}
      return;
    }
  }
}
/* ---- Settings, Infrastructure, Docker worker updates (hub 1.136.0, hubstore/worker_deploy.py, docs/worker-updates.md) ---- */
async function openCodeWorkerUpdates(){
  if(!$('settings-pane-infrastructure'))return;
  let p=$('settings-worker-updates');
  if(!p){
    p=settingsPanel('infrastructure','settings-worker-updates','Docker worker updates','Computers that run Docker workers update their AI Hub client, their OpenCode stack folder and the worker image by themselves when the hub has a newer one. Nothing is changed while a worker runs there, changes made in the stack folder are kept, and a new worker image is used only after it passes its check.');
    const on=el('input');on.type='checkbox';on.id='worker-updates-on';
    on.onchange=run(async()=>{const d=await api('worker_updates_set',{on:on.checked});openCodeWorkerFill(d);notice(on.checked?'Docker worker computers update by themselves.':'Docker worker computers no longer update by themselves.')});
    const l=el('label','',' ');l.append(on,el('span',' Let Docker worker computers update by themselves'));
    const head=el('p','','small-note');head.id='worker-updates-head';
    const list=el('div',undefined,'rows');list.id='worker-updates-list';
    p.append(l,head,list,el('p','On a computer: aihub.py worker-stack status shows the last update, and aihub.py worker-stack update runs one now. agent.json "tasks": {"stack_updates": false} turns it off for one computer.','muted small-note'));
  }
  if(typeof portalMay==='function'&&!portalMay('worker_updates_get')){p.hidden=true;return}
  p.hidden=false;
  openCodeWorkerFill(await api('worker_updates_get'));
}
function openCodeWorkerFill(d){
  $('worker-updates-on').checked=!!d.on;
  $('worker-updates-head').textContent=`This hub carries client ${d.client||'?'} and stack version ${d.version||'?'}.`;
  const list=$('worker-updates-list');list.replaceChildren();
  for(const w of d.workers||[]){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong',w.label+' '),el('small',`client ${w.client||'unknown'} · reported ${w.age<120?'just now':Math.round(w.age/60)+' min ago'}`));
    i.append(el('span',' '),pill(w.client_current?'client current':(w.update_queued?'update queued':'client older'),w.client_current?'success':'warn'));
    const s=w.stack||{};
    if(s.state){
      i.append(el('span',' '),pill(w.stack_current?'stack current':'stack '+s.state,w.stack_current&&s.state!=='failed'?'success':(s.state==='failed'?'danger':'warn')));
      if(s.image)i.append(el('span',' '),pill('image '+s.image,s.image==='failed'?'danger':'info'));
      if(s.note)i.append(el('p',s.note,'muted small-note'));
    }else i.append(el('p','No stack update reported yet (needs client aihub-1.66.0).','muted small-note'));
    r.append(i);list.append(r);
  }
  if(!(d.workers||[]).length)list.append(el('p','No computer reports Docker workers yet.','muted small-note'));
}
