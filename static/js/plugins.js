/* Settings, Plugins (hub 1.100.0; hubstore/plugins.py, docs/plugins.md). Three panels:
   - Plugins on this hub: the hub-wide switches (plugins on, installing from a file, installing from GitHub, how updates go in, how often
     GitHub is checked). Security admins may only turn every plugin off.
   - Add a plugin: a plugin.json or a ZIP, or a GitHub repository's latest release. Check shows everything it brings first (its agents' and
     board jobs' whole text and the permissions it needs); Install keeps it off until an owner turns it on.
   - Installed plugins: one row each with Turn on (ticking each permission it needs), Turn off, Settings (projects for its jobs, who may
     place its widgets, which computers get its files, where the Agent Kit comes from, job schedules), Run now, Send work as one of its agents,
     a waiting update, Remove and its recent log.
   Data collectors (1.113.0, hubstore/plugin_data.py): a plugin that reads agents, board tasks, answers, what needs you and hand-offs shows
   what it reads and why, its read key (made, last read, how often), Make a read key (shown once), Remove key, Preview data, and in Settings
   the projects it reads.
   Plugins with screens (1.310.0): what their screens may do, where they work, who opens them, their parts, their data: static/js/plugin-app.js.
   settings-page.js calls pluginsBuild and pluginsLoad. Every top-level name here starts with plugins or PLUGINS. */
const PLUGINS_UPDATES=[['safe','Safe ones go in by themselves: no new permission and no new agent, job, link or note text'],['ask','Ask me before any update']];
const PLUGINS_ORIGIN={bundled:'Comes with the hub',upload:'Uploaded',github:'From GitHub',market:'From another hub\'s marketplace'};
let pluginsSeq=0,pluginsLast=null;
const PLUGINS_READS={agents:'agents working',board:'board tasks at each stage',responses:'agent and reviewer answers',needs_you:'what needs you',handoffs:'hand-offs'};
function pluginsReadName(k){return PLUGINS_READS[k]||k}
function pluginsWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function pluginsTick(id,text,on,disabled){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;i.disabled=!!disabled;const l=el('label',undefined,'inline');l.append(i,' '+text);return l}
function pluginsChecks(id,choices,chosen,disabled){
  const box=el('span',undefined,'plugins-checks');box.id=id;box.style.display='flex';box.style.flexWrap='wrap';box.style.gap='.4em 1.2em';
  for(const [v,t] of choices){const i=document.createElement('input');i.type='checkbox';i.value=v;i.checked=chosen.includes(v);i.disabled=!!disabled;const l=el('label',undefined,'inline');l.append(i,' '+t);box.append(l)}
  return box;
}
function pluginsPicked(box){return [...box.querySelectorAll('input[type=checkbox]')].filter(i=>i.checked).map(i=>i.value)}
function pluginsBuild(){
  if($('plugins-hub')||!$('settings-pane-plugins'))return;
  const h=settingsPanel('plugins','plugins-hub','Plugins on this hub','Plugins add screens, widgets, agents and repeating board jobs without changing the hub\'s own code. Each one says what it needs, and works only after an owner approves each of those. Turning plugins off here stops every one at once.');
  const hb=el('div');hb.id='plugins-hub-body';h.append(hb);
  const a=settingsPanel('plugins','plugins-add','Add a plugin','Read a plugin before you install it: Check shows everything it brings, its agents\' and jobs\' whole text included. An installed plugin stays off until you turn it on. Plugins you add may not put files on computers; only the ones that come with the hub may.');
  const ab=el('div');ab.id='plugins-add-body';a.append(ab);
  const l=settingsPanel('plugins','plugins-list','Installed plugins');
  const lb=el('div',undefined,'rows');lb.id='plugins-list-body';l.append(lb);
}
async function pluginsLoad(){
  pluginsBuild();
  if(!$('plugins-hub'))return;
  const seq=++pluginsSeq;
  const r=await api('plugins_list').catch(e=>({error:e.message||String(e)}));
  if(seq!==pluginsSeq)return;
  if(r.error){$('plugins-hub-body').replaceChildren(el('p','This hub cannot show plugins: '+r.error,'muted small-note'));$('plugins-add').hidden=$('plugins-list').hidden=true;return}
  pluginsLast=r;
  pluginsHub(r);pluginsAdd(r);pluginsList(r);
}
function pluginsPerm(k,p,r){return p.pending&&p.pending.perm_text&&p.pending.perm_text[k]||p.perm_text&&p.perm_text[k]||r.perms&&r.perms[k]||k}   // 1.310.0: a permission for some files or one site has words of its own
async function pluginsSave(op,args,said){const r=await api(op,args);if(typeof pluginTabsKnown==='object')pluginTabsKnown.clear();notice(said);pluginsLast=r&&r.plugins?r:pluginsLast;await pluginsLoad();return r}
/* ---- the hub-wide switches ---- */
function pluginsHub(r){
  const h=r.hub,owner=r.may.manage,box=$('plugins-hub-body');
  const on=pluginsTick('plugins-on','Plugins work on this hub',h.on,!owner&&!(r.may.turn_off&&h.on));
  const up=pluginsTick('plugins-upload','Owners may install plugins from a file',h.upload,!owner);
  const gh=pluginsTick('plugins-github','Owners may install plugins from GitHub (and the hub looks there for updates)',h.github,!owner);
  const upd=document.createElement('select');upd.id='plugins-updates';upd.disabled=!owner||r.mode==='multi';
  for(const [v,t] of PLUGINS_UPDATES)upd.append(new Option(t,v));upd.value=r.mode==='multi'?'ask':h.updates;
  const hours=document.createElement('input');hours.type='number';hours.min='0';hours.max='168';hours.id='plugins-check-hours';hours.value=String(h.check_hours);hours.disabled=!owner;
  const save=el('button','Save');save.type='button';save.id='plugins-hub-save';save.hidden=!owner&&!r.may.turn_off;
  save.onclick=busyHandler(save,async()=>{
    const args={on:$('plugins-on').checked};
    if(owner)Object.assign(args,{upload:$('plugins-upload').checked,github:$('plugins-github').checked,check_hours:Number(hours.value)||0,...(r.mode==='multi'?{}:{updates:upd.value})});
    if(!args.on&&h.on&&!await askYesNo({title:'Turn every plugin off?',text:'Their widgets leave the pages and their agents and jobs stop until plugins are on again.',yes:'Turn plugins off'}))return;
    await pluginsSave('plugins_hub_set',args,args.on?'Plugin settings saved.':'Every plugin is off.');
  });
  const row=el('div',undefined,'actions start');row.append(save);
  box.replaceChildren(on,up,gh,settingsField('Updates',upd),...(r.mode==='multi'?[el('p','A hub for more than one person asks an owner before any plugin update.','muted small-note')]:[]),settingsField('Look on GitHub for updates every (hours, 0: never)',hours),row);
}
/* ---- add a plugin ---- */
function pluginsAdd(r){
  const box=$('plugins-add-body'),panel=$('plugins-add');
  panel.hidden=!r.may.manage;if(!r.may.manage)return;
  if(!r.hub.upload&&!r.hub.github){box.replaceChildren(el('p','Installing plugins is turned off above.','muted small-note'));return}
  const file=document.createElement('input');file.type='file';file.accept='.json,.zip,application/json,application/zip';file.id='plugins-file';
  const repo=document.createElement('input');repo.type='text';repo.id='plugins-github-repo';repo.placeholder='owner/repository';repo.maxLength=140;repo.spellcheck=false;repo.autocomplete='off';
  const out=el('div');out.id='plugins-preview';
  const check=el('button','Check');check.type='button';check.id='plugins-check';
  const parts=[];
  if(r.hub.upload)parts.push(settingsField('plugin.json or a ZIP that holds one',file));
  if(r.hub.github)parts.push(settingsField('Or a GitHub repository (its latest release)',repo));
  const row=el('div',undefined,'actions start');row.append(check);
  check.onclick=busyHandler(check,async()=>{
    const args=await pluginsSource(file,repo);if(!args)return;
    const p=await api('plugin_check',args);pluginsPreview(out,p,args);
  });
  box.replaceChildren(...parts,row,out);
}
async function pluginsSource(file,repo){
  const f=file.files&&file.files[0],g=(repo.value||'').trim();
  if(f&&g){notice('Pick a file or a GitHub repository, not both.');return null}
  if(g)return {github:g};
  if(!f){notice('Pick plugin.json or a ZIP, or name a GitHub repository.');return null}
  return pluginsFile(f);
}
async function pluginsFile(f){
  if(f.size>8*1024*1024){notice('A plugin file is at most 8 MiB.');return null}
  return /\.zip$/i.test(f.name)?{zip_b64:pluginHost64(new Uint8Array(await f.arrayBuffer()))}:{manifest:await f.text()};
}
function pluginsPreview(out,p,args){
  const head=el('p');head.append(el('strong',`${p.name} ${p.version}`),' ',el('span',`(${p.id})`,'muted'),p.author?' by '+p.author:'');
  const body=[head];
  if(p.description)body.push(el('p',p.description));
  if(p.planted&&p.planted.length&&typeof plantedNote==='function')body.push(plantedNote(p.planted,'This plugin'));   // 1.234.0 (static/js/planted.js)
  if(p.fetched_from)body.push(el('p','Read from '+p.fetched_from,'muted small-note'));
  if(p.too_old)body.push(el('p',p.too_old,'banner banner-warn'));
  if(p.installed)body.push(el('p',`A plugin with this id is already installed (${PLUGINS_ORIGIN[p.installed.origin]||p.installed.origin}, version ${p.installed.version}).`,'banner banner-warn'));
  body.push(el('p','It needs: '+(p.needs.length?p.needs.map(k=>p.perm_text[k]).join('; '):'nothing'),'small-note'));
  if(p.app)body.push(...pluginAppWords(p.app));   // 1.310.0
  for(const w of p.widgets)body.push(el('p',`Widget: ${w.title} (${w.kind})`,'small-note'));
  if(p.collect)body.push(el('p',`It reads: ${p.collect.reads.map(pluginsReadName).join(', ')}. What it does with them, in its own words: ${p.collect.why}`,'small-note'));
  for(const a of p.agents){const d=el('details');d.append(el('summary',`Agent: ${a.name}`+(a.description?' · '+a.description:'')),el('pre',a.instructions||'(no instructions)','plugins-text'));body.push(d)}
  if(p.app&&p.app.guide){const d=el('details');d.append(el('summary','What it tells agents that work with its data'),el('pre',p.app.guide,'plugins-text'));body.push(d)}   // 1.336.0
  for(const j of p.jobs){const d=el('details');d.append(el('summary',`Board job: ${j.title} · ${j.schedule} · ${j.project==='each'?'in each project you pick':'in no project'}`),el('pre',j.detail||'(no detail)','plugins-text'));body.push(d)}
  const inst=el('button','Install (off until you turn it on)','primary');inst.type='button';inst.id='plugins-install';inst.disabled=!!(p.too_old||p.installed);
  inst.onclick=busyHandler(inst,async()=>{await pluginsSave('plugin_install',args,`${p.name} is installed and off. Turn it on from its row when you are ready.`);out.replaceChildren()});
  const row=el('div',undefined,'actions start');row.append(inst);body.push(row);
  out.replaceChildren(...body);
}
/* ---- installed plugins ---- */
function pluginsList(r){
  const box=$('plugins-list-body');
  if(!r.plugins.length){box.replaceChildren(el('p','No plugins yet.','muted small-note'));return}
  box.replaceChildren(...r.plugins.map(p=>pluginsRow(p,r)));
}
function pluginsRow(p,r){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',p.name),' ',el('span',p.version,'muted'),' ',p.active?pill('On','success'):p.state==='on'?pill('On, but plugins are off on this hub','warn'):pill('Off'));
  if(p.state==='on'&&p.missing.length)head.append(' ',pill('Needs your OK: '+p.missing.join(', '),'warn'));
  if(p.app&&p.state==='on'&&!p.app.ready)head.append(' ',pill('Needs its files','warn'));
  if(p.too_old)head.append(' ',pill(p.too_old,'danger'));
  const what=[PLUGINS_ORIGIN[p.origin]||p.origin];
  if(p.widgets.length)what.push(p.widgets.length+' widget'+(p.widgets.length>1?'s':''));
  if(p.agents.length)what.push(p.agents.length+' agent'+(p.agents.length>1?'s':''));
  if(p.jobs.length)what.push(p.jobs.length+' board job'+(p.jobs.length>1?'s':''));
  if(p.computer)what.push(p.settings.kit_source&&p.settings.kit_source!=='bundled'?'computers get project '+p.settings.kit_source:'files for computers');
  if(p.collect)what.push('collects data');
  if(p.app)what.push(...pluginAppFacts(p,r));
  info.append(head,el('small',what.join(' · '),'muted'));
  if(p.description)info.append(el('small',p.description,'muted'));
  if(p.planted&&p.planted.length&&typeof plantedMark==='function')info.append(plantedMark(p.planted));
  if(p.collect){
    const dp=p.settings.data_projects,k=p.collect.key;
    info.append(el('small',`Reads ${p.collect.reads.map(pluginsReadName).join(', ')} · ${dp==='all'?'in every project':dp.length?'in '+dp.length+' project'+(dp.length>1?'s':''):'no projects picked yet (Settings)'} · ${k?'read key made '+pluginsWhen(k.made)+', last read '+pluginsWhen(k.used)+(k.reads?' ('+k.reads+' reads)':''):'no read key'}`,'muted'));
    info.append(el('small','What it does with them: '+p.collect.why,'muted'));
  }
  for(const j of p.jobs){
    const runs=j.runs.map(x=>`${x.project||'no project'}: next ${x.next?pluginsWhen(x.next):'not planned'}, last ${pluginsWhen(x.last)}${x.note?' ('+x.note+')':''}`);
    info.append(el('small',`${j.title} · ${j.off?'off':(j.schedule||'by hand only')}${runs.length?' · '+runs.join('; '):(j.project==='each'?' · pick projects in Settings':'')}`,'muted'));
  }
  if(p.pending)info.append(el('small',p.pending.error?'Update check: '+p.pending.error:`Version ${p.pending.version} waits${p.pending.new_perms.length?' and needs '+p.pending.new_perms.join(', '):''}${p.pending.code_changed?'; its screens changed':p.pending.text_changed?'; its agent or job text changed':''}.`,'muted'));
  const acts=el('span',undefined,'row-actions'),owner=r.may.manage;
  const extra=el('div');extra.id='plugins-extra-'+p.id;
  const btn=(t,f,cls)=>{const b=el('button',t,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,f);acts.append(b);return b};
  if(owner&&(p.state!=='on'||p.missing.length))btn(p.state==='on'?'Approve':'Turn on',async()=>pluginsTurnOn(p,extra,r),'primary');
  if(p.app&&p.active)acts.append(...pluginAppOpen(p));
  if(owner&&p.app&&p.active&&!p.app.ready)btn('Get its files',async()=>pluginAppGet(p),'primary');
  if(p.state==='on'&&r.may.turn_off)btn('Turn off',async()=>{if(!await askYesNo({title:`Turn ${p.name} off?`,text:(p.app?'Its screens close at once, its':'Its')+' widgets leave the pages and its agents and jobs stop. Its settings'+(p.app?' and what it kept':'')+' are kept.',yes:'Turn plugin off'}))return;await pluginsSave('plugin_turn_off',{id:p.id},`${p.name} is off.`)});
  if(owner)btn('Settings',async()=>pluginsSettings(p,extra,r));
  if(owner&&p.active&&(p.jobs.length||p.agents.length))btn('Use',async()=>pluginsUse(p,extra,r));
  if(owner&&p.collect)btn(p.collect.key?'New read key':'Make a read key',async()=>pluginsKey(p,extra));
  if(owner&&p.collect)btn('Preview data',async()=>pluginsDataPreview(p,extra));
  if(p.collect&&p.collect.key&&(owner||r.may.turn_off))btn('Remove key',async()=>{if(!await askYesNo({title:`Remove ${p.name}'s read key?`,text:'Whatever collects with it stops reading at once.',yes:'Remove key',danger:true}))return;await pluginsSave('plugin_data_key_remove',{id:p.id},`${p.name}'s read key is removed.`)});
  if(owner&&p.pending&&!p.pending.error)btn('Update to '+p.pending.version,async()=>pluginsUpdate(p,extra,r));
  if(owner&&p.source&&p.source.github&&r.hub.github)btn('Look for an update',async()=>pluginsSave('plugin_update_check',{id:p.id},'Checked.'));
  if(owner&&p.removable)btn('Remove',async()=>{if(!await askYesNo({title:`Remove ${p.name}?`,text:'Its widgets leave every page. Board tasks it added stay.'+(p.app?pluginAppGone(p):''),yes:'Remove plugin',danger:true}))return;await pluginsSave('plugin_remove',{id:p.id},`${p.name} is removed.`)},'danger');
  if(p.log&&p.log.length){const d=el('details');d.append(el('summary','Recent changes'),...p.log.map(x=>el('p',`${pluginsWhen(x.at)} · ${x.event}${x.detail?' · '+x.detail:''}${x.by?' · '+x.by:''}`,'small-note')));info.append(d)}
  row.append(info,acts);
  const wrap=el('div');wrap.append(row,extra);return wrap;
}
function pluginsTurnOn(p,box,r){
  const need=p.missing.length?p.missing:p.needs;
  const ticks=pluginsChecks('plugins-approve-'+p.id,need.map(k=>[k,pluginsPerm(k,p,r)]),[]),app=p.app&&p.state!=='on'?pluginAppFields(p,r):null;   // 1.310.0: where its screens work is chosen with the yes
  const go=el('button',p.state==='on'?'Approve these':'Turn on','primary');go.type='button';
  go.onclick=busyHandler(go,async()=>{
    const picked=pluginsPicked(ticks);
    if(picked.length<need.length){notice('Tick each permission to approve it, or leave the plugin off.');return}
    if(app)await api('plugin_settings_set',{id:p.id,...app.read()});   // first, so that it never works somewhere nobody picked
    await pluginsSave('plugin_turn_on',{id:p.id,approve:p.approved.concat(picked)},`${p.name} is on.`);
    const now=p.app&&(pluginsLast.plugins||[]).find(x=>x.id===p.id);if(now&&now.active&&!now.app.ready)await pluginAppGet(now);
  });
  const row=el('div',undefined,'actions start');row.append(go);
  box.replaceChildren(el('p',`${p.name} needs your OK for each of these:`,'small-note'),ticks,...(app?app.nodes:[]),row);
}
function pluginsSettings(p,box,r){
  const s=p.settings,c=r.choices,parts=[];
  const proj=pluginsChecks('plugins-projects-'+p.id,c.projects.map(x=>[x.id,x.name]),s.projects);
  if(p.jobs.some(j=>j.project==='each'))parts.push(el('p','Projects its board jobs run in:','small-note'),proj);
  let groups=null;
  if(r.mode==='multi'&&p.widgets.length){
    groups=pluginsChecks('plugins-groups-'+p.id,[['everyone','Everyone']].concat(c.groups.map(g=>[g.id,g.name])),s.widgets_for==='everyone'?['everyone']:s.widgets_for);
    parts.push(el('p','Who may place its widgets (owners always may):','small-note'),groups);
  }
  let comps=null,src=null;
  if(p.computer){
    comps=pluginsChecks('plugins-computers-'+p.id,[['all','Every computer']].concat(c.computers.map(x=>[x.id,x.name])),s.computers==='all'?['all']:s.computers);
    src=document.createElement('select');src.id='plugins-kit-source-'+p.id;src.append(new Option('The files that came with this hub','bundled'));
    for(const x of c.projects)src.append(new Option('Project: '+x.name,x.id));src.value=s.kit_source||'bundled';
    parts.push(el('p','Computers that get its files (a computer that already uses its own kit project keeps it):','small-note'),comps,settingsField('Where computers get it',src));
  }
  let reads=null;
  if(p.collect){
    reads=pluginsChecks('plugins-data-projects-'+p.id,[['all','Every project, now and later, and what belongs to none']].concat(c.projects.map(x=>[x.id,x.name])),s.data_projects==='all'?['all']:(s.data_projects||[]));
    parts.push(el('p','Projects it reads (none picked: it reads nothing that belongs to a project):','small-note'),reads);
  }
  const sched={};
  for(const j of p.jobs){
    const i=document.createElement('input');i.type='text';i.value=j.schedule||'';i.placeholder='by hand only';i.maxLength=60;
    const off=pluginsTick('plugins-job-off-'+p.id+'-'+j.key,'Off',j.off);sched[j.key]=[i,off];
    const line=settingsField(`${j.title} (e.g. "mon 09:00", "daily 02:00", "every 6h"; at most once an hour)`,i);line.append(off);parts.push(line);
  }
  const tz=document.createElement('input');tz.type='text';tz.value=s.tz||'UTC';tz.maxLength=64;
  if(p.jobs.length)parts.push(settingsField('Time zone for its job times',tz));
  const app=p.app?pluginAppFields(p,r):null,more=pluginAppMore(p,r);if(app)parts.unshift(...app.nodes);   // 1.310.0
  if(!parts.length){box.replaceChildren(...(more.length?more:[el('p','This plugin has nothing to set.','muted small-note')]));return}
  const save=el('button','Save settings','primary');save.type='button';
  save.onclick=busyHandler(save,async()=>{
    const args={id:p.id};
    if(p.jobs.some(j=>j.project==='each'))args.projects=pluginsPicked(proj);
    if(groups){const g=pluginsPicked(groups);args.widgets_for=g.includes('everyone')?'everyone':g}
    if(comps){const g=pluginsPicked(comps);args.computers=g.includes('all')?'all':g;args.kit_source=src.value}
    if(reads){const g=pluginsPicked(reads);args.data_projects=g.includes('all')?'all':g}
    if(p.jobs.length){args.jobs={};for(const [k,[i,off]] of Object.entries(sched))args.jobs[k]={schedule:i.value.trim(),off:off.querySelector('input').checked};args.tz=tz.value.trim()||'UTC'}
    if(app)Object.assign(args,app.read());
    await pluginsSave('plugin_settings_set',args,`${p.name}: settings saved.`);
  });
  const row=el('div',undefined,'actions start');row.append(save);
  box.replaceChildren(...parts,row,...more);
}
function pluginsUse(p,box,r){
  const parts=[],projOpts=()=>{const s=document.createElement('select');s.append(new Option('No project',''));for(const x of r.choices.projects)s.append(new Option(x.name,x.id));return s};
  for(const j of p.jobs){
    const where=j.project==='each'?projOpts():null;
    const go=el('button','Run now','sm');go.type='button';
    go.onclick=busyHandler(go,async()=>{await api('plugin_job_run_now',{id:p.id,job:j.key,project_id:where?where.value:''});notice(`${j.title} is on the board.`);await pluginsLoad()});
    const line=el('div',undefined,'actions start');line.append(el('span',j.title),...(where?[where]:[]),go);parts.push(line);
  }
  if(p.agents.length){
    const who=document.createElement('select');for(const a of p.agents)who.append(new Option(a.name,a.key));
    const title=document.createElement('input');title.type='text';title.maxLength=200;title.placeholder='What should it do?';
    const detail=document.createElement('textarea');detail.rows=3;detail.maxLength=8000;
    const where=projOpts();
    const send=el('button','Send to the board','primary');send.type='button';
    send.onclick=busyHandler(send,async()=>{
      if(!title.value.trim()){notice('Say what it should do.');return}
      await api('plugin_agent_task',{id:p.id,agent:who.value,title:title.value.trim(),detail:detail.value,project_id:where.value});
      notice('Sent to the board. The leader breaks it into tasks.');box.replaceChildren();
    });
    const row=el('div',undefined,'actions start');row.append(send);
    parts.push(settingsField('Agent',who),settingsField('Work',title),settingsField('More detail',detail),settingsField('Project',where),row);
  }
  box.replaceChildren(...parts);
}
function pluginsUpdate(p,box,r){
  const nw=p.pending.new_perms;
  const ticks=nw.length?pluginsChecks('plugins-update-'+p.id,nw.map(k=>[k,pluginsPerm(k,p,r)]),[]):null;
  const go=el('button','Put in version '+p.pending.version,'primary');go.type='button';
  go.onclick=busyHandler(go,async()=>{
    const picked=ticks?pluginsPicked(ticks):[];
    if(ticks&&p.state==='on'&&picked.length<nw.length){notice('Tick each new permission to approve it.');return}
    await pluginsSave('plugin_update_apply',{id:p.id,approve:picked,mark:p.pending.mark||''},`${p.name} is now version ${p.pending.version}.`);
    const now=(pluginsLast.plugins||[]).find(x=>x.id===p.id);if(now&&now.app&&now.active&&!now.app.ready)await pluginAppGet(now);   // 1.310.0
  });
  const row=el('div',undefined,'actions start');row.append(go);
  const marks=p.pending.planted&&p.pending.planted.length&&typeof plantedNote==='function'?[plantedNote(p.pending.planted,'The new version')]:[];   // 1.234.0
  box.replaceChildren(...marks,el('p',p.pending.code_changed?'The files of its screens changed: look at what this version brings with Check under Add a plugin before you put it in.':p.pending.text_changed?'Its agent or job text changed: check it with Add a plugin before you put it in.':'Only the version changed what it brings.','small-note'),...(ticks?[el('p','It needs these new permissions:','small-note'),ticks]:[]),row);
}
/* ---- data collectors (1.113.0) ---- */
async function pluginsKey(p,box){
  if(p.collect.key&&!await askYesNo({title:`Make a new read key for ${p.name}?`,text:'The key it has now stops working.',yes:'Make new key',danger:true}))return;
  const r=await api('plugin_data_key_new',{id:p.id});
  const k=document.createElement('input');k.type='text';k.readOnly=true;k.value=r.key;k.id='plugins-data-key-'+p.id;k.spellcheck=false;k.autocomplete='off';k.style.width='100%';k.style.fontFamily='monospace';
  const copy=el('button','Copy','sm');copy.type='button';copy.onclick=async()=>{try{await navigator.clipboard.writeText(k.value);notice('Copied.')}catch(e){k.select()}};
  const row=el('div',undefined,'actions start');row.append(copy);
  const where=location.origin+location.pathname.replace(/\/[^/]*$/,'')+'/remote/plugin-data';
  box.replaceChildren(el('p','Copy this key now: it is shown once. Give it only to the program that collects the data, and keep it like a password.','banner banner-warn'),k,row,
    el('p',`It reads with GET ${where} (Authorization: Bearer <key>), only while ${p.name} is on, only what you approved and only in the projects picked in its Settings.`,'muted small-note'));
  pluginsLast=r;await pluginsLoad();
  $('plugins-extra-'+p.id)?.replaceChildren(...box.childNodes);
}
async function pluginsDataPreview(p,box){
  const r=await api('plugin_data_preview',{id:p.id,limit:10});
  const parts=[el('p',`What ${p.name} would read now (up to 10 rows a list), in ${r.projects==='all'?'every project':r.projects.length?r.projects.length+' picked project'+(r.projects.length>1?'s':''):'no project yet'}. Its key may read: ${r.approved.length?r.approved.map(pluginsReadName).join(', '):'nothing until you approve it'}.`,'small-note')];
  if(r.note)parts.push(el('p',r.note,'muted small-note'));
  for(const k of r.kinds){const d=el('details');d.append(el('summary',pluginsReadName(k)),el('pre',JSON.stringify(r[k],null,2),'plugins-text'));parts.push(d)}
  box.replaceChildren(...parts);
}
