// node portal_tests/word_match_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.307.0 (static/js/word-match.js): what a person would type in Jump to and in Find a setting, and what must come first, against the real names of
// the portal's pages, actions, settings and requests, read from the scripts that make them, with 360 skills, 60 projects and thousands of files beside them.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8'),scripts=fs.readdirSync(path.join(STATIC,'js')).filter(f=>f.endsWith('.js')).map(f=>read('js/'+f));
const unq=s=>s.replace(/\\'/g,"'"),Q="'((?:[^'\\\\]|\\\\.)*)'";

/* ---- the real names ---- */
const lines=[],panels=[];
for(const s of scripts)for(const m of s.matchAll(new RegExp('\\{label:'+Q+',hint:'+Q+'(?:,words:'+Q+')?','g')))lines.push({label:unq(m[1]),hint:unq(m[2]),words:m[3]?unq(m[3]):''});
assert(lines.length>=20,'the lines other scripts add: '+lines.length);
const src=read('js/settings-page.js'),TABS=new Map([...src.match(/const SETTINGS_TABS=(\[\[.*?\]\]);/)[1].matchAll(/\['(\w+)','([^']+)'\]/g)].map(m=>[m[1],m[2]]));
const hints=Object.fromEntries([...src.slice(src.indexOf('const hints={'),src.indexOf('match(key,title+')).matchAll(/'([\w-]+)':'([^']*)'/g)].map(m=>[m[1],m[2]]));
for(const s of scripts)for(const m of s.matchAll(new RegExp("settingsPanel\\('(\\w+)','([\\w-]+)',"+Q,'g')))panels.push([m[1],m[2],unq(m[3])]);
const lateRows=src.match(/const SETTINGS_LATE=\[([\s\S]*?)\];\n/)[1];for(const m of lateRows.matchAll(/\['([\w-]+)','([\w-]+)','([^']+)','\w*'\]/g))if(!panels.some(x=>x[1]===m[2]))panels.push([m[1],m[2],m[3]]);
panels.push(['data','gc-panel','Clean up'],['people','settings-people','People'],['general','settings-help-words','Help with words']);
const rows=[...[...TABS].map(([tab,name])=>({tab,panel:'',name,words:name})),...panels.map(([tab,panel,name])=>({tab,panel,name,words:name+' '+(hints[panel]||'')}))];

/* ---- the page ---- */
const p=page(),went=[];
for(const id of ['home','projects','board','connections','talk','skills','memories','status','review','work-log']){const t=p.make('button');t.id=id+'-tab';p.body.append(t)}
for(const key of TABS.keys()){const b=p.make('button');b.id='settings-tabs-'+key;p.body.append(b)}
for(const id of ['signin-link','alerts-link']){const a=p.make('a');a.id=id;p.body.append(a)}
p.env.navigator=p.window.navigator;p.window.api=async()=>[];
const topics='review status dark-mode notification theme react-animation error-handling computer-vision cost-analysis routine-builder week-planner backup docker github git-flow password-hash settings-ui update-docs slack-bot search-api help-desk home-lab board-game memory-leak file-explorer sign-out-flow model-router'.split(' ');
p.env.skillList=Array.from({length:360},(_,i)=>({name:topics[i%topics.length]+'-'+['patterns','guide','expert','kit','pro'][i%5]+(i<130?'':'-'+i)}));
p.env.projects=[{id:'g',name:'Garden notes',revision:3},{id:'d',name:'Dark mode study',revision:1},{id:'w',name:'Weekly review',revision:2},...Array.from({length:57},(_,i)=>({id:'p'+i,name:'Project number '+i,revision:1}))];
p.env.openProject=id=>went.push(id);p.env.showSkill=async n=>went.push(n);
const files=[];for(let i=0;i<4000;i++)files.push('src/part'+i%90+'/'+topics[i%topics.length].replace(/-/g,'_')+'_'+i+'.py');files.push('server/settings.py','docs/README.md','src/errors.py','src/review.js','src/notifications.ts','src/file_explorer.js','a/theme.css','whats-new.js','Makefile','costs.sql');
p.env.prefGet=(k,f)=>f;p.window.helpOpen=()=>{};p.env.portalMay=()=>true;p.env.fdNow=q=>files.filter(f=>f.toLowerCase().includes(q.toLowerCase().replace(/ /g,'_'))||f.toLowerCase().includes(q.toLowerCase())||q.includes(' ')&&q.toLowerCase().split(' ').every(w=>f.toLowerCase().includes(w))).slice(0,8);
p.load('js/word-match.js');p.load('js/settings-intents.js');
p.run(read('js/find-names.js').replace(/^for\(const \[name,file\][\s\S]*$/m,''));
p.run("fdJump=typed=>fdNow(fdSplit(typed).q).map(f=>({group:'Files',label:f.split('/').pop()+(fdSplit(typed).line?':'+fdSplit(typed).line:''),hint:f,file:true,loose:false,run(){}}))");
p.window.jumpToExtras.push(()=>lines.map(l=>({...l,run(){}})),()=>rows.map(s=>({label:s.panel?s.name:s.name+' settings',hint:s.panel?'Settings, '+TABS.get(s.tab):'Settings',words:s.words,at:s.tab+(s.panel?'/'+s.panel:''),run(){}})));
p.load('ui/command-palette.js');
const U=p.window.AIHubUI,jump=q=>{
  const d=p.document.getElementById('cmdk');if(d&&d.open)d.close();U.openCommandPalette();
  const box=p.document.getElementById('cmdk'),input=p.walk(box).find(n=>n.className==='cmdk-input');input.value=q;input.oninput();
  return p.walk(box).filter(n=>/\bcmdk-item\b/.test(n.className)).map(n=>n.children[0].textContent);
};
p.env.rows=rows;
const find=q=>{p.env.q=q;return JSON.parse(p.run("JSON.stringify([siMatch(q,siShown).map(x=>x.say),wmFind(q.toLowerCase(),rows,r=>({name:r.name,words:r.words,said:wmSaid(r.tab+(r.panel?'/'+r.panel:''))})).map(x=>x.row.name)])"))};

/* ---- Jump to: [typed, what is first (one of)] ---- */
const JUMP=[
  ['review','Review'],['approvals waiting','Review','Approvals: deploys and removals waiting for your yes'],['work log','Work Log'],['worklog','Work Log'],['log work','Work Log'],
  ['computers','Connect devices'],['computer','Connect devices'],['add computer','Connect devices'],['add a new computer','Connect devices'],['connect my laptop','Connect devices'],
  ['dark mode','Change the colour theme'],['light mode','Change the colour theme'],['colors','Change the colour theme'],['animations','Appearance'],
  ['notifications','Alerts on your phone and computer, or turn them off'],['turn off notifications','Alerts on your phone and computer, or turn them off'],['notifcations','Alerts on your phone and computer, or turn them off'],
  ['file explorer','Projects'],['errors','Status'],['health','Status'],['costs','Usage and alerts settings'],['spending','Stop spending'],
  ['sign out','Change your password, two-factor or passkeys, or sign out','Sign-in and passkeys'],['log out','Change your password, two-factor or passkeys, or sign out','Sign-in and passkeys'],['whats new','What\'s new in this hub'],['what\'s new','What\'s new in this hub'],['release notes','What\'s new in this hub'],['changelog','What\'s new in this hub'],
  ['week','The next seven days: what runs when'],['this week','The next seven days: what runs when'],['routine','The next seven days: what runs when','Runs by itself'],['routines','Runs by itself','The next seven days: what runs when'],
  ['new project','New project'],['create a project','New project'],['add task','New task'],['new task','New task'],['help','Help: glossary and guides'],['documentation','Help: glossary and guides'],
  ['shortcuts','Keyboard shortcuts'],['hotkeys','Keyboard shortcuts'],['password','Password and authenticator app'],['change my password','Set up or change the password'],['two factor','Change your password, two-factor or passkeys, or sign out'],
  ['settings','Settings'],['preferences','Settings'],['setings','Settings'],['backup','Restore a project or person from a backup'],['restore a backup','Restore from a backup','Restore a project or person from a backup'],
  ['github','Link a project to GitHub, GitLab or Azure DevOps'],['audit log','Audit trail'],['encription','Encryption'],['encryption','Encryption'],['time zone','Dates, times and money'],['zone time','Dates, times and money'],
  ['slack','Integrations settings','Chat actions'],['docker','Docker hosts'],['my notes','Quick notes'],['memory','Memories'],['chat','Talk','Chat actions'],['todo','Board','New task'],['search everything','Search everything: files, notes, memories, skills, handoffs and board tasks'],
  // hub 1.312.6, the second test drive
  ['stop all agents','Stop every agent'],['undo a save','Go back to an older version'],['restore old version','Go back to an older version'],['compare versions','Go back to an older version'],['upload a file','Projects'],['schedule a task','New task'],
  ['edit home page','Choose what Home shows','Home'],['running agents','Board'],['what is running','Board'],['terminal','Connect devices'],['add friend','People settings','Add another person'],['is everything ok','Status'],['weekly digest','Read the weekly digest'],['weekly memory check','Weekly memory check'],
  ['remove a computer','Connect devices','Remove a computer'],['download project','Projects'],['ollama','Model providers for Docker workers'],['trash','Restore a project or person from a backup'],['memmories','Memories'],['logs','Audit trail','Work Log'],
  // exact names of projects, skills and files still win
  ['garden notes','Garden notes'],['notes garden','Garden notes'],['gardn notes','Garden notes'],['dark mode study','Dark mode study'],['weekly review','Weekly review'],['theme patterns','theme-patterns'],['docker-kit','docker-kit'],
  ['readme.md','README.md'],['errors.py','errors.py'],['errors.py:12','errors.py:12'],['review.js','review.js'],['theme.css','theme.css'],['makefile','Makefile'],['whats-new.js','whats-new.js'],['src/errors.py','errors.py'],['server sett','settings.py']];
const bad=[];
for(const [q,...want] of JUMP){const got=jump(q);if(!want.includes(got[0]))bad.push(`Jump to "${q}": wanted ${want.join(' or ')}, got ${got.slice(0,4).join(' | ')}`)}

/* ---- Find a setting: the first suggestion or the first panel is one of these ---- */
const FIND=[
  ['dark mode','Appearance'],['change my password','Change your password, two-factor or passkeys, or sign out'],['turn off notifications','Alerts on your phone and computer, or turn them off'],['24 hour clock','Dates, times and money'],
  ['how do i add another person','Add another person'],['two factor','Password and authenticator app'],['update the hub','Updates'],['delete old files','Clean up','Retention'],['which model','Thinking','Setup and routing','Model providers for Docker workers'],
  ['animations','Appearance'],['slack','Integrations','Chat actions'],['log out','Ask for this sign-in to open the portal'],['encription','Encryption'],['github','Link a project to GitHub, GitLab or Azure DevOps'],['theme','Appearance'],['api key','Key hygiene'],['backup','Move my hub','Data'],
  ['budget','Stop spending'],['stop spending money','Stop spending'],['clock 24','Dates, times and money'],['invite someone','People'],['kill switch','Stop every agent'],['who did what','Audit trail'],['logo','Name, logo and links'],['webhook','Event webhooks'],
  // hub 1.312.6, the second test drive
  ['stop all agents','Stop every agent'],['stop every agent','Stop every agent'],['transparent','Appearance'],['wallpaper','Appearance'],['auto approve','What waits for your yes'],['how often backups run','Off-disk copies'],['make agents ask before deleting','Removal guard'],
  ['too many approvals','What waits for your yes'],['claude api key','Model providers for Docker workers'],['email address','Alerts on your phone and computer, or turn them off'],['bigger text','Appearance'],['language','Dates, times and money'],['ollama','Model providers for Docker workers'],
  ['what is running','See everything that runs by itself'],['remove a computer','Remove a computer'],['add friend','Add another person','People'],['weekly digest','Read the weekly digest'],['undo a save','Go back to an older version'],['clashes','Clashes'],
  ['jira','Issue trackers'],['azure devops','Link a project to GitHub, GitLab or Azure DevOps'],['azure boards','Issue trackers'],['routines','Runs by itself'],['mcp servers','Tools and permissions'],['retension','Retention'],['font size','Appearance'],['stop agents','Stop every agent'],['week starts on monday','Dates, times and money'],['clean up','Clean up'],['share link','Pages people outside can open']];
for(const [q,...want] of FIND){const [say,named]=find(q);if(!want.includes(say[0])&&!want.includes(named[0]))bad.push(`Find a setting "${q}": wanted ${want.join(' or ')}, got ${say.join(' | ')} // ${named.slice(0,4).join(' | ')}`)}
assert.equal(bad.length,0,'\n'+bad.join('\n'));
assert(JUMP.length+FIND.length>=100);
assert.deepEqual(find('zebra'),[[],[]]);assert.deepEqual(find('qqqq'),[[],[]]);

/* ---- hub 1.312.6: a long name that only holds the letters, in order, is no answer beside real ones ---- */
{const inOrder=(s,q)=>{let i=0;for(const ch of s.toLowerCase())if(ch===q[i])i++;return i===q.length};
 for(const q of ['errors','trash','whats new','logs','memmories','ollama']){const w=q==='whats new'?/what.?s|new/i:q==='memmories'?/memor/i:null,odd=jump(q).filter(l=>inOrder(l,q)&&!l.toLowerCase().includes(q)&&p.run('wmScore('+JSON.stringify(q)+',{name:'+JSON.stringify(l)+'},true)')===null&&!(w&&w.test(l))&&!lines.concat(rows.map(r=>({label:r.name}))).some(x=>x.label===l));assert.deepEqual(odd,[],q)}
 assert(jump('dckr').length>0,'letters in order still help when there is nothing else')}

/* ---- a wrong letter ---- */
for(const [a,b,near] of [['encription','encryption',1],['setings','settings',1],['setitngs','settings',1],['theme','there',1],['backup','backlog',0],['colour','color',1],['abcde','abcde',1],['house','horse',1],['retention','detention',1],['motion','nation',0]])
  assert.equal(p.run(`wmNear('${a}','${b}')`),!!near,a+' '+b);
assert.equal(p.run("wmWord('datt',['data'],false,true)"),0,'not in a word of four');
assert(!jump('status').includes('Data settings'));assert.equal(p.run("wmScore('encription',{name:'Encryption'})"),null,'only when nothing else is found');
assert.equal(p.run("wmHas('animations react','react-spring: Animations for React')"),true);assert.equal(p.run("wmHas('animations vue','react animations')"),false);
assert.equal(p.run("wmScore('naive',{name:'Naïve Bayes'}).grade"),3);

/* ---- every place in the list of everyday words is a real one ---- */
const labels=new Set([...JSON.parse(p.run('JSON.stringify(SI_INTENTS.map(x=>x.say))')),...lines.map(l=>l.label),...[...read('ui/command-palette.js').matchAll(new RegExp('label: '+Q,'g'))].map(m=>unq(m[1]))]),all=scripts.join('\n')+read('login-setup.js')+read('index.html');
for(const key of JSON.parse(p.run('JSON.stringify(Object.keys(WM_SAID))'))){
  if(key.startsWith('line:'))assert(labels.has(key.slice(5)),key);
  else if(key.startsWith('page:'))assert(all.includes(key.slice(5)+'-tab'),key);
  else{const [tab,panel]=key.split('/');assert(TABS.has(tab),key);if(panel)assert(all.includes("'"+panel+"'")||all.includes('"'+panel+'"'),key)}
}

/* ---- quick enough to run at every letter ---- */
jump('warm');const t0=process.hrtime.bigint();let n=0;for(const q of ['r','re','rev','revi','revie','review','encriptoin','how do i add another person'])for(let i=0;i<5;i++){jump(q);n++}
const ms=Number(process.hrtime.bigint()-t0)/1e6/n;assert(ms<1000,'a letter takes '+ms.toFixed(1)+' ms');   // far above the some 10 ms it takes: a slow machine is no fault
console.log(`Words: ${JUMP.length} phrases in Jump to and ${FIND.length} in Find a setting come first where a person expects them; ${ms.toFixed(1)} ms a letter with 360 skills`);
