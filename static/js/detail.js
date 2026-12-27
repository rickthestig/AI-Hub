/* Project detail: sub-navigation, opening a project, the overview. */
/* ---- Project detail: sub-navigation ---- */
let detailPane='overview';
function moveTabIndicator(){
  const bar=$('detail-tabs'),ind=bar.querySelector('.subnav-indicator'),b=bar.querySelector('[aria-selected="true"]');
  if(!b||!b.offsetWidth)return;
  ind.style.transform=`translateX(${b.offsetLeft}px) scaleX(${b.offsetWidth/100})`;
  requestAnimationFrame(()=>bar.classList.add('ready'));
}
function showPane(name,focus){
  const changed=name!==detailPane;detailPane=name;
  for(const b of detailTabs()){
    const on=b.dataset.pane===name;
    b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
    $('pane-'+b.dataset.pane).hidden=!on;
    if(on&&focus)b.focus();
    if(on&&b.scrollIntoView&&$('detail-tabs').scrollWidth>$('detail-tabs').clientWidth)b.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  moveTabIndicator();
  if(typeof pluginTabsShown==='function')pluginTabsShown(name);   // 1.310.0: static/js/plugin-tabs.js
  if(changed)anim($('pane-'+name),[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
}
function detailTabs(){return [...$('detail-tabs').querySelectorAll('[role=tab]')]}
function detailTabWire(b){   // 1.310.0: for the tabs of plugins too, which come and go (static/js/plugin-tabs.js)
  const go=(pane,focus)=>{showPane(pane,focus);if(typeof wdPaneUsed==='function'&&!/^plugin/.test(pane))wdPaneUsed(pane)};   // 1.305.0: the tab you come back to (static/js/use-again.js)
  b.onclick=()=>go(b.dataset.pane);
  b.onkeydown=e=>{
    const tabs=detailTabs().filter(t=>!t.hidden),i=tabs.indexOf(b);let j=null;
    if(e.key==='ArrowRight')j=(i+1)%tabs.length;else if(e.key==='ArrowLeft')j=(i-1+tabs.length)%tabs.length;else if(e.key==='Home')j=0;else if(e.key==='End')j=tabs.length-1;
    if(j!==null){e.preventDefault();go(tabs[j].dataset.pane,true)}
  };
}
for(const b of detailTabs())detailTabWire(b);
function setCount(id,n,hot){const c=$(id);c.textContent=n?String(n):'';c.classList.toggle('hot',!!hot)}
function lockDetail(on){for(const n of document.querySelectorAll('#detail-view .ph-side,#detail-view .pane'))n.inert=on}
/* What belongs to one project on its page (hub 1.231.0). Opening another project hides these until each has its own answer, so no switch,
   button or field of the project before is on screen, or can be pressed, under the new project's name, not even when a read fails. Each
   part's own script shows its panel again. A panel whose rows are made afresh is emptied too (the second name). */
const PROJECT_PANELS=[['project-access-panel','project-access'],['removal-guard-panel','removal-guard'],['change-review-panel','change-review'],['git-link-panel','git-link'],
  ['peer-hubs-panel','peer-hubs'],['share-links-panel','share-links'],['progress-pages-panel','progress-pages'],['online-pages-panel','online-pages'],['readme-refresh-panel','readme-refresh'],['deps-panel','deps'],['live-checks-panel','live-checks'],['event-rules-panel','event-rules'],['outside-panel','outside'],
  ['project-templates-panel','project-templates'],['project-secrets-panel','project-secrets'],['secret-checks-panel','secret-checks-project'],['impact-panel','impact'],
  ['project-members-panel','project-members-list'],['project-locks-panel','project-locks-list'],['project-scratch-panel','project-scratch-list'],
  ['project-state-settings'],['project-state-panel'],['board-work-panel'],['widgets-project'],['again-overview'],['unsaved-overview'],['app-errors-overview'],['project-ready'],['project-copied-from'],['project-copy'],['settings-project-copy']];   // project-copied-from: 1.255.0 (static/js/project-copy.js); project-ready: 1.254.0 (static/js/project-ready.js); widgets-project: 1.244.0 (static/js/widget-pages.js); again-overview: 1.249.0 (static/js/again.js)
function projectPanelsBlank(){
  if(typeof pluginTabsBlank==='function')pluginTabsBlank();   // 1.310.0
  for(const id of ['overview-tools','project-environment','project-egress','history-older','newer-revision'])$(id)?.remove();
  for(const [id,body] of PROJECT_PANELS){const p=$(id);if(p)p.hidden=true;if(body)$(body)?.replaceChildren()}
}
function detailSkeleton(){
  $('project-shortcuts')?.remove();
  lockDetail(true);
  $('project-name').replaceChildren(skel('w40 xl'));$('project-description').replaceChildren(skel('w60'));
  $('project-id').textContent='';$('project-meta').textContent='';
  $('revision').textContent='';$('revision').classList.add('is-empty');
  $('historical-banner').hidden=true;
  const lines=[];for(const w of ['w90','w70','w80','w30','w60','w45','w70'])lines.push(skel(w),el('br'));
  $('resume').replaceChildren(...lines);
  $('files').replaceChildren(...skelRows(3,'skel-row slim'));$('history').replaceChildren(...skelRows(4));
  $('stats').replaceChildren(...skelStats(6));$('handoff-list').replaceChildren(...skelRows(2));
  for(const id of ['count-files','count-history','count-handoff'])setCount(id,0);
}
let openSeq=0;
async function openProject(id,revision){
  const stay=typeof pluginTabsLeave==='function'&&pluginTabsLeave(id);if(stay&&!await stay)throw Error('You are still in the project you were in.');   // 1.310.0: a plugin's screen holds changes that are not saved
  const seq=++openSeq,prevView=currentView,same=current&&current.id===id&&currentView==='detail';
  if(!same){
    if(!current||current.id!==id)showPane(typeof wdPane==='function'?wdPane(id,revision):'overview');   // 1.305.0: a press opens the tab used last, an address its own
    if(!current||current.id!==id)projectPanelsBlank();
    view('detail');detailSkeleton();
  }
  $('detail-view').setAttribute('aria-busy','true');
  let data;
  try{data=await api('get_project',{project_id:id,history_limit:200,include_context:true,...(revision===undefined?{}:{revision})})}
  catch(err){if(!same&&seq===openSeq){lockDetail(false);if(currentView==='detail')view(prevView==='detail'?'projects':prevView)}throw err}   // 1.231.0: not when you went somewhere else meanwhile
  finally{if(seq===openSeq)$('detail-view').removeAttribute('aria-busy')}
  if(seq!==openSeq)return;
  current=data;
  renderDetail();
  lockDetail(false);
  await renderDetailExtras();
}
function projectOverviewTools(id,revision){
  $('overview-tools')?.remove();
  const tools=el('div');
  tools.id='overview-tools';
  $('pane-overview').append(tools);
  if(portalMay('related_projects')){
    const links=el('details');
    const body=el('div');
    links.append(el('summary','Related projects'),body);
    tools.append(links);
    async function drawLinks(){
      const [ids,list]=await Promise.all([api('related_projects',{project_id:id}),api('list_projects')]);
      if(!links.isConnected)return;
      body.replaceChildren();
      const select=el('select');
      select.setAttribute('aria-label','Project to link');
      function change(other,linked){
        const button=el('button',linked?'Link project':'Unlink','sm');
        button.type='button';
        button.onclick=busyHandler(button,async()=>{
          await api('project_link_set',{project_id:id,other:other||select.value,linked});
          await drawLinks();
        });
        return button;
      }
      for(const project of list){
        if(project.id===id)continue;
        if(!ids.includes(project.id)){
          if(!project.archived)select.append(new Option(project.name,project.id));
          continue;
        }
        const go=el('button',project.name,'link-button');
        go.type='button';
        go.onclick=run(()=>openProject(project.id));
        const row=el('div',undefined,'actions start');
        row.append(go,change(project.id,false));
        body.append(row);
      }
      if(select.options.length){
        const line=el('div',undefined,'actions start');
        line.append(select,change('',true));
        body.append(line);
      }else if(!ids.length)body.append(el('p','No other active projects.','muted'));
    }
    links.ontoggle=()=>{if(links.open)run(drawLinks)()};
  }
  if(!revision||!portalMay('deploy_status'))return;
  const panel=el('details');
  panel.id='project-release-status';
  const title=el('summary','Deployment · revision '+revision);
  const content=el('div');
  const button=el('button','Refresh','sm');
  button.type='button';
  panel.append(title,content,button);
  tools.prepend(panel);
  let timer,loading=false;
  async function update(){
    clearTimeout(timer);
    if(!panel.isConnected||!panel.open||currentView!=='detail'||loading)return;
    loading=true;
    try{
      const data=await api('deploy_status',{project_id:id,revision});
      if(!panel.isConnected)return;
      title.textContent='Deployment · revision '+revision+' · '+data.state.replaceAll('_',' ');
      content.replaceChildren(el('p',data.message,'muted'));
      for(const home of data.homes){
        const row=el('div',undefined,'row');
        row.append(el('strong',home.label||home.device),el('p',home.state+' · pulled '+(home.pulled_revision??'—')+' · live '+(home.live_revision??'—')));
        if(home.task?.claimed)row.append(timeEl(home.task.claimed,'both','Started '));
        if(home.task?.finished)row.append(timeEl(home.task.finished,'both',' Finished '));
        content.append(row);
      }
      if(['waiting','deploying','approval'].includes(data.state)&&panel.open)timer=setTimeout(run(update),15000);
    }finally{loading=false}
  }
  button.onclick=busyHandler(button,update);
  panel.ontoggle=run(update);
}
function projectEnvironment(project){
  $('project-environment')?.remove();
  const env=project.environment;
  if(!env||!portalMay('project_environment_set'))return;
  const panel=el('article',undefined,'panel');
  panel.id='project-environment';
  const title=el('h3','Development environment');
  const detail=el('p',undefined,'muted small-note');
  const select=developmentSelect('project-runtime',[
    ['auto','Hub default · allow controller selection'],['','Hub default · lock selection'],
    ...developmentProfiles,['scratch','Scratch folder only']
  ]);
  const label=el('label','Runtime for board tasks');
  label.append(select);
  const form=el('form');
  const preset=developmentSelect('project-check',[['','Receiver policy'],['python','Python · unittest discover'],['node','Node · node --test'],['go','Go · go test ./...']]);
  const repair=el('input');repair.type='checkbox';
  const strict=el('input');strict.type='checkbox';
  const required=el('label');
  required.append(strict,' Require passing checks and reviewer approval before staging (OpenCode workers, Hub client 1.62+)');
  const plan=project.environment_plan, suggestion=el('div',undefined,'small-note');
  if(plan&&project.selected_revision===project.revision){
    const evidence=[...plan.tools,...plan.manifests,plan.compose?'Compose manifest':''].filter(Boolean);
    if(evidence.length)suggestion.append(el('p',evidence.join(' · '),'muted'));
    if(plan.profile){
      const apply=el('button','Use suggested '+plan.profile+' runtime'+(plan.check?' and tests':''),'ghost sm');
      apply.type='button';
      apply.onclick=()=>{
        select.value=plan.profile;
        preset.value=plan.check;
        notice('Review the selection and save to apply it.');
      };
      suggestion.append(apply,el('p',plan.check?'Test files detected. Offline checks need dependencies in the build image.':'No matching built-in tests detected. Choose a check or keep the receiver policy.','muted'));
    }else suggestion.append(el('p','No clear runtime detected. Select one manually or ask the controller.','muted'));
  }
  const checks=el('label','Offline checks on staged edits (Hub client 1.51+)');
  checks.append(preset);
  const retry=el('label');retry.append(repair,' Allow one repair attempt after a failed check');
  const save=el('button','Save environment','primary');
  save.type='submit';
  function paint(value){
    ask.hidden=!portalMay('board_task_add');
    ask.disabled=!value.can_choose;
    help.hidden=ask.hidden||value.can_choose;
    help.textContent=value.enabled&&value.controller?'Save the automatic runtime first to let the controller choose.':'Enable Docker and controller profile selection in Infrastructure first.';
    strict.checked=!!value.require_review;
    preset.value=value.check_preset||'';repair.checked=!!value.check_repair;
    select.value=value.source==='default'?'auto':value.choice;
    const profile=developmentProfiles.find(([key])=>key===value.profile)?.[1];
    const source={controller:'Controller selection',owner:'Owner selection',creation:'Selected at creation',default:'Hub default',legacy:'Existing project'};
    const state=value.active?profile+' · '+value.cpus+' CPU · '+value.memory_mb+' MiB · '+(value.network?'network enabled':'offline'):
      value.enabled?'Scratch folder':'Docker disabled in Settings → Projects';
    detail.textContent=source[value.source]+' · '+state;
  }
  form.onsubmit=busyHandler(save,async()=>{
    const value=await api('project_environment_set',{project_id:project.id,profile:select.value,check_preset:preset.value,check_repair:repair.checked,require_review:strict.checked});
    project.environment=value;
    paint(value);
    notice('Environment saved. Board tasks not started yet get it, and so do tasks you restart; tasks running now show Restart on the board.');
  });
  form.append(suggestion,label,checks,retry,required,save);
  const ask=el('button','Ask controller to choose a profile','sm');
  const help=el('p',undefined,'muted small-note');
  ask.type='button';
  ask.onclick=busyHandler(ask,async()=>{
    await api('board_task_add',{title:'Choose a development profile for '+project.name.slice(0,120),project_id:project.id,profile_only:true,kind:'item',use_tools:false});
    notice('Profile request queued. The board controller will select a supported runtime. Reopen settings to see its choice.');
  });
  panel.append(title,detail,form,ask,help);
  $('pane-settings').prepend(panel);
  paint(env);
}
function projectEgress(project){   // hub 1.110.0: the internet allow list for Docker workers (Erek, Dec 15)
  $('project-egress')?.remove();
  const egress=project.environment?.egress;
  if(!egress||!portalMay('project_egress_set'))return;
  const panel=el('article',undefined,'panel');panel.id='project-egress';
  const title=el('h3','Internet for Docker workers');
  const detail=el('p',undefined,'muted small-note');
  const form=el('form');
  const on=el('input');on.type='checkbox';on.id='project-egress-on';
  const onLabel=el('label');onLabel.append(on,' Let OpenCode workers in Docker reach the sites below (HTTPS only; everything else stays blocked)');
  const set=el('fieldset');set.append(el('legend','Package sites'));
  const boxes={};
  for(const ch of egress.choices||[]){
    const box=el('input');box.type='checkbox';box.value=ch.id;boxes[ch.id]=box;
    const label=el('label');label.title=ch.hosts.join(', ');label.append(box,' '+ch.label+' ',el('span',ch.hosts.join(', '),'muted small'));
    set.append(label);
  }
  const hostsLabel=el('label','Other sites, one per line (a host name such as example.com)');
  const hosts=el('textarea');hosts.rows=3;hosts.spellcheck=false;hosts.autocomplete='off';hostsLabel.append(hosts);
  const save=el('button','Save internet access','primary');save.type='submit';
  function paint(value){
    on.checked=!!value.enabled;
    for(const [k,box] of Object.entries(boxes))box.checked=value.presets.includes(k);
    hosts.value=(value.hosts||[]).join('\n');
    set.disabled=hosts.disabled=!on.checked;
    detail.textContent=value.enabled?(value.allow.length?'Workers can reach '+value.allow.length+' site'+(value.allow.length===1?'':'s')+'. Each receiver needs the 1.110.0 OpenCode stack.':'On, but no site is on the list, so workers stay offline.'):
      'Off: workers reach only the model gateway. Turning this on applies to tasks handed out from then on.';
  }
  on.onchange=()=>{set.disabled=hosts.disabled=!on.checked};
  form.onsubmit=busyHandler(save,async()=>{
    const value=await api('project_egress_set',{project_id:project.id,enabled:on.checked,presets:Object.keys(boxes).filter(k=>boxes[k].checked),
      hosts:hosts.value.split(/[\s,]+/).map(h=>h.trim()).filter(Boolean)});
    project.environment=value;paint(value.egress);
    notice('Internet access saved. Board tasks not started yet get it, and so do tasks you restart; tasks running now show Restart on the board.');
  });
  form.append(onLabel,set,hostsLabel,save);
  panel.append(title,detail,form);
  const env=$('project-environment');
  if(env)env.after(panel);else $('pane-settings').prepend(panel);
  paint(egress);
}
function projectShortcuts(project){
  $('project-shortcuts')?.remove();
  const bar=el('div',undefined,'actions project-shortcuts');
  bar.id='project-shortcuts';bar.setAttribute('role','group');bar.setAttribute('aria-label','Project shortcuts');
  const latest=project.selected_revision===project.revision;
  function action(label,fn){
    const b=el('button',label,'ghost sm');b.type='button';
    b.onclick=busyHandler(b,fn);bar.append(b);return b;
  }
  function jump(pane,id){
    const section=$(id);
    if(!section||section.hidden){notice('No details available for this project yet.');return}
    showPane(pane);
    if(typeof revealIn==='function')revealIn(section);
    if(section.tagName==='DETAILS')section.open=true;
    const target=section.querySelector('summary')||section;
    if(target===section)target.tabIndex=-1;
    target.focus({preventScroll:true});
    section.scrollIntoView({block:'start'});
  }
  if(latest&&!project.archived&&portalMay('board_task_add')&&typeof homeContinueProject==='function')
    action('New task',()=>homeContinueProject(project.id)).className='primary sm';
  if(latest&&portalMay('board_list')){
    const tasks=action('Tasks',()=>jump('overview','board-work-panel'));
    tasks.id='project-tasks-jump';tasks.hidden=true;
  }
  if($('project-release-status'))action('Deployment',()=>jump('overview','project-release-status'));
  if(latest&&$('project-environment'))action('Environment',()=>jump('settings','project-environment'));
  if(bar.childElementCount)$('historical-banner').before(bar);
}
/* 1.285.0: a long description shows three lines, and the rest on request, so the project's tabs stay in view. */
function projectAbout(text){
  const p=$('project-description');p.textContent=text;$('project-description-more')?.remove();
  p.classList.add('is-short');if(!(p.scrollHeight>p.clientHeight+2)){p.classList.remove('is-short');return}
  const b=el('button','Show all','link-button project-more');b.type='button';b.id='project-description-more';b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls','project-description');
  b.onclick=()=>{const short=p.classList.toggle('is-short');b.textContent=short?'Show all':'Show less';b.setAttribute('aria-expanded',String(!short))};
  p.after(b);
}
/* What the page says of the revision on screen: its number, when and by whom, the resume prompt, how many files and saves. Apart from renderDetail since 1.307.0,
   because a ticked box saves without drawing the page again (static/js/md-ticks.js). */
function projectRevisionSaid(){
  if(typeof nrClear==='function')nrClear();   // 1.312.6: the line about a newer revision (static/js/newer-revision.js)
  const files=Object.keys(current.manifest).length;
  $('revision').textContent='Revision '+current.selected_revision+(current.selected_revision!==current.revision?' · historical':' · latest');
  $('revision').classList.remove('is-empty');$('revision').classList.toggle('badge-warn',current.selected_revision!==current.revision);
  const c=current.checkpoint||{},who=[c.model&&'Agent '+c.model,c.device&&'Device '+c.device,c.auth&&'Key '+c.auth].filter(Boolean).join(' · ');
  $('project-meta').replaceChildren(current.selected_created?timeEl(current.selected_created,'','Saved '):timeEl(current.updated,'','Updated '));   // 1.312.6: an older revision gives its own time
  if(who)$('project-meta').append(' · '+who);
  $('resume').textContent=resumeText();
  $('revision-zip').href='api/project/'+encodeURIComponent(current.id)+'/'+current.selected_revision+'/zip';
  $('files-note').textContent=files?`${countNoun(files,'file')} in revision ${current.selected_revision}`:'';
  setCount('count-files',files);setCount('count-history',current.history_total);
}
function renderDetail(){
  const id=current.id;
  projectOverviewTools(id,current.selected_revision);
  projectEnvironment(current);
  projectEgress(current);
  projectShortcuts(current);
  $('project-name').textContent=current.name;projectAbout(current.description);$('project-id').textContent=current.id;
  projectRevisionSaid();
  $('files').replaceChildren();
  const names=Object.keys(current.manifest).sort();
  for(const name of names){
    const b=el('button',undefined,'file');b.type='button';
    const cut=name.lastIndexOf('/');
    const label=el('span',undefined,'file-name');
    if(cut>=0)label.append(el('span',name.slice(0,cut+1),'file-dir'));
    label.append(el('span',name.slice(cut+1),'file-base'));
    const size=el('span','','file-size');size.dataset.path=name;
    b.append(icon('file','file-ico'),label,size);b.dataset.path=name;
    b.onclick=run(()=>selectFile(name,b),true);
    $('files').append(typeof fmListRow==='function'?fmListRow(b,name):b);   // 1.299.0: its More (static/js/file-manage.js)
  }
  if(!names.length)$('files').append(emptyState('ill-projects','No files yet.','Upload here or sync from an enrolled device.',true));
  resetFilePane(names.length>0);loadFileSizes();
  if(typeof explorerProjectRender==='function')explorerProjectRender();   // List or Explorer (static/js/file-explorer.js, hub 1.103.0)
  if(typeof pluginTabsRender==='function')pluginTabsRender();   // 1.310.0
  renderHistory();
  $('checkpoint-form').querySelector('button').disabled=current.selected_revision!==current.revision;$('upload').disabled=current.selected_revision!==current.revision;
}
