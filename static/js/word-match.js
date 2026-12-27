/* One way to match what somebody types against a name (hub 1.307.0), for Find a setting (settings-page.js, settings-intents.js), Jump to
   (static/ui/command-palette.js) and the filters of Skills and Memories. Words may come in any order, little words do not count, "computers" finds
   "computer", an everyday word finds the hub's word for it (WM_SAME), and one wrong letter is forgiven in a word of five or more, but only when nothing
   is found without it. WM_SAID is the one list of what people call a page, a setting or an action when they do not know its name. A new place that people
   would ask for in other words gets its words there. The table of phrases that must work is in portal_tests/word_match_test.js.
   Loaded before settings-page.js. Nothing here calls the hub or touches the page. Every top-level name starts with wm. */
const WM_STOP=new Set('a an the my me to is it its do does did how can could when what where who why which of for on in and or be am are i we want would like please should with at from this that have has get there here all every any'.split(' '));
/* Words that mean the same on this hub. They count a little less than the word itself, and never for the name of a project, a skill or a file. */
const WM_SAME=['computer machine laptop pc desktop device','delete remove erase','colour color theme','cost costs price spend spending money budget','person user member people colleague friend',
  'picture image photo','setting settings preference preferences options configuration','alert notification notify','chat conversation talk','error problem failure','update upgrade','folder directory',
  'schedule scheduled routine cron','password passcode','login signin','git github gitlab repository repo'].map(s=>s.split(' '));
const wmSame=new Map();for(const g of WM_SAME)for(const w of g)wmSame.set(w,g);
/* What people say, by place: a page (page:<tab>), a Settings tab (security), a panel (general/settings-appearance), or a line of Jump to by its name (line:<name>).
   Phrases with commas between them, the likeliest first. */
const WM_SAID={
  'page:home':'dashboard, start page, front page, overview, widgets, edit home page',
  'page:projects':'file explorer, files, folders, my projects, search files, code, archive, upload a file, upload files, add files, drop files, download project, download a project, zip',
  'page:connections':'computers, add computer, connect a computer, my devices, laptop, new computer, pair, link a device, install the client, apps, connectors, task inbox, remove a computer, forget a computer, terminal, command line, cli',
  'page:board':'tasks, kanban, to do, todo, todo list, task list, agents at work, backlog, running agents, what is running, what is running now, who is working',
  'page:talk':'chat, chats, messages, ask an agent, conversation, conversations',
  'page:skills':'skill library, recipes, know how, procedures',
  'page:memories':'memory, remember, facts, what agents know',
  'page:status':'errors, health, what is wrong, problems, is the hub ok, server, diagnostics, disk space, version, uptime, is everything ok, everything ok',
  'page:review':'approve, approvals, waiting for me, pending changes, proposals, decisions, accept changes, merge',
  'page:work-log':'worklog, log, history of work, what did agents do, activity, queue, capacity, reports',
  general:'preferences, options',
  account:'my account, profile, my keys, api keys, who am i',
  updates:'update the hub, upgrade, new version, check for updates, which version, install update',
  data:'backup, backups, restore, retention, export, storage',
  security:'secure, protection, privacy, access',
  approvals:'what waits for my yes, approval rules, ask me first, auto approve, too many approvals',
  people:'add another person, add a user, invite someone, invite, users, members, family, colleague, friend, add friend, team, roles, permissions',
  usage:'costs, spending, tokens, how much did it cost, bill, limits, usage',
  integrations:'slack, teams, webhooks, jira, linear, azure boards, chat apps, trackers',
  plugins:'extensions, add ons, addons, marketplace, install a plugin',
  'general/settings-appearance':'dark mode, light mode, night mode, dark theme, animations, turn off animations, look, font size, colours, theme, reduce movement, background, classic look, bigger text, text size, transparent, transparency, see through, wallpaper',
  'general/settings-display':'24 hour clock, 24h, time format, date format, time zone, currency, dollars, euro, week starts on monday, language, region',
  'general/settings-identity':'rename the hub, hub name, logo, icon, branding',
  'general/settings-thinking':'which model, how hard agents think, reasoning',
  'general/settings-setup-discovery':'which model, choose a model, model routing, change model, default agent, which agent does the work',
  'general/settings-setup-guide':'getting started, first steps, onboarding, tutorial, set up again',
  'general/settings-help-words':'glossary, underlined words, tooltips, explain words',
  'general/settings-profiles':'presets, profiles, switch profile',
  'account/settings-account':'sync my settings, my keys, revoke a key',
  'account/ls-password':'change my password, new password, forgot password, two factor, two factor authentication, 2fa, authenticator',
  'account/ls-passkeys':'passkey, fingerprint, face id, security key',
  'account/ls-portal':'log out, sign out, log in, logout, sign in',
  'data/settings-data-retention':'delete old files, delete old data, how long things are kept, keep history, auto delete',
  'data/gc-panel':'delete old files, clean up, free up space, disk full, unused files, storage',
  'data/offsite':'backup, off site backup, copy backups elsewhere, s3, cloud backup, nas, how often backups run',
  'data/settings-data-restore':'restore a backup, undelete, get a project back, recover, trash, recycle bin, deleted projects',
  'data/settings-data-export':'export my data, download everything, delete my data, take out, delete a project',
  'security/settings-audit':'who did what, audit log, activity log, logs, history of changes',
  'security/settings-guardrails':'what agents may do, block commands, limits for agents, agent permissions, dangerous commands',
  'security/settings-agents-stop':'stop everything, kill switch, emergency stop, pause agents, stop agents, stop all agents',
  'security/settings-key-hygiene':'old keys, unused keys, expired keys, rotate keys, api key',
  'security/settings-encryption':'encrypt, encryption at rest, recovery key, fips',
  'security/settings-secrets':'passwords in code, leaked keys, secret scan',
  'security/settings-share-links':'public links, share a project, share link, publish a page, put it online, website',
  'approvals/settings-approvals-rules':'auto approve, approve automatically, too many approvals, fewer approvals, stop asking me',
  'projects/removal-bulk-panel':'ask before deleting, make agents ask before deleting, protect files, deleted files',
  'skills/memory-check-panel':'weekly check, check memories, tidy memories',
  'teamwork/settings-teamwork-hubmode':'add another person, more than one person, multi user, team mode, single user',
  'teamwork/settings-teamwork-locks':'lock files, locked files, locks',
  'tasks/board-settings':'pause the board, board settings, lead agent, orchestrator, how many agents at once',
  'tasks/self-runs-hub':'routines, routine, automations, scheduled jobs, cron, runs by itself, flows, rules',
  'tasks/settings-deploy-targets':'deploy, where to deploy, servers',
  'skills/settings-meaning':'semantic search, embeddings, search by meaning',
  'usage/usage-cost-limits':'costs, budget, spending limit, stop spending, price list, monthly limit',
  'usage/usage-alerts':'usage warning, plan limit, tell me when my plan runs out',
  'integrations/integrations-chat':'slack, microsoft teams, chat bot',
  'integrations/integrations-webhooks':'webhook, webhooks, zapier, n8n',
  'integrations/integrations-digest':'daily summary, daily email, digest',
  'integrations/settings-trackers':'jira, linear, azure boards, work items, github issues, issues',
  'infrastructure/settings-worker-providers':'which model, local model, ollama, openai key, claude api key, anthropic api key, api endpoint, model provider, openrouter',
  'infrastructure/settings-environments':'docker, containers, sandbox',
  'infrastructure/settings-tools':'mcp, mcp servers, allow commands, tool permissions',
  'line:Change the colour theme':'dark mode, light mode, night mode, dark theme, switch to dark, colours, color, palette, look',
  'line:Settings':'preferences, options, configuration, all settings',
  'line:Sign-in and passkeys':'log out, sign out, logout, signout, two factor, 2fa, log in, login, authenticator, account security',
  'line:Set up or change the password':'change my password, new password, forgot password, reset password',
  'line:Approve a computer\'s code':'enter code, sign in code, pairing code, add computer',
  'line:New project':'create project, start a project, add project, make a project',
  'line:Help: glossary and guides':'help, manual, documentation, docs, how to, guide, what does this word mean, support',
  'line:Keyboard shortcuts':'hotkeys, keys, key bindings, shortcut keys',
  'line:What\'s new in this hub':'whats new, release notes, changelog, what changed, new features, latest version',
  'line:The next seven days: what runs when':'week, this week, upcoming, coming up, routine, routines, schedule, calendar, what runs next, planned',
  'line:See what runs next in your calendar':'calendar, ical, google calendar, subscribe, outlook',
  'line:New task':'add task, create task, give an agent work, start work, new job, todo, schedule a task, task for later',
  'line:Go back to an older version':'undo a save, undo my save, restore old version, restore an old version, previous version, compare versions, version history, history, revisions, diff',
  'line:Read the weekly digest':'weekly digest, weekly summary, weekly report',
  'line:Choose what Home shows':'edit home page, edit home, customize home, arrange widgets',
  'line:Write to an agent':'new chat, new conversation, ask claude, message an agent, prompt',
  'line:Quick notes':'note, notes, write something down, sticky notes',
  'line:Search everything: files, notes, memories, skills, handoffs and board tasks':'search, find, look for something',
  'line:Copy a link to this page, or open it on your phone':'share this page, qr code, open on my phone, phone, mobile',
  'line:Import skills from a git repository':'add skills, import skills, install skills, more skills',
};
function wmSaid(place){return Object.prototype.hasOwnProperty.call(WM_SAID,place)?WM_SAID[place]:''}
function wmPlain(s){return String(s||'').toLowerCase().normalize('NFD').replace(/[\p{M}'’]/gu,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim()}
const wmKept=new Map();
function wmText(s){   // the plain text and its words, kept: the same names are asked about at every letter
  s=String(s||'');let t=wmKept.get(s);
  if(!t){const plain=wmPlain(s);t={plain,words:plain?[...new Set(plain.split(' '))]:[]};if(wmKept.size>6000)wmKept.clear();wmKept.set(s,t)}
  return t;
}
/* The words that count in what was typed. When all are little words ("how to"), they are what there is. */
function wmWords(q){const all=[...new Set(wmPlain(q).split(' '))].filter(Boolean),big=all.filter(w=>!WM_STOP.has(w));return big.length?big:all}
/* A name of a file is looked for as it is written: "b.m", "src/app". */
function wmFiley(q){return /\S[.\/\\]\S/.test(String(q||'').trim())}
function wmStem(w){const s=w.replace(/(?:ings?|ed|s)$/,'').replace(/(ss|x|z|ch|sh)e$/,'$1');return s.length>=4?s:w}
/* One letter wrong, missing, too many, or two swapped. */
function wmNear(a,b){
  if(Math.abs(a.length-b.length)>1)return false;
  let i=0;while(i<a.length&&i<b.length&&a[i]===b[i])i++;
  let x=a.length,y=b.length;while(x>i&&y>i&&a[x-1]===b[y-1]){x--;y--}
  return x-i<=1&&y-i<=1||x-i===2&&y-i===2&&a[i]===b[i+1]&&a[i+1]===b[i];
}
/* How well one typed word is among words: 4 the word, 3 the start of one, 2 another form of it, 1.5 another word for it, 1 with one letter wrong, 0 not. */
function wmWord(w,words,same,loose){
  let best=0;const stem=wmStem(w);
  for(const h of words){
    if(h===w)return 4;
    if(w.length>1&&h.startsWith(w))best=Math.max(best,3);
    else if(best<2&&stem.length>=4&&(h.startsWith(stem)||h.length>=4&&stem===wmStem(h)))best=2;
  }
  if(!best&&same){const g=wmSame.get(w)||wmSame.get(stem);if(g&&words.some(h=>g.includes(h)))best=1.5}
  if(!best&&loose&&w.length>=5)for(const h of words)if(h.length>=4&&(wmNear(w,h)||h.length>w.length+1&&(wmNear(w,h.slice(0,w.length))||wmNear(w,h.slice(0,w.length+1))))){best=1;break}
  return best;
}
function wmCalled(p,said){return !!said&&said.split(',').some(s=>wmText(s).plain===p)}   // people call it exactly that (WM_SAID)
/* How well something answers what was typed: {grade, pts}, or null. it: {name, words (more it is found by), said (WM_SAID), thing (a project or a skill: by its name alone)}.
   4 its name; 3 its name starts a word with it, or has every word, or people call it that; 2 the words are elsewhere in it, or mean the same;
   1 several words scattered over what it is found by, or (only when loose is asked for, because nothing better was found) with a letter wrong, or most of a
   longer sentence. */
function wmScore(q,it,loose){
  const p=wmPlain(q),n=wmText(it.name);if(!p)return null;
  if(n.plain===p)return {grade:4,pts:1000};
  const at=(' '+n.plain).indexOf(' '+p);
  /* 1.312.6: the start of a longer word ("week" in "Weekly memory check") comes after what people call exactly that. */
  if(at>=0&&!it.thing&&/^[\p{L}\p{N}]/u.test(n.plain.slice(at+p.length))&&!wmCalled(p,it.said))return {grade:3,pts:785-at*.2-(n.plain.length-p.length)*.1};
  if(at>=0&&!(it.thing&&at>0))return {grade:3,pts:1050-at*4-(n.plain.length-p.length)*.1+(!it.thing&&wmCalled(p,it.said)?20:0)};
  const words=wmWords(q),every=(list,min,same,bad)=>words.every(w=>wmWord(w,list,same,bad)>=min),filey=wmFiley(q);
  if(at>=0)return {grade:2,pts:1000-at*4};
  if(filey||p.length<2)return n.plain.includes(p)?{grade:2,pts:500}:null;
  if(every(n.words,2))return {grade:it.thing||words.some(w=>w.length<2)?2:3,pts:(every(n.words,4)?800:780)-n.words.length};
  if(it.thing){
    if(n.plain.includes(p))return {grade:2,pts:550};
    return loose&&every(n.words,1,false,true)?{grade:1,pts:450}:null;
  }
  if(it.said){
    const phrases=it.said.split(',');let best=0;
    phrases.forEach((s,i)=>{
      const t=wmText(s);let pts=0;
      if(t.plain===p)pts=790-i;
      else if(p.length>2&&every(t.words,2))pts=(t.words.filter(w=>!WM_STOP.has(w)).length===words.length?770:730)-i;
      if(pts>best)best=pts;
    });
    if(best)return {grade:3,pts:best};
  }
  const more=wmText(it.words),said=wmText(it.said),all=[...n.words,...said.words,...more.words];
  const far=words.length>1?1:2;   // several words scattered over what it is found by: under a file that has them in its name
  if(every(all,2)){const i=more.plain.indexOf(p);return i>=0?{grade:2,pts:650-Math.min(i,400)*.1}:{grade:far,pts:600}}
  if(p.length>2&&(n.plain.includes(p)||more.plain.includes(p)))return {grade:2,pts:n.plain.includes(p)?560:540};
  if(every(all,1.5,true))return {grade:far,pts:500};
  if(!loose)return null;
  if(every(all,1,true,true))return {grade:1,pts:460+(every(n.words,1,true,true)?20:0)};
  const hit=words.filter(w=>wmWord(w,all,true,true)>0).length;
  return words.length>2&&hit>=Math.ceil(words.length*.75)?{grade:1,pts:420+hit}:null;
}
/* The rows that answer what was typed, best first, each as {row, grade, pts}; as(row) gives what wmScore reads. A second look forgives a wrong letter. */
function wmFind(q,rows,as){
  for(const loose of [false,true]){
    const out=[];for(const row of rows){const s=wmScore(q,as(row),loose);if(s)out.push({row,...s})}
    if(out.length)return out.sort((a,b)=>b.grade-a.grade||b.pts-a.pts);
  }
  return [];
}
/* For a filter over a list: every typed word is somewhere in the text, in any order. The middle of a word will do. */
function wmHas(q,text){const hay=String(text||'').toLowerCase();return String(q||'').toLowerCase().split(/\s+/).every(w=>hay.includes(w))}
