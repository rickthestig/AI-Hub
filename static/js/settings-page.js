/* Settings pages and tabs (hub 1.27.0). The hub's own Settings page (General, Security, Approvals, Projects, Teamwork, and People on a hub for more than one person), opened from Settings, then All settings,
   or from Jump to; a Settings tab on every project (static/index.html #pane-settings: access and limits, the state page settings, archive or
   delete); and tabs that split the crowded views, Connect devices (Computers, Add a computer, Apps, Tasks) and Skills (Library, Add skills,
   Who gets which). Every tab bar is built like the project tabs: a tablist, arrow keys, the sliding underline. Panels that other scripts add
   later find their tab by what they hold, so those scripts need not know about the tabs; revealIn(node) shows the tab that holds a node before
   it takes focus. Both looks load this script, after the scripts whose panels it moves and before app.js. */
/* ---- A tab bar like the project tabs ---- */
const tabBars=[];
function tabBar(id,label,tabs,onSelect){
  const wrap=el('div',undefined,'subnav-wrap view-tabs'),bar=el('div',undefined,'subnav'),ind=el('span',undefined,'subnav-indicator');
  bar.id=id;bar.setAttribute('role','tablist');bar.setAttribute('aria-label',label);ind.setAttribute('aria-hidden','true');bar.append(ind);
  const buttons=tabs.map(([key,text],i)=>{
    const b=el('button',text);b.type='button';b.id=id+'-'+key;b.dataset.tab=key;b.setAttribute('role','tab');
    b.setAttribute('aria-selected',String(!i));b.tabIndex=i?-1:0;bar.append(b);return b;
  });
  wrap.append(bar);
  const t={wrap,bar,buttons,current:tabs[0][0]};
  t.move=()=>{
    const b=bar.querySelector('[aria-selected="true"]');if(!b||!b.offsetWidth)return;
    ind.style.transform=`translateX(${b.offsetLeft}px) scaleX(${b.offsetWidth/100})`;
    requestAnimationFrame(()=>bar.classList.add('ready'));
  };
  t.select=(key,focus)=>{
    if(!buttons.some(b=>b.dataset.tab===key&&!b.hidden))key=tabs[0][0];
    const changed=key!==t.current;t.current=key;
    for(const b of buttons){
      const on=b.dataset.tab===key;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
      if(on&&focus)b.focus();
      if(on&&b.scrollIntoView&&bar.scrollWidth>bar.clientWidth)b.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    t.move();onSelect(key,changed);
  };
  buttons.forEach((b,i)=>{
    b.onclick=()=>t.select(b.dataset.tab);
    b.onkeydown=e=>{
      const shown=buttons.filter(x=>!x.hidden),n=shown.length,k=shown.indexOf(b);   // a tab hidden with t.show is skipped
      let j=null;
      if(e.key==='ArrowRight')j=(k+1)%n;else if(e.key==='ArrowLeft')j=(k-1+n)%n;else if(e.key==='Home')j=0;else if(e.key==='End')j=n-1;
      if(j!==null){e.preventDefault();t.select(shown[j].dataset.tab,true)}
    };
  });
  // Show or hide one tab (Settings, People shows only on a multi-user hub); hiding the open tab opens the first.
  t.show=(key,on)=>{
    const b=buttons.find(x=>x.dataset.tab===key);if(!b||b.hidden===!on)return;
    b.hidden=!on;if(!on&&t.current===key)t.select(tabs[0][0]);else t.move();
  };
  tabBars.push(t);
  return t;
}
addEventListener('resize',()=>{for(const t of tabBars)t.move()});
// A view that was hidden had no width to measure: place its underline once it shows.
new MutationObserver(()=>requestAnimationFrame(()=>{for(const t of tabBars)t.move()})).observe(document.body,{attributes:true,attributeFilter:['data-view']});

/* ---- Tabs over a crowded view: each panel goes under the tab its contents name (the panels inside a .columns pair one by one) ---- */
const viewTabSets={};
function viewTabs(name,label,tabs,classify){
  const view=$(name+'-view');
  if(!view||viewTabSets[name])return null;
  let queued=false;
  const empty=el('p','Nothing here yet.','muted small-note tab-empty');empty.hidden=true;
  const units=()=>{const out=[];for(const n of view.children){if(n===t.wrap||n===empty)continue;if(n.classList.contains('columns'))out.push(...n.children);else out.push(n)}return out};
  const sort=()=>{
    queued=false;
    let shown=0;
    for(const n of units()){
      if(!n.dataset.viewTab)n.dataset.viewTab=classify(n)||tabs[0][0];
      n.classList.toggle('tab-off',n.dataset.viewTab!==t.current);
      if(n.dataset.viewTab===t.current&&!n.hidden)shown++;
    }
    if(empty.hidden!==!!shown)empty.hidden=!!shown;   // only on a change: setting it is a mutation the observer below sees
    for(const c of view.querySelectorAll(':scope>.columns')){
      const on=[...c.children].filter(k=>!k.classList.contains('tab-off')&&!k.hidden).length;
      c.classList.toggle('tab-off',!on);c.classList.toggle('one-col',on===1);
    }
    let first=true;   // what shows first under the bar needs no gap above it
    for(const n of view.children){
      n.classList.remove('tab-first');
      if(n===t.wrap||n.hidden||n.classList.contains('tab-off'))continue;
      if(first){n.classList.add('tab-first');first=false}
    }
  };
  const later=()=>{if(!queued){queued=true;requestAnimationFrame(sort)}};
  const t=tabBar(name+'-tabs',label,tabs,(key,changed)=>{
    sort();
    if(changed)for(const n of view.children)if(n!==t.wrap&&!n.classList.contains('tab-off')&&!n.hidden)anim(n,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
  });
  view.prepend(t.wrap);t.wrap.after(empty);view.classList.add('has-tabs');
  // Panels arrive and show themselves later (task inbox, routines, agents now ...): place them when they do.
  const inColumns=n=>n&&n.parentNode===view&&n.classList.contains('columns');
  new MutationObserver(records=>{
    for(const r of records){
      const n=r.target;   // a panel added to the view or to one of its .columns, or one of them shown or hidden
      if(r.type==='childList'?n===view||inColumns(n):n.parentNode===view||inColumns(n.parentNode)){later();return}
    }
  }).observe(view,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
  sort();
  return viewTabSets[name]=t;
}
/* Show the tab that holds node (before focusing it): a view's tabs, the Settings page or a project's tabs. */
function revealIn(node){
  if(!node||!node.closest)return;
  for(const [name,t] of Object.entries(viewTabSets)){
    const unit=$(name+'-view').contains(node)?node.closest('[data-view-tab]'):null;
    if(unit&&unit.dataset.viewTab!==t.current)t.select(unit.dataset.viewTab);
  }
  const sp=node.closest('#settings-view .pane');
  if(sp&&settingsTabs&&sp.hidden)settingsTabs.select(sp.id.replace('settings-pane-',''));
  const dp=node.closest('#detail-view .pane');
  if(dp&&dp.hidden&&typeof showPane==='function')showPane(dp.id.replace('pane-',''));
}

/* ---- Connect devices: Computers, Add a computer, Apps, Tasks (both looks; the classic look's panels sort the same way) ---- */
viewTabs('connections','Connect devices sections',[['computers','Computers'],['add','Add a computer'],['apps','Apps'],['tasks','Tasks']],n=>{
  if(['prompt-handoffs','task-inbox','routines'].includes(n.id))return 'tasks';
  if(['computers-panel','now-devices','computer-activity'].includes(n.id)||n.querySelector('#tokens'))return 'computers';
  if(n.querySelector('#connector-url,#connectors'))return 'apps';
  if(n.querySelector('#signin-form,#token-form,a[href$="client/aihub.py"]'))return 'add';
  return 'computers';
});
/* ---- Skills: Library, Add skills, Who gets which ---- */
viewTabs('skills','Skills sections',[['library','Library'],['add','Add skills'],['sharing','Who gets which']],n=>{
  if(n.id==='skill-subs-panel')return 'sharing';
  if(n.parentNode&&n.parentNode.classList.contains('columns'))return 'add';
  return 'library';
});
// The access settings moved to Settings, Security: say so where they were, under Your computers.
{
  const where=$('update-note');
  if(where){
    const p=el('p',undefined,'muted small-note moved-note');p.id='access-moved';
    const go=el('button','Settings, Security','link-button');go.type='button';go.onclick=()=>openHubSettings('security');
    p.append('New keys and apps, device signatures and who may send work: ',go,'.');
    where.after(p);
  }
}

/* ---- The hub's Settings page ---- */
const SETTINGS_TABS=[['general','General'],['security','Security'],['approvals','Approvals'],['projects','Projects'],['teamwork','Teamwork'],['people','People'],['data','Data'],['updates','Updates']];   // Approvals: static/js/approvals.js (1.43.0); People: multi-user hubs only; Data: static/js/data-rules.js (1.55.0); Updates: static/js/updates.js (1.48.0)
const TEAMWORK_MERGE=[['allow','Merge them onto the latest revision'],['never','Refuse them, as before']];
const TEAMWORK_LOCKS=[['off','Off: no locks'],['warn','Warn: the save goes through and says whose lock it touched'],['enforce','Enforce: the save is refused']];
const TEAMWORK_LOCK_KEYS=['locks','lock_minutes','lock_max','release_on_stop'];
const TEAMWORK_INTENT_SAVES=[['warn','Warn: the save goes through and says whose intent it changed'],['off','Off: no warning']];
const TEAMWORK_SCRATCH_KEYS=['scratchpad','scratch_days','intent_minutes','intent_saves'];
const TEAMWORK_MODES=[['single','One person: you and your agents'],['multi','More than one person: people, roles and project members']];
// The multi-user settings (hub 1.32.0, docs/design-teamwork.md subtask 4): shown, and saved, only on a hub for more than one person.
const TEAMWORK_MULTI=[
  ['require_lock','Require a lock to save',[['off','Off: a save needs no lock'],['on','On: an agent saves a file only while it holds a lock on it']]],
  ['lock_break_by','Who may break locks',[['owner','Only you, in this portal'],['maintainers','You, and each project\'s maintainers']]],
  ['require_session','Require a session on saves',[['on','On: on other people\'s keys, a save counts as a lock\'s holder only with the same session'],['off','Off: a save from the same key counts, with or without a session']]],
  ['scratch_read','Who can read the scratchpad',[['members','Every project member, viewers too'],['editors','Members and maintainers, not viewers']]]];   // people_deploys: Settings, Approvals (1.43.0)
const DEFAULT_MERGE=[['off','Only when I press Merge'],['on_save','After every save'],['on_deploy','After a home computer deploys']];
let settingsTabs=null;
function settingsPanel(pane,id,title,text){
  const p=el('article',undefined,'panel');p.id=id;
  p.append(el('h3',title));if(text)p.append(el('p',text,'muted small-note'));
  $('settings-pane-'+pane).append(p);
  return p;
}
function settingsField(label,input){const l=el('label',label);l.append(input);return l}
function settingsBuild(){
  let v=$('settings-view');
  if(!v){v=el('section',undefined,'view');v.id='settings-view';v.hidden=true;$('main').append(v)}   // a page saved before hub 1.27.0
  settingsTabs=tabBar('settings-tabs','Settings sections',SETTINGS_TABS,(key,changed)=>{
    for(const [k] of SETTINGS_TABS)$('settings-pane-'+k).hidden=k!==key;
    if(changed)anim($('settings-pane-'+key),[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
    run(()=>settingsLoad(key))();
  });
  v.replaceChildren(settingsTabs.wrap);
  for(const [k] of SETTINGS_TABS){
    const p=el('div',undefined,'pane');p.id='settings-pane-'+k;p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby','settings-tabs-'+k);p.hidden=k!=='general';
    $('settings-tabs-'+k).setAttribute('aria-controls',p.id);v.append(p);
  }
  // General: the hub's name and links (hub-identity.js keeps the dialog), and the switches from the Settings menu.
  const hub=settingsPanel('general','settings-identity','Name, logo and links','For everyone who opens this hub. The name shows in the browser tab, the sidebar and on the sign-in pages; your logo in the sidebar, on each person\'s page and on the sign-in pages, and your icon in the tab; the links show under the sections.');
  const summary=el('div',undefined,'rows');summary.id='settings-identity-summary';
  const change=el('button','Change name, logo and links');change.id='settings-identity-change';change.type='button';
  change.onclick=()=>{const b=$('identity-toggle');if(b)b.click()};
  const row=el('div',undefined,'actions start');row.append(change);hub.append(summary,row);
  const look=settingsPanel('general','settings-appearance','Appearance','Theme, colours and motion are kept in this browser only. The look is one setting for the whole hub, and switching it reloads the page.');
  const mirrors=el('div',undefined,'actions start settings-mirrors');mirrors.id='settings-mirrors';look.append(mirrors);
  // Security: sign-in, the access settings (connections.js builds them in #security-access) and the audit trail (static/js/audit.js fills it).
  const signin=settingsPanel('security','settings-signin','Sign-in','How you sign in to this portal and approve new computers and apps: passkeys, or a password with an authenticator code.');
  const links=el('div',undefined,'actions start');
  for(const [text,href] of [['Sign-in and passkeys','static/login-setup.html'],['Add a passkey','static/login-setup.html#passkeys'],['Password and authenticator','static/login-setup.html#password'],['Your own sign-in provider','static/login-setup.html#sso']]){   // the last: hub 1.47.0
    const a=el('a',text,'button');a.href=href;links.append(a);
  }
  signin.append(links);
  const access=el('div');access.id='security-access';$('settings-pane-security').append(access);
  if(typeof guardrailsBuild==='function')guardrailsBuild();   // Stop every agent and Agent guardrails (static/js/guardrails.js, hub 1.42.0)
  if(typeof secretChecksBuild==='function')secretChecksBuild();   // Secret checks (static/js/secret-checks.js, hub 1.41.0)
  if(typeof keyHygieneBuild==='function')keyHygieneBuild();   // Key hygiene: key lifetimes, people's keys, revoke every key (static/js/key-hygiene.js, hub 1.51.0)
  if(typeof approvalsBuild==='function')approvalsBuild();   // Approvals: waiting for your yes, what waits, recently decided (static/js/approvals.js, hub 1.43.0)
  if(typeof updatesBuild==='function')updatesBuild();   // Updates from GitHub: this hub, the available update, how updates install (static/js/updates.js, hub 1.48.0)
  if(typeof dataRulesBuild==='function')dataRulesBuild();   // Data: retention times, legal holds, export or delete a project or a person (static/js/data-rules.js, hub 1.55.0)
  if(typeof restoresBuild==='function')restoresBuild();   // Data: restore one project or one person from a backup (static/js/restores.js, hub 1.56.0)
  const audit=settingsPanel('security','settings-audit','Audit trail','Every change and every refused call on this hub, newest first.');
  const list=el('div');list.id='audit-list';audit.append(list);
  // Projects: the state page defaults for every project without its own, and a way into one project's Settings tab.
  const defaults=settingsPanel('projects','settings-state-defaults','Project state defaults','How every project keeps its state page, history archive and pending notes, unless its own Settings tab says otherwise.');
  const form=el('form');form.id='defaults-form';
  const text=id=>{const i=document.createElement('input');i.id=id;i.autocomplete='off';i.spellcheck=false;return i};
  const num=(id,min,max)=>{const i=document.createElement('input');i.id=id;i.type='number';i.min=min;i.max=max;return i};
  const mode=document.createElement('select');mode.id='defaults-merge';
  for(const [val,t] of DEFAULT_MERGE){const o=el('option',t);o.value=val;mode.append(o)}
  const pair=(...kids)=>{const d=el('div',undefined,'field-pair');d.append(...kids);return d};
  const save=el('button','Save defaults','primary');save.type='submit';
  form.append(pair(settingsField('State page',text('defaults-state-file')),settingsField('History archive',text('defaults-archive'))),
    pair(settingsField('Pending notes folder',text('defaults-notes-dir')),settingsField('Merge pending notes',mode)),
    pair(settingsField('Recent lines kept on the state page',num('defaults-recent',0,50)),settingsField('Suggested longest state page (bytes)',num('defaults-limit',500,200000))),save);
  form.onsubmit=busyHandler(save,async()=>{
    const n=id=>parseInt($(id).value||'0',10)||0;
    await api('project_state_defaults',{state_file:$('defaults-state-file').value.trim(),archive_file:$('defaults-archive').value.trim(),notes_dir:$('defaults-notes-dir').value.trim(),
      merge:mode.value,recent:n('defaults-recent'),state_limit:n('defaults-limit')});
    notice('Saved the defaults for every project without settings of its own.');await settingsLoad('projects');
  });
  defaults.append(form);
  const one=settingsPanel('projects','settings-one-project','One project','Access, limits, deploys and the state page of a single project are in that project\'s Settings tab.');
  const pick=document.createElement('select');pick.id='settings-project';
  const open=el('button','Open its settings');open.id='settings-project-open';open.type='button';
  open.onclick=run(async()=>{if(!pick.value)return;await openProject(pick.value);showPane('settings')});
  const line=el('div',undefined,'prune-row');const label=settingsField('Project',pick);const act=el('div',undefined,'actions');act.append(open);line.append(label,act);
  one.append(line);
  // Teamwork (docs/design-teamwork.md): how agents, and later people, share a project. One panel per teamwork part; locks, the scratchpad and
  // the hub mode add theirs here.
  // Hub mode (hub 1.32.0): one person, or more than one with people, roles and project members.
  const hm=settingsPanel('teamwork','settings-teamwork-hubmode','Hub mode','One person is the hub as it has always been: every key is yours. More than one person adds people with roles (Settings, People), project members (each project\'s Settings tab) and stricter teamwork settings. People work through keys you make for them, or sign in to their own page with team sign-in (Settings, People); only you sign in to this portal.');
  const hform=el('form');hform.id='teamwork-hub-form';
  const hpick=document.createElement('select');hpick.id='teamwork-hub-mode';
  for(const [val,t] of TEAMWORK_MODES){const o=el('option',t);o.value=val;hpick.append(o)}
  const hsave=el('button','Save','primary');hsave.type='submit';
  const hnote=el('p','','muted small-note');hnote.id='teamwork-hub-note';
  hform.append(settingsField('This hub is for',hpick),hsave);
  hform.onsubmit=busyHandler(hsave,async()=>{
    const mode=hpick.value;
    if(mode===hform._was){notice('Nothing changed.');return}
    let r=await api('hub_mode_set',{mode});
    if(!r.changed&&r.turned_off&&r.turned_off.length){
      const keys=r.turned_off.map(k=>'  '+k.person+': '+k.label).join('\n');
      if(!confirm(`Make this a one-person hub? These keys of other people stop working until you switch back:\n\n${keys}\n\nTheir locks and open intents end. People, their keys and their project memberships are kept.`)){hpick.value=hform._was;return}
      r=await api('hub_mode_set',{mode,confirm:true});
    }
    const off=(r.turned_off||[]).length;
    if(typeof peopleForget==='function')peopleForget();
    notice(mode==='multi'?'This hub is now for more than one person. Add people in Settings, People.':'This hub is now for one person.'+(off?` ${off} key${off===1?'':'s'} of other people stopped working.`:''));
    await settingsLoad('teamwork');
  });
  hm.append(hform,hnote);
  const team=settingsPanel('teamwork','settings-teamwork-saves','Saves made on an older revision','When an agent saves on top of a revision others have saved over since, with merge on: files nobody else changed save as usual, and a text file both changed is merged line by line unless they changed the same lines.');
  const tform=el('form');tform.id='teamwork-form';
  const merge=document.createElement('select');merge.id='teamwork-merge';
  for(const [val,t] of TEAMWORK_MERGE){const o=el('option',t);o.value=val;merge.append(o)}
  const tsave=el('button','Save','primary');tsave.type='submit';
  const tnote=el('p','','muted small-note');tnote.id='teamwork-mode';
  tform.append(settingsField('Merge saves',merge),tsave);
  tform.onsubmit=busyHandler(tsave,async()=>{
    await api('teamwork_settings_set',{settings:{merge_saves:merge.value}});
    notice(merge.value==='never'?'Saves made on an older revision are refused again.':'Saves made on an older revision are merged when the agent asks.');await settingsLoad('teamwork');
  });
  team.append(tform,tnote);
  // Locks (hub 1.30.0): agents lock a file, a folder or part of a text file while they work; each lock names who holds it and ends by itself.
  const locks=settingsPanel('teamwork','settings-teamwork-locks','Locks','An agent can lock a file, a folder or a section of a text file while it works on it, so others leave it alone meanwhile. Each lock names who holds it and ends by itself when its time runs out; a project\'s own Settings tab lists its locks and can break one.');
  const lform=el('form');lform.id='teamwork-locks-form';
  const lpick=(id,opts)=>{const s=document.createElement('select');s.id=id;for(const [val,t] of opts){const o=el('option',t);o.value=String(val);s.append(o)}return s};
  const lmode=lpick('teamwork-locks',TEAMWORK_LOCKS),lmin=lpick('teamwork-lock-minutes',[]),lmax=lpick('teamwork-lock-max',[]);
  const lstop=lpick('teamwork-release',[['on','Yes, when it reports it stopped'],['off','No, when they run out']]);
  const lsave=el('button','Save','primary');lsave.type='submit';
  const lreset=el('button','Use the defaults');lreset.id='teamwork-locks-reset';lreset.type='button';
  const lnote=el('p','','muted small-note');lnote.id='teamwork-locks-note';
  const lpair=(...kids)=>{const d=el('div',undefined,'field-pair');d.append(...kids);return d};
  const lacts=el('div',undefined,'actions start');lacts.append(lsave,lreset);
  lform.append(settingsField('When a save touches someone else\'s lock',lmode),lpair(settingsField('Lock length when the agent names none',lmin),settingsField('Longest lock',lmax)),
    settingsField('End an agent\'s locks when it stops',lstop),lacts);
  lform.onsubmit=busyHandler(lsave,async()=>{
    const now={locks:lmode.value,lock_minutes:+lmin.value,lock_max:+lmax.value,release_on_stop:lstop.value},was=lform._was||{},changed={};
    for(const k of TEAMWORK_LOCK_KEYS)if(now[k]!==was[k])changed[k]=now[k];   // only what changed, so the rest keeps following the hub mode
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    await api('teamwork_settings_set',{settings:changed});
    notice('Saved the lock settings.');await settingsLoad('teamwork');
  });
  lreset.onclick=busyHandler(lreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_LOCK_KEYS.map(k=>[k,null]))});
    notice('Locks follow this hub\'s defaults again.');await settingsLoad('teamwork');
  });
  locks.append(lform,lnote);
  // Agent scratchpad (hub 1.31.0): agents post what they are about to change and check for collisions before saving.
  const pad=settingsPanel('teamwork','settings-teamwork-scratch','Agent scratchpad','Agents sharing a project post what they are about to change (an intent), notes and questions, and check whether a change will collide with someone else\'s before they save. Entries are kept for a few days and are never part of the project\'s files; each project\'s Settings tab lists them and can close an open one.');
  const sform=el('form');sform.id='teamwork-scratch-form';
  const son=lpick('teamwork-scratchpad',[['on','On'],['off','Off: agents cannot post']]),sdays=lpick('teamwork-scratch-days',[]),smin=lpick('teamwork-intent-minutes',[]);
  const swarn=lpick('teamwork-intent-saves',TEAMWORK_INTENT_SAVES);
  const ssave=el('button','Save','primary');ssave.type='submit';
  const sreset=el('button','Use the defaults');sreset.id='teamwork-scratch-reset';sreset.type='button';
  const snote=el('p','','muted small-note');snote.id='teamwork-scratch-note';
  const sacts=el('div',undefined,'actions start');sacts.append(ssave,sreset);
  sform.append(settingsField('Scratchpad',son),lpair(settingsField('Keep entries for',sdays),settingsField('Intent length when the agent names none',smin)),
    settingsField('When a save changes what someone else said they are changing',swarn),sacts);
  sform.onsubmit=busyHandler(ssave,async()=>{
    const now={scratchpad:son.value,scratch_days:+sdays.value,intent_minutes:+smin.value,intent_saves:swarn.value},was=sform._was||{},changed={};
    for(const k of TEAMWORK_SCRATCH_KEYS)if(now[k]!==was[k])changed[k]=now[k];   // only what changed, so the rest keeps following the defaults
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    await api('teamwork_settings_set',{settings:changed});
    notice('Saved the scratchpad settings.');await settingsLoad('teamwork');
  });
  sreset.onclick=busyHandler(sreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_SCRATCH_KEYS.map(k=>[k,null]))});
    notice('The scratchpad follows this hub\'s defaults again.');await settingsLoad('teamwork');
  });
  pad.append(sform,snote);
  // The multi-user settings (hub 1.32.0): hidden on a one-person hub, which keeps the short list above.
  const multi=settingsPanel('teamwork','settings-teamwork-multi','More than one person','Only on a hub for more than one person. Your own saves from this portal are never refused by these.');
  multi.hidden=true;
  const mform=el('form');mform.id='teamwork-multi-form';
  for(const [key,label,opts] of TEAMWORK_MULTI)mform.append(settingsField(label,lpick('teamwork-'+key.replace(/_/g,'-'),opts)));
  const msave=el('button','Save','primary');msave.type='submit';
  const mreset=el('button','Use the defaults');mreset.id='teamwork-multi-reset';mreset.type='button';
  const mnote=el('p','','muted small-note');mnote.id='teamwork-multi-note';
  const macts=el('div',undefined,'actions start');macts.append(msave,mreset);mform.append(macts);
  mform.onsubmit=busyHandler(msave,async()=>{
    const was=mform._was||{},changed={};
    for(const [key] of TEAMWORK_MULTI){const val=$('teamwork-'+key.replace(/_/g,'-')).value;if(val!==was[key])changed[key]=val}
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    await api('teamwork_settings_set',{settings:changed});
    notice('Saved the settings for more than one person.');await settingsLoad('teamwork');
  });
  mreset.onclick=busyHandler(mreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_MULTI.map(([k])=>[k,null]))});
    notice('These follow the defaults again.');await settingsLoad('teamwork');
  });
  multi.append(mform,mnote);
  // Settings, People: built by static/js/people.js, shown only on a multi-user hub.
  settingsTabs.show('people',false);
  if(typeof approvalsBuild!=='function')settingsTabs.show('approvals',false);   // an older page without static/js/approvals.js
  else api('approvals_inbox').then(i=>approvalsCount(i.count)).catch(()=>{});
  api('teamwork_settings').then(t=>settingsTabs.show('people',t.mode==='multi')).catch(()=>{});
  if(typeof adminsApply==='function')adminsApply();   // a narrower hub admin's tabs (static/js/admins.js, hub 1.45.0), if it loaded first
  return v;
}
function settingsMinutes(m){return m<60?m+' minutes':m===60?'1 hour':m/60+' hours'}
function settingsMirror(id){
  const src=$(id);if(!src)return null;
  const b=el('button','','sm');b.type='button';b.dataset.mirror=id;
  const paint=()=>{b.textContent=src.textContent;b.hidden=src.hidden;const a=src.getAttribute('aria-label');if(a)b.setAttribute('aria-label',a);else b.removeAttribute('aria-label')};
  b.onclick=()=>{src.click();paint()};
  new MutationObserver(paint).observe(src,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['hidden','aria-label']});
  paint();
  return b;
}
async function settingsLoad(key){
  if(key==='general'){
    const box=$('settings-mirrors');
    box.replaceChildren(...['theme-toggle','palette-toggle','look-toggle','motion-toggle'].map(settingsMirror).filter(Boolean));
    const s=await api('hub_identity').catch(()=>null),sum=$('settings-identity-summary');
    $('settings-identity-change').disabled=!s||!$('identity-toggle');
    if(!s){sum.replaceChildren(el('p','This hub cannot change its name here.','muted small-note'));return}
    const name=el('p');name.append(el('span','Name: ','muted'),el('strong',s.name));
    const links=el('p');links.append(el('span','Sidebar links: ','muted'),s.links.length?s.links.map(l=>l.label).join(', '):'none');
    const b=s.branding,look=el('p');   // 1.50.0: the owner's own logo and tab icon
    if(b)look.append(el('span','Logo and tab icon: ','muted'),b.logo&&b.icon?'your own logo and icon':b.logo?'your own logo, the hub\'s tab icon':b.icon?'your own tab icon':'the hub\'s own',b.hide_name&&(b.logo||b.icon)?' (name hidden)':'');
    sum.replaceChildren(name,...(b?[look]:[]),links);
  }else if(key==='security'){
    const box=$('audit-list');   // the audit trail (static/js/audit.js); the older portal log only where that script did not load
    await Promise.all([accessSettings(),typeof guardrailsLoad==='function'?guardrailsLoad():null,typeof secretChecksLoad==='function'?secretChecksLoad():null,typeof keyHygieneLoad==='function'?keyHygieneLoad():null,typeof auditTrailLoad==='function'?auditTrailLoad():api('audit_list').then(rows=>{
      box.replaceChildren(...rows.map(r=>el('p',[new Date(r.at*1000).toLocaleString(),r.actor,r.operation,r.target].filter(Boolean).join(' · '))));
      if(!rows.length)box.append(el('p','Nothing yet.','muted small-note'));
      fold(box,{keep:5,noun:'entries',key:'audit-list'});
    })]);
  }else if(key==='projects'){
    const [d,list]=await Promise.all([api('project_state_defaults_get').catch(()=>null),projects.length?projects:api('list_projects')]);
    if(!projects.length)projects=list;
    const panel=$('settings-state-defaults');panel.hidden=!d;
    if(d){const s=d.settings;for(const [id,val] of [['defaults-state-file',s.state_file],['defaults-archive',s.archive_file],['defaults-notes-dir',s.notes_dir],['defaults-recent',s.recent],['defaults-limit',s.state_limit]])$(id).value=String(val);$('defaults-merge').value=s.merge}
    const pick=$('settings-project'),keep=pick.value;
    pick.replaceChildren(...list.filter(p=>!p.archived).concat(list.filter(p=>p.archived)).map(p=>new Option(p.name+(p.archived?' (archived)':''),p.id)));
    if([...pick.options].some(o=>o.value===keep))pick.value=keep;else if(current&&[...pick.options].some(o=>o.value===current.id))pick.value=current.id;
    $('settings-project-open').disabled=!pick.options.length;
  }else if(key==='approvals'){
    if(typeof approvalsLoad==='function')await approvalsLoad();
  }else if(key==='data'){
    if(typeof dataRulesLoad==='function')await dataRulesLoad();
    else $('settings-pane-data').replaceChildren(el('p','Reload the page to see the data settings.','muted small-note'));
    if(typeof restoresLoad==='function')await restoresLoad();
  }else if(key==='updates'){
    if(typeof updatesLoad==='function')await updatesLoad();
  }else if(key==='people'){
    await settingsPeople();
  }else if(key==='teamwork'){
    const t=await api('teamwork_settings').catch(()=>null);
    $('settings-teamwork-saves').hidden=!t;
    const modes=!!(t&&t.modes),multi=!!(t&&t.mode==='multi');   // a hub before 1.32.0 has one mode
    $('settings-teamwork-hubmode').hidden=!modes;
    settingsTabs.show('people',multi&&modes);
    if(!t)return;
    if(modes){
      $('teamwork-hub-mode').value=t.mode;$('teamwork-hub-form')._was=t.mode;
      $('teamwork-hub-note').textContent=multi?'Locks default to Enforce here, and the settings under More than one person apply.':'Every key is yours. Switching to more than one person keeps everything you have and adds the People tab.';
    }
    settingsMulti(t);
    $('teamwork-merge').value=t.settings.merge_saves;
    $('teamwork-mode').textContent=(t.mode==='multi'?'This hub is set up for more than one person.':'This hub is set up for one person (you) and your agents.')+(t.own.includes('merge_saves')?'':' Using the default.');
    const lp=$('settings-teamwork-locks'),c=t.choices||{};
    $('settings-teamwork-scratch').hidden=!c.scratchpad;   // a hub before 1.31.0 has no scratchpad
    lp.hidden=!c.locks;if(!c.locks)return;   // a hub before 1.30.0
    for(const [id,key] of [['teamwork-lock-minutes','lock_minutes'],['teamwork-lock-max','lock_max']])
      $(id).replaceChildren(...c[key].map(m=>new Option(settingsMinutes(m),String(m))));
    const f=$('teamwork-locks-form');f._was={};
    for(const [id,key] of [['teamwork-locks','locks'],['teamwork-lock-minutes','lock_minutes'],['teamwork-lock-max','lock_max'],['teamwork-release','release_on_stop']]){
      $(id).value=String(t.settings[key]);f._was[key]=t.settings[key];
    }
    const own=TEAMWORK_LOCK_KEYS.filter(k=>t.own.includes(k));
    $('teamwork-locks-reset').hidden=!own.length;
    $('teamwork-locks-note').textContent=own.length?'You changed '+own.length+' of these; the rest follow the defaults for '+(t.mode==='multi'?'a hub for more than one person.':'a one-person hub.'):
      (t.mode==='multi'?'Using the defaults for a hub for more than one person: saves that touch a lock are refused.':'Using the defaults for a one-person hub: saves that touch a lock only get a warning.');
    if(!c.scratchpad)return;
    $('teamwork-scratch-days').replaceChildren(...c.scratch_days.map(d=>new Option(d===1?'1 day':d+' days',String(d))));
    $('teamwork-intent-minutes').replaceChildren(...c.intent_minutes.map(m=>new Option(settingsMinutes(m),String(m))));
    const sf=$('teamwork-scratch-form');sf._was={};
    for(const [id,key] of [['teamwork-scratchpad','scratchpad'],['teamwork-scratch-days','scratch_days'],['teamwork-intent-minutes','intent_minutes'],['teamwork-intent-saves','intent_saves']]){
      $(id).value=String(t.settings[key]);sf._was[key]=t.settings[key];
    }
    const sown=TEAMWORK_SCRATCH_KEYS.filter(k=>t.own.includes(k));
    $('teamwork-scratch-reset').hidden=!sown.length;
    $('teamwork-scratch-note').textContent=sown.length?'You changed '+sown.length+' of these; the rest follow the defaults.':
      'Using the defaults: on, entries kept 7 days, an intent lasts an hour, and a save that changes what someone else said they are changing gets a warning.';
  }
}
function settingsMulti(t){
  const box=$('settings-teamwork-multi'),c=t.choices||{},shown=t.mode==='multi'&&TEAMWORK_MULTI.every(([k])=>c[k]);
  box.hidden=!shown;if(!shown)return;
  const f=$('teamwork-multi-form');f._was={};
  for(const [key] of TEAMWORK_MULTI){$('teamwork-'+key.replace(/_/g,'-')).value=String(t.settings[key]);f._was[key]=String(t.settings[key])}
  const own=TEAMWORK_MULTI.filter(([k])=>t.own.includes(k));
  $('teamwork-multi-reset').hidden=!own.length;
  $('teamwork-multi-note').textContent=own.length?'You changed '+own.length+' of these; the rest follow the defaults.':
    'Using the defaults: no lock needed to save, only you break locks, sessions required on other people\'s keys, and every member reads the scratchpad. Whose deploys wait for you: Settings, Approvals.';
}
async function settingsPeople(){
  if(typeof peopleLoad==='function')return peopleLoad($('settings-pane-people'));   // static/js/people.js, loaded from files.js
  $('settings-pane-people').replaceChildren(el('p','Reload the page to manage people.','muted small-note'));
}
function openHubSettings(tab){
  view('settings');
  settingsTabs.select(tab||settingsTabs.current);
}
settingsBuild();
// The identity dialog changed the name, logo or links: show the new ones.
document.addEventListener('close',e=>{if(e.target.id==='identity-dialog'&&currentView==='settings'&&settingsTabs.current==='general')run(()=>settingsLoad('general'))()},true);
// The Settings menu's first item opens this page (app.js orders the menu; the page markup holds the item, made here for an older page).
{
  const menu=$('settings-menu');
  let b=$('settings-all');
  if(menu&&!b){b=el('button','All settings','ghost sm');b.id='settings-all';b.type='button';menu.prepend(b)}
  if(b)b.onclick=()=>{
    const toggle=$('settings-toggle');if(menu){menu.hidden=true}if(toggle)toggle.setAttribute('aria-expanded','false');
    openHubSettings();
  };
}
// Phones hide the sidebar's Settings menu: their section list has a Settings button instead (CSS .nav-phone).
{const b=$('settings-tab');if(b)b.onclick=()=>openHubSettings()}
/* ---- A project's Settings tab: its archive and delete buttons are the ones in the project's heading; a link in Handoff points here ---- */
{
  const archive=$('settings-archive'),del=$('settings-delete');
  if(archive)archive.onclick=()=>$('archive-project').click();
  if(del)del.onclick=()=>$('delete-project').click();
}
// Links to another tab of the project (data-pane-link) or of this page (data-settings-link), also in panels other scripts add later.
document.addEventListener('click',e=>{
  const a=e.target.closest&&e.target.closest('[data-pane-link],[data-settings-link]');if(!a)return;
  e.preventDefault();
  if(a.dataset.paneLink)showPane(a.dataset.paneLink,true);else openHubSettings(a.dataset.settingsLink);
});
