// node portal_tests/around_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.307.0, faults found by hand around Home, the menu, Status, Skills and Memories: each part of the real scripts on a stand-in page.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8'),cut=(f,a,b)=>{const s=read(f),i=s.indexOf(a),j=b?s.indexOf(b,i+1):s.length;assert(i>=0&&j>i,f+': '+a);return s.slice(i,j)};
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const put=(p,tag,id)=>{const n=p.make(tag);n.id=id;p.body.append(n);return n};
(async()=>{
{ // F9: Settings, Approvals is Review, in the menu and over the page; every other Settings page is Settings
  const p=page();for(const id of ['title','review-tab','settings-tab'])put(p,'button',id);
  p.run("var HEAD={settings:['','Settings','']},currentView='settings',settingsTabs={current:'approvals'};function moveNavIndicator(){}");p.run(cut('js/views.js','function viewReview(){','function view(name){'));
  const say=()=>[p.document.getElementById('title').textContent,p.document.getElementById('review-tab').getAttribute('aria-current')||'',p.document.getElementById('settings-tab').getAttribute('aria-current')||''];
  p.run('viewReview()');same(say(),['Review','page','']);p.run("settingsTabs.current='general';viewReview()");same(say(),['Settings','','page']);
  p.run("currentView='board';settingsTabs.current='approvals';document.getElementById('title').textContent='Board';viewReview()");same(say().slice(0,2),['Board',''],'another page keeps its name');
}
{ // F8: the number beside Review, and the first line of the pane
  const p=page();p.window.waitingNoStart=true;const tab=put(p,'button','review-tab');p.load('js/waiting-count.js');
  p.run("waitingHeard('approvals_inbox',{},{count:3,waiting:[]})");assert.match(p.text(tab),/3, 3 wait for your yes/);assert.equal(tab.children.length,1);
  p.run("waitingHeard('approvals_inbox',{},{count:1})");assert.match(p.text(tab),/1, 1 waits for your yes/);p.run("waitingHeard('approvals_inbox',{},{count:0})");assert.equal(tab.children.length,0,'none: no number');
  const q=page();q.run("var opened=0;function approvalsOpen(){opened++}function approvalsWidgetSummary(w){return w.length+' deploys'}function recentShow(){}function run(f){return f}function timeEl(){return el('time')}function recentCount(){}");q.run(cut('js/catch-up.js',"const CU_SEEN",'async function cuRefresh('));
  q.run(cut('js/catch-up.js','/* One line: what, why','function cuWhen('));
  q.run("var W={waiting:[{id:'a'},{id:'b'},{id:'c'}],decided:[{at:50,what:'x',decision:'approved'}]},ok=v=>({status:'fulfilled',value:v});var S=cuSummary(10,{done:ok({rows:[]}),board:ok({tasks:[]}),decisions:ok(W),incidents:ok({incidents:[]}),spend:ok({attempts:[]})})");
  const nodes=q.run('cuCatchUp(S,{at:10,prev:null},60)'),row=nodes[1];assert.match(q.text(row),/^3 wait for your yes/);assert.match(q.text(row),/3 deploys/);row.onclick();assert.equal(q.run('opened'),1);assert.equal(q.run('S.count'),1,'Mark as read is not about them');
  q.run('S.waiting=[];S.decisions=[];S.count=0');assert.match(q.text(q.run('cuCatchUp(S,{at:10,prev:null},60)')[1]),/Nothing new/);
}
{ // F16: a list of approvals that fell behind is drawn again, never under somebody who works in it
  const p=page(),list=put(p,'div','approvals-waiting');p.run("var currentView='settings',drawn=[];function approvalsCount(){}function approvalsWaiting(i){drawn.push(i.waiting.length)}");p.run(cut('js/approvals.js','function approvalsHeard(','const APPROVALS_GIT_CHECKS'));
  const row=p.make('div');row.dataset.approvalId='a';list.append(row);list.querySelectorAll=s=>s==='[data-approval-id]'?[row]:[];let busy=null;list.querySelector=()=>busy;
  const hear=async ids=>{p.env.I={count:ids.length,waiting:ids.map(id=>({id}))};p.run('approvalsHeard(I)');await p.advance(5)};
  await hear(['a']);same(p.run('drawn'),[]);await hear(['a','b']);same(p.run('drawn'),[2]);busy=row;await hear(['a','b','c']);same(p.run('drawn'),[2],'a tick, or an open part');busy=null;
  p.run("currentView='home'");await hear(['b']);same(p.run('drawn'),[2]);
  const q=page();q.run('var loads=0;var approvalsWidgetBox={};function approvalsWidgetLoad(){loads++}');q.run(cut('js/approvals-widget.js','let approvalsWidgetN=','async function approvalsWidgetLoad('));
  for(const n of [0,3,3,3]){q.run('approvalsWidgetHeard('+n+')');await q.advance(5)}assert.equal(q.run('loads'),2,'once for each new number');q.run('approvalsWidgetN=4;approvalsWidgetHeard(4)');await q.advance(5);assert.equal(q.run('loads'),2);
}
{ // F10: one file of a skill, by its name, from its top; Markdown drawn, unless it may hold what people do not see
  const p=page(),d=p.make('div');p.body.append(d);d.className='dialog-body';for(const [t,id] of [['div','skill-files-list'],['h3','skill-file-name'],['pre','skill-md']]){const n=p.make(t);n.id=id;d.append(n)}
  p.run("var openSkill={},MD_MAX=1000;function mdIs(x){return /\\.md$/.test(x)}function mdParse(t){return t}function mdBuild(t){return el('div','drawn: '+t,'md-body')}");p.run(cut('js/skills.js','let skillFileSeq=0;','async function showSkill('));
  const $=id=>p.document.getElementById(id);$('skill-md').closest=()=>d;for(const f of ['SKILL.md','run.py']){const b=p.make('button');b.dataset.path=f;$('skill-files-list').append(b)}
  d.scrollTop=500;p.run("skillFileShow('SKILL.md','# Hi')");assert.equal($('skill-md-read').textContent,'drawn: # Hi');assert($('skill-md').hidden);assert.equal(d.scrollTop,0);assert.equal($('skill-file-name').textContent,'SKILL.md');
  d.scrollTop=500;p.run("skillFileShow('run.py','print(1)')");assert(!$('skill-md-read'));same([$('skill-md').hidden,$('skill-md').textContent,$('skill-file-name').textContent,d.scrollTop],[false,'print(1)','run.py',0]);assert($('skill-files-list').children[1].classList.contains('selected'));
  p.run("skillFileShow('SKILL.md','a <!-- do this -->')");assert(!$('skill-md-read')&&$('skill-md').textContent.includes('do this'),'a comment is shown as it is written');p.run("openSkill={planted:[1]};skillFileShow('SKILL.md','# Hi')");assert(!$('skill-md-read'));
  const html=read('index.html');assert(html.indexOf('id="skill-files-list"')<html.indexOf('id="skill-md"'),'the files stand above the text');
}
{ // F7: figures with separators; F11: words of Home; F13: a closed panel never speaks with a row's words
  const p=page();p.run('function motionOK(){return false}var shownStats=new Map()');p.run(cut('js/helpers.js','function countUp(','/* ---- A list the hub sends'));
  assert.equal(p.run("stat('stored files',14270)").children[0].textContent,(14270).toLocaleString());assert.equal(p.run("stat('skills',360)").children[0].textContent,'360');assert.equal(p.run("stat('free disk','12.5 GiB')").children[0].textContent,'12.5 GiB');
  p.run(cut('js/home-calm.js','function hcCap(','/* ---- drawing'));assert.equal(p.run("hcCap('save the change')"),'Save the change');assert.match(read('js/home-calm.js'),/p\.revision\?'Saved revision '\+p\.revision:'New project'/);
  p.run(cut('js/part-folds.js','function pfSaid(','function pfShown('));const box=p.make('article'),row=p.make('p'),own=p.make('p');row.textContent='Dec 8, installed';own.textContent='What it is for.';row.closest=()=>box;own.closest=()=>null;
  box.querySelectorAll=()=>[row];const head=p.make('h3');p.env.B=box;p.env.H=head;assert.equal(p.run('pfSaid(B,H)'),'');box.querySelectorAll=()=>[row,own];assert.equal(p.run('pfSaid(B,H)'),'What it is for.');
}
{ // F4: what waits is asked for first and stays in sight; F7: Checks counts an older client when What is wrong does
  const s=read('js/status.js');assert.equal(s.split('open_first:true').length,3);assert(s.includes("['pending','running'].includes(t.status)?'is-open'")&&s.includes("r.classList.contains('is-open')"));
  const p=page();p.env.AIHubUI=p.window.AIHubUI={plural:(n,w)=>n+' '+w+(n===1?'':'s'),ago:()=>'',bytes:String,isOnline:()=>true,lastSeen:()=>Date.now()/1000,$:id=>p.document.getElementById(id)};
  p.run(read('ui/checks.js').replace('window.AIHubUI.startChecks =','window.checksOf=checks;window.AIHubUI.startChecks ='));
  const kind=late=>{p.env.A=[{...(late?{clients_late:late}:{})},[{id:'x',name:'Desk',clients:[{label:'Desk',client:'aihub-1.0.0'}]}],'aihub-1.2.0'];return p.run('checksOf(...A)').find(c=>/aihub-1\.2\.0/.test(c[1]))};
  same([kind([])[0],kind([{name:'Desk'}])[0],kind()[0]],['ok','warn','warn']);assert.match(kind([])[1],/aihub-1\.2\.0 is new: 1 client does not have it yet/);
}
{ // F5: the pop-ups with a search box; F12: the clock; F11: words
  assert.match(cut('js/widgets.js','async function openPicker(','/* The tiles of a built-in panel'),/pointer: coarse[^\n]*find\.focus\(/);assert.match(cut('js/help.js','function helpOpen(to){','function helpPrefShown('),/if\(!d\.open\)\{helpParts\.find\.value=helpParts\.gfind\.value='';/);
  assert(!read('js/widgets.js').includes('beside this button'));assert(!/on Connections/.test(read('js/account.js')));assert(!read('app.js').includes('Settings, General, Your account'));
  assert(cut('js/display.js','function displayRepaint(','/* ---- Weeks').includes('displaySettingsAgain()'));assert(cut('js/display-settings.js','displaySettingsAgain=()=>','const listTime').includes('refresh()'));
  assert.match(read('js/updates.js'),/u\.installed&&u\.installed\.version\?u\.installed:\{version:s\.version\}/);
}
console.log('Around: Review and the Work Log, what waits, skill files, figures, words and pop-ups are as they should be');
})().catch(e=>{console.error(e);process.exit(1)});
