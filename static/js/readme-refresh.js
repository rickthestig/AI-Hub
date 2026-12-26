/* README refresh on version rises (hub 1.84.0, hubstore/readme_refresh.py): the project Settings tab's panel. When a save raises the project's
   version (by default the minor number), the hub puts a README refresh on the agent board, and the Git link holds its push until the refresh is
   saved, or a rebuild the refresh asked for. The owner turns it on or off, picks the trigger, the version file and the README files, whether
   the push waits, whether a rebuild goes straight to an agent or asks first, and writes guidance for the README; and can refresh now, send
   the push without waiting, or answer a refresh that asks for a rebuild.
   1.88.0: a refresh makes minor edits; a full README run (pictures and all) happens when the refresh judges a big feature came in, when the
   owner ticks the box for the next refresh, or with Full README run now. The refresh also writes the commit message for the version's push
   and the version's release notes (docs/readme-refresh.md).
   1.306.4: once a set number of versions has passed, a refresh also condenses the README; Condense now does it at once. */
const RR_STATE_KIND={waiting:'neutral',pending:'info',refreshing:'info',asking:'warning',rewriting:'info',done:'success',skipped:'neutral',cancelled:'neutral',off:'neutral'};
async function renderReadmeRefresh(){
  const box=$('readme-refresh'),panel=$('readme-refresh-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('readme_refresh_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('readme_refresh_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('readme_refresh_set',w);
  box.replaceChildren(...readmeRefreshView(g,project,edit));
  const rl=$('readme-runs');if(rl&&typeof fold==='function')fold(rl,{keep:3,noun:'refreshes',key:'readme-runs'});
}
function readmeSize(n){return n<1024?n+' bytes':Math.round(n/1024)+' KB'}
function readmeCondenseFact(g){
  const d=g.condense,after=g.settings.condense_after;
  if(!d||!g.on||!after||!g.version)return '';
  if((g.runs||[]).some(r=>r.condense&&['pending','waiting','refreshing','asking','rewriting'].includes(r.state)))return 'it is being condensed';   // 1.306.5
  const last=d.version?`last condensed for ${d.version}`:'';
  if(d.due)return [last,'the next refresh also condenses it'].filter(Boolean).join(', ');
  if(d.versions>=after)return `condensed once it is longer than ${readmeSize(d.least)}`;
  const left=after-d.versions;
  return (last?last+', again':'condensed')+` after ${left} more version${left===1?'':'s'}`;
}
function readmeRefreshView(g,project,edit){
  const s=g.settings,out=[];
  const facts=[g.on?'On':'Off',g.why!=='on'&&g.why!=='off'?g.why:''];
  facts.push(g.version?`version ${g.version}`+(g.version_file?` in ${g.version_file}`:''):'no version found yet');
  if(g.refreshed_version)facts.push(`README last brought up to date for ${g.refreshed_version}`);
  if(g.holds_push)facts.push('the push to Git waits for it');
  const cond=readmeCondenseFact(g);if(cond)facts.push(cond);
  out.push(el('p',facts.filter(Boolean).join(' · '),'muted small-note'));
  const asking=(g.runs||[]).find(r=>r.state==='asking');
  if(asking){
    const ask=el('div',undefined,'readme-ask');
    ask.append(el('p',`The refresh for ${asking.to_version||'this version'} says the README needs a full run`+(asking.why?': '+asking.why:'.')+' The push to Git waits for your answer.','small-note'));
    if(edit){
      const act=el('div',undefined,'actions start');
      const yes=el('button','Do a full run','primary sm');yes.type='button';yes.id='readme-rebuild';
      const no=el('button','Leave it as refreshed','sm');no.type='button';no.id='readme-leave';
      yes.onclick=busyHandler(yes,async()=>{await api('readme_refresh_rewrite',{project_id:project,run_id:asking.id,rebuild:true});await renderReadmeRefresh();notice('The full README run is on the agent board.')});
      no.onclick=busyHandler(no,async()=>{await api('readme_refresh_rewrite',{project_id:project,run_id:asking.id,rebuild:false});await renderReadmeRefresh();notice('Left as refreshed. The push to Git can go.')});
      act.append(yes,no);ask.append(act);
    }
    out.push(ask);
  }
  if(edit){
    const act=el('div',undefined,'actions start');
    const now=el('button','Refresh now','sm');now.type='button';now.id='readme-now';now.disabled=!g.on;
    now.onclick=busyHandler(now,async()=>{await api('readme_refresh_now',{project_id:project});await renderReadmeRefresh();notice('A README refresh is on the agent board.')});
    const full=el('button','Full README run now','sm');full.type='button';full.id='readme-full-now';full.disabled=!g.on;
    full.onclick=busyHandler(full,async()=>{await api('readme_refresh_now',{project_id:project,full:true});await renderReadmeRefresh();notice('A full README run is on the agent board.')});
    const trim=el('button','Condense now','sm');trim.type='button';trim.id='readme-condense-now';trim.disabled=!g.on||!!g.condense&&!g.condense.size;
    trim.title='Shorten the texts for each version and the long feature lists; the sections, links, commands and pictures stay';
    trim.onclick=busyHandler(trim,async()=>{await api('readme_refresh_now',{project_id:project,condense:true});await renderReadmeRefresh();notice('A refresh that condenses the README is on the agent board.')});
    act.append(now,full,trim);
    if(g.holds_push){
      const go=el('button','Send without waiting','sm');go.type='button';go.id='readme-release';
      go.onclick=busyHandler(go,async()=>{if(!await askYesNo({title:'Let the push to Git go without waiting for the README?',text:'The board task goes on; what it saves goes to Git with the next push.',yes:'Send without waiting'}))return;await api('readme_refresh_release',{project_id:project});await renderReadmeRefresh();if(typeof renderGitLink==='function')await renderGitLink();notice('The push no longer waits for the README.')});
      act.append(go);
    }
    out.push(act);
  }
  if(g.runs&&g.runs.length){
    out.push(el('h4','Latest refreshes'));
    const list=el('div',undefined,'rows');list.id='readme-runs';
    for(const r of g.runs){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
      const span=r.to_version?(r.from_version?r.from_version+' to '+r.to_version:r.to_version):'revisions '+r.from_revision+' to '+r.to_revision;
      head.append(pill(r.state,RR_STATE_KIND[r.state]||'neutral'),' ',span);
      if(r.full)head.append(' ',pill('full run','info'));
      if(r.condense)head.append(' ',pill('condense','info'));
      info.append(head,el('small',[r.words,r.condense&&r.size_from&&r.size_to?`README ${readmeSize(r.size_from)} to ${readmeSize(r.size_to)}`:'',r.why||'',r.by==='web'?'asked in the portal':'',ago(r.created)].filter(Boolean).join(' · '),'muted'));
      if(r.commit_subject)info.append(el('small','Commit message: '+r.commit_subject,'muted'));
      row.append(info);list.append(row);
    }
    out.push(list);
  }
  out.push(readmeRefreshSettings(g,project,edit));
  return out;
}
function readmeRefreshSettings(g,project,edit){
  const s=g.settings,box=el('details',undefined,'readme-settings');box.id='readme-settings';
  box.append(el('summary','How it works for this project'));
  const on=gitSelect('readme-on',[['auto','On while linked to Git'],['on','On'],['off','Off']],s.on===null?'auto':s.on?'on':'off');
  const trigger=gitSelect('readme-trigger',[['minor','Minor versions (1.4 to 1.5) and up'],['patch','Every version (1.4.0 to 1.4.1)'],['major','Major versions only (1 to 2)']],s.trigger);
  const pair=el('div',undefined,'field-pair');pair.append(gitField('README refresh',on),gitField('Refresh when the version rises by',trigger));
  const file=gitInput('readme-version-file','text',300,s.version_file);file.placeholder=g.version_file?'found: '+g.version_file:'found by itself';
  const readmes=gitInput('readme-files','text',1000,(s.readmes||[]).join(', '));readmes.placeholder='README.md';
  const pair2=el('div',undefined,'field-pair');pair2.append(gitField('Version file (optional)',file),gitField('README files (comma between them)',readmes));
  const [holdRow,hold]=gitCheck('readme-hold','The push to Git waits until the README is saved',s.hold_push);
  const rewrite=gitSelect('readme-rewrite',[['agent','Put the full run on the board'],['ask','Ask me first'],['never','Only when I ask (box below)']],s.rewrite);
  const [fullRow,fullNext]=gitCheck('readme-full-next','Make the next refresh a full README run (pictures, diagram and all)',!!s.full_next);
  const [msgRow,msg]=gitCheck('readme-commit-message',"The refresh writes the commit message for the version's push",s.commit_message!==false);
  const notes=gitInput('readme-release-notes','text',300,s.release_notes||'');notes.placeholder='empty: no release notes';
  const after=gitInput('readme-condense-after','number',4,String(s.condense_after===undefined?20:s.condense_after));after.min='0';after.max='1000';
  const guide=document.createElement('textarea');guide.id='readme-guidance';guide.maxLength=1500;guide.value=s.guidance||'';
  guide.placeholder='What the README should always get across, for example how the project describes itself.';
  box.append(pair,pair2,holdRow,gitField('When the refresh says a big feature needs a full README run',rewrite),fullRow,msgRow,
    gitField('Condense the README after this many versions (0: only when I press Condense now)',after),gitField('Release notes file ({version} becomes the version)',notes),gitField('Guidance for the README',guide),
    el('p','The version is read from the file you name, or from the first of VERSION, package.json, pyproject.toml, Cargo.toml, setup.py or a Python file\'s VERSION or __version__. An agent on the board makes minor edits to keep the README current with what changed since the last refresh, writes the release notes and the commit message, and says whether a big feature calls for a full README run; a full run goes to a supervisor-tier agent, which brings back the pictures, diagram, screenshots and short animated tours. Screenshots need an agent on a computer that can run a browser. A condense shortens the texts for each version and the long feature lists, keeps every section, command, link and picture, and moves what stands nowhere else to docs/readme-archive.md; text between <!-- readme:keep --> and <!-- /readme:keep --> is never touched. Without a Git link nothing waits; the refresh still runs when it is on.','muted small-note'));
  if(!edit){for(const c of box.querySelectorAll('select,input,textarea'))c.disabled=true;return box}
  const save=el('button','Save','primary sm');save.type='button';save.id='readme-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={on:on.value==='auto'?null:on.value==='on',trigger:trigger.value,version_file:file.value.trim(),
      readmes:readmes.value.split(',').map(x=>x.trim()).filter(Boolean),hold_push:hold.checked,rewrite:rewrite.value,guidance:guide.value.trim(),
      full_next:fullNext.checked,commit_message:msg.checked,release_notes:notes.value.trim(),condense_after:/^\d+$/.test(after.value.trim())?+after.value:s.condense_after};
    await api('readme_refresh_set',{project_id:project,settings});await renderReadmeRefresh();notice('Saved.');
  });
  const act=el('div',undefined,'actions start');act.append(save);box.append(act);
  return box;
}
