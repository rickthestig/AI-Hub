/* Find settings by what you want to do (hub 1.199.0; UX-SETTINGS and the settings index of UI-04 in docs/orchestration-roadmap.md). Typing
   in Settings' Find a setting box now also matches plain requests and their usual words ("stop spending", "keep working overnight", "do not
   send code outside", "why is my task stuck", "undo an update"...), shown first under Suggested, each with where it leads (Settings ›
   Usage and alerts › Spending limits) and one sentence on what it does and how it differs from the control people confuse it with. Enter
   opens the first. The panel-name matches of static/js/settings-page.js follow as before.
   It is an index only: it opens existing pages and panels (openHubSettings, the Board, Connect devices, Home), keeps no settings of its own
   and shows an entry only when its tab or page is shown to you. Every top-level name here starts with si. Nothing here uses innerHTML. */
const SI_INTENTS=[
  {say:'Stop spending',words:'stop spending budget budgets cost costs money limit limits cap spend price pay monthly bill',tab:'usage',panel:'settings-slot-usage-cost-limits',where:'Usage and alerts › Spending limits',
    why:'Budgets and alerts warn you and never stop an agent. A monthly routing limit (Infrastructure, Setup and routing) stops new board work before it is handed out, and a hold keeps money aside for work already running.'},
  {say:'Limit what the board may spend',words:'routing limit dispatch hold holds reserve usd enforcement stop new work',tab:'infrastructure',panel:'settings-setup-discovery',where:'Infrastructure › Setup and routing',
    why:'The monthly USD limit is checked before each hand-out, retry and review; a warning only tells you, a limit stops new work.'},
  {say:'Keep working overnight',words:'keep working overnight unattended while away night laptop off close laptop turn off computer schedule asleep',tab:'tasks',panel:'settings-slot-board-settings',where:'Tasks and board › Leader and settings',
    why:'The board hands out work while the computer that runs each agent stays on. A project\'s time windows and spending are in its Tools, Automation; a task\'s What is blocking it says what it waits for.'},
  {say:'Do not send code outside',words:'do not send code outside private privacy local only cloud internet network offline outside egress allow list keep code',tab:'infrastructure',panel:'settings-environments',where:'Infrastructure › Docker environments',
    why:'Two separate controls: where an agent runs (routing rules, Setup and routing) and whether a worker container may reach the internet (each environment\'s network allow list).'},
  {say:'Why is my task stuck?',words:'why is my task stuck waiting not starting never starts queued slow stalled blocked pending',go:()=>view('board'),page:'board',where:'Board › the task',
    why:'Open the task on the Board: What is blocking it names the prerequisite, approval, missing worker or quiet agent. The Work Log\'s Queue says who goes next.'},
  {say:'Make this computer a worker',words:'make this computer a worker add computer pair enroll receiver device worker connect',go:()=>connections(),page:'connections',where:'Connect devices',
    why:'Pair the computer, start its receiver (aihub.py agent) and let it take board work; its report then shows what it can run.'},
  {say:'Fix the wrong agent name',words:'fix the wrong agent name label rename agent identity which agent key',tab:'security',panel:'settings-agent-keys',where:'Security › Agent security › Agent keys',
    why:'The app that sent the work, the computer, the controller, the worker and the actual author are told apart; each agent\'s own key carries its name.'},
  {say:'Where did my change go?',words:'where did my change go change proposed approval approvals merged deployed saved verified waiting review',tab:'approvals',where:'Approvals',
    why:'Proposed, saved, merged, deployed and verified are different steps: a change waiting for you is here; a saved one is in the project\'s History; a deploy shows on the project.'},
  {say:'Check texts for hidden instructions',words:'hidden planted instructions prompt injection invisible characters poisoned malicious skill memory plugin text to look at safe hold marked',tab:'security',panel:'settings-planted',where:'Security › Agent security › Texts to look at',
    why:'The hub marks texts agents read that hold something people do not see, and tells the agent. It refuses nothing. A switch there makes a marked skill wait for approval; Secret checks beside it look for keys instead.'},
  {say:'Undo an update',words:'undo an update rollback roll back revert downgrade previous version update history',tab:'updates',panel:'settings-updates-history',where:'Updates › History',
    why:'Rolling the hub back, pinning a client version and restoring a project revision (the project\'s History) are three different undos.'},
  {say:'Hide widgets',words:'hide widgets home layout customize simpler home calm dashboard panels rearrange',go:()=>view('home'),page:'home',where:'Home',
    why:'Customize under Home\'s widgets arranges them for you only; Try the simpler Home folds the rest away, in this browser.'},
  {say:'When a deploy fails, do something',words:'when this happens do that event rule rules automatic automatically react trigger if then deploy fails failed notify needs you',tab:'projects',panel:'event-rules-hub-panel',where:'Projects › When this happens, do that',
    why:'The rules themselves are in each project\'s Settings tab: when a deploy, a check or a routine fails, files change or a project goes quiet, add an item to the board, run a routine, start a flow or send an alert. Here you turn them all off, and see which projects have some.'},
  {say:'Let a form or a script start work here',words:'start from outside form script monitor webhook address url zapier n8n shortcut github endpoint trigger automation call hub',page:'projects',where:'A project\'s Settings tab › Start from outside',go:()=>view('projects'),
    why:'Open the project, then its Settings tab. You write the work beforehand and make an address; each call waits for your yes. Rules above it react to what happens inside the hub instead, and Event webhooks tell other services about it.'},
  {say:'Open a preview on my phone',words:'open preview on my phone another device tablet laptop app running look at it remote qr preview share link',tab:'projects',panel:'preview-open-panel',where:'Projects › Open previews on other devices',
    why:'A task\'s preview runs on one computer and answers only there. With this on, its pop-up has the link Open on this device. A share link is something else: it shows a project\'s files.'},
  {say:'Show progress to someone without an account',words:'show progress someone client customer friend colleague outside page status how is it going public share link recruiter reviewer visitor',tab:'security',panel:'settings-share-links',where:'Security › Access and API › Pages people outside can open',
    why:'Here you turn them on or off for the whole hub. You make the page in the project\'s Settings tab, or in its Tools: a progress page shows only words you write and steps you choose, a share link shows the project\'s files.'},
  {say:'Move my hub',words:'move my hub migrate migration move server backup restore export copy new machine',tab:'data',panel:'settings-data-export',where:'Data › Export and restore',
    why:'A full backup restores this hub elsewhere; a setup package (Work Log) carries one project\'s setup. Computers and sign-ins are reconnected after either.'}];
// The best few intents for a query: (nearly) every word of the query starts a word of the entry's request or its usual words.
const SI_STOP=new Set(['a','an','the','my','me','to','is','it','its','do','how','can','when','what','where','of','for','on','in','and','or','be','am','are','i','want','would','like','please','should']);
function siMatch(query,shown=()=>true){
  const q=String(query||'').toLowerCase().replace(/[^a-z0-9 ]+/g,' ').split(/\s+/).filter(w=>w.length>1&&!SI_STOP.has(w));
  if(!q.length)return [];
  const out=[];
  for(const it of SI_INTENTS){
    if(!shown(it))continue;
    const hay=(it.say+' '+it.words).toLowerCase();
    const hits=q.filter(w=>hay.split(/\s+/).some(h=>h.startsWith(w))).length;
    if(hits>=(q.length<=2?q.length:Math.ceil(q.length*.75)))out.push([hits+(it.say.toLowerCase().includes(q.join(' '))?2:0),it]);
  }
  return out.sort((a,b)=>b[0]-a[0]).slice(0,3).map(x=>x[1]);
}
function siShown(it){
  if(it.tab){const t=$('settings-tabs-'+it.tab);return !!t&&!t.hidden}
  const nav=$(it.page+'-tab');return !nav||!nav.hidden;
}
function siOpen(it){
  const s=$('settings-search');
  if(it.go){if(s){s.value='';s.oninput&&s.oninput()}it.go();return}
  openHubSettings(it.tab,it.panel);
}
function siDraw(){
  const s=$('settings-search'),results=$('settings-results');if(!s||!results)return;
  results.querySelector('.si-suggested')?.remove();
  const found=siMatch(s.value,siShown);
  // 1.208.0 (UX-21): a setting you may not change still shows, locked, with who can change it, instead of disappearing.
  const locked=siMatch(s.value,it=>!!it.tab&&!siShown(it)).slice(0,Math.max(0,3-found.length));
  if(!found.length&&!locked.length)return;
  const box=el('div',undefined,'si-suggested');box.setAttribute('role','group');box.setAttribute('aria-label','Suggested');
  box.append(el('small','Suggested','muted si-head'));
  for(const it of found){
    const b=el('button',undefined,'si-item');b.type='button';
    b.append(el('strong',it.say),el('small','Settings'+(it.tab?' › ':' · ')+it.where,'muted si-where'),el('span',it.why,'si-why'));
    b.onclick=()=>siOpen(it);
    box.append(b);
  }
  for(const it of locked){
    const b=el('div',undefined,'si-item si-locked');b.setAttribute('role','note');
    b.append(el('strong',it.say),el('small','Settings › '+it.where+' · not open to you','muted si-where'),
      el('span','A hub owner changes this. Ask one of them, and name this place: Settings › '+it.where+'. For one project, its Tools › Why a setting wins shows what holds and why.','si-why'));
    box.append(b);
  }
  if(results.lastElementChild?.matches?.('p'))results.lastElementChild.remove();   // "No matching settings": a suggestion matched
  results.prepend(box);results.hidden=false;
}
{
  const s=$('settings-search');
  if(s)s.addEventListener('input',siDraw);   // after settings-page.js redraws the panel matches
}
