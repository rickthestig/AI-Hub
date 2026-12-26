/* The dependency tracker (hub 1.90.0, hubstore/deps.py, docs/dependencies.md): the project Settings tab's Dependencies panel. The owner keeps
   the list of the project's dependencies and the versions in use (typed in, read from the project's own manifests, or found by an agent on
   the board), chooses when it is checked (after a save, on a schedule, both, or only with Check now) and what is worth an alert, and sees
   each dependency's latest version, how far behind it is, and its known security issues with the version that fixes them. */
const DEPS_UPDATE_KIND={major:'warn',minor:'info',patch:'neutral',newer:'neutral'};
const DEPS_SEVERITY_KIND={critical:'danger',high:'danger',moderate:'warn',low:'neutral',unknown:'neutral'};
const DEPS_SOURCE_WORDS={hand:'typed in',file:'from a file',agent:'found by an agent'};
const DEPS_FIND_WORDS={on_board:'A scan is on the agent board',done:'The last scan',failed:'The last scan did not finish',cancelled:'The last scan was cancelled'};
let depsPolling=null;
function depsTime(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
async function renderDeps(){
  const box=$('deps'),panel=$('deps-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('deps_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('deps_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('deps_set',w);
  const open=box.querySelector('details#deps-settings')?.open;
  box.replaceChildren(...depsView(g,project,edit));
  if(open){const d=$('deps-settings');if(d)d.open=true}
  if(typeof newPackagesPanel==='function')newPackagesPanel(box,project);   // hub 1.272.0 (static/js/new-packages.js)
  const list=$('deps-list');if(list&&typeof fold==='function')fold(list,{keep:12,noun:'dependencies',key:'deps-list'});
  const checks=$('deps-checks');if(checks&&typeof fold==='function')fold(checks,{keep:2,noun:'checks',key:'deps-checks'});
  depsPoll(g,project);
}
function depsPoll(g,project){
  /* While a check runs, or a scan is on the board, look again now and then so the panel shows the result without a reload. */
  clearTimeout(depsPolling);depsPolling=null;
  const waiting=g.checking||g.queued||(g.find&&g.find.state==='on_board');
  if(!waiting)return;
  depsPolling=setTimeout(()=>{if(current&&current.id===project&&$('deps'))renderDeps()},g.find&&g.find.state==='on_board'&&!g.checking&&!g.queued?30000:4000);
}
function depsView(g,project,edit){
  const s=g.settings,n=g.counts,out=[];
  const facts=[g.on?'On':'Off'];
  if(g.on)facts.push(s.check==='save'?'checks after each save':s.check==='schedule'?'checks '+(g.schedule_words||'on a schedule').toLowerCase():s.check==='both'?'checks after each save and '+(g.schedule_words||'on a schedule').toLowerCase():'checks only when you press Check now');
  facts.push(n.total?`${n.total} dependenc${n.total===1?'y':'ies'}`:'no dependencies listed yet');
  if(g.checking)facts.push('checking now');else if(g.queued)facts.push('a check is queued');
  else if(g.last_check)facts.push('last checked '+ago(g.last_check)+(g.checked_revision?` (revision ${g.checked_revision})`:''));
  if(g.on&&g.next_check&&(s.check==='schedule'||s.check==='both'))facts.push('next '+depsTime(g.next_check));
  out.push(el('p',facts.join(' · '),'muted small-note'));
  if(!g.lookups)out.push(el('p','Lookups are turned off on this hub (AI_DEP_LOOKUPS=0): the list is kept, but no registry or advisory database is asked.','small-note'));
  if(n.total&&g.last_check){
    const sum=el('p',undefined,'small-note');sum.id='deps-summary';
    sum.append(n.issues?pill(`${n.issues} known issue${n.issues===1?'':'s'}`,'danger'):pill('no known issues','success'),' ',
      n.outdated?pill(`${n.outdated} with a newer version`,'info'):pill('all current','success'));
    out.push(sum);
  }
  if(g.find&&g.find.state){
    const f=g.find,line=el('p',[DEPS_FIND_WORDS[f.state]||f.state,f.why||'',f.at?ago(f.at):''].filter(Boolean).join(' · '),'muted small-note');
    line.id='deps-find-state';out.push(line);
  }
  if(edit){
    const act=el('div',undefined,'actions start');
    const check=el('button','Check now','primary sm');check.type='button';check.id='deps-check-now';check.disabled=!!(g.checking||g.queued);
    check.title='Look up the latest versions and known security issues now';
    check.onclick=busyHandler(check,async()=>{await api('deps_check_now',{project_id:project});await renderDeps();notice('The check runs in the background; this panel shows the result when it is done.')});
    const find=el('button','Find them on the board','sm');find.type='button';find.id='deps-find';find.disabled=g.find&&g.find.state==='on_board';
    find.title='An agent reads the project (manifests, lockfiles, Dockerfiles and the rest) and lists its dependencies';
    find.onclick=busyHandler(find,async()=>{await api('deps_find',{project_id:project});await renderDeps();notice('A dependency scan is on the agent board. Its list replaces the earlier one an agent found; yours stays.')});
    const read=el('button','Read from files','sm');read.type='button';read.id='deps-read-files';
    read.title='Read '+(g.readable||[]).join(', ')+' in the latest revision';
    read.onclick=busyHandler(read,async()=>{const r=await api('deps_read_files',{project_id:project});await renderDeps();const d=r.read||{};notice(`Read the project's files: ${d.added||0} added, ${d.changed||0} updated, ${d.removed||0} removed.`)});
    act.append(check,find,read);out.push(act);
    out.push(depsAddForm(g,project));
  }
  if(g.entries.length){
    const list=el('div',undefined,'rows');list.id='deps-list';
    for(const e of g.entries)list.append(depsRow(e,project,edit));
    out.push(list);
  }else out.push(el('p','Nothing is listed yet. Add a dependency, read the project\'s own files, or have an agent find them on the board.','muted small-note'));
  if(g.checks&&g.checks.length){
    out.push(el('h4','Latest checks'));
    const list=el('div',undefined,'rows');list.id='deps-checks';
    const why={save:'after a save',schedule:'on schedule',both:'on schedule',web:'Check now',on:'turned on',scan:'after a scan'};
    for(const c of g.checks){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('span',c.summary||`${c.total} dependencies`,'row-title'),el('small',[why[c.why]||c.why,c.rev?'revision '+c.rev:'',ago(c.at)].filter(Boolean).join(' · '),'muted'));
      row.append(info);list.append(row);
    }
    out.push(list);
  }
  out.push(depsSettings(g,project,edit));
  return out;
}
function depsRow(e,project,edit){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',e.name),' ',e.version||'(no version)');
  if(e.open_issues)head.append(' ',pill(`${e.open_issues} issue${e.open_issues===1?'':'s'}`,'danger'));
  if(e.update)head.append(' ',pill(`${e.update}: ${e.latest}`,DEPS_UPDATE_KIND[e.update]||'neutral'));
  else if(e.latest&&e.checked)head.append(' ',pill('current','success'));
  const eco=(e.ecosystem||'other');
  info.append(head,el('small',[eco,e.path||'',DEPS_SOURCE_WORDS[e.source]||e.source,e.note||'',e.error||''].filter(Boolean).join(' · '),'muted'));
  for(const v of e.vulns||[]){
    const line=el('small',undefined,v.muted?'muted deps-issue muted-issue':'deps-issue');
    const id=v.link&&/^https:\/\/osv\.dev\//.test(v.link)?Object.assign(el('a',v.id),{href:v.link,target:'_blank',rel:'noopener noreferrer'}):el('span',v.id);
    line.append(pill(v.severity,v.muted?'neutral':(DEPS_SEVERITY_KIND[v.severity]||'neutral')),' ',id);
    const rest=[(v.aliases||[]).filter(a=>a.startsWith('CVE-')).join(', '),v.summary||'',v.fixed?'fixed in '+v.fixed:'no fixed version named',v.muted?'muted':''].filter(Boolean).join(' · ');
    line.append(' '+rest);
    if(edit){
      const b=el('button',v.muted?'Unmute':'Mute','link-button');b.type='button';
      b.onclick=busyHandler(b,async()=>{await api('deps_mute',{project_id:project,entry_id:e.id,vuln_id:v.id,muted:!v.muted});await renderDeps()});
      line.append(' ',b);
    }
    info.append(line);
  }
  row.append(info);
  if(edit){
    const act=el('span',undefined,'row-actions');
    const change=el('button','Edit','sm');change.type='button';
    change.onclick=()=>{const f=depsAddFormFill(e);if(f)f.scrollIntoView({block:'nearest'})};
    const rm=el('button','Remove','sm');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Take ${e.name} off the list?`,text:e.source==='file'?'It comes back at the next check while its file still lists it.':'',yes:'Take it off',danger:true}))return;await api('deps_entry_remove',{project_id:project,entry_id:e.id});await renderDeps()});
    act.append(change,rm);row.append(act);
  }
  return row;
}
function depsAddForm(g,project){
  const box=el('details',undefined,'deps-add');box.id='deps-add';
  box.append(el('summary','Add or change a dependency'));
  const eco=gitSelect('deps-ecosystem',(g.ecosystems||[]).map(x=>[x.id,x.name]),'pypi');
  const name=gitInput('deps-name','text',200,'');name.placeholder='requests, react, serde, group:artifact';
  const ver=gitInput('deps-version','text',80,'');ver.placeholder='2.32.3 or ^1.2';
  const path=gitInput('deps-path','text',300,'');path.placeholder='requirements.txt (optional)';
  const note=gitInput('deps-note','text',300,'');note.placeholder='optional';
  const id=document.createElement('input');id.type='hidden';id.id='deps-entry-id';
  const p1=el('div',undefined,'field-pair');p1.append(gitField('Kind',eco),gitField('Name',name));
  const p2=el('div',undefined,'field-pair');p2.append(gitField('Version in use',ver),gitField('Declared in',path));
  const save=el('button','Save','primary sm');save.type='button';save.id='deps-entry-save';
  save.onclick=busyHandler(save,async()=>{
    const entry={ecosystem:eco.value,name:name.value.trim(),version:ver.value.trim(),path:path.value.trim(),note:note.value.trim()};
    if(id.value)entry.id=id.value;
    await api('deps_entry_set',{project_id:project,entry});await renderDeps();notice(id.value?'Changed. The hub no longer changes it from files or scans.':'Added.');
  });
  const act=el('div',undefined,'actions start');act.append(save);
  box.append(p1,p2,gitField('Note',note),id,act,el('p','A dependency you add or change stays as you wrote it: files and scans do not change it. Maven names are group:artifact and Packagist names vendor/package; "Other" is listed without lookups.','muted small-note'));
  return box;
}
function depsAddFormFill(e){
  const box=$('deps-add');if(!box)return null;
  box.open=true;$('deps-ecosystem').value=e.ecosystem;$('deps-name').value=e.name;$('deps-version').value=e.version||'';
  $('deps-path').value=e.path||'';$('deps-note').value=e.note||'';$('deps-entry-id').value=e.id;
  return box;
}
function depsSettings(g,project,edit){
  const s=g.settings,box=el('details',undefined,'deps-settings');box.id='deps-settings';
  box.append(el('summary','When it checks and what it tells you'));
  const on=gitSelect('deps-on',[['off','Off'],['on','On']],s.on?'on':'off');
  const check=gitSelect('deps-check',[['save','After each save'],['schedule','On a schedule'],['both','After each save and on a schedule'],['manual','Only when I press Check now']],s.check);
  const pair=el('div',undefined,'field-pair');pair.append(gitField('Dependency checks',on),gitField('Check',check));
  const sched=gitInput('deps-schedule','text',60,s.schedule||'');sched.placeholder='daily 06:00, every 12h, mon,thu 18:00';
  const quiet=gitInput('deps-quiet','number',3,String(s.quiet));quiet.min='0';quiet.max='120';
  const pair2=el('div',undefined,'field-pair');pair2.append(gitField('Schedule'+(g.schedule_words?` (now: ${g.schedule_words})`:''),sched),gitField('Minutes after a save before checking',quiet));
  const alert=gitSelect('deps-alert',[['security','New known security issues'],['all','New security issues and newer versions'],['off','Nothing (the list still shows them)']],s.alert);
  const [filesRow,files]=gitCheck('deps-from-files',"Read the project's own manifests at each check ("+(g.readable||[]).join(', ')+')',s.from_files!==false);
  box.append(pair,pair2,gitField('Alert me about',alert),filesRow,
    el('p','Each check looks up the newest version of every dependency in its registry (PyPI, npm, crates.io, the Go proxy, RubyGems, Packagist, NuGet, Maven Central) and asks the OSV advisory database which known issues affect the version in use. Only package names and versions are sent, and only once checks are on. Alerts go to the destinations that chose Dependency checks (Settings, Alerts); waiting a few minutes after a save means a save sent in parts is checked once.','muted small-note'));
  if(!edit){for(const c of box.querySelectorAll('select,input,textarea'))c.disabled=true;return box}
  const save=el('button','Save','primary sm');save.type='button';save.id='deps-save';
  save.onclick=busyHandler(save,async()=>{
    const q=parseInt(quiet.value,10);
    const settings={on:on.value==='on',check:check.value,schedule:sched.value.trim(),quiet:Number.isFinite(q)?q:5,alert:alert.value,from_files:files.checked};
    try{settings.tz=Intl.DateTimeFormat().resolvedOptions().timeZone||'';settings.utc_offset=-new Date().getTimezoneOffset()}catch(_){}
    await api('deps_set',{project_id:project,settings});await renderDeps();notice(settings.on&&!s.on?'Saved. A first check runs now.':'Saved.');
  });
  const act=el('div',undefined,'actions start');act.append(save);box.append(act);
  return box;
}
