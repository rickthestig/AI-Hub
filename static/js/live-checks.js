/* Checks before going live (hub 1.95.0, hubstore/live_checks.py, docs/live-checks.md): the project Settings tab's panel, and the hub-wide panel
   on Settings, Projects. A project's checks run on every saved revision; a home computer's deploy waits until they pass, and a failed check
   holds it for a yes in Settings, Approvals ("send it anyway"). Checks the hub runs itself read the revision's files; a check on a computer runs a
   command its owner set up there (aihub.py checks add NAME "COMMAND"), on a fresh copy of that revision. A key's save can be turned away at once
   by a check set to refuse; the portal's own saves never are. Who may change them: the hub's own account, its co-owners and security admins;
   an auditor reads them. Every top-level name here starts with liveChecks or LIVE_CHECKS. */
const LIVE_CHECKS_KINDS={files_present:'Files must be there',files_absent:'Files must not be there',size_limit:'Size limits',text_absent:'Text must not appear',
  text_present:'Text must appear',syntax:'Files parse',no_secrets:'No keys or passwords',deps_clean:'No known security issues in its dependencies',computer:'A command on a computer',new_packages:'New packages'};
const LIVE_CHECKS_STATES={passed:'passed',failed:'failed',running:'running',waiting:'waiting',skipped:'replaced by a newer revision',replaced:'replaced by a newer revision',none:'no checks',queued:'waiting'};
const LIVE_CHECKS_FORMATS={json:'JSON',python:'Python',toml:'TOML',yaml:'YAML'};
function liveChecksPats(v){return String(v||'').split(/[\n,]/).map(x=>x.trim()).filter(Boolean)}
function liveChecksDescribe(ch,computers){
  const pats=(ch.patterns||[]).join(', ');
  switch(ch.kind){
    case 'files_present':return 'Must be there: '+pats;
    case 'files_absent':return 'Must not be there: '+pats;
    case 'size_limit':return [ch.max_file_kb&&`files up to ${ch.max_file_kb} KB`,ch.max_total_mb&&`${ch.max_total_mb} MB in all`,ch.max_files&&`at most ${ch.max_files} files`].filter(Boolean).join(', ')+(pats?' ('+pats+')':'');
    case 'text_absent':case 'text_present':return `"${ch.text}"`+(ch.case?' (exact case)':'')+(pats?' in '+pats:' in any file');
    case 'syntax':return (ch.formats||[]).map(f=>LIVE_CHECKS_FORMATS[f]||f).join(', ')+(pats?' in '+pats:'');
    case 'no_secrets':return pats?'In '+pats:'In every file';
    case 'deps_clean':return `Nothing ${ch.severity} or worse that is not muted`;
    case 'new_packages':return `At least ${ch.days||3} days old, real, and from the public list`+(ch.on_fail==='say'?'; only said, nothing waits':'');   // hub 1.272.0
    case 'computer':{const c=(computers||[]).find(x=>x.id===ch.computer);return `"${ch.check}" on ${ch.computer==='home'||!ch.computer?'its home computer':c?c.label:'a removed computer'}, ${ch.timeout} minutes to answer`}
  }
  return '';
}
function liveChecksField(text,control){const l=el('label',text);l.append(control);return l}
function liveChecksInput(id,value,placeholder,type='text'){const i=document.createElement('input');i.type=type;i.id=id;i.autocomplete='off';i.spellcheck=false;if(value!==undefined&&value!==null)i.value=value;if(placeholder)i.placeholder=placeholder;return i}
function liveChecksSelect(id,pairs,value,label){const s=el('select',undefined,'sm');if(id)s.id=id;if(label)s.setAttribute('aria-label',label);for(const [v,t] of pairs){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}return s}
/* The editor both panels share: the list of checks, a form to add or change one, and Save. `prefix` keeps the two panels' ids apart. */
function liveChecksEditor(box,g,prefix,edit,onSave){
  const checks=(g.settings.checks||[]).map(c=>({...c})),ch=g.choices||{};
  const list=el('div',undefined,'rows');list.id=prefix+'-list';
  let editing=-1;
  const draw=()=>{
    list.replaceChildren();
    if(!checks.length)list.append(el('p',prefix==='live-checks-hub'?'No checks for every project yet.':'No checks of its own yet.','muted small-note'));
    checks.forEach((c,i)=>{
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
      info.append(el('strong',c.name),el('small',' '+(LIVE_CHECKS_KINDS[c.kind]||c.kind)+' · '+liveChecksDescribe(c,ch.computers)+(c.on_fail==='refuse'?' · turns a key\'s save away':'')+(c.on?'':' · off'),'muted'));
      if(edit){
        const on=document.createElement('input');on.type='checkbox';on.checked=c.on;on.setAttribute('aria-label','On: '+c.name);on.onchange=()=>{c.on=on.checked};
        const onl=el('label');onl.append(on,' On');
        const ed=el('button','Change','sm');ed.type='button';ed.onclick=()=>{editing=i;fill(c)};
        const x=el('button','Remove','danger-ghost sm');x.type='button';x.onclick=()=>{checks.splice(i,1);if(editing===i){editing=-1;fill(null)}draw()};
        acts.append(onl,ed,x);
      }
      row.append(info,acts);list.append(row);
    });
  };
  draw();box.append(list);
  if(!edit)return;
  // the form for one check
  const form=el('div',undefined,'live-checks-form');form.id=prefix+'-form';
  const kind=liveChecksSelect(prefix+'-kind',(ch.kinds||Object.keys(LIVE_CHECKS_KINDS)).map(k=>[k,LIVE_CHECKS_KINDS[k]||k]),'syntax','What to check');
  const name=liveChecksInput(prefix+'-name','','A short name');name.maxLength=60;
  const pats=document.createElement('textarea');pats.id=prefix+'-patterns';pats.rows=2;pats.placeholder='One per line, like README.md, *.py or docs/*.md';pats.spellcheck=false;
  const text=liveChecksInput(prefix+'-text','','The text to look for');text.maxLength=200;
  const cs=document.createElement('input');cs.type='checkbox';cs.id=prefix+'-case';const csl=el('label');csl.append(cs,' Exact case');
  const fmts=el('div',undefined,'actions start');const fmtBoxes={};
  for(const f of ch.formats||Object.keys(LIVE_CHECKS_FORMATS)){const b=document.createElement('input');b.type='checkbox';b.checked=true;b.id=`${prefix}-format-${f}`;const l=el('label');l.append(b,' '+(LIVE_CHECKS_FORMATS[f]||f));fmtBoxes[f]=b;fmts.append(l)}
  if(ch.yaml===false&&fmtBoxes.yaml){fmtBoxes.yaml.checked=false;fmtBoxes.yaml.disabled=true;fmtBoxes.yaml.parentNode.title='This hub cannot read YAML'}
  const kb=liveChecksInput(prefix+'-kb','','KB','number'),mb=liveChecksInput(prefix+'-mb','','MB','number'),nf=liveChecksInput(prefix+'-files','','files','number');for(const i of [kb,mb,nf])i.min='1';
  const sev=liveChecksSelect(prefix+'-severity',(ch.severities||['low','moderate','high','critical']).map(s=>[s,s+' or worse']),'high','Which issues count');
  const comp=liveChecksSelect(prefix+'-computer',[['home','Its home computer']].concat((ch.computers||[]).map(c=>[c.id,c.label])),'home','Which computer');
  const cname=liveChecksInput(prefix+'-check','','tests');cname.maxLength=64;
  const tmo=liveChecksInput(prefix+'-timeout',ch.timeout||30,'','number');tmo.min='1';tmo.max='240';
  const days=liveChecksInput(prefix+'-days',3,'','number');days.min='1';days.max='90';
  const fail=liveChecksSelect(prefix+'-on-fail',[['hold','Hold the deploy for a yes'],['refuse','Turn a key\'s save away at once'],['say','Only say it']],'hold','When it fails');
  const help=el('p','','muted small-note');help.id=prefix+'-help';
  const parts={patterns:liveChecksField('Files',pats),text:liveChecksField('Text',text),case:csl,formats:fmts,
    size:(()=>{const d=el('div',undefined,'field-pair');d.append(liveChecksField('Largest file (KB)',kb),liveChecksField('All files (MB)',mb),liveChecksField('Most files',nf));return d})(),
    severity:liveChecksField('Fails on issues that are',sev),computer:(()=>{const d=el('div',undefined,'field-pair');d.append(liveChecksField('Computer',comp),liveChecksField('Check name',cname),liveChecksField('Minutes to answer',tmo));return d})(),
    days:liveChecksField('A package must be this many days old',days),fail:liveChecksField('When it fails',fail)};
  const show={files_present:['patterns'],files_absent:['patterns'],size_limit:['size','patterns'],text_absent:['text','case','patterns'],text_present:['text','case','patterns'],
    syntax:['formats','patterns'],no_secrets:['patterns'],deps_clean:['severity'],computer:['computer'],new_packages:['days']};
  const helps={files_present:'Each pattern must match at least one file. A pattern without a / matches a file name anywhere; with a / it matches the whole path.',
    files_absent:'No file may match these, like *.log, dist/* or a file you never want saved here.',size_limit:'Set any of the three. Files narrows it to some files.',
    text_absent:'No file may hold this text, like a word you use to mark unfinished work. Files narrows it to some files.',text_present:'At least one file must hold this text, like a license line.',
    syntax:'Every file of these kinds must read without an error.',no_secrets:'No file may hold what looks like a key, a token or a password. It names the file, never what it found.',
    deps_clean:'Uses the Dependencies panel above: fails while one of its packages has a known issue this bad that you have not muted.',
    computer:'Runs a command you set up on that computer, on a fresh copy of the revision. On that computer run: aihub.py checks add NAME "COMMAND", from the project\'s folder. It cannot turn a save away, because it runs after the save.',
    new_packages:'Looks at each package a save or a proposed change adds: is it on the public list, since when, is its name one letter from a well known one, does it run a script. The names of packages are asked from npm, PyPI and OSV. What is in the project when you save this counts as known. More of it is in Dependencies, New packages.'};
  const sync=()=>{
    const k=kind.value,want=show[k]||[];
    for(const [n,node] of Object.entries(parts))node.hidden=n==='fail'?k==='computer':!want.includes(n);
    for(const o of fail.options||[]){o.hidden=o.disabled=o.value==='say'?k!=='new_packages':o.value==='refuse'&&k==='new_packages'}   // hub 1.272.0
    if(k==='computer'||(fail.value==='refuse'&&k==='new_packages')||(fail.value==='say'&&k!=='new_packages'))fail.value='hold';
    help.textContent=helps[k]||'';
  };
  kind.onchange=sync;
  const fill=c=>{
    kind.value=c?c.kind:'syntax';name.value=c?c.name:'';pats.value=c?(c.patterns||[]).join('\n'):'';text.value=c&&c.text||'';cs.checked=!!(c&&c.case);
    for(const [f,b] of Object.entries(fmtBoxes))if(!b.disabled)b.checked=!c||!c.formats||c.formats.includes(f);
    kb.value=c&&c.max_file_kb||'';mb.value=c&&c.max_total_mb||'';nf.value=c&&c.max_files||'';sev.value=c&&c.severity||'high';
    comp.value=c&&c.computer||'home';if(c&&c.computer&&comp.value!==c.computer)comp.value='home';cname.value=c&&c.check||'';tmo.value=c&&c.timeout||ch.timeout||30;days.value=c&&c.days||3;fail.value=c&&c.on_fail||'hold';
    add.textContent=c?'Update check':'Add check';cancel.hidden=!c;sync();
  };
  const add=el('button','Add check','sm');add.type='button';add.id=prefix+'-add';
  const cancel=el('button','Cancel','sm');cancel.type='button';cancel.hidden=true;cancel.onclick=()=>{editing=-1;fill(null)};
  add.onclick=run(()=>{
    const k=kind.value,c={kind:k,name:name.value.trim()||LIVE_CHECKS_KINDS[k],on:editing>=0?checks[editing].on:true,on_fail:k==='computer'?'hold':fail.value};
    if(editing>=0)c.id=checks[editing].id;
    const p=liveChecksPats(pats.value),want=show[k]||[];
    if(want.includes('patterns')&&p.length)c.patterns=p;
    if((k==='files_present'||k==='files_absent')&&!p.length)throw Error('Name at least one file or pattern.');
    if(want.includes('text')){if(!text.value.trim())throw Error('Type the text to look for.');c.text=text.value.trim();c.case=cs.checked}
    if(k==='syntax'){c.formats=Object.entries(fmtBoxes).filter(([,b])=>b.checked).map(([f])=>f);if(!c.formats.length)throw Error('Pick at least one kind of file.')}
    if(k==='size_limit'){for(const [key,i] of [['max_file_kb',kb],['max_total_mb',mb],['max_files',nf]])if(i.value)c[key]=parseInt(i.value,10);if(!c.max_file_kb&&!c.max_total_mb&&!c.max_files)throw Error('Set at least one limit.')}
    if(k==='deps_clean')c.severity=sev.value;
    if(k==='new_packages')c.days=parseInt(days.value,10)||3;
    if(k==='computer'){if(!/^[A-Za-z0-9._-]{1,64}$/.test(cname.value.trim()))throw Error('The check name is letters, digits, dots, dashes and underscores, as you named it on that computer.');c.computer=comp.value;c.check=cname.value.trim();c.timeout=parseInt(tmo.value,10)||ch.timeout||30}
    if(editing>=0)checks[editing]=c;else{if(checks.length>=(ch.max||20))throw Error(`At most ${ch.max||20} checks.`);checks.push(c)}
    editing=-1;fill(null);draw();
  });
  form.append(liveChecksField('What to check',kind),liveChecksField('Name',name),help,...Object.values(parts));
  const formActs=el('div',undefined,'actions start');formActs.append(add,cancel);form.append(formActs);
  box.append(el('h4','Add a check'),form);
  fill(null);
  let anyway=null;
  if(g.mode==='multi'&&prefix!=='live-checks-hub'){
    anyway=liveChecksSelect(prefix+'-send-anyway',[['approvers','Whoever decides deploys here'],['owner','Only you']],g.settings.send_anyway,'Who may send a failed revision anyway');
    box.append(liveChecksField('Who may send a revision that failed anyway',anyway));
  }
  const save=el('button','Save checks','primary sm');save.type='button';save.id=prefix+'-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={checks:checks.map(c=>{const o={...c};return o})};if(anyway)settings.send_anyway=anyway.value;
    await onSave(settings);
  });
  const acts=el('div',undefined,'actions start');acts.append(save);box.append(acts);
}
function liveChecksResults(box,g,project,edit){
  const r=g.recent||[];if(!r.length)return;
  const wrap=el('div');wrap.id='live-checks-recent';
  wrap.append(el('h4','Latest revisions'));
  for(const one of r.slice(0,5)){
    const d=document.createElement('details');if(one===r[0])d.open=one.state==='failed'||one.state==='running';
    const s=el('summary',`Revision ${one.revision}: ${LIVE_CHECKS_STATES[one.state]||one.state}`);s.className=one.state==='failed'?'bad':'';d.append(s);
    for(const c of one.checks||[]){
      const p=el('p',undefined,'small-note');p.append(el('strong',c.name+': '),(LIVE_CHECKS_STATES[c.state]||c.state)+(c.scope==='hub'?' (every project)':'')+(c.detail?'. '+c.detail:''));
      d.append(p);
    }
    wrap.append(d);
  }
  if(edit&&g.latest){
    const again=el('button','Run again on the latest revision','sm');again.type='button';again.id='live-checks-run-now';
    again.onclick=busyHandler(again,async()=>{await api('live_checks_run_now',{project_id:project});await renderLiveChecks();notice('Running the checks again on revision '+g.latest+'.')});
    const a=el('div',undefined,'actions start');a.append(again);wrap.append(a);
  }
  box.append(wrap);
}
async function renderLiveChecks(){
  const box=$('live-checks'),panel=$('live-checks-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('live_checks_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('live_checks_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('live_checks_set',w);
  box.replaceChildren();
  const own=(g.settings.checks||[]).filter(c=>c.on).length,hub=(g.hub_checks||[]).filter(c=>c.on).length;
  box.append(el('p',g.on?`On: ${own} check${own===1?'':'s'} of its own`+(hub?` and ${hub} for every project`:'')+`. The latest revision, ${g.latest}: ${LIVE_CHECKS_STATES[g.latest_state]||g.latest_state}.`
    :'Off: saves go live as before. Add a check to have each revision pass it before its deploy goes.','small-note'));
  if(g.waiting&&g.waiting.length){
    const n=el('p',undefined,'muted small-note'),go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    n.append(g.waiting.map(x=>`Revision ${x.revision} waits to go to ${x.computer}`).join('; ')+'. A deploy whose checks failed is in ',go,', where you can send it anyway.');box.append(n);
  }
  if(g.hub_checks&&g.hub_checks.length){
    const h=el('div',undefined,'rows');h.append(el('p','Every project must also pass these, set in Settings, Projects:','muted small-note'));
    for(const c of g.hub_checks){const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');info.append(el('strong',c.name),el('small',' '+(LIVE_CHECKS_KINDS[c.kind]||c.kind)+' · '+liveChecksDescribe(c,(g.choices||{}).computers)+(c.on?'':' · off'),'muted'));row.append(info);h.append(row)}
    box.append(h);
  }
  liveChecksEditor(box,g,'live-checks',edit,async settings=>{
    await api('live_checks_set',{project_id:project,settings});await renderLiveChecks();
    notice(settings.checks.length?'Saved. The latest revision is checked again now, and every save from here on.':'Saved. No checks left: saves go live as before.');
  });
  liveChecksResults(box,g,project,edit);
}
/* Settings, Projects: the checks every project must pass. */
async function liveChecksHubLoad(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('live-checks-hub-panel');if(!slot)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('live_checks_hub_get',w)){slot.replaceChildren();return}
  const g=await api('live_checks_hub_get').catch(()=>null);
  if(!g){slot.replaceChildren();return}
  const box=el('article',undefined,'panel');box.id='live-checks-hub-panel';
  box.append(el('h3','Checks before going live, for every project'),el('p','Every revision of every project must pass these before its deploy goes, on top of the checks in each project\'s Settings tab. A project cannot turn them off.','muted small-note'));
  if(g.projects_with_own)box.append(el('p',`${g.projects_with_own} project${g.projects_with_own===1?' has':'s have'} checks of its own.`,'muted small-note'));
  const inner=el('div');box.append(inner);
  liveChecksEditor(inner,g,'live-checks-hub',typeof portalMay!=='function'||portalMay('live_checks_hub_set',w),async settings=>{
    await api('live_checks_hub_set',{settings});await liveChecksHubLoad();notice('Saved. Every project\'s latest revision is checked again now.');
  });
  slot.replaceChildren(box);
}
