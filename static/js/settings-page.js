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
      const down=bar.getAttribute('aria-orientation')==='vertical'?'ArrowDown':'ArrowRight',up=down==='ArrowDown'?'ArrowUp':'ArrowLeft';   // the Settings side menu runs down (1.74.0)
      if(e.key===down)j=(k+1)%n;else if(e.key===up)j=(k-1+n)%n;else if(e.key==='Home')j=0;else if(e.key==='End')j=n-1;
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
  t.waiting=on=>{const s=on?'Loading…':'Nothing here yet.';if(empty.textContent!==s)empty.textContent=s};   // 1.258.1: while the view's first read is on its way (board.js)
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
  const collapsed=node.closest('.settings-fold.is-closed');
  if(collapsed)collapsed.querySelector('.settings-heading').click();
  const part=node.closest('.part-fold.is-closed');   // 1.289.0: static/js/part-folds.js
  if(part)pfOpen(part,true);
  for(const [name,t] of Object.entries(viewTabSets)){
    const unit=$(name+'-view').contains(node)?node.closest('[data-view-tab]'):null;
    if(unit&&unit.dataset.viewTab!==t.current)t.select(unit.dataset.viewTab);
  }
  const sp=node.closest('#settings-view .pane');
  if(sp&&settingsTabs&&sp.hidden)settingsTabs.select(sp.id.replace('settings-pane-',''));
  if(sp&&typeof settingsSubReveal==='function')settingsSubReveal(node);   // 1.115.0: and the part of the tab that holds it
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
/* ---- The agent board (static/js/board.js; its own view since hub 1.62.0): Tasks, Agents, Agent results. Its leader and settings are on
   Settings, Tasks and board since 1.74.0. ---- */
viewTabs('board','Board sections',[['tasks','Tasks'],['completed','Completed'],['lessons','Lessons'],['agents','Sub agents'],['results','Agent results']],
  n=>({'board-roster':'agents','board-results':'results','board-moved':'agents','board-done-page':'completed','board-lessons':'lessons'})[n.id]||'tasks')?.waiting(true);   // 1.89.0: Completed; 1.119.0: Lessons (static/js/lessons.js); 1.323.0: Loading until its first read is back (board.js)
/* ---- Skills: Library, Add skills. Who gets which is on Settings, Skills and memories since 1.74.0 ---- */
viewTabs('skills','Skills sections',[['library','Library'],['add','Add skills']],n=>{
  if(n.id==='skill-subs-moved'||n.parentNode&&n.parentNode.classList.contains('columns'))return 'add';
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
const SETTINGS_TABS=[['general','General'],['account','Your account'],['updates','Updates'],['data','Data'],['security','Security'],['approvals','Approvals'],['people','People'],['projects','Projects'],['infrastructure','Infrastructure'],['teamwork','Teamwork'],['tasks','Tasks and board'],['skills','Skills and memories'],['usage','Usage and alerts'],['integrations','Integrations'],['plugins','Plugins']];   // Approvals: static/js/approvals.js (1.43.0); People: multi-user hubs only; Data: static/js/data-rules.js (1.55.0); Integrations: static/js/integrations.js (1.59.0); Updates: static/js/updates.js (1.48.0); Tasks and board, Skills and memories, Usage and alerts: settings that moved off the pages (1.74.0); Plugins: static/js/plugins.js (1.100.0); Your account: static/js/account.js and the Sign-in and passkeys page (1.115.0)
// 1.74.0: on a wide window the tabs are a side menu in four groups (the hub, access, work, usage); a gap opens above each group's first tab.
const SETTINGS_GROUPS=['security','projects','usage'];
// 1.74.0: settings panels that other scripts build, and the tab each one lives on, in the order they show there. Each script puts its panel in
// settingsSlot(id) when this page has one and where it always did otherwise; the place it left says where it went.
const SETTINGS_SLOTS=[['offsite','data'],['gc-panel','data'],['self-runs','tasks'],['task-routing','tasks'],['board-settings','tasks'],['skill-subs-panel','skills'],['memory-stale-panel','skills'],
  ['usage-alerts','usage'],['usage-cost-limits','usage'],['usage-days-flag-panel','usage'],['removal-bulk-panel','projects'],['live-checks-hub-panel','projects'],['event-rules-hub-panel','projects'],['preview-open-panel','projects'],['hub-secrets-panel','security']];   // 1.75.0: static/js/removal-guard-bulk.js; 1.95.0: static/js/live-checks.js; 1.99.0: static/js/project-secrets.js; 1.233.0: static/js/event-rules.js; 1.246.0: static/js/preview-open.js
function settingsSlot(id){return $('settings-slot-'+id)}
// 1.115.0: a long Settings tab opens a submenu beside the tab list (a row above its panels on a narrower window), and only the chosen part's
// panels show. Each part names the panels, slots and places it holds; anything else on the tab goes to its first part. The tab's intro shows
// on every part. A part with nothing to show is hidden. The chosen part is kept per tab (hub.settings.sub.<tab>, synced like the tab).
const SETTINGS_SUBS={
  account:[['you','Your account'],['signin','Sign-in and passkeys']],
  security:[['open','Open to the outside'],['main','Agent stop and encryption'],['access','Access and API'],['agents','Agent security'],['detect','Detections'],['flight','Flight recorder'],['provenance','Signed provenance'],['policy','Policy as code'],['comply','Compliance evidence']],
  people:[['people','People'],['signin','Team sign-in and groups'],['admins','Hub admins']],
  data:[['keep','Keeping data'],['export','Export and restore'],['storage','Copies and clean up']],
  teamwork:[['mode','Hub mode and saves'],['locks','Locks, scratchpad and clashes']],
  integrations:[['chat','Chat, webhooks and digest'],['trackers','Issue trackers']]};
const SETTINGS_SUB_OF={
  'settings-account':'you','settings-signin':'signin',
  'settings-open-doors':'open','settings-agents-stop':'main','settings-encryption':'main','settings-audit':'main',
  'security-access':'access','settings-key-hygiene':'access','settings-signin-rules':'access','settings-admin-api':'access','settings-slot-hub-secrets-panel':'access','settings-share-links':'access',
  'settings-guardrails':'agents','settings-secrets':'agents','settings-planted':'agents','settings-agent-keys':'agents','settings-compliance':'comply','settings-detections':'detect','settings-flight':'flight','settings-provenance':'provenance','settings-policy-code':'policy',
  'settings-people':'people','settings-invites':'people','project-members-panel':'people','groups-panel':'signin','scim-panel':'signin','settings-sso':'signin','admins-panel':'admins','admins-glass':'admins',
  'settings-data-retention':'keep','settings-data-holds':'keep','settings-data-export':'export','settings-data-restore':'export','settings-slot-offsite':'storage','settings-slot-gc-panel':'storage',
  'settings-teamwork-hubmode':'mode','settings-teamwork-saves':'mode','settings-teamwork-multi':'mode','settings-teamwork-locks':'locks','settings-teamwork-scratch':'locks','settings-teamwork-clashes':'locks',
  'integrations-chat':'chat','integrations-webhooks':'chat','integrations-digest':'chat','settings-trackers':'trackers'};
const settingsSubBars={};
// hub 1.286.0: the parts stand in the Settings menu under their page (one menu, not two side by side), and only the open page's show.
function settingsSubsShow(){
  for(const [k,t] of Object.entries(settingsSubBars))t.wrap.hidden=!settingsTabs||settingsTabs.current!==k;
  if(typeof sgDraw==='function')sgDraw();
}
function settingsSubOf(n,subs){
  if(n.classList.contains('settings-intro'))return '*';
  return SETTINGS_SUB_OF[n.id]||(subs.some(s=>s[0]==='main')?'main':subs[0][0]);
}
function settingsSubs(tab){
  const subs=SETTINGS_SUBS[tab],pane=$('settings-pane-'+tab);
  if(!subs||!pane||settingsSubBars[tab])return settingsSubBars[tab]||null;
  let queued=false;
  const kids=()=>[...pane.children];
  const shows=n=>!n.hidden&&!n.classList.contains('hv-off')&&!(n.classList.contains('settings-slot')&&!n.childElementCount);   // hv-off: folded on a one-person hub (static/js/hub-views.js, hub 1.212.0)
  const sort=()=>{
    queued=false;
    const count={};
    for(const n of kids()){
      const sub=n.dataset.settingsSub=settingsSubOf(n,subs);
      n.classList.toggle('settings-sub-off',sub!=='*'&&sub!==t.current);
      if(sub!=='*'&&shows(n))count[sub]=(count[sub]||0)+1;
    }
    for(const [k] of subs)t.show(k,!!count[k]||k===subs[0][0]||k===t.current);   // the open part stays while its panels are still coming
    let first=true;
    for(const n of kids()){n.classList.remove('settings-sub-first');if(first&&shows(n)&&!n.classList.contains('settings-sub-off')&&n.dataset.settingsSub!=='*'){n.classList.add('settings-sub-first');first=false}}
  };
  const later=()=>{if(!queued){queued=true;requestAnimationFrame(sort)}};
  const t=tabBar('settings-sub-'+tab,(SETTINGS_TABS.find(x=>x[0]===tab)||[,tab])[1]+' parts',subs,(key,changed)=>{
    sort();
    try{localStorage.setItem('hub.settings.sub.'+tab,key)}catch{}
    if(typeof sgDraw==='function')sgDraw();
    if(changed)settingsToTop(pane);
    if(changed)for(const n of kids())if(!n.classList.contains('settings-sub-off')&&!n.hidden&&n.dataset.settingsSub!=='*')anim(n,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:220});
  });
  t.wrap.classList.add('settings-subnav');t.bar.classList.add('settings-sub-bar');t.sort=sort;   // hub 1.212.0: hub-views.js asks for a fresh look after folding
  for(const b of t.buttons)b.setAttribute('aria-controls',pane.id);
  pane.classList.add('has-subs');t.bar.setAttribute('aria-orientation','vertical');
  const at=String(SETTINGS_TABS.findIndex(x=>x[0]===tab)*2+3);for(const b of t.buttons)b.style.order=at;   // right under its page
  settingsTabs.wrap.append(t.wrap);
  // Panels arrive and show themselves later (scripts that load after this one, the hub's answer): place them when they do.
  new MutationObserver(records=>{
    for(const r of records){const n=r.target;if(n===pane||n.parentNode===pane){later();return}}
  }).observe(pane,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
  let last='';try{last=localStorage.getItem('hub.settings.sub.'+tab)||''}catch{}
  settingsSubBars[tab]=t;t.current=null;t.select(subs.some(x=>x[0]===last)?last:subs[0][0]);settingsSubsShow();
  return t;
}
// The part of a tab that holds node (revealIn and the search open it), or a part by name (an address #settings/<tab>/<part>).
function settingsSubShow(tab,sub){
  const t=settingsSubBars[tab];if(!t||!sub)return;
  if(t.buttons.some(b=>b.dataset.tab===sub)&&t.current!==sub)t.select(sub);
}
function settingsSubReveal(node){
  const pane=node.closest&&node.closest('#settings-view .pane');if(!pane)return;
  const tab=pane.id.replace('settings-pane-',''),t=settingsSubBars[tab];if(!t)return;
  let n=node;while(n&&n.parentNode!==pane)n=n.parentNode;
  if(!n)return;
  const sub=settingsSubOf(n,SETTINGS_SUBS[tab]);
  if(sub!=='*'&&sub!==t.current){const b=t.buttons.find(x=>x.dataset.tab===sub);if(b)b.hidden=false;t.select(sub)}
}
const TEAMWORK_MERGE=[['allow','Merge them onto the latest revision'],['never','Refuse them, as before']];
const TEAMWORK_LOCKS=[['off','Off: no locks'],['warn','Warn: the save goes through and says whose lock it touched'],['enforce','Enforce: the save is refused']];
const TEAMWORK_LOCK_KEYS=['locks','lock_minutes','lock_max','release_on_stop'];
const TEAMWORK_INTENT_SAVES=[['warn','Warn: the save goes through and says whose intent it changed'],['off','Off: no warning']];
const TEAMWORK_SCRATCH_KEYS=['scratchpad','scratch_days','intent_minutes','intent_saves'];
const TEAMWORK_CLASH_KEYS=['clashes','clash_days'];   // 1.96.0: the clash screen (static/clashes.html, hubstore/clashes.py)
const TEAMWORK_MODES=[['single','One person: you and your agents'],['multi','More than one person: people, roles and project members']];
// The multi-user settings (hub 1.32.0, docs/design-teamwork.md subtask 4): shown, and saved, only on a hub for more than one person.
const TEAMWORK_MULTI=[
  ['require_lock','Require a lock to save',[['off','Off: a save needs no lock'],['on','On: an agent saves a file only while it holds a lock on it']]],
  ['lock_break_by','Who may break locks',[['owner','Only you, in this portal'],['maintainers','You, and each project\'s maintainers']]],
  ['require_session','Require a session on saves',[['on','On: on other people\'s keys, a save counts as a lock\'s holder only with the same session'],['off','Off: a save from the same key counts, with or without a session']]],
  ['scratch_read','Who can read the scratchpad',[['members','Every project member, viewers too'],['editors','Members and maintainers, not viewers']]]];   // people_deploys: Settings, Approvals (1.43.0)
const DEFAULT_MERGE=[['off','Only when I press Merge'],['on_save','After every save'],['on_deploy','After a home computer deploys'],['tidy','By themselves, one line each: the docs stay small']];
let settingsTabs=null;
function settingsPanel(pane,id,title,text){
  const p=el('article',undefined,'panel');p.id=id;
  p.append(el('h3',title));if(text)p.append(el('p',text,'muted small-note'));
  $('settings-pane-'+pane).append(p);
  return p;
}
function settingsField(label,input){const l=el('label',label);l.append(input);return l}
function buildEnvironmentSettings(){
  const panel=settingsPanel('infrastructure','settings-environments','Development environments',
    'Board workers run builds and tests in a temporary Docker container with a separate project copy. OpenCode receivers can run the agent beside the build container on a private network. Configure provider credentials on the receiver.');
  panel.hidden=true;
  const form=el('form');
  form.id='environment-form';
  const yesNo=[['false','Off'],['true','On']];
  const fields={};
  function option(key,label,choices){
    const input=developmentSelect('env-'+key,choices);
    fields[key]=input;
    return settingsField(label,input);
  }
  function number(key,label,min,max){
    const input=el('input');
    input.type='number';
    input.required=true;
    input.id='env-'+key;
    input.min=min;
    input.max=max;
    fields[key]=input;
    return settingsField(label,input);
  }
  function pair(left,right){
    const row=el('div',undefined,'field-pair');
    row.append(left,right);
    form.append(row);
  }
  pair(option('enabled','Docker environments',yesNo),option('profile','Default image',developmentProfiles));
  pair(option('controller','Allow profile selection at creation and first planning',yesNo),
       option('network','Container network access',yesNo));
  pair(number('cpus','CPU limit',1,16),number('memory_mb','Memory (MiB)',128,16384));
  pair(number('minutes','Task time limit (minutes)',1,240),number('source_mb','Project copy limit (MiB)',1,1024));
  // hub 1.216.0: the models come from the hub's provider list (static/js/worker-providers.js), not from a fixed set
  const providerNote=el('p','','small-note');providerNote.id='env-provider-note';providerNote.hidden=true;
  form.append(el('h4','OpenCode workers'),providerNote,el('p','Small tasks run on the small model, bigger tasks and reviews on the medium model. A model named on a task or a board worker takes priority. Updated gateways count provider errors toward the limit.','muted small-note'),
    el('p','Codex and Claude Code run in the same worker container, signed in with your own plan: add the key file CODEX_AUTH_JSON (the auth.json from codex login) or CLAUDE_CODE_OAUTH_TOKEN (from claude setup-token) under OpenCode for board workers, Key files. Workers need Hub client 1.67+ and the rebuilt worker image.','muted small-note'));
  // hub 1.137.0: Codex and Claude Code in the same worker container, on the account's own ChatGPT or Claude plan (docs/plan-signins.md)
  pair(option('medium','Medium model',[['receiver','Receiver default']]),   // filled from the provider list when the settings arrive (workerEnvChoices)
       option('escalate','Use medium model on retries and fixes',yesNo));
  form.append(option('low','Small model',[['','Receiver default']]));
  pair(option('review_floor','Minimum OpenCode review (Hub client 1.50+)',[['receiver','Receiver policy'],['proposal','Require approval'],['medium','Medium review and approval']]),
       option('allow_repair','Allow one repair when enabled on the receiver',yesNo));
  form.append(number('request_limit','Provider requests per attempt',1,500));
  // hub 1.120.0, one chain by provider since 1.139.0: what a worker tries next when its model's provider fails (out of credits, a limit,
  // an outage). Step 1 is tried when the selected model fails, step 2 when step 1 fails; the last step may list several models.
  form.append(el('h4','Fallback when a provider fails'),el('p','When the provider of the model a task runs on refuses the work (out of credits, no access, a limit, an outage), the same attempt goes down this chain. Each step picks a provider and its model, each provider once. The models of one provider fail together, so when one fails the others are skipped, and a step whose provider already failed is skipped too. Receivers need Hub client 1.68+ for Codex, Claude Code and the last step\'s extra models, and 1.89+ for a provider you added to the list; older ones use the models they know.','muted small-note'));
  const stepsInput=el('textarea');   // the chain as JSON: what refreshDraftForm keeps as an unsaved edit
  stepsInput.id='env-fallback_steps';
  stepsInput.hidden=true;
  const chainBox=el('div',undefined,'fallback-chain');
  chainBox.id='env-fallback-chain';
  form.append(stepsInput,chainBox);
  let fallbackCatalog=[];
  function providerOf(id){
    for(const p of fallbackCatalog)for(const m of p.models)if(m.id===id)return p.id;
    return '';
  }
  function cleanChain(steps){
    const out=[],used=new Set(),seen=new Set();
    const list=Array.isArray(steps)?steps:[];
    list.forEach((step,i)=>{
      if(out.length<i)return;   // a step after an empty one is dropped
      let ids=(Array.isArray(step)?step:[step]).filter(id=>typeof id==='string');
      if(i<list.length-1)ids=ids.slice(0,1);
      const kept=[],here=new Set();
      for(const id of ids){
        const p=providerOf(id);
        if(!p||seen.has(id)||used.has(p))continue;
        kept.push(id);seen.add(id);here.add(p);
      }
      if(!kept.length)return;
      out.push(kept);
      here.forEach(p=>used.add(p));
    });
    return out;
  }
  function readChain(){
    try{return cleanChain(JSON.parse(stepsInput.value||'[]'))}catch{return []}
  }
  function setChain(steps){
    stepsInput.value=JSON.stringify(cleanChain(steps));
    trackSetting({target:stepsInput});
    renderChain();
  }
  function chainSelect(choices,value,onchange){
    const select=developmentSelect('',choices);
    select.style.maxWidth='100%';
    select.removeAttribute('id');   // drawn again on every change; the chain itself is the saved field
    select.value=value;
    select.onchange=()=>onchange(select.value);
    return select;
  }
  function renderChain(){
    const chain=readChain(),anyReported=fallbackCatalog.some(p=>p.models.some(m=>m.reported));
    const label=(p,m)=>p.name+': '+m.name+(anyReported&&!m.reported?' (no worker has it yet)':'');
    const used=new Set();
    chainBox.replaceChildren();
    chain.forEach((step,i)=>{
      const last=i===chain.length-1,choices=[];
      for(const p of fallbackCatalog)if(!used.has(p.id))for(const m of p.models)choices.push([m.id,label(p,m)]);
      const row=el('div',undefined,'fallback-step');
      row.append(settingsField(i?'If that fails, try':'If the selected model fails, try',chainSelect([['','Nothing (the attempt fails here)'],...choices],step[0],value=>{
        const next=readChain();
        if(!value)setChain(next.slice(0,i));
        else{next[i]=[value,...next[i].slice(1).filter(id=>id!==value)];setChain(next)}
      })));
      used.add(providerOf(step[0]));
      const extra=choices.filter(([id])=>id!==step[0]);
      if(last&&extra.length){   // the last step may hold several models, tried in order before the attempt fails
        const box=el('div',undefined,'fallback-also');
        box.append(el('p','Then, as the last step, also try (in this order):','muted small-note'));
        for(const [id,text] of extra){
          const line=el('label',undefined,'inline'),check=el('input');
          check.type='checkbox';
          check.checked=step.includes(id);
          check.onchange=()=>{
            const next=readChain(),picked=new Set(next[i]);
            if(check.checked)picked.add(id);else picked.delete(id);
            next[i]=[next[i][0],...extra.map(([x])=>x).filter(x=>picked.has(x))];
            setChain(next);
          };
          line.append(check,' '+text);
          box.append(line);
        }
        row.append(box);
      }
      chainBox.append(row);
    });
    const firsts=new Set(chain.map(step=>providerOf(step[0])));
    const left=fallbackCatalog.filter(p=>!firsts.has(p.id));
    if(!chain.length)chainBox.append(el('p','Nothing to fall back to: an attempt whose provider fails stops there.','muted small-note'));
    if(left.length){
      const add=el('button',chain.length?'Add a step':'Add a fallback');
      add.type='button';
      add.onclick=()=>{   // a new last step: the step before it keeps only its first model
        const next=readChain().map(step=>step.slice(0,1));
        next.push([left[0].models[0].id]);
        setChain(next);
      };
      chainBox.append(add);
    }
  }
  form.append(option('fallback_on','Fall back when',[['provider','The provider fails (payment, limits, outages)'],['any','Any attempt fails'],['off','Never']]));
  const save=el('button','Save defaults','primary');
  save.type='submit';
  form.append(el('p','Existing projects can opt in from their Settings tab. Disabling Docker here pauses it for every project.','muted small-note'),save);
  panel.append(form);
  function fill(policy,saved){
    panel.hidden=!policy;
    if(!policy)return;
    if(typeof workerEnvChoices==='function')workerEnvChoices(policy,fields,providerNote);   // hub 1.216.0: the listed providers' models
    refreshDraftForm(form,()=>{
      for(const [key,input] of Object.entries(fields))input.value=String(policy[key]??'');
      fallbackCatalog=Array.isArray(policy.fallback_catalog)?policy.fallback_catalog:[];   // hub 1.139.0
      stepsInput.value=JSON.stringify(cleanChain(policy.fallback_steps));
    },saved);
    renderChain();
  }
  form.onsubmit=busyHandler(save,async()=>{
    const settings={};
    for(const [key,input] of Object.entries(fields)){
      settings[key]=input.type==='number'?input.valueAsNumber:(['profile','medium','low','review_floor'].includes(key)||key.startsWith('fallback_'))?input.value:input.value==='true';
    }
    settings.fallback_steps=readChain();   // hub 1.139.0
    fill(await api('environment_defaults_set',{settings}),true);
    notice('Development defaults saved.');
  });
  return fill;
}
async function loadInfrastructureHosts(){
  if(!portalMay('board_insights'))return;
  const rows=$('infrastructure-hosts');
  rows.textContent='Checking workers...';
  try{
    const {workers}=await api('board_insights',{});
    rows.replaceChildren(...workers.map(boardWorkerRow));
    if(!workers.length)rows.textContent='No workers have reported yet.';
  }catch{rows.textContent='Worker reports unavailable. Try refreshing.'}
}
let fillEnvironment;
/* hub 1.280.1: another section or part starts at its top. Only upwards, and at once: a link to one panel scrolls on to it afterwards. */
function settingsToTop(n){
  if(!n||!n.offsetWidth)return;
  const bar=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--topbar'))||0,top=n.getBoundingClientRect().top;
  if(top<bar)scrollBy({top:top-bar-18,behavior:'instant'});
}
function settingsBuild(){
  let v=$('settings-view');
  if(!v){v=el('section',undefined,'view');v.id='settings-view';v.hidden=true;$('main').append(v)}   // a page saved before hub 1.27.0
  settingsTabs=tabBar('settings-tabs','Settings sections',SETTINGS_TABS,(key,changed)=>{
    for(const [k] of SETTINGS_TABS)$('settings-pane-'+k).hidden=k!==key;
    settingsSubsShow();if(typeof viewReview==='function')viewReview();
    if(changed)settingsToTop(v);
    if(changed)anim($('settings-pane-'+key),[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
    if(key!=='approvals'||!$('review-tab'))try{localStorage.setItem('hub.settings.tab',key)}catch{}   // 1.312.6: Approvals is the page Review, which is never where Settings goes back to
    settingsTabs.loading=settingsLoad(key);
    run(()=>settingsTabs.loading)();
  });
  buildSettingsSearch();
  v.replaceChildren(settingsTabs.wrap);v.classList.add('settings-page');
  for(const [k] of SETTINGS_TABS){
    const p=el('div',undefined,'pane');p.id='settings-pane-'+k;p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby','settings-tabs-'+k);p.hidden=k!=='general';
    $('settings-tabs-'+k).setAttribute('aria-controls',p.id);v.append(p);
  }
  for(const k of SETTINGS_GROUPS)$('settings-tabs-'+k).classList.add('tab-group-start');
  settingsTabs.bar.setAttribute('aria-orientation','vertical');
  settingsTabs.buttons.forEach((b,i)=>{b.style.order=String(i*2+2)});   // with the parts of a page right under it (settingsSubs)
  // General: the hub's name and links (hub-identity.js keeps the dialog), and the switches from the Settings menu.
  const hub=settingsPanel('general','settings-identity','Name, logo and links','Choose the name, logo, browser icon and sidebar links everyone sees.');
  const summary=el('div',undefined,'rows');summary.id='settings-identity-summary';
  const change=el('button','Change name, logo and links');change.id='settings-identity-change';change.type='button';
  change.onclick=()=>{const b=$('identity-toggle');if(b)b.click()};
  const row=el('div',undefined,'actions start');row.append(change);hub.append(summary,row);
  // 1.94.0: the setup guide (static/setup-guide.html, hubweb/setup_guide.py): the choices a new hub starts with, one step at a time. Owners only.
  if(typeof portalMay!=='function'||portalMay('setup_guide')){
    const guide=settingsPanel('general','settings-setup-guide','Setup guide','Go through the choices a new hub starts with: who uses it, sign-in, what new keys and apps may do, the board, updates, backups and more. Nothing changes unless you pick something.');
    const go=el('a','Open the setup guide','button');go.href='static/setup-guide.html';go.id='settings-setup-guide-open';
    const grow=el('div',undefined,'actions start');grow.append(go);guide.append(grow);
  }
  if(typeof setupDiscoveryBuild==='function')setupDiscoveryBuild();   // 1.142.0: setup and routing, read-only (static/js/setup-discovery.js)
  if(typeof wdPanelBuild==='function')wdPanelBuild();   // 1.305.0: My words (static/js/my-words.js)
  if(typeof thinkBuild==='function')thinkBuild();   // 1.269.0: how hard agents think, a panel of its own (static/js/thinking.js)
  if(typeof profilesBuild==='function')profilesBuild();   // 1.151.0: portable profiles, owners only (static/js/profiles.js)
  const look=settingsPanel('general','settings-appearance','Appearance','Theme, colours and motion apply to this browser, and to your other devices while your account syncs them (Settings, Your account). Changing the portal look reloads the page for you and sets the look for everyone.');
  const mirrors=el('div',undefined,'actions start settings-mirrors');mirrors.id='settings-mirrors';look.append(mirrors);
  if(typeof displaySettingsBuild==='function')displaySettingsBuild();   // 1.217.0: Dates, times and money, each person's own display choices (static/js/display-settings.js)
  if(typeof accountBuild==='function')accountBuild();   // Your account: its keys, apps and synced look (static/js/account.js, hub 1.107.0)
  // 1.115.0: Sign-in and passkeys is part of Settings (Your account, Sign-in and passkeys): static/js/signin-settings.js brings the sections of
  // static/login-setup.html in here and runs static/login-setup.js on them. That page stays for links from before and the sign-in provider's return.
  const signin=el('div',undefined,'login-setup ls-embedded');signin.id='settings-signin';$('settings-pane-account').append(signin);
  if(typeof openDoorBuild==='function')openDoorBuild();   // 1.270.0: what is open to the outside, the first page of Security (static/js/open-doors.js)
  // Security: the access settings (connections.js builds them in #security-access) and the audit trail (static/js/audit.js fills it).
  const access=el('div');access.id='security-access';$('settings-pane-security').append(access);
  if(typeof guardrailsBuild==='function')guardrailsBuild();   // Stop every agent and Agent guardrails (static/js/guardrails.js, hub 1.42.0)
  if(typeof secretChecksBuild==='function')secretChecksBuild();   // Secret checks (static/js/secret-checks.js, hub 1.41.0)
  if(typeof plantedBuild==='function')plantedBuild();   // Texts to look at: signs of planted instructions in what agents share (static/js/planted.js, hub 1.234.0)
  if(typeof keyHygieneBuild==='function')keyHygieneBuild();   // Key hygiene: key lifetimes, people's keys, revoke every key (static/js/key-hygiene.js, hub 1.51.0)
  if(typeof signinRulesBuild==='function')signinRulesBuild();   // Sign-in rules: use notice, session times, passkeys only, new passwords, unused people (static/js/signin-rules.js, hub 1.282.0)
  if(typeof adminApiBuild==='function')adminApiBuild();   // Admin API and metrics: keys for scripts and scrapers (static/js/admin-api.js, hub 1.65.0)
  if(typeof encryptionBuild==='function')encryptionBuild();   // Encryption at rest and in transit (static/js/encryption.js, hub 1.102.0)
  if(typeof agentKeysBuild==='function')agentKeysBuild();   // Agent keys: each agent's own key under its computer (static/js/agent-keys.js, hub 1.115.0)
  if(typeof detectionBuild==='function')detectionBuild();   // Detections: rules that open reviewable cases from the audit trail (static/js/detections.js, hub 1.126.0)
  if(typeof flightRecorderBuild==='function')flightRecorderBuild();   // Flight recorder: what each agent did, encrypted and chained (static/js/flight-recorder.js, hub 1.127.0)
  if(typeof provenanceBuild==='function')provenanceBuild();   // Signed provenance: who made each save, signed and chained (static/js/provenance.js, hub 1.128.0)
  if(typeof policyCodeBuild==='function')policyCodeBuild();   // Policy as code: export, check with a dry run and load the hub's rules (static/js/policy-code.js, hub 1.129.0)
  if(typeof complianceBuild==='function')complianceBuild();   // Compliance evidence: SOC 2 and FedRAMP High evidence from the hub's own settings (static/js/compliance.js, hub 1.118.0)
  if(typeof shareLinksBuild==='function')shareLinksBuild();   // Share links: read-only pages of one project, off by default (static/js/share-links.js, hub 1.116.0)
  if(typeof approvalsBuild==='function')approvalsBuild();   // Approvals: waiting for your yes, what waits, recently decided (static/js/approvals.js, hub 1.43.0)
  if(typeof updatesBuild==='function')updatesBuild();   // Updates from GitHub: this hub, the available update, how updates install (static/js/updates.js, hub 1.48.0)
  if(typeof dataRulesBuild==='function')dataRulesBuild();   // Data: retention times, legal holds, export or delete a project or a person (static/js/data-rules.js, hub 1.55.0)
  if(typeof restoresBuild==='function')restoresBuild();   // Data: restore one project or one person from a backup (static/js/restores.js, hub 1.56.0)
  if(typeof integrationsBuild==='function')integrationsBuild();   // Integrations: event webhooks, Slack and Teams chat actions, the daily digest (static/js/integrations.js, hub 1.59.0)
  if(typeof trackersBuild==='function')trackersBuild();   // Integrations: issue trackers, work from a Jira, Linear or Azure Boards issue (static/js/trackers.js, hub 1.66.0)
  if(typeof pluginsBuild==='function')pluginsBuild();   // Plugins: widgets, agents and board jobs added without changing the hub's code (static/js/plugins.js, hub 1.100.0)
  if(typeof marketBuild==='function')marketBuild();   // Plugins: the skill and plugin marketplace shared with other hubs (static/js/marketplace.js, hub 1.138.0)
  if(typeof meaningBuild==='function')meaningBuild();   // Skills and memories: search by meaning, a small local model (static/js/meaning.js, hub 1.132.0)
  const audit=settingsPanel('security','settings-audit','Audit trail','Every change and every refused call on this hub, newest first.');
  const list=el('div');list.id='audit-list';audit.append(list);
  // Projects: the state page defaults for every project without its own, and a way into one project's Settings tab.
  fillEnvironment=buildEnvironmentSettings();
  if(typeof workerProvidersBuild==='function')workerProvidersBuild();   // Model providers for Docker workers: the list the worker settings pick from (static/js/worker-providers.js, hub 1.216.0)
  if(typeof openCodeBuild==='function')openCodeBuild();   // OpenCode for board workers: config versions, AI setup, sealed key files (static/js/opencode-config.js, hub 1.131.0)
  if(window.toolList)window.toolList.build();   // Tools and permissions: one list for the agents on every computer (static/js/tool-list.js, hub 1.279.0)
  const hosts=settingsPanel('infrastructure','settings-worker-health','Docker hosts',
    'Counts include all labeled Hub containers on each engine at the last report. Receivers may share an engine.');
  const hostRows=el('div',undefined,'rows'),reloadHosts=el('button','Refresh','sm ghost');
  hostRows.id='infrastructure-hosts';
  hostRows.setAttribute('aria-live','polite');
  reloadHosts.onclick=loadInfrastructureHosts;
  hosts.append(reloadHosts,hostRows);
  hosts.hidden=!portalMay('board_insights');
  const defaults=settingsPanel('projects','settings-state-defaults','Project state defaults','How every project keeps its state page, history archive and pending notes, unless its own Settings tab says otherwise.');
  const form=el('form');form.id='defaults-form';
  const text=id=>{const i=document.createElement('input');i.id=id;i.autocomplete='off';i.spellcheck=false;return i};
  const num=(id,min,max)=>{const i=document.createElement('input');i.id=id;i.type='number';i.min=min;i.max=max;return i};
  const mode=document.createElement('select');mode.id='defaults-merge';
  for(const [val,t] of DEFAULT_MERGE){const o=el('option',t);o.value=val;mode.append(o)}
  const start=document.createElement('select');start.id='defaults-start-page';   // 1.123.0: the self-updating start page (static/js/start-page.js)
  if(typeof startModeFill==='function')startModeFill(start);
  const pair=(...kids)=>{const d=el('div',undefined,'field-pair');d.append(...kids);return d};
  const save=el('button','Save defaults','primary');save.type='submit';
  form.append(pair(settingsField('State page',text('defaults-state-file')),settingsField('History archive',text('defaults-archive'))),
    pair(settingsField('Pending notes folder',text('defaults-notes-dir')),settingsField('Merge pending notes',mode)),
    pair(settingsField('Recent lines kept on the state page',num('defaults-recent',0,50)),settingsField('Suggested longest state page (bytes)',num('defaults-limit',500,200000))),
    pair(settingsField('How the hub keeps the start page',start),settingsField('Quiet minutes before it is brought up to date',num('defaults-start-quiet',1,1440))),save);
  form.onsubmit=busyHandler(save,async()=>{
    const n=id=>parseInt($(id).value||'0',10)||0;
    await api('project_state_defaults',{state_file:$('defaults-state-file').value.trim(),archive_file:$('defaults-archive').value.trim(),notes_dir:$('defaults-notes-dir').value.trim(),
      merge:mode.value,recent:n('defaults-recent'),state_limit:n('defaults-limit'),...(start.value?{start_page:start.value,start_quiet:n('defaults-start-quiet')||15}:{})});
    notice('Saved the defaults for every project without settings of its own.');await settingsLoad('projects',form);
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
  const hm=settingsPanel('teamwork','settings-teamwork-hubmode','Hub mode','Team mode adds roles, project members and stricter sharing rules. Manage accounts and team sign-in under People.');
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
      if(!await askYesNo({title:'Make this a one-person hub?',text:`These keys of other people stop working until you switch back:\n\n${keys}\n\nTheir locks and open intents end. People, their keys and their project memberships are kept.`,yes:'Switch to one person',danger:true})){hpick.value=hform._was;trackSetting({target:hpick});return}
      r=await api('hub_mode_set',{mode,confirm:true});
    }
    const off=(r.turned_off||[]).length;
    if(typeof peopleForget==='function')peopleForget();
    if(typeof hvModeChanged==='function')hvModeChanged(mode);   // hub 1.212.0: the fold and Mine or Everyone follow at once (static/js/hub-views.js)
    notice(mode==='multi'?'This hub is now for more than one person. Add people in Settings, People.':'This hub is now for one person.'+(off?` ${off} key${off===1?'':'s'} of other people stopped working.`:''));
    await settingsLoad('teamwork',hform);
  });
  hm.append(hform,hnote);
  const team=settingsPanel('teamwork','settings-teamwork-saves','Saves made on an older revision','With merging enabled, independent edits save together. Changes to the same lines still need review.');
  const tform=el('form');tform.id='teamwork-form';
  const merge=document.createElement('select');merge.id='teamwork-merge';
  for(const [val,t] of TEAMWORK_MERGE){const o=el('option',t);o.value=val;merge.append(o)}
  const tsave=el('button','Save','primary');tsave.type='submit';
  const tnote=el('p','','muted small-note');tnote.id='teamwork-mode';
  tform.append(settingsField('Merge saves',merge),tsave);
  tform.onsubmit=busyHandler(tsave,async()=>{
    await api('teamwork_settings_set',{settings:{merge_saves:merge.value}});
    notice(merge.value==='never'?'Saves made on an older revision are refused again.':'Saves made on an older revision are merged when the agent asks.');await settingsLoad('teamwork',tform);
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
    notice('Saved the lock settings.');await settingsLoad('teamwork',lform);
  });
  lreset.onclick=busyHandler(lreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_LOCK_KEYS.map(k=>[k,null]))});
    notice('Locks follow this hub\'s defaults again.');await settingsLoad('teamwork',lform);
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
    notice('Saved the scratchpad settings.');await settingsLoad('teamwork',sform);
  });
  sreset.onclick=busyHandler(sreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_SCRATCH_KEYS.map(k=>[k,null]))});
    notice('The scratchpad follows this hub\'s defaults again.');await settingsLoad('teamwork',sform);
  });
  pad.append(sform,snote);
  // Clashes (hub 1.96.0): a merged save refused on clashing lines is kept for a person to settle side by side on the clash screen.
  const cl=settingsPanel('teamwork','settings-teamwork-clashes','Clashes','When two agents change the same lines of a file, the second save is refused so nothing is lost. With this on, the hub also keeps that save, and you pick what to keep from both sides on the clash screen, then land it as a new revision.');
  cl.hidden=true;   // until the hub answers: Find a setting knows it before (SETTINGS_LATE)
  const cform=el('form');cform.id='teamwork-clash-form';
  const con=lpick('teamwork-clashes',[['keep','Keep them to settle on the clash screen'],['off','Off: the save is only refused']]),cdays=lpick('teamwork-clash-days',[]);
  const csave=el('button','Save','primary');csave.type='submit';
  const creset=el('button','Use the defaults');creset.id='teamwork-clash-reset';creset.type='button';
  const copen=el('a','Open the clash screen','button');copen.href='static/clashes.html';
  const cnote=el('p','','muted small-note');cnote.id='teamwork-clash-note';
  const cacts=el('div',undefined,'actions start');cacts.append(csave,creset,copen);
  cform.append(lpair(settingsField('Clashing saves',con),settingsField('An unsettled clash expires after',cdays)),cacts);
  cform.onsubmit=busyHandler(csave,async()=>{
    const now={clashes:con.value,clash_days:+cdays.value},was=cform._was||{},changed={};
    for(const k of TEAMWORK_CLASH_KEYS)if(now[k]!==was[k])changed[k]=now[k];
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    await api('teamwork_settings_set',{settings:changed});
    notice('Saved the clash settings.');await settingsLoad('teamwork',cform);
  });
  creset.onclick=busyHandler(creset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_CLASH_KEYS.map(k=>[k,null]))});
    notice('Clashes follow this hub\'s defaults again.');await settingsLoad('teamwork',cform);
  });
  cl.append(cform,cnote);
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
    notice('Saved the settings for more than one person.');await settingsLoad('teamwork',mform);
  });
  mreset.onclick=busyHandler(mreset,async()=>{
    await api('teamwork_settings_set',{settings:Object.fromEntries(TEAMWORK_MULTI.map(([k])=>[k,null]))});
    notice('These follow the defaults again.');await settingsLoad('teamwork',mform);
  });
  multi.append(mform,mnote);
  // 1.74.0: a place on its tab for each settings panel another script builds (SETTINGS_SLOTS), after the panels the tab's own scripts made.
  for(const [id,pane] of SETTINGS_SLOTS){const d=el('div',undefined,'settings-slot');d.id='settings-slot-'+id;$('settings-pane-'+pane).append(d)}
  for(const [pane,text] of [['tasks','How the hub hands out work: tasks sent to Auto, and the agent board\'s leader and settings. Which agents take board work stays on the Board, under Sub agents.'],
    ['skills','Which computers and apps get which skills, and when a memory nobody touched is flagged.'],
    ['usage','Alerts, budgets, quotas, prices, and when usage is flagged. What was used is on Status: press a figure there for the breakdown.']]){
    const p=el('p',text,'muted small-note settings-intro');$('settings-pane-'+pane).prepend(p);
  }
  // Clean up unreferenced files moved here from Status (the panel is in the page markup; status.js still runs its buttons).
  const gc=$('gc-preview')&&$('gc-preview').closest('.panel');
  if(gc){gc.id='gc-panel';settingsSlot('gc-panel').append(gc)}
  // Settings, People: built by static/js/people.js, shown only on a multi-user hub.
  settingsTabs.show('infrastructure',portalMay('environment_defaults'));
  settingsTabs.show('people',false);
  if(typeof approvalsBuild!=='function')settingsTabs.show('approvals',false);   // an older page without static/js/approvals.js
  else (typeof portalWho==='function'?portalWho():Promise.resolve(null)).then(w=>{
    if(typeof portalMay!=='function'||portalMay('approvals_inbox',w))api('approvals_inbox').then(i=>approvalsCount(i.count)).catch(()=>{});
  });
  if(typeof portalWho==='function')portalWho().then(w=>{
    if(!w||w.hub_account)return;
    const sn=$('settings-signin');if(sn)sn.hidden=true;
    if(w.role!=='owner'){const ch=$('settings-identity-change');if(ch)ch.hidden=true}
  });
  api('teamwork_settings').then(t=>settingsTabs.show('people',t.mode==='multi')).catch(()=>{});
  for(const k of Object.keys(SETTINGS_SUBS))settingsSubs(k);   // 1.115.0: the submenus of the long tabs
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
// These forms share a loader. Refresh saved values without discarding edits in sibling forms.
const settingsDrafts=new Map();
const savedValues=new WeakMap();
// A refresh can replace the controls themselves (retention). Keep edits by field ID.
function refreshDraftForm(form,fill,saved){
  if(!form)return;
  const edits=new Map();
  for(const input of form.elements){
    if(!saved&&settingsDrafts.has(input))edits.set(input.id,settingsDrafts.get(input));
    settingsDrafts.delete(input);
  }
  fill();
  for(const input of form.querySelectorAll('input[type=number],select,textarea')){
    if(!input.id||input.disabled||input.closest('label[hidden]'))continue;
    savedValues.set(input,input.value);
    if(!edits.has(input.id)||input.value===edits.get(input.id))continue;
    input.value=edits.get(input.id);
    settingsDrafts.set(input,input.value);
  }
  showDraftState(form);
}
function trackSetting(event){
  const input=event.target;
  if(!savedValues.has(input))return;
  if(input.value===savedValues.get(input))settingsDrafts.delete(input);
  else settingsDrafts.set(input,input.value);
  showDraftState(input.form);
}
function showDraftState(form){
  const dirty=[...form.elements].some(input=>settingsDrafts.has(input));
  form.classList.toggle('settings-unsaved',dirty);
  const tab=$(form.closest('.pane').getAttribute('aria-labelledby'));
  tab.classList.toggle('has-draft',!!form.closest('.pane').querySelector('.settings-unsaved'));
}
addEventListener('beforeunload',event=>{
  if(settingsDrafts.size){event.preventDefault();event.returnValue=true}
});
async function settingsLoad(key,savedForm){
  if(key==='general'&&typeof displaySettingsAgain==='function'&&displaySettingsAgain)displaySettingsAgain();   // 1.307.0
  if(key!=='projects'&&key!=='teamwork'&&key!=='infrastructure')return loadSettingsPanels(key).then(()=>{settingsRead.add(key)});   // 1.312.6: from now on the page says which panels it has
  const pane=$('settings-pane-'+key);
  if(!savedForm&&pane.querySelector('.settings-unsaved'))return;
  if(savedForm)for(const input of savedForm.elements)settingsDrafts.delete(input);
  await loadSettingsPanels(key);settingsRead.add(key);
  for(const form of pane.querySelectorAll('#defaults-form,form[id^=teamwork-]')){
    for(const input of form.querySelectorAll('input:not([type=checkbox]):not([type=password]):not([type=hidden]),select')){
      savedValues.set(input,input.value);
      if(settingsDrafts.has(input)){
        const draft=settingsDrafts.get(input);
        if(input.value===draft||input.closest('.panel[hidden]'))settingsDrafts.delete(input);
        else input.value=draft;
      }
    }
    showDraftState(form);
  }
}
async function loadSettingsPanels(key){
  if(key==='general'){
    settingsTabs.growing=Promise.all([typeof setupDiscoveryLoad==='function'?setupDiscoveryLoad().catch(()=>{}):null,   // 1.142.0: not waited for, so the rest of the tab shows at once
      typeof profilesLoad==='function'?profilesLoad().catch(()=>{}):null]);   // 1.151.0: portable profiles, not waited for either
    if(typeof wdPanelLoad==='function')wdPanelLoad().catch(()=>{});   // 1.305.0
    const thinking=typeof thinkLoad==='function'?thinkLoad().catch(()=>{}):null;   // 1.269.0
    const box=$('settings-mirrors');
    box.replaceChildren(...['theme-toggle','palette-toggle','look-toggle','motion-toggle'].map(settingsMirror).filter(Boolean));
    const [s,w]=await Promise.all([api('hub_identity').catch(()=>null),typeof portalWho==='function'?portalWho():null,thinking]),sum=$('settings-identity-summary');
    const canEdit=!!s&&!!$('identity-toggle')&&(typeof portalMay!=='function'||portalMay('hub_identity_set',w));
    $('settings-identity-change').disabled=!canEdit;
    $('settings-identity-change').hidden=!canEdit;
    if(!s){sum.replaceChildren(el('p','This hub cannot change its name here.','muted small-note'));return}
    const name=el('p');name.append(el('span','Name: ','muted'),el('strong',s.name));
    const links=el('p');links.append(el('span','Sidebar links: ','muted'),s.links.length?s.links.map(l=>l.label).join(', '):'none');
    const b=s.branding,look=el('p');   // 1.50.0: the owner's own logo and tab icon
    if(b)look.append(el('span','Logo and tab icon: ','muted'),b.logo&&b.icon?'your own logo and icon':b.logo?'your own logo, the hub\'s tab icon':b.icon?'your own tab icon':'the hub\'s own',b.hide_name&&(b.logo||b.icon)?' (name hidden)':'');
    sum.replaceChildren(name,...(b?[look]:[]),links);
  }else if(key==='account'){   // 1.115.0: Your account (static/js/account.js) and Sign-in and passkeys (static/js/signin-settings.js)
    await Promise.all([typeof accountLoad==='function'?accountLoad().catch(()=>{}):null,typeof signinSettingsLoad==='function'?signinSettingsLoad().catch(()=>{}):null]);
  }else if(key==='security'){
    const box=$('audit-list');   // the audit trail (static/js/audit.js); the older portal log only where that script did not load
    await Promise.all([accessSettings(),typeof openDoorLoad==='function'?openDoorLoad():null,typeof guardrailsLoad==='function'?guardrailsLoad():null,typeof secretChecksLoad==='function'?secretChecksLoad():null,typeof plantedLoad==='function'?plantedLoad():null,typeof projectSecretsHubLoad==='function'?projectSecretsHubLoad():null,typeof keyHygieneLoad==='function'?keyHygieneLoad():null,typeof signinRulesLoad==='function'?signinRulesLoad():null,typeof adminApiLoad==='function'?adminApiLoad():null,typeof encryptionLoad==='function'?encryptionLoad():null,typeof agentKeysLoad==='function'?agentKeysLoad():null,typeof shareLinksLoad==='function'?shareLinksLoad():null,typeof detectionLoad==='function'?detectionLoad():null,typeof flightRecorderLoad==='function'?flightRecorderLoad():null,typeof provenanceLoad==='function'?provenanceLoad():null,typeof policyCodeLoad==='function'?policyCodeLoad():null,typeof complianceLoad==='function'?complianceLoad():null,typeof auditTrailLoad==='function'?auditTrailLoad():api('audit_list').then(rows=>{
      box.replaceChildren(...rows.map(r=>el('p',[new Date(r.at*1000).toLocaleString(),r.actor,r.operation,r.target].filter(Boolean).join(' · '))));
      if(!rows.length)box.append(el('p','Nothing yet.','muted small-note'));
      fold(box,{keep:5,noun:'entries',key:'audit-list'});
    })]);
  }else if(key==='infrastructure'){
    await loadInfrastructureHosts();
    if(portalMay('environment_defaults'))fillEnvironment(await api('environment_defaults').catch(()=>null),false);
    if(typeof workerProvidersLoad==='function')await workerProvidersLoad().catch(e=>notice(e.message,true));
    if(window.toolList)window.toolList.load().catch(e=>notice(e.message,true));   // 1.279.0
    if(typeof openCodeLoad==='function')await openCodeLoad().catch(e=>notice(e.message,true));
  }else if(key==='projects'){
    const [d,list]=await Promise.all([api('project_state_defaults_get').catch(()=>null),projects.length?projects:api('list_projects')]);
    if(!projects.length)projects=list;
    const panel=$('settings-state-defaults');panel.hidden=!d;
    if(d){const s=d.settings;for(const [id,val] of [['defaults-state-file',s.state_file],['defaults-archive',s.archive_file],['defaults-notes-dir',s.notes_dir],['defaults-recent',s.recent],['defaults-limit',s.state_limit],['defaults-start-quiet',s.start_quiet||15]])$(id).value=String(val);$('defaults-merge').value=s.merge;if(typeof startModeFill==='function')startModeFill($('defaults-start-page'));if(s.start_page)$('defaults-start-page').value=s.start_page}
    const pick=$('settings-project'),keep=pick.value;
    pick.replaceChildren(...list.filter(p=>!p.archived).concat(list.filter(p=>p.archived)).map(p=>new Option(p.name+(p.archived?' (archived)':''),p.id)));
    if([...pick.options].some(o=>o.value===keep))pick.value=keep;else if(current&&[...pick.options].some(o=>o.value===current.id))pick.value=current.id;
    $('settings-project-open').disabled=!pick.options.length;
    if(typeof removalBulkLoad==='function')await removalBulkLoad();   // 1.75.0: the removal guard summary on this tab
    if(typeof liveChecksHubLoad==='function')await liveChecksHubLoad();   // 1.95.0: checks every project must pass before going live
    if(typeof eventRulesHubLoad==='function')await eventRulesHubLoad();   // 1.233.0: "when this happens, do that" rules on or off for the hub
    if(typeof previewOpenHubLoad==='function')await previewOpenHubLoad();   // 1.246.0: running previews opened on other devices
  }else if(key==='approvals'){
    if(typeof approvalsLoad==='function')await approvalsLoad();
  }else if(key==='data'){
    if(typeof dataRulesLoad==='function')await dataRulesLoad();
    else $('settings-pane-data').prepend(el('p','Reload the page to see the data settings.','muted small-note'));
    if(typeof restoresLoad==='function')await restoresLoad();
    await settingsMoved('data');
  }else if(key==='integrations'){
    if(typeof integrationsLoad==='function')await integrationsLoad();
    else $('settings-pane-integrations').replaceChildren(el('p','Reload the page to see the integrations.','muted small-note'));
    if(typeof trackersLoad==='function')await trackersLoad();   // 1.66.0
  }else if(key==='plugins'){
    if(typeof pluginsLoad==='function')await pluginsLoad();
    else $('settings-pane-plugins').replaceChildren(el('p','Reload the page to see the plugins.','muted small-note'));
    if(typeof marketLoad==='function')await marketLoad();   // 1.138.0
  }else if(key==='updates'){
    if(typeof updatesLoad==='function')await updatesLoad();
  }else if(key==='tasks'||key==='skills'||key==='usage'){
    await settingsMoved(key);
  }else if(key==='people'){
    await settingsPeople();
  }else if(key==='teamwork'){
    const t=await api('teamwork_settings').catch(()=>null);
    $('settings-teamwork-saves').hidden=!t;
    const modes=!!(t&&t.modes),multi=!!(t&&t.mode==='multi');   // a hub before 1.32.0 has one mode
    const w=typeof portalWho==='function'?await portalWho():null;
    $('settings-teamwork-hubmode').hidden=!modes||(typeof portalMay==='function'&&!portalMay('hub_mode_set',w));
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
    $('settings-teamwork-clashes').hidden=!c.clashes;   // a hub before 1.96.0 keeps no clashes
    if(c.clashes){
      $('teamwork-clash-days').replaceChildren(...c.clash_days.map(d=>new Option(d+' days',String(d))));
      const cf=$('teamwork-clash-form');cf._was={};
      for(const [id,key] of [['teamwork-clashes','clashes'],['teamwork-clash-days','clash_days']]){$(id).value=String(t.settings[key]);cf._was[key]=t.settings[key]}
      const cown=TEAMWORK_CLASH_KEYS.filter(k=>t.own.includes(k));
      $('teamwork-clash-reset').hidden=!cown.length;
      $('teamwork-clash-note').textContent=cown.length?'You changed '+cown.length+' of these; the rest follow the defaults.':'Using the defaults: clashing saves are kept, and one nobody settles expires after 14 days.';
    }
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
/* 1.74.0: the tabs that hold panels other scripts build (SETTINGS_SLOTS). Each panel is made and filled by its own script, as on the page it
   came from; a panel the hub or this session cannot use stays out. */
async function settingsMoved(key){
  const w=typeof portalWho==='function'?await portalWho():null,may=op=>typeof portalMay!=='function'||portalMay(op,w);
  const jobs=[];
  if(key==='data'){
    if(typeof offsiteRefresh==='function'&&may('offsite_get'))jobs.push(offsiteRefresh(true));
    const gc=$('gc-panel');if(gc)gc.hidden=!may('gc_blobs');
    if($('storage-chart')&&!$('storage-chart').dataset.fed&&may('hub_status'))jobs.push(api('hub_status').then(()=>{$('storage-chart').dataset.fed='1'}));   // the stored-content bar (static/ui/storage-chart.js) fills from it
  }else if(key==='tasks'){
    if(window.selfRuns&&may('self_runs'))jobs.push(window.selfRuns.hub());   // 1.276.0: what runs by itself (static/js/self-runs.js)
    if(typeof inboxRefresh==='function'&&may('routing_get'))jobs.push(inboxRefresh(true));
    if(typeof deployTargetsLoad==='function'&&may('deploy_targets_list'))jobs.push(deployTargetsLoad());   // 1.153.0: Deploy targets (static/js/deploy-targets.js)
    if(typeof roomLoad==='function'&&may('plan_room_get'))jobs.push(roomLoad());   // 1.274.0: When there is room (static/js/plan-room.js)
    if(typeof boardSettings==='function'&&typeof boardPanel==='function'&&may('board_settings')){
      boardPanel();   // the board's own panels (static/js/board.js); its settings go to this tab
      jobs.push((async()=>{if(typeof boardRoster==='function'&&typeof boardAgentsState!=='undefined'&&!boardAgentsState)await boardRoster();await boardSettings()})());
    }
  }else if(key==='skills'){
    if(typeof renderSkillSubs==='function'&&may('skill_subscriptions'))jobs.push((async()=>{
      if(typeof skillList!=='undefined'&&!skillList.length)[skillList,skillTagList]=await Promise.all([api('skill_catalog'),api('skill_tags_list')]);   // the Which list
      await renderSkillSubs();
    })());
    if(typeof staleSetting==='function'&&may('memory_settings'))jobs.push(api('memory_settings').then(c=>{memoryStaleDays=c.stale_days;staleSetting();$('memory-stale-days').value=String(memoryStaleDays)}));
    if(typeof meaningLoad==='function'&&may('meaning_status'))jobs.push(meaningLoad());   // search by meaning (static/js/meaning.js, hub 1.132.0)
  }else if(key==='usage'){
    if(typeof usageAlertsRefresh==='function'&&may('usage_alerts'))jobs.push(usageAlertsRefresh());
    if(typeof usageCostRefresh==='function'&&may('usage_cost'))jobs.push(usageCostRefresh());
    if(typeof usageDaysRefresh==='function'&&may('usage_days'))jobs.push(usageDaysRefresh());
  }
  await Promise.all(jobs.map(j=>Promise.resolve(j).catch(e=>notice(e.message,true))));
  const pane=$('settings-pane-'+key);let none=pane.querySelector(':scope>.settings-none');
  const shown=[...pane.querySelectorAll(':scope>.panel,:scope>.settings-slot>.panel')].some(n=>!n.hidden);
  if(!shown&&!none){none=el('p','Nothing to set here on this hub.','muted small-note settings-none');pane.append(none)}
  if(none)none.hidden=shown;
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
let settingsFindEach=null;   // hub 1.227.0: set by buildSettingsSearch
/* hub 1.312.6: panels that are made, or show themselves, only once their Settings page was read: [page, panel, its name, the call that fills it]. Until
   then Find a setting and Jump to know them from here, for whoever may make that call; once the page was read (settingsRead) the page itself says what
   there is. A script that gets such a panel adds its line. portal_tests/jump_settings_test.js holds the names against the scripts. */
const SETTINGS_LATE=[
  ['account','ls-passkeys','Passkeys',''],['account','ls-password','Password and authenticator app',''],['account','ls-portal','Ask for this sign-in to open the portal',''],['account','ls-apps','Connect an AI app',''],
  ['infrastructure','settings-environments','Development environments','environment_defaults'],['infrastructure','settings-worker-providers','Model providers for Docker workers','worker_providers_get'],
  ['security','settings-open-doors','Open to the outside','open_doors'],['security','hub-secrets-panel','Secrets on computers, for every project','hub_secrets_get'],
  ['teamwork','settings-teamwork-clashes','Clashes','teamwork_settings'],['teamwork','settings-teamwork-multi','More than one person','teamwork_settings'],
  ['projects','removal-bulk-panel','Removal guard','removal_guard_list'],['projects','live-checks-hub-panel','Checks before going live, for every project','live_checks_hub_get'],
  ['projects','event-rules-hub-panel','When this happens, do that','event_rules_hub_get'],['projects','preview-open-panel','Open previews on other devices','preview_open_settings'],
  ['data','offsite','Off-disk copies','offsite_get'],
  ['tasks','self-runs-hub','Runs by itself','self_runs'],['tasks','task-routing','Task routing','routing_get'],['tasks','board-settings','Leader and settings','board_settings'],
  ['tasks','settings-deploy-targets','Deploy targets','deploy_targets_list'],['tasks','settings-room','When there is room','plan_room_get'],
  ['skills','skill-subs-panel','Who gets which skills','skill_subscriptions'],['skills','memory-stale-panel','Memories not touched lately','memory_settings'],['skills','memory-check-panel','Weekly memory check','memory_check_settings'],
  ['usage','usage-alerts','Usage alerts','usage_alerts'],['usage','usage-cost-limits','Budgets, quotas and prices','usage_cost'],['usage','usage-days-flag-panel','When usage is flagged','usage_days']];
const settingsRead=new Set();
function settingsLate(key,had){
  if(settingsRead.has(key))return [];
  return SETTINGS_LATE.filter(([tab,id,,op])=>tab===key&&!had.has(id)&&(op?typeof portalMay!=='function'||portalMay(op):!!$('settings-signin')&&!$('settings-signin').hidden)
    &&(id!=='settings-teamwork-multi'||!$('settings-tabs-people').hidden));   // the People page shows only on a hub for more than one person, and so does this panel
}
function buildSettingsSearch(){
  const search=el('input');
  search.type='search';
  search.id='settings-search';
  search.placeholder='Find a setting';
  search.setAttribute('aria-label','Find a setting');
  const results=el('div');
  results.id='settings-results';
  results.hidden=true;
  settingsTabs.wrap.prepend(search,results);
  function update(){
    const query=search.value.trim().toLowerCase();
    results.replaceChildren();
    results.hidden=!query;
    settingsTabs.bar.hidden=!!query;
    if(!query){settingsTabs.move();return}
    /* 1.307.0: word by word, in any order, by everyday words too, and best first (static/js/word-match.js). */
    const rows=[];settingsFindEach((key,title,panel,words,name)=>rows.push({key,title,panel,words,name}));
    for(const {row:{key,title,panel}} of wmFind(query,rows,r=>({name:r.name,words:r.words,said:wmSaid(r.key+(r.panel?'/'+r.panel.id:''))}))){
      const button=el('button',title,'ghost sm');
      button.type='button';
      button.onclick=()=>{
        search.value='';
        update();
        openHubSettings(key,panel?.id);
      };
      results.append(button);
    }
    if(!results.childElementCount)results.append(el('p','No matching settings','muted small-note'));
  }
  /* hub 1.227.0: the walk Find a setting makes, on its own so that Jump to reads the very same list (settingsFindList, below): every tab
     shown to this person, then every panel on it that is not hidden, each handed to match with the words it is found by. The lines under
     this keep the indent they had inside update(), so that a change to the search words still lands on the same lines. */
  settingsFindEach=function(match){
    for(const [key,title] of SETTINGS_TABS){
      if($('settings-tabs-'+key).hidden)continue;
      match(key,title,null,title,title);
      const pane=$('settings-pane-'+key);
      const there=[],had=new Set();
      for(const panel of pane.querySelectorAll('.panel[id]')){
        const ancestor=panel.parentElement.closest('[hidden]');
        if(panel.hidden||(ancestor&&ancestor!==pane&&pane.contains(ancestor)))continue;   // 1.312.6: over the pane stands Settings itself, hidden while you are elsewhere
        const heading=panel.querySelector(':scope > h3,:scope > h2,:scope > .panel-heading h3');
        if(!heading)continue;
        const name=heading.textContent.trim();
        const labels=[...panel.querySelectorAll('label')].map(label=>typeof glossOwnText==='function'?glossOwnText(label):label.firstChild?.nodeValue||'');   // 1.225.0: whole when a word in it is underlined (static/js/glossary.js)
        there.push({panel,name,labels});had.add(panel.id);
      }
      for(const [,id,name] of settingsLate(key,had))there.push({panel:{id},name,labels:[]});
      for(const {panel,name,labels} of there){
        const hints={
          'settings-appearance':'theme colours colors motion',
          'settings-thinking':'how hard agents think effort reasoning plan lasts longer kind of work',   // 1.269.0
          'settings-my-words':'my words snippets snippet text expander slash commands canned replies templates phrases saved text shortcuts keep a text reuse',   // 1.305.0
          'settings-planted':'planted hidden instructions prompt injection invisible characters zero-width poisoned skill suspicious texts caution hold marked skills',   // 1.234.0
          'settings-display':'dates times clock 12-hour 24-hour am pm time zone timezone week first day money currency dollars usd exchange rate format',   // 1.217.0
          'settings-account':'account keys apps computers sync devices preferences rename',
          'settings-environments':'docker runtime containers development environments model escalation OpenCode limits',
          'settings-key-hygiene':'api keys expiry',
          'settings-signin-rules':'banner use notice consent session timeout idle sign out automatically concurrent browsers passkeys only phishing-resistant breached leaked password inactive unused people disable fedramp nist compliance',   // 1.282.0
          'settings-opencode':'opencode config mcp servers key files secrets ai setup worker',
          'settings-tools':'tools permissions mcp servers allow deny ask never commands same on every computer laptop claude codex gemini opencode settings sync',   // 1.279.0
          'settings-worker-providers':'model providers endpoint openai compatible api key file codex claude plan bridge local model docker workers',
          'ls-passkeys':'passkey passkeys fingerprint face sign-in',   // 1.115.0: Sign-in and passkeys, under Your account
          'ls-password':'password authenticator code totp two-factor 2fa sign-in',
          'ls-portal':'portal sign-in login recovery',
          'ls-sso':'sso openid keycloak authentik authelia provider',
          'ls-apps':'apps connector claude duet register',
          'settings-agent-keys':'agent keys per-agent revoke',
          'settings-state-defaults':'project state history notes'
        };
        match(key,title+' / '+name,panel,[name,hints[panel.id],...labels].join(' '),name);
      }
    }
  };
  search.oninput=update;
  search.onkeydown=event=>{
    if(event.key==='Escape'){event.preventDefault();search.value='';update()}
    if(event.key==='Enter'){event.preventDefault();results.querySelector('button')?.click()}
  };
}
/* hub 1.227.0: what Find a setting can find, as plain rows for another script: {tab, tabName, panel (its id, '' for the tab itself), name,
   words}. Nothing is kept: it is read from the page each time, so a tab or panel this person is not shown is never in it. */
function settingsFindList(){
  const out=[],names=new Map(SETTINGS_TABS);
  if(typeof settingsFindEach!=='function')return out;
  settingsFindEach((tab,title,panel,words)=>{
    const tabName=names.get(tab)||tab;
    out.push({tab,tabName,panel:panel?panel.id:'',name:panel?String(title).slice(tabName.length+3):tabName,words:String(words||'')});
  });
  return out;
}
/* Jump to (static/ui/command-palette.js, both looks) offers each of them, found by the same words. A tab reads "Infrastructure settings";
   a panel keeps its own name and says "Settings" and its tab on the right. Choosing one opens it the way Find a setting does. */
function settingsJump(){
  return settingsFindList().map(s=>({label:s.panel?s.name:s.tabName+' settings',hint:s.panel?'Settings, '+s.tabName:'Settings',words:s.words,
    at:s.tab+(s.panel?'/'+s.panel:''),run:()=>openHubSettings(s.tab,s.panel||undefined)}));
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(settingsJump);
function openHubSettings(tab,panelId){
  view('settings');
  let last;
  try{last=localStorage.getItem('hub.settings.tab')}catch{}
  const review=k=>k==='approvals'&&!!$('review-tab');   // 1.312.6: Settings opens Settings, also when Review was open last
  if(!tab&&last&&!review(last)&&$('settings-tabs-'+last)?.hidden===false)tab=last;
  if(!tab&&review(settingsTabs.current))tab=SETTINGS_TABS[0][0];
  const search=$('settings-search');
  if(search.value){search.value='';search.oninput()}
  settingsTabs.select(tab||settingsTabs.current);
  if(panelId)run(async()=>{
    await settingsTabs.loading;
    const panel=$(panelId);
    if(!panel||panel.hidden||settingsTabs.current!==tab)return;
    revealIn(panel);
    const focus=panel.querySelector('.settings-heading,h3,h2')||panel;
    if(focus.tagName!=='BUTTON')focus.tabIndex=-1;
    focus.focus({preventScroll:true});
    focus.scrollIntoView({block:'center'});
    if(tab!=='general')return;   // 1.269.0: Setup and routing fills in above some of the panels there: go back to the one asked for, unless you went on meanwhile
    const at=scrollY;
    await settingsTabs.growing;
    if(document.activeElement===focus&&scrollY===at)focus.scrollIntoView({block:'center'});
  })();
}
settingsBuild();
$('settings-view').addEventListener('input',trackSetting);
$('settings-view').addEventListener('change',trackSetting);
// Keep each form mounted so closing a section preserves its draft and server messages.
function foldSetting(id){
  const panel=$(id);
  const heading=panel?.querySelector(':scope > h3');
  if(!heading)return;
  const toggle=el('button',heading.textContent,'settings-heading');
  toggle.type='button';
  const body=el('div');
  body.id=id+'-body';
  toggle.setAttribute('aria-controls',body.id);
  panel.classList.add('settings-fold');
  while(heading.nextSibling)body.append(heading.nextSibling);
  heading.replaceChildren(toggle);
  panel.append(body);
  function expand(open){
    toggle.setAttribute('aria-expanded',String(open));
    panel.classList.toggle('is-closed',!open);
    body.hidden=!open;
  }
  const preference='hub.settings.open.'+id;
  toggle.onclick=()=>{
    expand(body.hidden);
    try{localStorage.setItem(preference,String(!body.hidden))}catch{}
  };
  let open=false;
  try{open=localStorage.getItem(preference)==='true'}catch{}
  expand(open);
}
[
  'settings-guardrails','settings-secrets','settings-key-hygiene','settings-signin-rules','settings-audit',
  'settings-teamwork-locks','settings-teamwork-scratch','settings-teamwork-clashes','settings-teamwork-multi',
  'settings-data-holds','settings-data-export','removal-guard-panel',
  'secret-checks-panel','project-state-settings','project-danger'
].forEach(foldSetting);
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
/* ---- 1.74.0: pages keep what matters at a glance; the breakdowns open in a pop-up (a wide dialog, both looks). A pop-up is made once and keeps
   its contents: the scripts that fill a panel keep filling it there. popupBody(key) is where another script puts a panel it builds later. ---- */
const popups={};
function popupMake(key,title,note){
  if(popups[key])return popups[key];
  const d=el('dialog',undefined,'wide popup');d.id='popup-'+key;d.setAttribute('aria-labelledby','popup-'+key+'-title');
  const head=el('div',undefined,'dialog-head'),h=el('h2',title);h.id='popup-'+key+'-title';head.append(h);
  if(note)head.append(el('p',note,'muted'));
  const body=el('div',undefined,'dialog-body');body.id='popup-'+key+'-body';
  const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.id='popup-'+key+'-close';
  acts.append(el('span',undefined,'spacer'),close);
  d.append(head,body,acts);
  const p={key,dialog:d,body,opener:null};
  close.onclick=()=>shut(d);
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  d.addEventListener('click',e=>{   // a press outside the box closes it, as the other wide dialogs do
    if(e.target!==d)return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)shut(d);
  });
  d.addEventListener('close',()=>{const o=p.opener;p.opener=null;if(o&&o.isConnected&&typeof o.focus==='function')o.focus()});
  document.body.append(d);
  return popups[key]=p;
}
function popupHold(key,title,node,note){const p=popupMake(key,title,note);if(node&&node.parentNode!==p.body)p.body.append(node);return p}
function popupBody(key){return popups[key]?popups[key].body:null}
function popupOpen(key,from){
  const p=popups[key];if(!p)return;
  p.opener=from||document.activeElement;
  openDialog(p.dialog);
}
function popupClose(key){const p=popups[key];if(p)shut(p.dialog)}
function popupCloseAll(){for(const p of Object.values(popups))shut(p.dialog)}
/* A figure that opens its breakdown: key is a pop-up, or settings:<tab> for a tab of this page. */
function popupTile(tile,key,what){
  const toSettings=key.startsWith('settings:');
  tile.classList.add('stat-pop');tile.tabIndex=0;tile.setAttribute('role','button');
  if(!toSettings)tile.setAttribute('aria-haspopup','dialog');
  const go=()=>toSettings?openHubSettings(...key.slice(9).split('/')):popupOpen(key,tile);
  tile.onclick=go;
  tile.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go()}};
  tile.append(el('span',what||(toSettings?'Open in Settings':'Details'),'stat-more'));
  return tile;
}
// Status: the overview figures stay; device tasks, handoffs and reported agent limits open from their figures. Clean up and off-disk copies are
// on Settings, Data; usage alerts, budgets, quotas, prices and flags on Settings, Usage and alerts.
{
  const sv=$('status-view');
  const tasks=$('task-list')&&$('task-list').closest('.panel'),hand=$('status-handoffs')&&$('status-handoffs').closest('.panel');
  if(tasks)popupHold('tasks','Recent device tasks',tasks,'Syncs, deploys and other work sent to your computers. What still waits or runs comes first, then the newest; failed ones stay in sight when older rows are folded away.');
  if(hand)popupHold('handoffs','Recent handoffs',hand,'Work handed from one computer or app to another.');
  const lim=$('usage-list');
  if(lim){
    const was=lim.closest('details');
    popupHold('limits','Reported agent limits',lim,'When an agent last said it reached a usage limit, and when it expects it to reset.');
    if(was)was.remove();
  }
  popupMake('usage-days','Usage by day','What each computer, app and person did each day.');
  popupMake('usage-cost','Usage and cost','Tokens and cost your agents reported. Budgets, quotas and prices are in Settings, Usage and alerts.');
  if(sv)for(const c of sv.querySelectorAll(':scope>.columns'))if(!c.children.length)c.remove();
  const more=sv&&sv.querySelector('.status-more');
  if(more&&!$('status-moved')){
    const p=el('p',undefined,'muted small-note moved-note');p.id='status-moved';
    const link=(text,tab)=>{const b=el('button',text,'link-button');b.type='button';b.dataset.settingsLink=tab;return b};
    p.append('Press a figure for its breakdown. Clean up and off-disk copies are in ',link('Settings, Data','data'),'; usage alerts, budgets and flags in ',
      link('Settings, Usage and alerts','usage'),'.');
    more.prepend(p);
  }
}
// Memories: at a glance and the library stay; adding a memory and the tidy-up list open from buttons under the summary.
{
  const add=$('memory-form')&&$('memory-form').closest('.panel'),tidy=$('memory-tidy-panel'),sum=$('memory-summary');
  const cols=add&&add.parentNode;
  if(add)popupHold('memory-add','Add a memory',add,'One durable fact, hub-wide or for one project. Never store passwords or keys here.');
  if(cols&&cols.classList.contains('columns'))cols.classList.add('one-col');
  if(tidy)popupHold('memory-tidy','Memories to check',tidy);
  if(sum&&!$('memory-glance-actions')){
    const row=el('div',undefined,'actions start');row.id='memory-glance-actions';
    const a=el('button','Add a memory','primary sm');a.type='button';a.id='memory-add-open';a.setAttribute('aria-haspopup','dialog');
    a.onclick=()=>popupOpen('memory-add',a);
    const t=el('button','Memories to check','sm');t.type='button';t.id='memory-tidy-open';t.setAttribute('aria-haspopup','dialog');
    t.onclick=()=>popupOpen('memory-tidy',t);
    row.append(a,t);sum.after(row);
  }
}
