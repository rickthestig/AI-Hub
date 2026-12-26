/* One approvals inbox (hub 1.43.0, hubstore/approvals.py): Settings, Approvals. Three panels: what waits for your yes now (deploys, removals,
   computers asking to sign in, hub updates from GitHub since 1.48.0, skill versions and hub-wide memory changes since 1.52.0), the rules that make things wait (deploys hub-wide and per project, removals per project, and on a multi-user
   hub people's deploys and each person's own rules; since 1.52.0 skills, hub-wide memories and trusted keys), and what you decided lately. A skill
   or memory change has Show changes, which opens the diff dialog (history.js) with what a yes would change. Approving and changing a rule ask you to confirm your
   sign-in, like the access settings. A computer's sign-in is approved only with the code its screen shows, so its row opens that box.
   settings-page.js calls approvalsBuild and approvalsLoad; an alert tapped on a phone opens this tab (#approvals). Every top-level name here
   starts with approvals or APPROVALS. The Projects front page shows the same list in a small panel (static/js/approvals-widget.js, hub 1.82.0): it
   uses approvalsRow for its buttons, approvalsLoad repaints it after each decision, and approvalsFocusOn opens this tab at one item. */
const APPROVALS_DEPLOYS=[['auto','At once'],['approve','After I approve each one'],['granted','At once from keys granted to the project, others after I approve']];
const APPROVALS_PEOPLE_DEPLOYS=[['approve','It waits for my yes'],['rule','It follows the project\'s rule']];
const APPROVALS_REVIEW=[['off','Never: changes reach everyone at once'],['others','Changes from people who are not hub maintainers'],['all','Every key\'s changes, except keys you trust']];   // 1.52.0 (hubstore/review_rules.py)
const APPROVALS_BY=[['owner','Only you'],['maintainers','You, and the maintainers of each project (team sign-in, never their own)']];   // 1.44.0: people signed in with team sign-in decide from their own page
function approvalsMinutes(m){return m<60?m+' minutes':m===60?'an hour':m%60?m+' minutes':m/60+' hours'}
function approvalsSelect(id,options,value){
  const s=el('select',undefined,'sm');s.id=id;
  for(const [v,t] of options){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}
  return s;
}
function approvalsProjectPick(id,skip){
  const s=el('select',undefined,'sm');s.id=id;s.setAttribute('aria-label','Project');
  for(const p of (projects||[]).filter(p=>!p.archived&&!skip.has(p.id)))s.append(new Option(p.name,p.id));
  return s;
}
function approvalsBuild(){
  if($('settings-approvals-waiting')||!$('settings-pane-approvals'))return;
  setInterval(()=>{approvalsLook()},30000);   // 1.307.0
  const w=settingsPanel('approvals','settings-approvals-waiting','Waiting for your yes',
    'Oldest first: changes to a project or the hub (deploys, removals, proposed changes, clashes, Git pushes and pull requests, another hub\'s changes, hub updates, skill versions, hub-wide memories), '+
    'what board work needs (plans, lessons, tools, folders, work from an issue) and computers that ask to sign in. Approving asks you to confirm your sign-in.');
  const list=el('div',undefined,'rows');list.id='approvals-waiting';w.append(list);
  const going=el('div');going.id='approvals-by-itself';going.hidden=true;w.append(going);   // 1.241.1: deploys that need no yes
  const r=settingsPanel('approvals','settings-approvals-rules','What waits for your yes','The rules that make an agent, a computer or a person wait for you. Changing one asks you to confirm your sign-in. This portal itself never waits.');
  const rules=el('div');rules.id='approvals-rules';r.append(rules);
  const d=settingsPanel('approvals','settings-approvals-decided','Recently decided','Your latest yes and no answers. The audit trail (Settings, Security) keeps every one.');
  const done=el('div',undefined,'rows');done.id='approvals-decided';d.append(done);
}
function approvalsCount(n){
  if(typeof approvalsWidgetHeard==='function')approvalsWidgetHeard(n);   // 1.307.0
  const b=$('settings-tabs-approvals');if(!b)return;
  b.textContent='Approvals'+(n?` (${n})`:'');b.setAttribute('aria-label',n?`Approvals, ${n} waiting`:'Approvals');
  if(typeof settingsTabs!=='undefined'&&settingsTabs)settingsTabs.move();
}
/* 1.307.0: what waits changed while Settings, Approvals or Home shows an older list (any read of the inbox says it: static/js/waiting-count.js): draw it again,
   but never under somebody who is ticking, typing or reading an open part of it. */
function approvalsHeard(inbox){
  setTimeout(()=>{   // after whoever asked has drawn its own answer
    const ids=[...inbox.waiting.map(i=>i.id)].sort().join('\n'),shown=box=>[...box.querySelectorAll('[data-approval-id]')].map(r=>r.dataset.approvalId).sort().join('\n');
    const list=$('approvals-waiting');approvalsCount(inbox.count);
    if(!list||typeof currentView==='undefined'||currentView!=='settings'||shown(list)===ids)return;
    if(list.contains(document.activeElement)||list.querySelector('input:checked,details[open],[aria-busy=true]')||[...list.querySelectorAll('input:not([type=checkbox]),textarea')].some(i=>i.value))return;   // the next read tries again
    approvalsWaiting(inbox);
  },0);
}
const APPROVALS_GIT_CHECKS={passed:'checks passed',failed:'checks failed',pending:'checks running',none:'no checks reported',unread:'checks cannot be read'};
// hub 1.226.0: the heading and the yes button of the question each kind of approval asks (static/js/ask.js); the long text is built in approvalsRow
const APPROVALS_ASK={deploy:['Approve this deploy?','Approve deploy'],removal:['Allow removals?','Allow removals'],update:['Approve this update?','Approve update'],skill:['Approve this skill version?','Approve skill'],
  memory:['Approve this memory change?','Approve change'],change:['Approve this change?','Approve change'],push:['Send this revision to Git?','Send to Git'],git:['Merge this pull request?','Merge it'],
  tracker:['Start work from this issue?','Start the work'],peer:['Take in these changes?','Take them in'],lesson:['Keep this lesson?','Keep lesson'],folder:['Allow this folder?','Allow folder'],tools:['Approve these tools?','Approve tools'],plan:['Start this plan?','Start']};
/* An item's heading. A lesson's or a suggestion's is its own name (1.258.1): twelve that wait all said "Keep a lesson from board reviews as a memory of ...". */
function approvalsPlain(text){return String(text||'').replace(/(^|[^\w/])\*\*(?=\w)/g,'$1').replace(/([\w.,:;!?)])\*\*(?![\w/*])/g,'$1').replace(/`/g,'')}   // the marks of bold and code out; src/**/*.py stays
function approvalsTitle(item){
  if(item.kind==='lesson'&&item.name)return approvalsPlain(item.name).replace(/^Lesson: /,'');
  return item.what.charAt(0).toUpperCase()+item.what.slice(1);
}
function approvalsRow(item){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  row.dataset.approvalId=item.id;   // 1.82.0: the front page's panel opens this tab at one item (approvalsFocusOn)
  const kinds={deploy:['Deploy','warn'],removal:['Removal','danger'],signin:['Sign-in','warn'],update:['Update','warn'],skill:['Skill','info'],memory:['Memory','info'],git:['Pull request','info'],tracker:['Issue','info'],tools:['Tools','warn'],folder:['Folder','warn'],change:['Change','info'],clash:['Clash','danger'],peer:['Other hub','info'],lesson:['Lesson','info'],plan:['Plan','info']},[word,tone]=kinds[item.kind]||[item.kind,'warn'];
  const content=item.kind==='skill'||item.kind==='memory'||item.kind==='change',push=item.kind==='git'&&item.offer===true;   // 1.63.0: a Git link's push offer
  const what=item.what.charAt(0).toUpperCase()+item.what.slice(1);
  head.append(pill(push?'Git push':word,tone),' ',el('strong',approvalsTitle(item)));
  const facts=[item.project_name,item.asked_by?'asked by '+item.asked_by:'',item.summary?'“'+item.summary+'”':'',ago(item.at)];
  if(content&&item.stale)facts.push(item.kind==='skill'?'another version was published after this one was proposed':item.kind==='change'?`the project moved on to revision ${item.latest} since (it was made on ${item.base_revision}); a yes merges it onto the latest`:'the memory changed after this was proposed');
  if(item.kind==='removal')facts.push(item.for_everyone?'a yes allows removals here for everyone for '+approvalsMinutes(item.allow_minutes):'a yes lets this key remove here for '+approvalsMinutes(item.allow_minutes));
  if(item.checks)facts.push(item.checks.note||APPROVALS_GIT_CHECKS[item.checks.state]||'');   // 1.60.0: the Git link's checks on a pull request or on a deploy's commit
  if(item.live_checks)facts.push(item.live_checks.note||'');   // 1.95.0: checks before going live (static/js/live-checks.js)
  if(item.repair)facts.push(`repair ${item.repair.id}: ${item.repair.words}`+(item.repair.verified_on?` on revision ${item.repair.verified_on}`:'')+(item.repair.reason?` (${item.repair.reason})`:'')+(item.repair.state==='verified'?'':'; a yes cannot land it yet'));   // 1.168.0: a repair's verification (hubstore/maint_fix.py)
  if(item.contracts){const k=item.contracts;   // 1.177.0: who a contract change breaks (hubstore/contracts.py)
    if(k.breaks.length)facts.push('breaks '+k.breaks.map(b=>`${b.project} (${b.tests.join(', ')||b.fields.join(', ')})`).join('; '));
    if(k.unverified.length)facts.push('unverified: '+k.unverified.join(', '));
    if(!k.breaks.length&&!k.unverified.length&&k.ok)facts.push(`its ${k.ok} contract user(s) still find their fields`)}
  if(item.packages&&item.packages.state!=='fine')facts.push(item.packages.words);   // 1.272.0: each package below (static/js/new-packages.js)
  if(item.merge_queue){const q=item.merge_queue;facts.push(`merge queue: ${q.words.toLowerCase()}${q.partner?' ('+q.partner+')':''}`)}   // 1.183.0: where it stands in the project's merge queue (hubstore/merge_queue.py)
  if(item.asked_changes){const s=el('small',undefined,'muted');s.append('You asked for changes ',timeEl(item.asked_changes.at));head.append(' ',pill('Changes asked for','neutral'));info.append(head,el('small',facts.filter(Boolean).join(' · '),'muted'),s)}   // 1.307.0
  else info.append(head,el('small',facts.filter(Boolean).join(' · '),'muted'));
  if(item.packages&&typeof newPackagesList==='function')info.append(...newPackagesList(item.packages,{most:4}));
  if(item.kind==='tracker'){for(const t of [item.excerpt,item.extra?'Added in the comment: '+item.extra:''])if(t)info.append(el('small',t,'muted'))}   // 1.66.0: what the issue asks (the tracker's text, redacted and cut)
  if(item.kind==='tools'){   // 1.87.0: the tools board work needs (hubstore/board_tools.py), each with why, and what is approved already
    for(const x of item.tools||[])info.append(el('small',`${x.name} (${x.kind==='mcp'?'MCP server':x.kind==='network'?'network host':x.kind}): ${x.reason||'no reason given'}${x.broad?'. It can run other code.':''}`,'muted'));
    if(item.already?.length)info.append(el('small','Already approved there: '+item.already.map(x=>x.name).join(', '),'muted'));
    info.append(el('small','Claude Code gets approved commands and MCP servers as allow rules in the task\'s folder; Codex, OpenCode and other agents are not narrowed per project.','muted'));
  }
  if(item.kind==='folder'){   // 1.98.0: a folder outside a board task's own (hubstore/board_folders.py)
    info.append(el('small',`${item.path}: ${item.access==='read'?'read only':'read and change (it may also delete files there)'}. Why: ${item.reason||'no reason given'}`,'muted'));
    info.append(el('small','Claude Code gets it on a computer with client aihub-1.38.0 or newer. Codex and OpenCode run as they are set up on that computer either way.','muted'));
  }
  if(item.kind==='lesson'){   // 1.119.0: a lesson from board reviews (hubstore/lessons.py); Approve keeps it as suggested, Edit opens it on the Board
    info.append(el('small',what+'. '+approvalsPlain(item.text),'muted'));
    if(item.there)info.append(el('small','There now: '+item.there,'muted'));   // 1.253.0: a suggestion that would change a memory
    if(item.suggestion&&item.skill)info.append(el('small',item.old?'Takes this out of the skill: '+item.old:item.moved?'The passage it would change is not in the skill any more: it adds a line':'Adds a line to the skill','muted'));
    if(item.why)info.append(el('small',item.why,'muted'));
    if(item.seen>1&&item.target!=='rule')info.append(el('small',item.suggestion?`It came up ${item.seen} times.`:`Reviews asked for this fix ${item.seen} times.`,'muted'));
  }
  if(item.kind==='signin'){
    const go=el('button','Enter its code','sm');go.type='button';
    go.onclick=()=>{view('connections');setTimeout(()=>{const f=$('signin-code');if(f){if(window.revealIn)revealIn(f);f.focus()}},60)};
    actions.append(go);
  }else if(item.kind==='clash'){   // 1.96.0: picked and landed on the clash screen (static/clashes.html), which shows both sides
    const go=el('a','Open the clash screen','button sm');go.href='static/clashes.html#'+String(item.id).slice(6);actions.append(go);
    const no=el('button','Drop','danger-ghost sm');no.type='button';
    no.onclick=busyHandler(no,async()=>{if(!await askYesNo({title:'Drop this clash?',text:`The incoming change from ${item.asked_by} is not saved, and the agent sees it was dropped.`,yes:'Drop clash',danger:true}))return;await api('approval_decline',{id:item.id});notice('Dropped.');await approvalsLoad()});
    actions.append(no);
  }else if(item.kind==='plan'&&typeof boardPlanOpen==='function'){   // 1.264.0: the leader's tasks for an item, looked at before any of them reaches the board (static/js/board-plan.js)
    info.append(el('small','Its tasks: '+(item.titles||[]).join('; ')+(item.tasks>(item.titles||[]).length?'; and more':''),'muted'));
    const look=el('button','Look at the plan','sm primary');look.type='button';look.onclick=busyHandler(look,()=>boardPlanOpen(item.board_id));actions.append(look);
    if(boardPlanMay()){
      const go=el('button','Start','sm'),no=el('button','Cancel the item','danger-ghost sm');go.type=no.type='button';
      go.onclick=busyHandler(go,async()=>{const [title,yes]=APPROVALS_ASK.plan;if(!await askYesNo({title,text:`${countNoun(item.tasks,'task')} of "${approvalsTitle(item).replace(/^Plan ready: /,'').replace(/, \d+ tasks?$/,'')}" go on the board as they are.`,yes}))return;await api('approval_approve',{id:item.id});notice('Started. Its tasks are on the board.');await approvalsLoad()});
      no.onclick=busyHandler(no,async()=>{if(!await askYesNo({title:'Cancel this item?',text:'None of the plan goes on the board. Back to To do on the item starts it over.',yes:'Cancel item',no:'Keep it',danger:true}))return;await api('approval_decline',{id:item.id});notice('Cancelled.');await approvalsLoad()});
      actions.append(go,no);
    }
  }else{
    const ok=el('button',item.kind==='removal'||item.kind==='folder'?'Allow':'Approve','sm'),no=el('button',item.kind==='removal'?'Dismiss':'Decline','danger-ghost sm');ok.type=no.type='button';
    if((item.kind==='git'||item.kind==='tracker')&&typeof item.url==='string'&&/^https?:\/\//.test(item.url)){const a=el('a','Open it','button sm ghost');a.href=item.url;a.target='_blank';a.rel='noopener noreferrer';actions.append(a)}
    if(item.kind==='lesson'&&typeof lessonsFocus==='function'){const look=el('button','Edit','sm ghost');look.type='button';look.onclick=busyHandler(look,()=>lessonsFocus(item.lesson));actions.append(look)}
    if((item.kind==='tools'||item.kind==='folder')&&typeof boardOpen==='function'){const look=el('button',item.kind==='folder'?'Open the task':'Open or edit','sm ghost');look.type='button';look.onclick=busyHandler(look,()=>boardOpen(item.board_id));actions.append(look)}
    if(content){const look=el('button','Show changes','sm ghost');look.type='button';look.onclick=busyHandler(look,()=>approvalsShowChanges(item));actions.append(look)}
    row.approvalsYes=async()=>{   // 1.307.0: the sign-in comes before the question, so that nobody answers it twice
      await approvalsFresh();   // 1.301.0: true once it is decided; the window that shows the change asks the same (static/js/go-through.js)
      const ask=content?`Approve: ${what}? `+(item.kind==='skill'?'Computers that follow it get it at their next sync.':item.kind==='change'?`It lands in ${item.project_name} as a new revision under ${item.asked_by}'s name, and the project's deploy rules apply.`+(item.removes?` It removes ${item.removes} file${item.removes===1?'':'s'}.`:''):'Every project and agent sees it at once.'):item.kind==='update'?`${item.what.charAt(0).toUpperCase()+item.what.slice(1)} on this hub? The updater installs it at its next pass, keeps the changes made on the hub's computer and rolls back by itself if the new version is not healthy.`:push?`Send revision ${item.revision} of ${item.project_name} to ${item.where}? The hub's changes become commits there.`:item.kind==='git'?`Merge pull request #${item.number} into the linked branch? Commits it adds come back into ${item.project_name} as a new revision.`:item.kind==='tracker'?`${what}? It starts at once, and how it ends is posted back to ${item.issue_key}.`:item.kind==='peer'?`Take in ${item.count} changed file${item.count===1?'':'s'} from ${item.hub} as a new revision of ${item.project_name}? `+(item.files||[]).slice(0,8).map(f=>f[0]).join(', ')+((item.count||0)>8?' and more.':'.')+' This hub\'s deploy rules apply.':item.kind==='lesson'?`${approvalsTitle(item)}\n\n${what}? It is saved as suggested; use Edit to change it first.`:item.kind==='folder'?`${what}? It applies to this task only.`:item.kind==='tools'?`${what}? Later items in ${item.project_name} that need only these do not ask again.`:item.kind==='deploy'?`Let ${item.computer} ${item.what.startsWith('run ')?item.what.replace(' on '+item.computer,''):'pull revision '+item.revision} of ${item.project_name}? Its own after-pull steps run there.`+(item.live_checks&&item.live_checks.state==='failed'?` Its checks before going live failed (${item.live_checks.failed.join(', ')}): a yes sends it anyway.`:''):
        item.for_everyone?`Allow removals in ${item.project_name} for everyone for ${approvalsMinutes(item.allow_minutes)}?`:`Let ${item.asked_by} remove files and restore revisions in ${item.project_name} for ${approvalsMinutes(item.allow_minutes)}?`;
      if(!await approvalsNotes([item.id],true))return;
      const [title,yes]=APPROVALS_ASK[push?'push':item.kind]||[ok.textContent+' this?',ok.textContent];
      if(!await askYesNo({title,text:ask,yes}))return;
      const done=await api('approval_approve',item.kind==='deploy'?{id:item.id,revision:item.revision}:item.seen?{id:item.id,seen:item.seen}:{id:item.id});
      notice(content?(item.kind==='skill'?'Approved. It is in the skill store now.':item.kind==='change'?`Approved. It landed as revision ${done.revision}.`:'Approved. The hub-wide memory is updated.'):item.kind==='update'?'Approved. It installs at the updater\'s next pass (Settings, Updates).':push?'Approved. The link sends it to Git within seconds.':item.kind==='git'?'Merged. It comes back into the project at the link\'s next look.':item.kind==='tracker'?'Approved. The work starts within seconds.':item.kind==='peer'?'Approved. The changes come in within seconds.':item.kind==='lesson'?`Kept: ${done.result||'saved'}.`:item.kind==='folder'?"Allowed. The task goes out at the board's next look.":item.kind==='tools'?'Approved. Its tasks go out at the board\'s next look.':item.kind==='deploy'?`Approved. ${item.computer} pulls it at its next check-in.`:'Allowed. Ask the agent to try again.');await approvalsLoad();return true;
    };ok.onclick=busyHandler(ok,row.approvalsYes);
    row.approvalsNo=async()=>{if(!await approvalsNotes([item.id],false))return;await api('approval_decline',{id:item.id});notice(content?'Declined. The change is dropped.':item.kind==='update'?'Declined. Later checks do not offer it again (Settings, Updates).':push?'Declined. It stays in the hub; the next revision that passes asks again.':item.kind==='git'?'Declined. The pull request is closed and its branch deleted.':item.kind==='tracker'?'Declined. Nothing starts from that issue.':item.kind==='peer'?'Declined. They stay out until the other hub changes again.':item.kind==='lesson'?'Dropped. Fixes like it stay dropped.':item.kind==='folder'?'Declined. The task goes ahead without it.':item.kind==='tools'?'Declined. Its tasks go ahead without them.':item.kind==='deploy'?'Declined. The computer keeps what it has.':'Dismissed.');await approvalsLoad();return true};no.onclick=busyHandler(no,row.approvalsNo);
    actions.append(ok,no);
  }
  row.append(info,actions);
  return row;
}
// What a yes to a skill version or hub-wide memory change would change, in the diff dialog (history.js paints each file, unified or side by side).
async function approvalsShowChanges(item){
  const d=await api('review_diff',{id:item.id});
  $('diff-title').textContent=d.what.charAt(0).toUpperCase()+d.what.slice(1);
  const sum=$('diff-summary');sum.replaceChildren(pill(d.added.length+' added','success'),pill(d.removed.length+' removed','danger'),pill(d.changed.length+' changed','info'));
  if(d.kind==='skill')sum.append(pill(d.unchanged+' unchanged'));
  if(d.kind==='change'&&d.conflicts&&d.conflicts.length)sum.append(pill(d.conflicts.length+' conflict'+(d.conflicts.length===1?'':'s'),'danger'));   // 1.93.0: it no longer applies to the latest revision
  sum.append(el('span',` Asked by ${d.asked_by}.`+(d.kind==='change'&&d.title?` “${d.title}”`+(d.body?` ${d.body.slice(0,300)}`:''):'')+(d.kind==='change'&&d.conflicts&&d.conflicts.length?' It no longer applies to the latest revision: '+d.conflicts.slice(0,5).map(x=>x.path+' ('+x.reason+')').join('; ')+'. A yes would be refused; decline it and ask for a new one.':'')+(d.changelog?` “${d.changelog}”`:'')+(d.kind!=='change'&&d.stale?(d.kind==='skill'?` Version ${d.latest} was published after this was proposed (it was made from version ${d.based_on}): this compares it with version ${d.latest}, which a yes replaces.`:' The memory changed after this was proposed: this compares it with the memory as it is now.'):''),'restore-note'));
  if(d.planted&&d.planted.length&&typeof plantedNote==='function')sum.append(plantedNote(d.planted,'What a yes brings'));   // 1.234.0 (static/js/planted.js); a yes also says that these are fine
  const box=$('diff-paths');box.replaceChildren();
  const words={added:'added',removed:'removed',changed:'changed'};
  for(const f of d.files){
    const btn=el('button',undefined,'file diff-'+f.status);btn.type='button';
    btn.append(el('span',words[f.status],'diff-kind'),el('span',f.path,'file-name'));
    btn.onclick=()=>{for(const x of box.children)x.classList.toggle('selected',x===btn);diffState={path:f.path,file:{diff:f.diff,truncated:f.truncated},restore:null};paintFileDiff()};
    box.append(btn);
  }
  if(!d.files.length)box.append(el('p',d.conflicts&&d.conflicts.length?'It cannot be shown against the latest revision, because it no longer applies there.':'Nothing would change: it matches what is there now.','muted small-note'));
  $('diff-file').hidden=true;$('diff-file').replaceChildren();
  const go=diffRestoreButton();go.hidden=true;
  if(!$('diff-dialog').open)openDialog($('diff-dialog'));
  if(typeof gvDialog==='function'){   // 1.243.0: in the order to read them, with marks and notes (static/js/guided-review.js)
    if(!d.files.length)gvDialogOff();else if(await gvDialog({item:item.id},{changed:()=>{shut($('diff-dialog'));return approvalsLoad()}}))return;
  }
  if(d.files.length===1)box.firstChild.click();
}
// 1.82.0: the item to show when this tab has loaded, picked on the Projects front page (static/js/approvals-widget.js).
let approvalsFocusId='';
function approvalsFocusOn(id){approvalsFocusId=String(id||'')}
function approvalsFocusShow(list){
  if(!approvalsFocusId)return;
  const id=approvalsFocusId;approvalsFocusId='';
  const row=[...list.children,...($('approvals-by-itself')?.querySelectorAll('.token-row')||[])].find(r=>r.dataset&&r.dataset.approvalId===id);
  if(!row){notice('That one is no longer waiting: it was decided already, or it ran out.');return}
  row.tabIndex=-1;
  requestAnimationFrame(()=>{
    row.scrollIntoView({block:'center',behavior:typeof motionOK==='function'&&motionOK()?'smooth':'auto'});row.focus({preventScroll:true});
    row.classList.remove('approval-flash');void row.offsetWidth;row.classList.add('approval-flash');
  });
}
/* 1.241.1: a deploy whose save is still coming in parts goes by itself after the last one. It is no question, so it stands apart, in no count, with
   a way to send it early for whoever knows that the save is whole. */
function approvalsByItself(items){
  const box=$('approvals-by-itself');if(!box)return;
  box.hidden=!items.length;box.replaceChildren();
  if(!items.length)return;
  const rows=el('div',undefined,'rows');
  for(const item of items){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');row.dataset.approvalId=item.id;
    info.append(el('strong',item.project_name||item.what),el('small',`Revision ${item.revision} for ${item.computer}. ${item.parts?.words||'The rest of its save is still coming in.'}`,'muted'));
    const now=el('button','Send it now','sm ghost');now.type='button';now.setAttribute('aria-label',`Send revision ${item.revision} of ${item.project_name} now`);
    now.onclick=busyHandler(now,async()=>{
      if(!await askYesNo({title:'Send it before the rest is in?',text:`Revision ${item.revision} of ${item.project_name} holds only a part of a change: ${item.computer} would get it unfinished.`,yes:'Send it now',danger:true}))return;
      await api('approval_approve',{id:item.id,revision:item.revision});notice('Sent.');await approvalsLoad();
    });
    actions.append(now);row.append(info,actions);rows.append(row);
  }
  box.append(el('h4','Still coming in: nothing to decide yet'),rows);
}
function approvalsWaiting(inbox){
  const list=$('approvals-waiting');if(!list)return;
  approvalsShown=approvalsSig(inbox);
  const waitRows=inbox.waiting.map(approvalsRow),many=typeof approvalsManyBar==='function'?approvalsManyBar(waitRows,inbox.waiting,approvalsLoad):null;   // 1.263.0 (static/js/approvals-many.js)
  list.replaceChildren(...(many?[many]:[]),...waitRows);
  if(!inbox.waiting.length)list.append(el('p','Nothing is waiting for your yes.','muted small-note'));
  approvalsByItself(inbox.by_itself||[]);
  approvalsFocusShow(list);
  const done=$('approvals-decided');
  done.replaceChildren(...inbox.decided.map(d=>{
    const p=el('p',undefined,'small-note');
    p.append(pill(d.decision==='approved'?'Approved':'Declined',d.decision==='approved'?'success':'neutral'),' ',d.what.charAt(0).toUpperCase()+d.what.slice(1),
      el('span',' · asked by '+d.asked_by+' · ','muted'),timeEl(d.at));
    return p;
  }));
  if(!inbox.decided.length)done.append(el('p','Nothing decided yet.','muted small-note'));
  else fold(done,{keep:5,noun:'decisions',key:'approvals-decided'});
}
async function approvalsRule(args,said){await api('approval_rule_set',args);if(said)notice(said);await approvalsLoad()}
function approvalsRules(s){
  const box=$('approvals-rules');if(!box)return;
  const parts=[];
  // Deploys: the hub-wide rule, then the projects with their own.
  parts.push(el('h4','Saves reaching home computers'));
  const hub=approvalsSelect('approvals-deploys',APPROVALS_DEPLOYS,s.deploys.hub);
  hub.onchange=run(()=>approvalsRule({kind:'deploys',mode:hub.value},'Saved the rule for every project without its own.'));
  parts.push(settingsField('Every project',hub));
  const own=el('div',undefined,'rows');own.id='approvals-deploy-projects';
  for(const p of s.deploys.projects){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
    const pick=approvalsSelect('',APPROVALS_DEPLOYS,p.mode);pick.setAttribute('aria-label','Rule for '+p.project_name);
    pick.onchange=run(()=>approvalsRule({kind:'deploys',mode:pick.value,project_id:p.project},'Saved the rule for '+p.project_name+'.'));
    const drop=el('button','Follow every project','sm');drop.type='button';
    drop.onclick=busyHandler(drop,()=>approvalsRule({kind:'deploys',mode:'',project_id:p.project},p.project_name+' follows the rule for every project again.'));
    info.append(el('strong',p.project_name));actions.append(pick,drop);row.append(info,actions);own.append(row);
  }
  parts.push(own);
  const ownSkip=new Set(s.deploys.projects.map(p=>p.project));
  const addPick=approvalsProjectPick('approvals-deploy-add',ownSkip),addMode=approvalsSelect('approvals-deploy-add-mode',APPROVALS_DEPLOYS,'approve');addMode.setAttribute('aria-label','Its rule');
  const add=el('button','Give it its own rule','sm');add.type='button';add.disabled=!addPick.options.length;
  add.onclick=busyHandler(add,()=>approvalsRule({kind:'deploys',mode:addMode.value,project_id:addPick.value},'Saved the project\'s own rule.'));
  const addRow=el('div',undefined,'actions start approvals-add');addRow.append(addPick,addMode,add);parts.push(addRow);
  // Removals: the projects whose removals need a yes.
  parts.push(el('h4','Removing files and restoring revisions'));
  parts.push(el('p',`In these projects agents, computers and other people's keys wait for your yes before they delete files or restore a revision. A yes lets the key that asked do it for ${approvalsMinutes(s.removals.pass_minutes)}.`,'muted small-note'));
  const guarded=el('div',undefined,'rows');guarded.id='approvals-removal-projects';
  for(const p of s.removals.projects){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
    info.append(el('strong',p.project_name));
    if(p.allowed_until)info.append(el('small','Removals allowed until '+shortDate(p.allowed_until),'muted'));
    const off=el('button','Stop asking','sm');off.type='button';
    off.onclick=busyHandler(off,()=>approvalsRule({kind:'removals',mode:'',project_id:p.project},'Removals in '+p.project_name+' no longer wait for you.'));
    actions.append(off);row.append(info,actions);guarded.append(row);
  }
  if(!s.removals.projects.length)guarded.append(el('p','No project asks yet: removals go through as before.','muted small-note'));
  parts.push(guarded);
  const rPick=approvalsProjectPick('approvals-removal-add',new Set(s.removals.projects.map(p=>p.project)));
  const rAdd=el('button','Ask me first in this project','sm');rAdd.type='button';rAdd.disabled=!rPick.options.length;
  rAdd.onclick=busyHandler(rAdd,()=>approvalsRule({kind:'removals',mode:'approve',project_id:rPick.value},'Removals in that project now wait for your yes.'));
  const rRow=el('div',undefined,'actions start approvals-add');rRow.append(rPick,rAdd);parts.push(rRow);
  // A hub for more than one person: other people's deploys, and one person's own rules.
  if(s.mode==='multi'){
    parts.push(el('h4','Other people'));
    const pd=approvalsSelect('approvals-people-deploys',APPROVALS_PEOPLE_DEPLOYS,s.people_deploys);
    pd.onchange=run(()=>approvalsRule({kind:'people_deploys',mode:pd.value},'Saved.'));
    parts.push(settingsField('When someone\'s save sends work to a computer that isn\'t theirs',pd));
    const ab=approvalsSelect('approvals-by',APPROVALS_BY,s.approvals_by||'owner');
    ab.onchange=run(()=>approvalsRule({kind:'approvals_by',mode:ab.value},ab.value==='maintainers'?'Maintainers signed in with team sign-in now decide in their projects too.':'Only you decide again.'));
    parts.push(settingsField('Who decides what waits',ab));
    parts.push(el('p','Make one person\'s work always wait for you, whatever the project\'s rule.','muted small-note'));
    const people=el('div',undefined,'rows');people.id='approvals-people';
    for(const p of s.people){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions approvals-checks');
      info.append(el('strong',p.name),el('small',p.role+(p.disabled?' · disabled':''),'muted'));
      for(const [kind,text] of [['deploys','Deploys wait'],['removals','Removals wait']]){
        const i=document.createElement('input');i.type='checkbox';i.checked=p[kind]==='approve';
        i.onchange=run(async()=>{i.disabled=true;try{await approvalsRule({kind,mode:i.checked?'approve':'',person:p.id},i.checked?`${p.name}'s ${kind} now wait for your yes.`:`${p.name}'s ${kind} follow the project's rule again.`)}catch(e){i.checked=!i.checked;throw e}finally{i.disabled=false}});
        const l=el('label',undefined,'inline');l.append(i,' '+text);actions.append(l);
      }
      row.append(info,actions);people.append(row);
    }
    if(!s.people.length)people.append(el('p','Add people in Settings, People.','muted small-note'));
    parts.push(people);
  }
  // Skills and hub-wide memories (1.52.0): when a change waits, and the keys that never wait.
  if(s.content){
    const c=s.content,choices=APPROVALS_REVIEW.filter(([v])=>c.choices.includes(v));
    parts.push(el('h4','Skills and hub-wide memories'));
    parts.push(el('p','A new skill version or a change to a hub-wide memory reaches every project and, through skill sync, every computer. While one waits here, nobody else gets it. You see what it changes before you say yes. This portal never waits.','muted small-note'));
    for(const [kind,label] of [['skills','New skill versions wait'],['memories','Hub-wide memory changes wait']]){
      const pick=approvalsSelect('approvals-review-'+kind,choices,c[kind]);
      pick.onchange=run(()=>approvalsRule({kind,mode:pick.value},pick.value==='off'?(kind==='skills'?'New skill versions reach everyone at once again.':'Hub-wide memory changes reach everyone at once again.'):'Saved. Changes that wait show up here.'));
      parts.push(settingsField(label,pick));
    }
    if(c.skills==='all'||c.memories==='all'||c.trusted.length){
      parts.push(el('p','Trusted keys never wait, whatever the rule.','muted small-note'));
      const list=el('div',undefined,'rows');list.id='approvals-trusted';
      for(const k of c.trusted){
        const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),actions=el('span',undefined,'row-actions');
        info.append(el('strong',k.label),el('small',k.person?k.person+'\'s key':'your key','muted'));
        const off=el('button','Stop trusting','sm');off.type='button';
        off.onclick=busyHandler(off,()=>approvalsRule({kind:'review_trust',mode:'',key:k.id},k.label+'\'s skill and memory changes follow the rules again.'));
        actions.append(off);row.append(info,actions);list.append(row);
      }
      if(!c.trusted.length)list.append(el('p','No trusted keys yet.','muted small-note'));
      parts.push(list);
      const keyPick=el('select',undefined,'sm');keyPick.id='approvals-trust-add';keyPick.setAttribute('aria-label','Key');
      for(const k of c.keys.filter(k=>!k.trusted))keyPick.append(new Option(k.person?`${k.person} (${k.label})`:k.label,k.id));
      const trust=el('button','Trust this key','sm');trust.type='button';trust.disabled=!keyPick.options.length;
      trust.onclick=busyHandler(trust,()=>approvalsRule({kind:'review_trust',mode:'trusted',key:keyPick.value},'Trusted: that key\'s skill and memory changes no longer wait.'));
      const tRow=el('div',undefined,'actions start approvals-add');tRow.append(keyPick,trust);parts.push(tRow);
    }
  }
  // Alerts: where a new wait reaches you.
  const alerts=el('p',undefined,'muted small-note');
  alerts.append(s.alerts.on&&s.alerts.destinations?`Alerts: ${s.alerts.destinations} destination${s.alerts.destinations===1?' tells':'s tell'} you when something new waits. `:'Alerts are off for approvals, so nothing tells you when something new waits. ');
  const a=el('a','Alerts and notifications');a.href='static/alerts.html';alerts.append(a,'.');
  parts.push(alerts);
  box.replaceChildren(...parts);
}
/* The tab looks again by itself (hub 1.307.0): a new item shows without a reload. Never under your hands: not while something in the list has the focus, a
   pop-up is open or items are ticked. */
let approvalsShown='',approvalsLooking=false;
async function approvalsLook(){
  const list=$('approvals-waiting');
  const still=()=>!document.hidden&&currentView==='settings'&&list.offsetParent!==null&&!list.contains(document.activeElement)&&!document.querySelector('dialog[open]:not(.bs-held)')&&!(typeof approvalsManyTicked!=='undefined'&&approvalsManyTicked.size);
  if(!list||approvalsLooking||!approvalsShown||!still())return;
  approvalsLooking=true;
  try{const was=approvalsShown,inbox=await api('approvals_inbox');if(was===approvalsShown&&approvalsSig(inbox)!==was&&still()){approvalsWaiting(inbox);approvalsCount(inbox.count)}}catch(e){}finally{approvalsLooking=false}
}
function approvalsSig(inbox){return JSON.stringify([...inbox.waiting,...(inbox.by_itself||[])].map(i=>[i.id,i.at,i.revision||0,i.asked_changes?.at||0]))}
async function approvalsLoad(){
  if(!$('approvals-waiting')){if(typeof approvalsWidgetLoad==='function')await approvalsWidgetLoad();return}   // 1.82.0: a decision on the front page before Settings, Approvals was opened
  const [inbox,s]=await Promise.all([api('approvals_inbox'),api('approvals_settings'),projects.length?null:api('list_projects').then(l=>{projects=l})]);
  approvalsWaiting(inbox);approvalsRules(s);approvalsCount(inbox.count);
  if(typeof approvalsWidgetPaint==='function')approvalsWidgetPaint(inbox);   // 1.82.0: the Projects front page's panel shows the same list
}
// An alert tapped on a phone or computer opens this tab: a new window comes with #approvals, an open one gets a message from static/sw.js.
function approvalsOpen(){if(typeof openHubSettings==='function')openHubSettings('approvals')}
if('serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{if(e.data&&e.data.open==='approvals')approvalsOpen()});
addEventListener('DOMContentLoaded',()=>{if(typeof routeStart!=='function'&&location.hash==='#approvals'){history.replaceState(null,'',location.pathname+location.search);setTimeout(approvalsOpen,0)}});

/* ---- hub 1.174.0: the decision inbox, one review page per incident (hubstore/decision_inbox.py, docs/decision-inbox.md) ----
   #decision/<key> keeps the page in the address, so a sign-in that comes back (keep-place.js, stepUp) and a reload open it again; when the
   connection comes back or the tab is shown again, the open page is read again. Deciding goes through the ordinary Approvals yes and no. */
let approvalsDecisionKey='',approvalsDecisionDialog=null;
function approvalsDecisionHash(){const plan=typeof boardPlanHash==='function'?boardPlanHash():'';if(plan)return plan;return approvalsDecisionKey&&approvalsDecisionDialog&&approvalsDecisionDialog.open?'#decision/'+encodeURIComponent(approvalsDecisionKey):''}
function approvalsDecisionMoney(x){return typeof fmtMoney==='function'?fmtMoney(+x||0):'$'+(+x||0).toFixed(2)}   // hub 1.217.0: static/js/display.js
async function approvalsDecisionOpen(key){
  if(/^plan:/.test(String(key||''))&&typeof boardPlanOpen==='function'){if(approvalsDecisionDialog&&approvalsDecisionDialog.open)approvalsDecisionDialog.close();return boardPlanOpen(key)}   // hub 1.264.0: a plan has its own page
  approvalsDecisionKey=String(key||'');if(!approvalsDecisionKey)return;
  if(!approvalsDecisionDialog){
    approvalsDecisionDialog=el('dialog',undefined,'wide decision-dialog');approvalsDecisionDialog.setAttribute('aria-labelledby','decision-title');
    approvalsDecisionDialog.addEventListener('close',()=>{approvalsDecisionKey='';approvalsDecisionDialog.replaceChildren();if(typeof routeWrite==='function')routeWrite()});
    document.body.append(approvalsDecisionDialog);
  }
  const d=approvalsDecisionDialog,want=approvalsDecisionKey,p=await api('decision_page',{key:want});if(approvalsDecisionKey!==want)return;approvalsDecisionKey=p.key;   // 1.301.0: closed, or another one asked for meanwhile: the late answer draws nothing
  api('decision_looked',{key:p.key}).catch(()=>{});
  const head=el('div',undefined,'dialog-head'),t=el('h2',p.what||'Decision');t.id='decision-title';head.append(t);
  const WORDS={open:'Waiting for you',deferred:'Deferred',approved:'Approved',declined:'Declined',gone:'Settled elsewhere'};
  head.append(el('p',`${WORDS[p.state]||p.state}${p.repeats?` · came ${p.repeats+1} times`:''}${p.latest_revision!=null?` · project at revision ${p.latest_revision}`:''}`,'muted'));
  const over=!['open','deferred'].includes(p.state);   // 1.307.0: decided: nothing is asked any more, and empty parts are left out
  const body=el('div',undefined,'dialog-body decision-body'),asked=p.items.find(i=>i.asked_changes)?.asked_changes;
  if(asked){const n=el('p','You asked for changes ','note');n.append(timeEl(asked.at),'. This version still waits for a yes or no; a new version comes as a change of its own.');body.append(n)}
  if(p.invalidated)body.append(el('p',p.invalidated,'note'));
  body.append(el('h3','Next safe action'),el('p',p.next));
  if(p.risk.length){body.append(el('h3','Risk'));const u=el('ul');for(const r of p.risk)u.append(el('li',r));body.append(u)}
  const ev=p.evidence||{},evAt=body.children.length;body.append(el('h3','Evidence'));
  if(ev.repair){const r=ev.repair,s=x=>x?`${x.state}${x.revision!=null?' on revision '+x.revision:''}`:'not run';
    body.append(el('p',`Repair ${r.words||r.state||''}: the failure ${s(r.failure)}; the fix ${s(r.test)}${r.suite?'; the suite '+s(r.suite):''}.`))}
  if(ev.contracts){const k=ev.contracts;if(k.breaks.length)body.append(el('p','Breaks: '+k.breaks.map(b=>`${b.project} (${b.tests.join(', ')||b.fields.join(', ')})`).join('; '),'note'));if(k.unverified.length)body.append(el('p','Unverified: '+k.unverified.join(', '),'muted small-note'))}
  if(ev.packages&&typeof newPackagesList==='function')body.append(el('p','New packages: '+ev.packages.words,ev.packages.state==='held'?'note':'muted small-note'),...newPackagesList(ev.packages));   // 1.272.0
  if(ev.body)body.append(el('p',ev.body,'muted small-note'));
  if(ev.conflicts&&ev.conflicts.length)body.append(el('p',`Conflicts: ${ev.conflicts.length}`,'note'));
  for(const f of ev.files||[]){const det=el('details');det.append(el('summary',`${f.path} (${f.status})${f.truncated?' · cut':''}`));const pre=el('pre',f.diff||'','diff');det.append(pre);body.append(det)}
  if(ev.summary)body.append(el('p',ev.summary));
  if(p.board_task&&typeof previewOpenPart==='function')body.append(previewOpenPart(p.board_task));   // hub 1.246.0: the change running, on this device
  if(over&&body.children.length===evAt+1)body.lastChild.remove();
  const c=p.cost||{};if(!over||c.attempts)body.append(el('h3','Cost'),el('p',c.attempts?`${c.attempts} board attempt(s): settled ${approvalsDecisionMoney(c.settled)}, ${c.unknown} still unknown, estimated ${approvalsDecisionMoney(c.estimated)}.`:(c.note||'Nothing recorded.')));
  if(!over)body.append(el('h3','Who decides'),el('p',`${p.owner.decides||''}${p.owner.asked_by?'. Asked by '+p.owner.asked_by:''}.`));
  if(p.history.length){body.append(el('h3','History'));const u=el('ul');for(const h of p.history)u.append(el('li',`${new Date(h.at*1000).toLocaleString()}: ${h.what}`));body.append(u)}
  const actions=el('div',undefined,'actions'),again=()=>approvalsDecisionOpen(p.key);
  const waiting=p.items.map(i=>i.id);
  if(waiting.length&&p.state!=='deferred'){
    if(waiting.length===1)actions.append(approvalsDecisionButton('Approve','',async()=>{await approvalsFresh();if(!await approvalsNotes(waiting,true))return;await api('approval_approve',p.items[0].revision?{id:waiting[0],revision:p.items[0].revision}:{id:waiting[0]});await again()}));
    actions.append(approvalsDecisionButton(waiting.length>1?`Decline all ${waiting.length}`:'Decline','danger',async()=>{
      if(waiting.length>1&&!await askYesNo({title:`Decline all ${waiting.length}?`,text:'None of these goes in:',lines:p.items.map(i=>i.what),yes:`Decline all ${waiting.length}`,danger:true}))return;   // 1.307.0
      if(!await approvalsNotes(waiting,false))return;for(const id of waiting)await api('approval_decline',{id});await again()}));
    actions.append(approvalsDecisionButton('Defer a day','ghost',async()=>{await api('decision_defer',{key:p.key,hours:24});await again()}));
  }
  if(p.state==='deferred')actions.append(approvalsDecisionButton('Bring back now','',async()=>{await api('decision_reopen',{key:p.key});await again()}));
  actions.append(approvalsDecisionButton('Close','ghost',async()=>d.close()));
  d.replaceChildren(head,body,actions);if(!d.open)(typeof openDialog==='function'?openDialog(d):d.showModal());
  approvalsDecisionLast=p;   // 1.201.0: static/js/review-surface.js reads the page it drew
  if(typeof routeWrite==='function')routeWrite();
}
let approvalsDecisionLast=null;
/* A yes needs a fresh sign-in (hub 1.307.0): asked for before the question, where the hub says it is needed. The hub checks it again with the yes itself. */
async function approvalsFresh(){
  const w=await api('portal_whoami').catch(()=>null);
  if(w&&w.step_up){stepUp(w.step_up.url);throw Error('Confirm it is you (sign in again), then press it again.')}
}
/* 1.243.0: notes on lines you did not send yet are named before the change is decided (static/js/guided-review.js). */
function approvalsNotes(ids,yes){return typeof gvBeforeDecide==='function'?gvBeforeDecide(ids,yes):true}
function approvalsDecisionButton(text,cls,fn){const b=el('button',text,cls||'');b.type='button';b.onclick=run(fn);return b}
function approvalsDecisionRefresh(){if(approvalsDecisionKey&&approvalsDecisionDialog&&approvalsDecisionDialog.open&&!document.hidden)approvalsDecisionOpen(approvalsDecisionKey).catch(()=>{})}
window.addEventListener('online',approvalsDecisionRefresh);document.addEventListener('visibilitychange',approvalsDecisionRefresh);
