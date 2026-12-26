// node portal_tests/jump_settings_test.js (hub_tests/jump_settings_cases.py runs it)
// Hub 1.227.0 (static/ui/command-palette.js, static/js/settings-page.js): Jump to lists pages, actions and settings before projects and
// skills; it offers every Settings tab and panel that Find a setting finds, by the same words, read from the same place; a tab or panel
// this person is not shown is never offered; choosing one opens it the way Find a setting does.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');

/* ---- A page with Jump to on it ---- */
function withJump(o={}){
  const p=page();
  for(const id of ['home','projects','board','connections','skills','memories','status']){const t=p.make('button');t.id=id+'-tab';p.body.append(t);t.onclick=()=>{p.env.went=id}}
  for(const key of o.settingsTabs||[]){const b=p.make('button');b.id='settings-tabs-'+key;p.body.append(b)}
  p.env.skillList=(o.skills||[]).map(name=>({name}));
  p.env.projects=o.projects||[];
  p.env.navigator=p.window.navigator;
  p.window.api=async()=>[];
  p.env.openProject=id=>{p.env.went='project:'+id};p.env.showSkill=async name=>{p.env.went='skill:'+name};
  if(o.before)o.before(p);
  p.load('js/word-match.js');p.load('ui/command-palette.js');
  const U=p.window.AIHubUI,pal=()=>p.document.getElementById('cmdk');
  const type=q=>{
    if(pal()&&pal().open)pal().close();
    U.openCommandPalette();
    const input=p.walk(pal()).find(n=>n.className==='cmdk-input');
    input.value=q;input.oninput();
    const rows=[];let group='';
    for(const n of p.walk(pal())){
      if(n.className==='cmdk-group')group=n.textContent;
      if(n.className==='cmdk-item')rows.push({group,label:n.children[0].textContent,hint:n.children[1].textContent,selected:n.getAttribute('aria-selected')==='true',node:n});
    }
    return rows;
  };
  const groups=rows=>[...new Set(rows.map(r=>r.group))];
  return {p,U,pal,type,groups};
}
const SKILLS=['infographics','motion-framer','writing-for-agents','genomic-coordinates','theme-factory','information-design','inference-notes','infra-red-photos'];
const went=[];
const setting=(label,hint,words,at)=>({label,hint,words,at,run:()=>went.push(at)});
const EXTRA=()=>[
  setting('Infrastructure settings','Settings','Infrastructure','infrastructure'),
  setting('Docker environments','Settings, Infrastructure','Docker environments docker runtime containers development environments model escalation OpenCode limits','infrastructure/settings-environments'),
  setting('Dates, times and money','Settings, General','Dates, times and money dates times clock 12-hour 24-hour am pm time zone timezone week first day money currency dollars usd exchange rate format','general/settings-display'),
  setting('Appearance','Settings, General','Appearance theme colours colors motion','general/settings-appearance'),
  setting('Security settings','Settings','Security','security'),
  setting('Audit trail','Settings, Security','Audit trail who did what lockdown','security/settings-audit')];

// 1. What the owner saw: "infra" put seven skills above the Infrastructure setting. Now the setting is first and highlighted.
{
  const j=withJump({skills:SKILLS,projects:[{id:'p1',name:'Garden notes',revision:3}],settingsTabs:['general','security','data'],before:p=>{p.window.jumpToExtras=[EXTRA]}});
  let rows=j.type('infra');
  assert.equal(rows[0].label,'Infrastructure settings');assert.equal(rows[0].hint,'Settings');assert.equal(rows[0].selected,true,'the first line is the highlighted one');
  assert.deepEqual(j.groups(rows).slice(0,2),['Actions','Skills']);
  assert(rows.some(r=>r.group==='Skills'&&r.label==='infra-red-photos')&&!rows.some(r=>r.label==='infographics'),'a skill with the word is still listed, under the actions; one that only holds its letters is not (1.312.6)');
  assert(rows.findIndex(r=>r.label==='Infrastructure settings')<rows.findIndex(r=>r.group==='Skills'));
  // a skill whose name starts with what was typed does not get above a setting that matches at the start of a word
  assert(rows.some(r=>r.label==='infra-red-photos'));
  // 2. "dates" offers the panel Find a setting finds by that word, and says where it is
  rows=j.type('dates');
  assert.equal(rows[0].label,'Dates, times and money');assert.equal(rows[0].hint,'Settings, General');assert.equal(rows[0].group,'Actions');
  assert(!rows.some(r=>r.label==='genomic-coordinates'),'1.312.6: a skill that only has those letters in order is not listed beside real answers');assert(j.type('gncrd').some(r=>r.label==='genomic-coordinates'),'and is when there is nothing else');
  // found by its search words alone, also by two words together, as Find a setting matches
  for(const q of ['clock','time zone','currency','Timezone'])assert.equal(j.type(q)[0].label,'Dates, times and money',q);
  assert.equal(j.type('docker')[0].label,'Docker environments');
  // a line found by its words is not matched letter by letter: "dts" would fit "Dates, times and money" that way
  assert(!j.type('dts').some(r=>r.label==='Dates, times and money'));
  // 3. The rule for projects and skills. A name that starts with what was typed is first only when no page, action or setting matches at
  //    the start of a word: "motion" is only one of Appearance's search words, "theme" starts a word of an action's name.
  rows=j.type('motion');
  assert.equal(rows[0].label,'motion-framer');assert.deepEqual(j.groups(rows).slice(0,2),['Skills','Actions']);assert(rows.some(r=>r.label==='Appearance'));
  rows=j.type('theme');
  assert.equal(rows[0].label,'Change the colour theme');assert.deepEqual(j.groups(rows).slice(0,2),['Actions','Skills']);assert(rows.some(r=>r.label==='theme-factory'));
  // inside a name, or only letters in order: after pages and actions that match as well, before ones that match worse
  rows=j.type('framer');assert.equal(rows[0].label,'motion-framer','a skill with the word in its name is above actions that only have its letters');
  rows=j.type('garden');assert.equal(rows[0].label,'Garden notes');
  rows=j.type('notes');assert(rows.findIndex(r=>r.label==='Garden notes')>=0);
  // pages first on a tie
  rows=j.type('s');assert.equal(rows[0].group,'Go to');assert.deepEqual(j.groups(rows).slice(0,2),['Go to','Actions']);
  // every section is in one piece
  for(const q of ['s','a','in','set','e']){rows=j.type(q);const seen=[];for(const r of rows){if(seen[seen.length-1]!==r.group){assert(!seen.includes(r.group),'section '+r.group+' is in one piece for '+q);seen.push(r.group)}}}
  // 4. This file's own line for a place stays, is found by the place's words, and is not listed twice.
  rows=j.type('security');
  assert.equal(rows.filter(r=>/^Security settings/.test(r.label)).length,1);assert.equal(rows[0].label,'Security settings: access, guardrails, who may send work');
  rows=j.type('lockdown');assert.equal(rows.length,1);assert.equal(rows[0].label,'Audit trail');assert.equal(rows[0].hint,'Settings');
  went.length=0;rows[0].node.onclick();assert.deepEqual(went,['security/settings-audit']);assert.equal(j.pal().open,false);
  // 5. With nothing typed the list is as it was: pages, actions and recent projects; the Settings panels wait to be asked for.
  rows=j.type('');
  assert.equal(rows[0].label,'Home');assert(rows.some(r=>r.label==='Settings')&&rows.some(r=>r.label==='Audit trail')&&rows.some(r=>r.label==='Garden notes'));
  assert(!rows.some(r=>r.label==='Dates, times and money'||r.label==='Docker environments'||r.group==='Skills'));
}
// A name that is exactly what was typed is first, whatever it is.
{
  const j=withJump({skills:['theme'],projects:[{id:'p1',name:'Infra',revision:1}],before:p=>{p.window.jumpToExtras=[EXTRA]}});
  let rows=j.type('infra');assert.equal(rows[0].label,'Infra');assert.equal(rows[0].group,'Projects');assert.equal(rows[1].label,'Infrastructure settings');
  rows=j.type('theme');assert.equal(rows[0].label,'theme');assert.equal(rows[0].group,'Skills');
  rows=j.type('status');assert.equal(rows[0].label,'Status');assert.equal(rows[0].group,'Go to');
}
// A word that many panels answer to does not bury everything else: eight of them at most.
{
  const many=()=>Array.from({length:30},(_,i)=>setting('Panel '+i,'Settings, Data','Panel '+i+' retention','data/p'+i));
  const j=withJump({skills:['retention-rules'],before:p=>{p.window.jumpToExtras=[many]}});
  const rows=j.type('retention');
  assert.equal(rows.filter(r=>r.hint==='Settings, Data').length,8);assert(rows.some(r=>r.label==='retention-rules'));
}

/* ---- The real list: Find a setting's own walk and words, cut out of static/js/settings-page.js ---- */
const src=read('js/settings-page.js');
const from=src.indexOf('let settingsFindEach=null;'),to=src.indexOf('function openHubSettings(');
assert(from>0&&to>from,'the search and the list for Jump to sit together, before openHubSettings');
const TABS=src.match(/const SETTINGS_TABS=(\[\[.*?\]\]);/)[1];
function settingsPage(o={}){
  const opened=[];
  const j=withJump({skills:SKILLS,settingsTabs:[],before:p=>{
    const {make}=p;
    const hiddenUp=n=>{let c=n;while(c){if(c.hidden)return c;c=c.parentNode}return null};
    const node=(tag,id,cls)=>{
      const n=make(tag);if(id)n.id=id;if(cls)n.className=cls;
      Object.defineProperty(n,'parentElement',{get(){return n.parentNode}});
      n.closest=sel=>{if(sel==='[hidden]')return hiddenUp(n);let c=n;while(c){if(c.matches&&c.matches(sel))return c;c=c.parentNode}return null};
      return n;
    };
    const tabs=JSON.parse(TABS.replace(/'/g,'"'));
    const panes={},sv=node('section','settings-view','view');sv.hidden=true;p.body.append(sv);   // as on the page: while you are elsewhere Settings is hidden, and the open pane in it is not
    p.panes=panes;p.sv=sv;
    for(const [key] of tabs){
      const b=make('button');b.id='settings-tabs-'+key;p.body.append(b);
      const pane=panes[key]=node('section','settings-pane-'+key,'pane');pane.hidden=key!=='general';sv.append(pane);
      pane.querySelectorAll=sel=>{assert.equal(sel,'.panel[id]');return p.walk(pane).filter(n=>n!==pane&&n.classList&&n.classList.contains('panel')&&n.id)};
    }
    const panel=(tab,id,title,labels=[],into)=>{
      const a=node('article',id,'panel'),h=make('h3');h.textContent=title;a.append(h);
      for(const t of labels){const l=make('label');l.append(t);l.children[0].nodeValue=t;a.append(l)}
      a.querySelector=sel=>{assert.equal(sel,':scope > h3,:scope > h2,:scope > .panel-heading h3');return a.children.find(c=>c.tag==='h3'||c.tag==='h2')||null};
      a.querySelectorAll=sel=>{assert.equal(sel,'label');return p.walk(a).filter(n=>n.tag==='label')};
      (into||panes[tab]).append(a);
      return a;
    };
    p.panel=panel;p.panes=panes;p.node=node;
    panel('general','settings-appearance','Appearance');
    panel('general','settings-display','Dates, times and money',['Clock','First day of the week']);
    panel('infrastructure','settings-environments','Docker environments',['Runtime']);
    panel('security','settings-audit','Audit trail');
    panel('security','settings-agent-keys','Agent keys');
    panel('data','settings-data-retention','How long things are kept',['Keep device task results for']);
    panel('data','settings-data-holds','Legal holds',['Reason for the hold']).classList.add('hv-off');   // folded on a one-person hub: not hidden
    panel('data','gc-panel','Clean up').hidden=true;                                                    // a panel this person may not use
    const slot=node('div','settings-slot-offsite','settings-slot');slot.hidden=true;panes.data.append(slot);
    panel('data','offsite-panel','Off-disk copies',[],slot);                                            // inside a part that is hidden
    panel('people','settings-people','People');
    const nameless=node('article','settings-odd','panel');panes.general.append(nameless);
    nameless.querySelector=()=>null;nameless.querySelectorAll=()=>[];
    p.run('const SETTINGS_TABS='+TABS+';');
    const wrap=make('div');p.body.append(wrap);
    p.env.settingsTabs={wrap,bar:make('div'),move(){}};
    p.env.openHubSettings=(tab,panelId)=>{opened.push([tab,panelId])};
    p.run(src.slice(from,to));
    p.run('buildSettingsSearch()');
    if(o.before)o.before(p);
  }});
  return {...j,opened};
}
{
  const j=settingsPage(),{p,opened}=j;
  assert.equal(p.window.jumpToExtras.length,1);assert.equal(p.run('window.jumpToExtras[0]===settingsJump'),true);
  const list=JSON.parse(p.run('JSON.stringify(settingsFindList())'));
  // every tab that is shown, then its panels; never a hidden panel, one inside a hidden part, or one without a heading
  const names=list.map(s=>s.tab+(s.panel?'/'+s.panel:''));
  for(const want of ['general','general/settings-appearance','general/settings-display','infrastructure','infrastructure/settings-environments','security/settings-audit','data/settings-data-holds','people/settings-people','plugins'])assert(names.includes(want),want);
  for(const never of ['data/gc-panel','data/offsite-panel','general/settings-odd'])assert(!names.includes(never),never);
  const display=list.find(s=>s.panel==='settings-display');
  assert.equal(display.name,'Dates, times and money');assert.equal(display.tabName,'General');
  assert(display.words.includes('time zone')&&display.words.includes('currency')&&display.words.includes('First day of the week'),'the words Find a setting keeps for the panel, and its labels');
  // 6. Find a setting and Jump to agree, and open the same way.
  const search=p.document.getElementById('settings-search'),found=p.document.getElementById('settings-results');
  const find=q=>{search.value=q;search.oninput();return found.children.filter(n=>n.tag==='button')};
  let hits=find('dates');assert.deepEqual(hits.map(b=>b.textContent),['General / Dates, times and money','Updates']);   // "Updates" has the letters too
  hits[0].onclick();assert.deepEqual(opened.pop(),['general','settings-display']);
  let rows=j.type('dates');assert.equal(rows[0].label,'Dates, times and money');assert.equal(rows[0].hint,'Settings, General');
  rows[0].node.onclick();assert.deepEqual(opened.pop(),['general','settings-display'],'Jump to opens it with the same call as Find a setting');assert.equal(j.pal().open,false);
  for(const q of ['clock','time zone','currency','first day']){assert.equal(find(q)[0].textContent,'General / Dates, times and money',q);assert.equal(j.type(q)[0].label,'Dates, times and money',q)}
  assert.equal(find('zzz').length,0);assert(p.walk(found).some(n=>n.textContent==='No matching settings'));
  rows=j.type('infra');
  assert.equal(rows[0].label,'Infrastructure settings');assert.equal(rows[0].hint,'Settings');assert.equal(rows[0].selected,true);
  assert(rows.findIndex(r=>r.group==='Skills')>rows.findIndex(r=>r.label==='Infrastructure settings'));
  rows[0].node.onclick();assert.deepEqual(opened.pop(),['infrastructure',undefined]);
  assert.deepEqual(find('infra').map(b=>b.textContent),['Infrastructure']);find('infra')[0].onclick();assert.deepEqual(opened.pop(),['infrastructure',undefined]);
  // everything Find a setting finds for a word, Jump to offers too
  for(const q of ['keys','docker','audit','hold','people','runtime']){
    const a=find(q).map(b=>b.textContent.split(' / ').pop()),b=j.type(q).map(r=>r.label.replace(/ settings$/,''));
    assert(a.length>0,q);for(const name of a)assert(b.some(l=>l===name||l.startsWith(name)),q+': Jump to offers '+name);
  }
  // 7. A narrower admin: a tab that is not shown, and every panel on it, is not offered, in either place.
  p.document.getElementById('settings-tabs-infrastructure').hidden=true;p.document.getElementById('settings-tabs-security').hidden=true;
  assert.equal(find('infra').length,0);assert.equal(find('docker').length,0);
  rows=j.type('infra');assert(!rows.some(r=>/Infrastructure|Docker/.test(r.label)),'no Infrastructure for someone who may not open it');
  assert(!j.type('docker').some(r=>r.label==='Docker environments'));
  assert(!j.type('audit').some(r=>r.label==='Audit trail'),'neither this file\'s own Audit trail line nor the panel');
  assert(!j.type('agent keys').some(r=>r.label==='Agent keys'));
  assert.equal(j.type('dates')[0].label,'Dates, times and money','what they may open is still there');
  // a panel that is hidden, or sits in a hidden part, is never offered (once its tab was read: 9, below)
  p.run("settingsRead.add('data')");
  assert(!j.type('clean up').some(r=>r.label==='Clean up'));assert(!j.type('off-disk').some(r=>r.label==='Off-disk copies'));
  // one that shows later (the tab loaded, the hub answered) is offered the next time Jump to opens
  p.document.getElementById('gc-panel').hidden=false;
  assert.equal(j.type('clean up')[0].label,'Clean up');
}
// 8. A one-person hub folds some panels under "For teams and audits" (static/js/hub-views.js). They are not hidden, Find a setting finds
//    them, and Jump to already named each one: one line, now found by the panel's words too, opened the same way.
{
  const j=settingsPage({before:p=>{
    p.run("const HV_FOLD=[['data','settings-data-holds','Legal holds','Legal holds'],['plugins','market-publish','What this hub publishes','Marketplace: what this hub publishes']];"+
      "function hvJump(){return HV_FOLD.filter(([tab])=>{const b=$('settings-tabs-'+tab);return !!b&&!b.hidden}).map(([tab,id,,label])=>({label,run:()=>openHubSettings(tab,id)}))}");
    p.panel('plugins','market-publish','What this hub publishes',['Feed address']).classList.add('hv-off');
  }}),{opened}=j;
  let rows=j.type('legal');
  assert.equal(rows.filter(r=>r.label==='Legal holds').length,1);assert.equal(rows[0].label,'Legal holds');
  rows=j.type('reason for the hold');assert.equal(rows[0].label,'Legal holds','found by a label inside the panel');
  rows[0].node.onclick();assert.deepEqual(opened.pop(),['data','settings-data-holds']);
  rows=j.type('publishes');assert.deepEqual(rows.filter(r=>/publishes/.test(r.label)).map(r=>r.label),['Marketplace: what this hub publishes']);
  rows=j.type('feed address');assert.equal(rows[0].label,'Marketplace: what this hub publishes');
  rows[0].node.onclick();assert.deepEqual(opened.pop(),['plugins','market-publish']);
  // the People tab is hidden on a one-person hub (settings-page.js shows it only when the hub says it is for more than one person)
  j.p.document.getElementById('settings-tabs-people').hidden=true;
  assert(!j.type('people').some(r=>/^People/.test(r.label)));
}

// 9. Hub 1.312.6: what the page makes or shows only once its tab was read is found before that, by those who may read it; then the page itself says.
{
  let may=()=>true;const j=settingsPage({before:p=>{p.env.portalMay=op=>may(op);const s=p.make('div');s.id='settings-signin';p.panes.account.append(s);const c=p.panel('teamwork','settings-teamwork-clashes','Clashes');c.hidden=true}}),{p,opened}=j;
  const late=JSON.parse(p.run('JSON.stringify(SETTINGS_LATE)')),names=()=>JSON.parse(p.run('JSON.stringify(settingsFindList())')).map(s=>s.panel);
  p.document.getElementById('settings-tabs-people').hidden=true;
  for(const [tab,id] of late)assert.equal(names().filter(x=>x===id).length,id==='settings-teamwork-multi'?0:1,tab+'/'+id);
  p.document.getElementById('settings-tabs-people').hidden=false;assert(names().includes('settings-teamwork-multi'));
  let rows=j.type('ollama');assert.equal(rows[0].label,'Model providers for Docker workers');rows[0].node.onclick();assert.deepEqual(opened.pop(),['infrastructure','settings-worker-providers']);
  may=op=>op!=='worker_providers_get'&&op!=='teamwork_settings';assert(!names().includes('settings-worker-providers')&&!names().includes('settings-teamwork-clashes'),'not for who may not');
  may=()=>true;p.document.getElementById('settings-signin').hidden=true;assert(!names().includes('ls-passkeys'));
  p.run("settingsRead.add('teamwork');settingsRead.add('tasks')");assert(!names().includes('settings-teamwork-clashes')&&!names().includes('settings-deploy-targets'),'read, and it is not there');
  p.document.getElementById('settings-teamwork-clashes').hidden=false;assert.equal(names().filter(x=>x==='settings-teamwork-clashes').length,1);
  // the names are the ones the scripts write
  const all=fs.readdirSync(path.join(STATIC,'js')).map(f=>read('js/'+f)).join('\n').replace(/const SETTINGS_LATE=\[[\s\S]*?\n(?=const settingsRead)/,'')+read('login-setup.html');
  for(const [,id,name] of late){assert(all.includes("'"+(id.replace(/^ls-/,''))+"'")||all.includes('id="'+id.replace(/^ls-/,'')+'"'),id);assert(all.includes("'"+name.replace(/'/g,"\\'")+"'")||all.includes('>'+name+'<'),name)}
}

/* ---- Where things live ---- */
const palette=read('ui/command-palette.js');
assert(!palette.includes('12-hour')&&!/settings-display|settings-environments/.test(palette),'the search words are not copied into Jump to');
assert.equal(src.split("'settings-display':'dates times clock").length,2,'one word list, in settings-page.js');
assert(src.includes('settingsFindEach((key,title,panel,words,name)=>rows.push('),'Find a setting reads the list Jump to reads');
assert(src.includes('run:()=>openHubSettings(s.tab,s.panel||undefined)')&&src.includes('openHubSettings(key,panel?.id);'),'both open a setting with openHubSettings');
assert(palette.includes('window.jumpToExtras')&&palette.includes('window.hvJump')&&palette.includes('window.openHubSettings'));
// the Classic look and phones load the same file (static/js/shortcuts.js), so they get the same list and order
assert(read('js/shortcuts.js').includes("s.src='static/ui/command-palette.js'"));
assert(read('js/shortcuts.js').includes('go to a page, a setting, a project or a skill'));
console.log('Jump to: settings before skills, every panel Find a setting finds, nothing a narrower admin may not open, opened the same way');
