/* The two-way Git link (hub 1.60.0, hubstore/git_link.py): the project Settings tab's panel. Link the project to a GitHub, GitLab or Azure DevOps branch,
   then hub saves become commits under the saver's name, Git's commits come back as revisions, agents that may only propose open pull requests,
   and deploys can wait for the checks on their commit. The owner sets who may commit, propose or nothing at all (by key, computer, agent and,
   on a hub for more than one person, person or group). The token is sealed on the hub and never shown again. */
// 1.81.0: the choices say where a save goes: a key set to propose has its saves turned away from the hub, and only a merged pull request brings them back
const GIT_ACTION_WORDS={commit:'Save on the hub (Git gets them as commits)',propose:'Pull request only (nothing saved on the hub)',block:'No saves at all'};
const GIT_STATE_WORDS={passed:'Checks passed',failed:'Checks failed',pending:'Checks running',none:'No checks',unread:'Checks cannot be read',not_sent:'Not in Git yet'};
const GIT_FORGES={github:'GitHub',gitlab:'GitLab',azure:'Azure DevOps'};   // 1.330.0
function gitForge(g){return GIT_FORGES[g.provider]||'Git'}
function gitField(text,control){const l=el('label',text);l.append(control);return l}
function gitInput(id,type,max,value){const i=document.createElement('input');i.id=id;i.type=type||'text';if(max)i.maxLength=max;i.autocomplete=type==='password'?'new-password':'off';i.spellcheck=false;if(value!==undefined&&value!==null)i.value=value;return i}
function gitSelect(id,options,value){const s=el('select',undefined,'sm');s.id=id;for(const [v,t] of options){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}return s}
function gitCheck(id,label,checked){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!checked;const l=el('label');l.append(i,' '+label);return [l,i]}
function gitLinkOut(url,text){   // only the forge's own web address, never a page the hub was told to show
  if(typeof url!=='string'||!/^https?:\/\//.test(url))return el('span',text);
  const a=el('a',text);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;
}
async function renderGitLink(){
  const box=$('git-link'),panel=$('git-link-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('git_link_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('git_link_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('git_link_set',w);
  box.replaceChildren(...(g.linked?gitLinked(g,project,edit):gitNew(g,project,edit)));
  if(typeof renderGitWork==='function'&&g.linked)renderGitWork().catch(()=>{});   // hub 1.245.0: issues, failed checks and pull requests as work (static/js/git-work.js)
  const rl=$('git-requests');if(rl&&typeof fold==='function')fold(rl,{keep:4,noun:'pull requests',key:'git-requests'});
}
function gitNew(g,project,edit){
  const out=[el('p','Not linked. Link this project to a branch on GitHub, GitLab or Azure DevOps: each save becomes a commit under the name of who saved it, commits made in Git come back here as revisions, and agents you allow only to propose open pull requests instead. Once linked, issues, failed checks and comments on pull requests there can become work for your agents too, if you switch that on.','muted small-note')];
  if(!edit)return out;
  const provider=gitSelect('git-provider',Object.entries(GIT_FORGES),'github');
  const repo=gitInput('git-repo','text',200),branch=gitInput('git-branch','text',200,'main'),token=gitInput('git-token','password',500),folder=gitInput('git-folder','text',200);
  repo.placeholder='owner/name';folder.placeholder='all of it';
  const pair=el('div',undefined,'field-pair');pair.append(gitField('Repository',repo),gitField('Branch',branch));
  const pair2=el('div',undefined,'field-pair');pair2.append(gitField('Token',token),gitField('Only this folder of the repository (optional)',folder));
  const help=el('p','',`muted small-note`);help.id='git-token-help';
  const say=()=>{help.textContent=provider.value==='azure'?'Azure DevOps: a personal access token for the one organization, with Code: Read & write. Add Build: Read to have failed builds seen, and Work Items: Read to take work items as work. Put the address of the repository as your browser shows it, or its three names. The branch must already have a commit.':provider.value==='github'?'GitHub: a fine-grained token for this repository with Contents and Pull requests read and write, and Commit statuses and Checks read. Add Workflows read and write if the project has .github/workflows files. The branch must already have a commit.':'GitLab: a project or personal access token with the api scope, from someone with the Developer role or higher. The branch must already have a commit.';repo.placeholder={github:'owner/name',azure:'organization/project/repository'}[provider.value]||'group/name or project id';api_.placeholder={github:'https://git.example.com/api/v3',azure:'https://azure.example.com/tfs'}[provider.value]||'https://git.example.com/api/v4'};
  provider.onchange=say;
  const more=el('details');more.append(el('summary','Your own server (GitHub Enterprise, self-managed GitLab or Azure DevOps Server)'));
  const api_=gitInput('git-api','url',300);say();
  const [localRow,local]=gitCheck('git-allow-local','The server is on my own network',false);
  more.append(gitField('API address',api_),localRow);
  const multi=g.mode==='multi';
  const note=el('p',multi?'On a hub for more than one person, your keys commit and other people\'s keys propose by default, and pull requests merge only after their checks pass. You can change both once it is linked.':'Your keys and agents save on the hub by default, and their saves go to Git as commits. Once it is linked you can make some of them open pull requests instead (their saves then do not land on the hub), or keep them from saving at all.','muted small-note');
  const go=el('button','Link to Git','primary sm');go.type='button';go.id='git-link-go';
  go.onclick=busyHandler(go,async()=>{
    if(!repo.value.trim()||!branch.value.trim()||!token.value.trim())throw Error('Fill in the repository, the branch and the token.');
    await api('git_link_set',{project_id:project,provider:provider.value,repo:repo.value.trim(),branch:branch.value.trim(),token:token.value.trim(),folder:folder.value.trim(),api:api_.value.trim(),allow_local:local.checked});
    token.value='';notice('Linked. The hub compares both sides now; files only one side has are copied to the other.');await renderGitLink();
  });
  const act=el('div',undefined,'actions start');act.append(go);
  out.push(gitField('Where',provider),pair,pair2,help,more,note,act);
  return out;
}
function gitLinked(g,project,edit){
  const out=[];
  const where=el('p');where.append('Linked to ',gitLinkOut(g.web,g.repo),' on branch ',el('strong',g.branch),g.folder?' (folder '+g.folder+')':'',' at '+gitForge(g)+'.');
  out.push(where);
  const facts=[];
  facts.push(g.state==='paused'?(g.why==='conflict'?'Paused: the same lines changed on both sides':'Paused by you'):'On');
  facts.push(g.behind?`${g.behind} revision${g.behind===1?'':'s'} not in Git yet`:'Git has the latest revision');
  if(g.last_ok)facts.push('last look '+ago(g.last_ok));
  if(g.open_requests)facts.push(`${g.open_requests} open pull request${g.open_requests===1?'':'s'}`);
  if(g.waiting_for_checks)facts.push(`${g.waiting_for_checks} deploy${g.waiting_for_checks===1?'':'s'} waiting for checks`);
  out.push(el('p',facts.join(' · '),'muted small-note'));
  const offer=gitOfferNote(g.offer);if(offer)out.push(el('p',offer,'small-note'));
  const stage=gitStageNote(g.stage,g.branch);if(stage)out.push(stage);   // 1.86.0
  if(g.readme&&!(g.offer&&g.offer.status==='readme'))out.push(el('p','Nothing goes to Git until the README refresh'+(g.readme.to_version?' for '+g.readme.to_version:'')+' is saved (see README refresh below).','small-note'));   // 1.84.0
  if(!g.token)out.push(el('p','The hub can no longer open this link\'s token (its key changed). Paste the token again below.','small-note'));
  if(g.last_error)out.push(el('p','Last problem: '+g.last_error+(g.fails>1?` (${g.fails} times in a row; the hub keeps trying, more slowly)`:''),'small-note'));
  if(edit){
    const act=el('div',undefined,'actions start');
    const sync=el('button','Look now','sm');sync.type='button';sync.id='git-sync';
    sync.onclick=busyHandler(sync,async()=>{await api('git_link_sync_now',{project_id:project});await renderGitLink();notice('Looked at the branch.')});
    const pause=el('button',g.state==='paused'?'Resume':'Pause','sm');pause.type='button';pause.id='git-pause';
    pause.onclick=busyHandler(pause,async()=>{await api('git_link_pause',{project_id:project,paused:g.state!=='paused'});await renderGitLink();notice(g.state==='paused'?'Resumed. The hub compares both sides again.':'Paused. Nothing crosses until you resume.')});
    const drop=el('button','Unlink','danger-ghost sm');drop.type='button';drop.id='git-unlink';
    drop.onclick=busyHandler(drop,async()=>{if(!await askYesNo({title:'Unlink this project from Git?',text:'Nothing changes in Git or in the hub\'s files; open pull requests stay open there, and deploys that waited only for checks go now.',yes:'Unlink project',danger:true}))return;await api('git_link_remove',{project_id:project});await renderGitLink();notice('Unlinked.')});
    act.append(sync,pause,drop);out.push(act);
  }
  if(g.conflict_files&&g.conflict_files.length){
    const c=el('div',undefined,'git-conflicts');c.append(el('h4','Changed on both sides'));
    for(const f of g.conflict_files)c.append(el('div',f.path+' · '+f.why+(f.keep?' · keeping '+(f.keep==='hub'?'the hub\'s':'Git\'s'):''),'small-note'));
    if(edit){
      const act=el('div',undefined,'actions start');
      const hub=el('button','Keep the hub\'s','sm');hub.type='button';hub.id='git-keep-hub';
      const git=el('button','Take Git\'s','sm');git.type='button';git.id='git-keep-git';
      hub.onclick=busyHandler(hub,async()=>{if(!await askYesNo({title:'Keep the hub\'s version?',text:'Send the hub\'s version of these files to Git, replacing what Git has?',yes:'Keep the hub\'s'}))return;await api('git_link_resolve',{project_id:project,keep:'hub'});await renderGitLink();notice('Settled: the hub\'s version goes to Git.')});
      git.onclick=busyHandler(git,async()=>{if(!await askYesNo({title:'Take Git\'s version?',text:'Bring Git\'s version of these files into the hub as a new revision? The hub\'s version stays in its history.',yes:'Take Git\'s'}))return;await api('git_link_resolve',{project_id:project,keep:'git'});await renderGitLink();notice('Settled: Git\'s version comes into the hub.')});
      act.append(hub,git);c.append(act);
    }
    out.push(c);
  }
  if(g.settled_files&&g.settled_files.length){const n=g.settled_files.length;out.push(el('p',`${n} file${n===1?'':'s'} you settled ${n===1?'waits':'wait'} for the next sync to carry over the version you kept. Your choice holds until then.`,'muted small-note'))}   // 1.85.1
  const twins=g.skipped_names||[],large=(g.skipped||[]).filter(x=>!twins.includes(x)),some=l=>l.slice(0,10).join(', ')+(l.length>10?` and ${l.length-10} more`:'');
  if(large.length)out.push(el('p','Left in Git (too large for the hub): '+some(large),'muted small-note'));
  if(twins.length)out.push(el('p','Left in Git (the name differs from another file\'s only in capital letters, and Windows and macOS keep only one of them): '+some(twins)+'. Rename one of them in Git and it comes in.','muted small-note'));
  const work=el('div',undefined,'git-work');work.id='git-work';work.hidden=true;out.push(work);   // 1.245.0
  out.push(gitRules(g,project,edit),gitChecks(g,project,edit),gitStage(g,project,edit),gitSign(g,project,edit));   // 1.86.0
  if(g.requests&&g.requests.length){
    out.push(el('h4','Pull requests from the hub'));
    const list=el('div',undefined,'rows');list.id='git-requests';
    for(const r of g.requests){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
      head.append(pill(r.state,r.state==='merged'?'success':r.state==='open'?'info':'neutral'),' ',gitLinkOut(r.url,(r.number?'#'+r.number+' ':'')+r.title));
      info.append(head,el('small',[r.asked_by?'asked by '+r.asked_by:'',r.checks?GIT_STATE_WORDS[r.checks.state]||r.checks.state:'',r.decided_by?'decided by '+r.decided_by:'',r.error||'',ago(r.created)].filter(Boolean).join(' · '),'muted'));
      row.append(info);list.append(row);
    }
    out.push(list);
    if(g.requests.some(r=>r.state==='open'))out.push(el('p','Approve or decline open ones in Settings, Approvals, or at '+gitForge(g)+'.','muted small-note'));
  }
  if(edit){
    const t=el('details');t.append(el('summary','Change the token'));
    const token=gitInput('git-token-new','password',500);
    const save=el('button','Save the token','sm');save.type='button';
    save.onclick=busyHandler(save,async()=>{if(!token.value.trim())throw Error('Paste the new token first.');await api('git_link_set',{project_id:project,token:token.value.trim()});token.value='';await renderGitLink();notice('Saved. The old token is gone from the hub.')});
    const act=el('div',undefined,'actions start');act.append(save);
    t.append(gitField('New token',token),act);out.push(t);
  }
  return out;
}
function gitOfferNote(o){   // 1.63.0: the link asks before sending (push offer); 1.81.0: once per version
  if(!o||typeof o!=='object')return '';
  const r=o.version?'Version '+o.version:'Revision '+o.revision,m=o.quiet===1?'1 minute':o.quiet+' minutes',rev=o.version?` (revision ${o.revision})`:'';
  return {offered:r+rev+' passed and waits for your yes in Settings, Approvals, to go to Git.',approved:r+rev+' was approved and is on its way to Git.',
    deploying:r+' goes to Git after '+(o.version?`its newest revision, ${o.revision},`:'it')+' passes on the project\'s home computers and nothing newer is saved for '+m+'.',
    quiet:r+rev+' passed. It is offered '+(o.at?'at '+new Date(o.at*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}):'soon')+' unless something newer is saved first.',
    same_version:`Git already has version ${o.version}. Revision ${o.revision} keeps that version, so it goes to Git with the next version.`,
    declined:'You declined '+r.toLowerCase()+rev+'. The next revision that passes asks again.',
    readme:'The push to Git waits for the README refresh'+(o.readme&&o.readme.to_version?' for '+o.readme.to_version:'')+' (see README refresh below).'}[o.status]||'';
}
function gitRules(g,project,edit){
  const s=g.settings,ch=g.choices,multi=g.mode==='multi',box=el('div',undefined,'git-rules');box.id='git-rules';
  box.append(el('h4','Who may change the code'));
  box.append(el('p',multi?'Your keys and other people\'s keys each get a default. Rules below are for one key, computer, agent, person or group; the strictest rule that matches wins. The portal is never stopped.':'Your keys and agents get a default. Rules below are for one key, computer or agent; the strictest rule that matches wins. The portal is never stopped. Agent rules use the name the agent gives its status.','muted small-note'));
  box.append(el('p','Save on the hub: saves land here as usual, and the link sends them to Git as commits (after your yes when it asks first). Pull request only: a save from here is turned away, and the agent opens a pull request on '+gitForge(g)+' instead; the change reaches the hub only once someone merges it there. It is not a check that lets good saves through. No saves at all: nothing from here changes this project.','muted small-note'));
  const actions=Object.entries(GIT_ACTION_WORDS);
  const owner=gitSelect('git-owner',actions,s.owner),people=multi?gitSelect('git-people',actions,s.people):null;
  const defaults=el('div',undefined,multi?'field-pair':'');defaults.append(gitField(multi?'Your keys':'Every key and agent',owner));if(people)defaults.append(gitField('Other people\'s keys',people));
  box.append(defaults);
  const rules=(s.rules||[]).map(r=>({...r}));
  const labels={};for(const k of ['keys','computers','agents','people','groups'])for(const o of ch[k]||[])labels[o.subject]=o.label;
  const list=el('div',undefined,'rows');
  const draw=()=>{
    list.replaceChildren();
    if(!rules.length)list.append(el('p','No rules for single keys, computers or agents yet.','muted small-note'));
    rules.forEach((r,i)=>{
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
      const [kind]=r.subject.split(':');
      info.append(el('strong',(labels[r.subject]||r.subject.slice(kind.length+1))),el('small',' '+kind+(r.note?' · '+r.note:''),'muted'));
      const pick=gitSelect('',actions,r.action);pick.disabled=!edit;pick.setAttribute('aria-label','What it may do');pick.onchange=()=>{r.action=pick.value};
      acts.append(pick);
      if(edit){const x=el('button','Remove','danger-ghost sm');x.type='button';x.onclick=()=>{rules.splice(i,1);draw()};acts.append(x)}
      row.append(info,acts);list.append(row);
    });
  };
  draw();box.append(list);
  if(!edit){owner.disabled=true;if(people)people.disabled=true;return box}
  const who=el('select',undefined,'sm');who.id='git-rule-subject';who.setAttribute('aria-label','Who the rule is for');
  const groupsOf={keys:'Keys',computers:'Computers',agents:'Agents',people:'People',groups:'Groups'};
  for(const [k,name] of Object.entries(groupsOf)){
    const items=ch[k]||[];if(!items.length)continue;
    const og=document.createElement('optgroup');og.label=name;for(const o of items)og.append(new Option(o.label,o.subject));who.append(og);
  }
  const agent=gitInput('git-rule-agent','text',64);agent.placeholder='or an agent\'s name';
  const what=gitSelect('git-rule-action',actions,'propose');
  const add=el('button','Add rule','sm');add.type='button';add.id='git-rule-add';
  add.onclick=run(()=>{
    const subject=agent.value.trim()?'agent:'+agent.value.trim():who.value;
    if(!subject)throw Error('Pick who the rule is for.');
    const had=rules.find(r=>r.subject===subject);if(had)had.action=what.value;else rules.push({subject,action:what.value});
    if(agent.value.trim())labels[subject]=agent.value.trim();
    agent.value='';draw();
  });
  const addRow=el('div',undefined,'actions start git-rule-add');addRow.append(who,agent,what,add);
  const save=el('button','Save who may change the code','primary sm');save.type='button';save.id='git-rules-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={owner:owner.value,rules:rules.map(r=>({subject:r.subject,action:r.action,...(r.note?{note:r.note}:{})}))};
    if(people)settings.people=people.value;
    await api('git_link_set',{project_id:project,settings});await renderGitLink();notice('Saved. It applies to the next save.');
  });
  const act=el('div',undefined,'actions start');act.append(save);
  box.append(addRow,act);
  return box;
}
function gitChecks(g,project,edit){
  const s=g.settings,box=el('div',undefined,'git-checks');box.id='git-checks';
  box.append(el('h4','Checks, merging and commits'));
  const push=gitSelect('git-push',[['each_save','Each save, at once'],['offer','Ask me after it passes']],s.push||'each_save');
  const quiet=gitInput('git-quiet','number',null,s.quiet);quiet.min=0;quiet.max=1440;
  const pair0=el('div',undefined,'field-pair');pair0.append(gitField('Send the hub\'s saves to Git',push),gitField('Nothing newer for (minutes)',quiet));
  const by=gitSelect('git-push-by',[['version','Once for each version'],['revision','After each revision']],s.push_by||'version');   // hub 1.81.0
  const vfile=gitInput('git-version-file','text',200,s.version_file||'');vfile.placeholder='found by itself';
  const pairV=el('div',undefined,'field-pair');pairV.append(gitField('When asking, ask',by),gitField('File that names the version',vfile));
  const pushNote=el('p','Asking: a revision passes when it went live on the project\'s home computers (with no home computer, when it is saved). Then Settings, Approvals asks before it goes to Git. Once for each version: it asks when the project\'s version changed and its newest revision passed, so one yes sends the whole version; revisions that keep a version Git already has go with the next one. The version is read from that file, or else from VERSION, package.json, pyproject.toml and the like, or a VERSION line in a .py file at the top; with none, it asks for each revision. Commits made in Git still come in on their own. Not together with the deploy wait for checks.','muted small-note');
  const [gateRow,gate]=gitCheck('git-ci-gate','Deploys to home computers wait for the checks on their commit',s.ci_gate);
  const noCi=gitSelect('git-no-ci',[['allow','send it anyway'],['hold','keep it waiting for you']],s.no_ci);
  const grace=gitInput('git-ci-grace','number',null,s.ci_grace);grace.min=0;grace.max=1440;
  const pair=el('div',undefined,'field-pair');pair.append(gitField('When no checks report',noCi),gitField('within (minutes)',grace));
  const [mergeRow,toMerge]=gitCheck('git-ci-to-merge','A pull request merges only after its checks pass',s.ci_to_merge);
  const method=gitSelect('git-merge-method',[['merge','Merge commit'],['squash','Squash'],['rebase','Rebase']],s.merge_method);
  const clash=gitSelect('git-on-conflict',[['pause','Pause and ask me'],['hub','The hub\'s version wins'],['git','Git\'s version wins']],s.on_conflict);
  const pair2=el('div',undefined,'field-pair');pair2.append(gitField('How a pull request merges',method),gitField('When the same lines changed on both sides',clash));
  const name=gitInput('git-author-name','text',100,s.author_name),email=gitInput('git-author-email','email',200,s.author_email);
  name.placeholder='your hub name';email.placeholder='a no-reply address';
  const pair3=el('div',undefined,'field-pair');pair3.append(gitField('Commit author for your keys',name),gitField('Author email',email));
  const [whoRow,who]=gitCheck('git-who-trailers','Add which agent and key saved it to each commit message',s.who_trailers);
  const ex=document.createElement('textarea');ex.id='git-exclude';ex.value=(s.exclude||[]).join('\n');ex.placeholder='build/\n*.log';ex.spellcheck=false;
  const poll=gitInput('git-poll','number',null,s.poll);poll.min=30;poll.max=3600;
  box.append(pair0,pairV,pushNote,gateRow,pair,mergeRow,pair2,pair3,whoRow,gitField('Files that never cross (one pattern a line)',ex),gitField('Seconds between looks at the branch',poll));
  box.append(el('p','Keys, passwords, databases, ZIP files and the hub\'s own files never cross, whatever this says.','muted small-note'));
  if(!edit){for(const i of box.querySelectorAll('input,select,textarea'))i.disabled=true;return box}
  const save=el('button','Save these','primary sm');save.type='button';save.id='git-checks-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={push:push.value,push_by:by.value,version_file:vfile.value.trim(),quiet:Math.round(+quiet.value||0),ci_gate:gate.checked,no_ci:noCi.value,ci_grace:Math.round(+grace.value||0),ci_to_merge:toMerge.checked,merge_method:method.value,on_conflict:clash.value,
      author_name:name.value.trim(),author_email:email.value.trim(),who_trailers:who.checked,exclude:ex.value.split('\n').map(x=>x.trim()).filter(Boolean),poll:Math.round(+poll.value||60)};
    await api('git_link_set',{project_id:project,settings});await renderGitLink();notice('Saved.');
  });
  const act=el('div',undefined,'actions start');act.append(save);box.append(act);
  return box;
}
// 1.86.0: branch mode (the hub's changes wait on a branch for their checks, then merge) and SSH signing of the hub's commits
const GIT_STAGE_WORDS={pending:'waits for its checks',waiting:'waits for its checks',failed:'failed its checks and waits for a fix',no_checks:'got no checks',
  blocked:'could not be merged',closed:'has a pull request someone closed',stale:'is staged again at the next look'};
function gitStageNote(st,branch){
  if(!st||typeof st!=='object')return null;
  const p=el('p',undefined,'small-note');
  p.append('Revision '+st.revision+' is on '+st.branch+' (commit '+st.commit+') and '+(GIT_STAGE_WORDS[st.state]||st.state)+'. It merges into '+branch+' once the checks pass.');
  if(st.detail)p.append(' '+st.detail);
  if(st.request)p.append(' ',gitLinkOut(st.request,'Open the pull request'));
  return p;
}
function gitStage(g,project,edit){
  const s=g.settings,box=el('div',undefined,'git-stage');box.id='git-stage';
  box.append(el('h4','Check on a branch first'));
  const [onRow,on]=gitCheck('git-stage-on','Send the hub\'s changes to a branch of their own first, and merge them into '+g.branch+' only once its checks pass',!!s.stage_branch);
  const name=gitInput('git-stage-branch','text',200,s.stage_branch||'hub/next');
  const gitlab=g.provider==='gitlab';
  const merge=gitSelect('git-stage-merge',gitlab?[['request','Through a merge request']]:[['fast_forward','Move '+g.branch+' to the checked commit'],['request','Through a pull request']],gitlab?'request':(s.stage_merge||'fast_forward'));
  const pair=el('div',undefined,'field-pair');pair.append(gitField('Branch to check on',name),gitField('How it merges',merge));
  box.append(onRow,pair,el('p','Your checks must run on that branch: '+(g.provider==='azure'?'in a pipeline, add it under trigger: branches: include (or run them on pull requests, with a build validation policy)':'in a GitHub workflow, add it under on: push: branches (or run them on pull requests)')+'. When they pass, the hub merges and '+g.branch+' gets the same commit, so a workflow that builds releases from '+g.branch+' runs as usual. If they fail, nothing merges and you get an alert; the next save that fixes it is checked again. Pick the pull request way when '+g.branch+' is protected.','muted small-note'));
  if(!edit){on.disabled=true;name.disabled=true;merge.disabled=true;return box}
  const save=el('button','Save','primary sm');save.type='button';save.id='git-stage-save';
  save.onclick=busyHandler(save,async()=>{
    const b=name.value.trim();if(on.checked&&!b)throw Error('Name the branch to check on, such as hub/next.');
    await api('git_link_set',{project_id:project,settings:{stage_branch:on.checked?b:'',stage_merge:merge.value}});await renderGitLink();
    notice(on.checked?'Saved. The next changes go to '+b+' first.':'Saved. Changes go straight to '+g.branch+' again.');
  });
  const act=el('div',undefined,'actions start');act.append(save);box.append(act);
  return box;
}
function gitSign(g,project,edit){
  if(g.provider!=='github')return el('span');
  const s=g.settings,sg=g.signing||{},box=el('div',undefined,'git-sign');box.id='git-sign';
  box.append(el('h4','Signed commits'));
  const [onRow,on]=gitCheck('git-sign-on','Sign the hub\'s commits with an SSH key',!!s.sign);
  box.append(onRow);
  if(sg.public){
    box.append(el('p','Add this public key to your GitHub account as a Signing Key (Settings, SSH and GPG keys, New SSH key, Key type: Signing Key). The commits\' author email must be verified on that account.','muted small-note'));
    const code=el('code',sg.public);code.id='git-sign-public';const pre=el('pre');pre.append(code);box.append(pre);
    if(sg.fingerprint)box.append(el('p','Fingerprint '+sg.fingerprint,'muted small-note'));
  }
  if(sg.problem)box.append(el('p',sg.problem,'small-note'));
  if(sg.last)box.append(el('p',(sg.last.verified?'GitHub shows commit '+sg.last.commit+' as Verified':'GitHub shows commit '+sg.last.commit+' as Unverified ('+sg.last.reason+')')+(sg.last.at?', '+ago(sg.last.at):'')+'.','muted small-note'));
  const file=gitInput('git-sign-file','text',300,s.signing_key_file||'');file.placeholder='/run/secrets/git_signing_key';
  const key=document.createElement('textarea');key.id='git-sign-key';key.spellcheck=false;key.autocomplete='off';
  key.placeholder=sg.saved_key?'A key is saved. Paste another to replace it.':'-----BEGIN OPENSSH PRIVATE KEY-----';
  box.append(gitField('Key file on the hub\'s server (optional)',file),gitField('Or paste the private key (sealed on the hub, never shown again)',key));
  box.append(el('p','Make a key without a passphrase just for the hub: ssh-keygen -t ed25519 -N "" -C "AI Hub" -f hub_signing. Paste hub_signing here, or put it where the hub can read it and give its path; add hub_signing.pub to GitHub. A key file wins over a pasted key.','muted small-note'));
  if(!edit){on.disabled=true;file.disabled=true;key.disabled=true;return box}
  const save=el('button','Save','primary sm');save.type='button';save.id='git-sign-save';
  save.onclick=busyHandler(save,async()=>{
    const args={project_id:project,settings:{sign:on.checked,signing_key_file:file.value.trim()}};
    if(key.value.trim())args.signing_key=key.value;
    await api('git_link_set',args);key.value='';await renderGitLink();notice(on.checked?'Saved. The next commits are signed.':'Saved.');
  });
  const act=el('div',undefined,'actions start');act.append(save);
  if(sg.saved_key){
    const drop=el('button','Delete the saved key','danger-ghost sm');drop.type='button';drop.id='git-sign-drop';
    drop.onclick=busyHandler(drop,async()=>{if(!await askYesNo({title:'Delete the saved signing key?',text:'Delete the signing key saved on the hub? Signing stops until you add one again.',yes:'Delete key',danger:true}))return;await api('git_link_set',{project_id:project,settings:{sign:false},signing_key:''});await renderGitLink();notice('Deleted the saved key.')});
    act.append(drop);
  }
  box.append(act);
  return box;
}
