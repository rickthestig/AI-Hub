// node portal_tests/test_drive_settings_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.312.6, faults the second test drive found around Settings, search and Status: each through the real script on a stand-in page.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js'),{page}=require('./smalls_env.js');
const ROOT=path.join(__dirname,'..'),read=f=>fs.readFileSync(path.join(ROOT,'static',f),'utf8');
const cut=(f,a,b)=>{const s=read(f),i=s.indexOf(a),j=s.indexOf(b,i+1);assert(i>=0&&j>i,f+': '+a);return s.slice(i,j)};
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);

/* ---- N1: no statement stands at the end of a comment ---- */
// The line comments of a script, by one pass that knows strings, templates and patterns. Rough on purpose: it is only asked for // comments.
function comments(s){
  const out=[],tpl=[];let i=0,prev='',line=1;
  const text=()=>{while(i<s.length&&s[i]!=='`'){if(s[i]==='\\'){i+=2;continue}if(s[i]==='$'&&s[i+1]==='{'){tpl.push(0);i+=2;prev='(';return}if(s[i]==='\n')line++;i++}i++;prev='x'};
  while(i<s.length){
    const c=s[i],d=s[i+1];
    if(c==='\n'){line++;i++;continue}
    if(c==='/'&&d==='/'){let e=s.indexOf('\n',i);if(e<0)e=s.length;out.push([line,s.slice(i+2,e)]);i=e;continue}
    if(c==='/'&&d==='*'){const e=s.indexOf('*/',i+2);line+=s.slice(i,e).split('\n').length-1;i=e+2;continue}
    if(c==='"'||c==="'"){i++;while(i<s.length&&s[i]!==c)i+=s[i]==='\\'?2:1;i++;prev='x';continue}
    if(c==='`'){i++;text();continue}
    if(c==='}'&&tpl.length&&!tpl[tpl.length-1]){tpl.pop();i++;text();continue}
    if(tpl.length){if(c==='{')tpl[tpl.length-1]++;if(c==='}')tpl[tpl.length-1]--}
    if(c==='/'&&(/^$|[(,=:\[!&|?{};>+]/.test(prev)||/\breturn\s*$/.test(s.slice(Math.max(0,i-12),i)))){i++;for(let set=false;i<s.length&&(s[i]!=='/'||set);i++){if(s[i]==='\\')i++;else if(s[i]==='[')set=true;else if(s[i]===']')set=false}i++;prev='x';continue}
    if(!/\s/.test(c))prev=c;i++;
  }
  return out;
}
// Words, and then a member that is set or a call that ends in ";", with nothing between: "... of the weekday.value=String(c.weekday);"
const swallowed=t=>/\w\.\w+(?:\.\w+)*=[^=>\s]/.test(t)||/[\w\])]\([^()]*(?:\([^()]*\)[^()]*)*\);\s*$/.test(t)||/;(?:const|let|return|if|for|await)\b/.test(t);
{
  assert(swallowed(' the first day of the weekday.value=String(c.weekday);')&&swallowed(' done go(a);')&&!swallowed(' one rule a line: group = role'));
  const walk=d=>fs.readdirSync(d,{withFileTypes:true}).flatMap(e=>e.isDirectory()?walk(d+'/'+e.name):e.name.endsWith('.js')?[d+'/'+e.name]:[]);
  let n=0;const odd=[];
  for(const f of walk(path.join(ROOT,'static')))for(const [l,t] of comments(fs.readFileSync(f,'utf8'))){n++;if(swallowed(t))odd.push(path.relative(ROOT,f)+':'+l+' '+t.trim().slice(-90))}
  assert(n>2000,'comments read: '+n);same(odd,[],'a statement inside a comment does nothing');
}

(async()=>{
/* ---- N1: the boxes show the stored day, and Save sends it back ---- */
{
  const p=env(['js/memory-tidy.js','js/weekly-digest.js'],{ids:{'memory-check-body':'div','weekly-digest-form':'form'},pre:'var weekOrder=()=>[6,0,1,2,3,4,5];'});
  const C={on:true,weekday:0,hour:9,minute:0,tz:'America/Chicago',when:'Mondays at 09:00',send_empty:false};p.env.C=C;
  p.run("auto=op=>op==='memory_check_settings'?C:op==='memory_check_settings_set'?C:undefined;memoryCheckLoad()");await settle();
  assert.equal(p.document.getElementById('memory-check-day').value,'0','Monday');
  p.run('weeklyDigestForm({...C,weekday:3})');assert.equal(p.document.getElementById('weekly-digest-day').value,'3','Thursday');
}
/* ---- N6: as many columns as squares ---- */
{
  const p=page(),panel=p.make('div');panel.id='computers-panel';p.main.append(panel);let hear;
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);n.style.setProperty=(k,v)=>{n.style[k]=v};return n};
  p.window.AIHubUI={$:id=>p.document.getElementById(id),api:async()=>[],el:(t,c,x)=>{const n=p.document.createElement(t);if(c)n.className=c;if(x)n.textContent=x;return n},getProjects:()=>[],onApi:f=>{hear=f},savesSince:async()=>[],play(){},plural:(n,w)=>n+' '+w};
  p.document.body.dataset.view='connections';p.load('ui/computer-strip.js');
  p.window.AIHubUI.startComputerStrip();hear('computers_list',{},[{id:'a',name:'Desk',clients:[]}]);await p.advance(500);
  const seen=()=>{const t=p.walk(p.body).find(n=>n.className==='cs-track');return [t.style['--bins'],String(t.children.filter(c=>/cs-cell/.test(c.className)).length)]};
  same(seen(),['24','24']);p.walk(p.body).find(n=>n.tag==='button'&&n.textContent==='7 days').click();same(seen(),['28','28']);
}
/* ---- N7: the closed line of Encryption says what is so ---- */
{
  const p=env(['js/encryption.js'],{ids:{'settings-pane-security':'div'},pre:"function settingsPanel(tab,id,h,t){const a=el('article');a.id=id;a.append(el('h3',h),el('p',t,'muted small-note'));$('settings-pane-'+tab).append(a);return a}"});
  const S=(on,backups,saved,plain,opens=null)=>({on,backups,data_key:{opens,error:'x'},recovery_key:{saved},secrets:{encrypted:on?3:0,plain},backups_kept:{encrypted:0,plain:0},disk:{},transport:{plain_http:'allow',hsts:false,plain_seen:[]}});
  const say=async s=>{p.env.S=s;p.run("auto=op=>op==='atrest_status'?S:null;encryptionLoad()");await settle();return p.document.getElementById('encryption-said').textContent.split('. ')[0]};
  p.run('encryptionBuild()');assert(!/are stored encrypted/.test(p.flat('settings-encryption')),'before the hub answered it claims nothing');
  assert.match(await say(S(false,true,false,2)),/^Off: .* plain text$/);assert.match(await say(S(true,true,true,0)),/^On: the secrets this hub stores are encrypted, and new backups are too$/);
  assert.match(await say(S(true,true,false,0)),/plain until the recovery key is written down$/);assert.match(await say(S(true,false,true,0)),/new backups are plain$/);
  assert.match(await say(S(true,true,true,1)),/but for 1 that is still plain/);assert.match(await say(S(true,true,true,0,false)),/do not open/);
  for(const [f,no] of [['js/flight-recorder.js',"'An encrypted"],['me.html','kept encrypted'],['js/restores.js','makes a backup every day'],['js/secret-checks.js','and warns or refuses']])assert(!read(f).includes(no),f+' claims nothing that can be off');
}
/* ---- N8: one row for a computer with two keys ---- */
{
  const p=env(['js/deploy-targets.js']);
  const k=(key,computer,o)=>({key,computer,name:'n',docker:true,allowed:false,stale:false,age:9,stacks:[],...o}),pick=l=>{p.env.L=l;return JSON.parse(p.run('JSON.stringify(deployTargetsComputers(L).map(c=>c.key))'))};
  same(pick([k('a','pc',{allowed:true}),k('b','pc'),k('c','other')]),['a','c']);same(pick([k('a','pc',{age:50}),k('b','pc')]),['b'],'none allows it: the newest report');
  same(pick([k('a','pc',{allowed:true,stale:true,age:900}),k('b','pc',{age:3})]),['b'],'an old yes is no yes');same(pick([k('a','pc',{allowed:true}),k('b','pc',{allowed:true})]),['a','b'],'each offers something');same(pick([k('a',''),k('b','')]),['a','b']);
}
/* ---- N9: a donut's colour goes by the name ---- */
{
  const p=page();p.run("function h(t,x,c){const n=el(t);if(x!==undefined)n.textContent=x;if(c)n.className=c;return n}function svgEl(t,a={}){const n=el(t);for(const k in a)n.setAttribute(k,a[k]);return n}");
  p.run(cut('js/widgets.js','function donut(','function lineChart('));
  const colours=l=>{p.env.L=l;const d=p.run('donut(L,"Outcome",String)');return Object.fromEntries(p.walk(d).filter(n=>n.tag==='li').map(li=>[li.children[1].textContent,li.children[0].className.split(' ').pop()]))};
  const a=colours([['refused',4],['failed',3]]),b=colours([['failed',5],['refused',4]]);same([a.failed,a.refused],[b.failed,b.refused]);assert.notEqual(a.failed,a.refused);assert.equal(colours([['x',1],['Other',1]]).Other,'wc-other');
}
/* ---- N9: a wrong address is not a success ---- */
{
  const s=read('js/route.js');for(const m of s.matchAll(/notice\('([^']*(?:address|open)[^']*)'(,true)?\)/g))assert(m[2],m[1]);
  assert.match(s,/'That is already settled\.',\/\^#project/);
}
/* ---- idea 1: nothing is chosen beside Delete project and data ---- */
{
  const s=read('js/data-rules.js');assert.match(s,/pick\.replaceChildren\(new Option\('Choose a project',''\)/);assert.match(s,/who\.replaceChildren\(new Option\('Choose a person',''\)/);
}
/* ---- Review is the one page marked as current, and Settings opens Settings ---- */
{
  const p=page();for(const id of ['title','review-tab','settings-tab','settings-toggle']){const n=p.make('button');n.id=id;p.body.append(n)}
  p.run("var HEAD={settings:['','Settings','']},currentView='settings',settingsTabs={current:'approvals'};function moveNavIndicator(){}");p.run(cut('js/views.js','function viewReview(){','function view(name){'));
  const now=()=>['review-tab','settings-tab','settings-toggle'].map(id=>p.document.getElementById(id).getAttribute('aria-current')||'');
  p.run('viewReview()');same(now(),['page','','']);p.run("settingsTabs.current='data';viewReview()");same(now(),['','page','page']);
  const q=page(),went=[];for(const id of ['review-tab','settings-search','settings-tabs-data','settings-tabs-approvals']){const n=q.make('button');n.id=id;q.body.append(n)}
  q.run("var SETTINGS_TABS=[['general','General']],settingsTabs={current:'approvals'};function view(){}");q.env.settingsTabs.select=k=>went.push(k);q.run(cut('js/settings-page.js','function openHubSettings(','\nsettingsBuild();'));
  q.run('openHubSettings()');q.local.setItem('hub.settings.tab','approvals');q.run('openHubSettings()');q.local.setItem('hub.settings.tab','data');q.run('openHubSettings()');q.run("openHubSettings('approvals')");same(went,['general','general','data','approvals']);
}
console.log('Settings, search and Status: stored days, squares, true words, one row a computer, steady colours');
})().catch(e=>{console.error(e);process.exit(1)});
