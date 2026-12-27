/* Find settings by what you want to do (hub 1.199.0; UX-SETTINGS and the settings index of UI-04 in docs/orchestration-roadmap.md). Typing
   in Settings' Find a setting box now also matches plain requests and their usual words ("stop spending", "keep working overnight", "do not
   send code outside", "why is my task stuck", "undo an update"...), shown first under Suggested, each with where it leads (Settings ›
   Usage and alerts › Spending limits) and one sentence on what it does and how it differs from the control people confuse it with. Enter
   opens the first. The panel-name matches of static/js/settings-page.js follow as before.
   It is an index only: it opens existing pages and panels (openHubSettings, the Board, Connect devices, Home), keeps no settings of its own
   and shows an entry only when its tab or page is shown to you. Every top-level name here starts with si. Nothing here uses innerHTML. */
const SI_INTENTS=[
  {say:'Stop spending',words:'stop spending budget budgets cost costs money limit limits cap spend price pay monthly bill',tab:'usage',panel:'settings-slot-usage-cost-limits',where:'Usage and alerts › Spending limits',
    why:'Budgets and alerts warn you and never stop an agent. A monthly routing limit (General, Setup and routing) stops new board work before it is handed out, and a hold keeps money aside for work already running.'},
  {say:'Limit what the board may spend',words:'routing limit dispatch hold holds reserve usd enforcement stop new work',tab:'general',panel:'settings-setup-discovery',where:'General › Setup and routing',
    why:'The monthly USD limit is checked before each hand-out, retry and review; a warning only tells you, a limit stops new work.'},
  {say:'Choose how hard agents think',words:'thinking think effort reasoning hard little much plan lasts longer cheaper save usage small tasks low high',tab:'general',panel:'settings-thinking',where:'General › Thinking',
    why:'One step for each kind of work: small tasks with little thinking, planning and reviews with much. A task and an agent on the board can have their own.'},   // hub 1.268.0
  {say:'Limit what waits for you',words:'waiting for me at most limit review pile too much to look at agents start nothing new needs you overwhelmed',tab:'tasks',panel:'settings-slot-board-settings',where:'Tasks and board › Leader and settings',
    why:'While that many things of a project wait for you, agents start nothing new there and finish what is open. A project can have its own number: its Tools, Automation.'},   // hub 1.273.0
  {say:'Use what my plan has left',words:'when there is room plan allowance left over unused lost reset weekly limit use up spare capacity before it resets night',tab:'tasks',panel:'settings-room',where:'Tasks and board › When there is room',
    why:'Tasks and routines you mark go out shortly before a plan resets, and only while enough of it is left. Nothing goes out this way until you tick a plan.'},   // hub 1.274.0
  {say:'Keep working overnight',words:'keep working overnight unattended while away night laptop off close laptop turn off computer schedule asleep',tab:'tasks',panel:'settings-slot-board-settings',where:'Tasks and board › Leader and settings',
    why:'The board hands out work while the computer that runs each agent stays on. A project\'s time windows and spending are in its Tools, Runs by itself; a task\'s What is blocking it says what it waits for.'},
  {say:'See everything that runs by itself',words:'runs by itself automatic automation schedule scheduled nightly cron flow flows routine routines rule rules repeating recurring trigger what starts next run last run turn off what is running',tab:'tasks',panel:'self-runs-hub',where:'Tasks and board › Runs by itself',
    why:'Flows, routines, rules, addresses from outside, scheduled tests, checks and repeating work, each with on or off, its last run and the next one. For one project: its Tools, Runs by itself.'},   // hub 1.276.0
  {say:'Do not send code outside',words:'do not send code outside private privacy local only cloud internet network offline outside egress allow list keep code',tab:'infrastructure',panel:'settings-environments',where:'Infrastructure › Docker environments',
    why:'Two separate controls: where an agent runs (routing rules, Setup and routing) and whether a worker container may reach the internet (each environment\'s network allow list).'},
  {say:'Find an old conversation',words:'find old conversation conversations chat chats session sessions search history talk transcript claude codex opencode where did i say',page:'connections',where:'Connect devices › Find a conversation',go:()=>window.talkFind.open(''),
    why:'Your computers look through their own conversations with agents, where you typed aihub.py find on. The search in Talk looks only through conversations begun on the hub.'},   // hub 1.280.0
  {say:'Same tools on every computer',words:'same tools permissions mcp server servers every computer laptop allow deny forbid never ask commands git push claude codex gemini opencode sync settings',tab:'infrastructure',panel:'settings-tools',where:'Infrastructure › Tools and permissions',
    why:'One list of tool servers and of commands agents may never use, use after asking, or use freely. Each computer waits for your yes. What Docker workers get is set apart, under OpenCode for board workers.'},   // hub 1.279.0
  {say:'Why is my task stuck?',words:'why is my task stuck waiting not starting never starts queued slow stalled blocked pending',go:()=>view('board'),page:'board',where:'Board › the task',
    why:'Open the task on the Board: What is blocking it names the prerequisite, approval, missing worker or quiet agent. The Work Log\'s Queue says who goes next.'},
  {say:'Make this computer a worker',words:'make this computer a worker add computer pair enroll receiver device worker connect',go:()=>connections(),page:'connections',where:'Connect devices',
    why:'Pair the computer, start its receiver (aihub.py agent) and let it take board work; its report then shows what it can run.'},
  {say:'Read the weekly digest',words:'weekly digest summary report week past digests send',go:()=>$('status-tab').click(),page:'status',where:'Status › Weekly digest',
    why:'What every agent did in the last seven days, what looks stuck and what needs you. Send now, past ones, and the day it goes out are there.'},   // hub 1.312.6
  {say:'Remove a computer',words:'remove a computer delete forget revoke disconnect unlink old lost stolen laptop device pc',go:()=>connections(),page:'connections',where:'Connect devices › the computer › Details',
    why:'Revoke, last in the computer\'s Details, ends its key at once: it can no longer read or save here. Files already on it stay there.'},   // hub 1.312.6
  {say:'Fix the wrong agent name',words:'fix the wrong agent name label rename agent identity which agent key',tab:'security',panel:'settings-agent-keys',where:'Security › Agent security › Agent keys',
    why:'The app that sent the work, the computer, the controller, the worker and the actual author are told apart; each agent\'s own key carries its name.'},
  {say:'Where did my change go?',words:'where did my change go change proposed approval approvals merged deployed saved verified waiting review',tab:'approvals',where:'Approvals',
    why:'Proposed, saved, merged, deployed and verified are different steps: a change waiting for you is here; a saved one is in the project\'s History; a deploy shows on the project.'},
  {say:'Check texts for hidden instructions',words:'hidden planted instructions prompt injection invisible characters poisoned malicious skill memory plugin text to look at safe hold marked',tab:'security',panel:'settings-planted',where:'Security › Agent security › Texts to look at',
    why:'The hub marks texts agents read that hold something people do not see, and tells the agent. It refuses nothing. A switch there makes a marked skill wait for approval; Secret checks beside it look for keys instead.'},
  {say:'Go back to an older version',words:'undo a save restore old version versions previous earlier revision revisions history compare difference diff changes go back mistake',go:()=>view('projects'),page:'projects',where:'A project\'s History',
    why:'Open the project, then its History: Changes compares a revision with the one before it, and Restore brings an older one back as a new save, so nothing after it is lost.'},   // hub 1.312.6
  {say:'Undo an update',words:'undo an update rollback roll back revert downgrade previous version update history',tab:'updates',panel:'settings-updates-history',where:'Updates › History',
    why:'Rolling the hub back, pinning a client version and restoring a project revision (the project\'s History) are three different undos.'},
  {say:'Take one task\'s work back out',words:'take work back out undo a task revert remove what one agent changed keep later work go back change bad result',go:()=>view('board'),page:'board',where:'Board › the task',
    why:'Open the finished task: Take this work back out removes only what it changed and keeps what was saved after it. For a save without a task, open Changes in the project\'s History. Restoring a revision instead takes the whole project back to it.'},   // hub 1.271.0
  {say:'Look at new packages before they come in',words:'new packages package npm pypi pip typosquat fake name supply chain malicious dependency install script lock file hold check library always fine',page:'projects',where:'A project\'s Settings tab › Dependencies › New packages',go:()=>view('projects'),
    why:'Open the project, its Settings tab, then Dependencies. A package that a change adds is looked up first: does it exist, how old is it, is its name one letter from a well known one. For every project at once: Settings, Projects, Checks before going live.'},   // hub 1.272.0
  {say:'See what is not saved on a computer',words:'not saved yet unsaved changes changed files laptop desktop other computer behind forgot save push from here phone',go:()=>view('projects'),page:'projects',where:'A project\'s Overview › Not saved yet',
    why:'Each project says how many files its folders on your computers hold that the hub does not, with Save it now. Undo on a computer is the other way round: files back as they were.'},   // 1.277.0 (static/js/unsaved.js)
  {say:'Watch an app for new errors after a deploy',words:'new errors after deploy app log logs crash exception traceback monitor watch 500 production sentry docker',go:()=>view('projects'),page:'projects',where:'A project\'s Tools › New errors',
    why:'The computer that deploys the app reads its log and tells what was not there before. Release safeguards look at whether the services are healthy, and roll back.'},   // 1.278.0 (static/js/app-errors.js)
  {say:'Test an app for ways to break in',words:'break in test security hack attack pentest penetration vulnerability holes sql injection xss agent sealed copy container safe owasp',go:()=>view('projects'),page:'projects',where:'A project\'s Tools › Break-in test',
    why:'A computer of yours starts a sealed copy of the app, an agent looks for ways in, and what it can show is listed with the fix. New errors looks at the log of the real app, and Checks before going live at the files of a save.'},   // 1.325.0 (static/js/break-in.js)
  {say:'Have an agent try my app',words:'app tester test my app like a person user use click around find bugs faults broken buttons exploratory testing qa browser phone schedule',go:()=>view('projects'),page:'projects',where:'A project\'s Tools › App tester',
    why:'An agent uses a private copy of the app as a person would and puts what breaks on the board. Off until you switch it on for a project. Scheduled tests run the commands you wrote; this one finds its own way.'},   // hub 1.322.0
  {say:'Choose what Home shows',words:'hide widgets home layout customize edit page simpler home calm dashboard panels rearrange add widget picker',go:()=>view('home'),page:'home',where:'Home',
    why:'Everything on Home is a widget. Add widget puts one on or takes it off, Arrange moves and resizes them. Only you see your layout.'},
  {say:'When a deploy fails, do something',words:'when this happens do that event rule rules automatic automatically react trigger if then deploy fails failed notify needs you',tab:'projects',panel:'event-rules-hub-panel',where:'Projects › When this happens, do that',
    why:'The rules themselves are in each project\'s Settings tab: when a deploy, a check or a routine fails, files change or a project goes quiet, add an item to the board, run a routine, start a flow or send an alert. Here you turn them all off, and see which projects have some.'},
  {say:'Let a form or a script start work here',words:'start from outside form script monitor webhook address url zapier n8n shortcut github endpoint trigger automation call hub',page:'projects',where:'A project\'s Settings tab › Start from outside',go:()=>view('projects'),
    why:'Open the project, then its Settings tab. You write the work beforehand and make an address; each call waits for your yes. Rules above it react to what happens inside the hub instead, and Event webhooks tell other services about it.'},
  {say:'Open a preview on my phone',words:'open preview on my phone another device tablet laptop app running look at it remote qr preview share link',tab:'projects',panel:'preview-open-panel',where:'Projects › Open previews on other devices',
    why:'A task\'s preview runs on one computer and answers only there. With this on, its pop-up has the link Open on this device. A share link is something else: it shows a project\'s files.'},
  {say:'Show progress to someone without an account',words:'show progress someone client customer friend colleague outside page status how is it going public share link recruiter reviewer visitor',tab:'security',panel:'settings-share-links',where:'Security › Access and API › Pages people outside can open',
    why:'Here you turn them on or off for the whole hub. You make the page in the project\'s Settings tab, or in its Tools: a progress page shows only words you write and steps you choose, a share link shows the project\'s files.'},
  {say:'Put a web page online',words:'put online publish website web page site landing page host hosting address domain url send link public anyone internet deploy html',tab:'security',panel:'settings-share-links',where:'Security › Access and API › Pages people outside can open',
    why:'Here you set the address for pages and switch them on. You put a page there in its project: Tools, Put it online. You see which files go along, and anyone with the address can open it until you take it down.'},
  {say:'See what is open to the outside',words:'what is open outside exposed public door doors access who can get in ways in links addresses keys tokens services list close everything unused external reachable',tab:'security',panel:'settings-open-doors',where:'Security › Open to the outside',
    why:'Every link, page, address, key and service that lets somebody in, on one page, with who opened it, its last use and Close. The switches that allow links and previews at all are where they were.'},   // hub 1.270.0
  {say:'Move my hub',words:'move my hub migrate migration move server backup restore export copy new machine',tab:'data',panel:'settings-data-export',where:'Data › Export and restore',
    why:'A full backup restores this hub elsewhere; a setup package (Work Log) carries one project\'s setup. Computers and sign-ins are reconnected after either.'},
  {say:'Keep texts I write often',words:'my words snippets snippet text expander slash type / canned reply phrase saved text reuse template shortcut write once',tab:'general',panel:'settings-my-words',where:'General › My words',
    why:'Type / in a box where you write to an agent or a person, and pick one. Only you see them.'},   // hub 1.305.0
  {say:'Add another person',words:'add another person people user users member someone invite share hub friend family colleague team second account more than one',tab:'teamwork',panel:'settings-teamwork-hubmode',where:'Teamwork › Hub mode',
    why:'A hub for more than one person gives each their own sign-in and computers. Once it is one, Settings, People is where you add them or send them an invite link. For a look at one project, a share link is enough.'},   // hub 1.307.0, from here on
  {say:'Change your password, two-factor or passkeys, or sign out',words:'change my password new reset two factor 2fa authenticator code passkey fingerprint log out logout sign out signout login account',link:'signin-link',where:'Your account › Sign-in and passkeys',go:()=>location.assign('#settings/account/signin'),
    why:'How you sign in to this portal, and the button that signs this browser out. How long everybody stays signed in is in Security, Sign-in rules.'},
  {say:'Alerts on your phone and computer, or turn them off',words:'turn off notifications notification alerts alert mute silence quiet hours push phone sound email address slack discord teams ping tell me when stop',link:'alerts-link',where:'Alerts and notifications',go:()=>$('alerts-link').click(),
    why:'Which events tell you something, where they go, and quiet hours. When usage is high is set apart, under Usage and alerts.'},
  {say:'Link a project to GitHub, GitLab or Azure DevOps',words:'github gitlab azure devops repos git link repo repository push pull commit commits branch token sync backup code',page:'projects',where:'A project\'s Settings tab › Git link',go:()=>view('projects'),
    why:'Open the project, then its Settings tab. Each save becomes a commit, and commits made there come back here.'}];
// The best few intents for a query: (nearly) every word of the query is in the entry's request or its usual words. 1.307.0: by the words of
// static/js/word-match.js, so "costs" finds "cost"; a wrong letter is forgiven only when nothing matches without that.
function siMatch(query,shown=()=>true){
  const q=wmWords(query).filter(w=>w.length>1);
  if(!q.length)return [];
  for(const loose of [false,true]){
    const out=[];
    for(const it of SI_INTENTS){
      if(!shown(it))continue;
      const hay=wmText(it.say+' '+it.words).words;
      const hits=q.map(w=>wmWord(w,hay,true,loose)).filter(Boolean);
      if(hits.length>=(q.length<=2?q.length:Math.ceil(q.length*.75)))out.push([hits.reduce((a,b)=>a+b,0)/4+(wmPlain(it.say).includes(q.join(' '))?2:0),it]);
    }
    if(out.length)return out.sort((a,b)=>b[0]-a[0]).slice(0,3).map(x=>x[1]);
  }
  return [];
}
function siShown(it){
  if(it.link){const a=$(it.link);return !!a&&!a.hidden}   // 1.307.0: a page of its own, reached by a link of the Settings menu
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
/* 1.307.0: Jump to offers them too, under what has the name, and never locked ones. */
function siJump(){return SI_INTENTS.filter(siShown).map(it=>({label:it.say,hint:it.where.split(' › ')[0],words:it.words,run:()=>siOpen(it)}))}
if(typeof window==='object')(window.jumpToExtras=window.jumpToExtras||[]).push(siJump);
{
  const s=$('settings-search');
  if(s)s.addEventListener('input',siDraw);   // after settings-page.js redraws the panel matches
}
