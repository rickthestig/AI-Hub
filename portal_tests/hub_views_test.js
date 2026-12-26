// node portal_tests/hub_views_test.js (hub_tests/hub_views_cases.py runs it)
// Hub 1.212.0, one-person and team views (static/js/hub-views.js) against the stand-in page:
// - a one-person hub folds the team and audit panels under "For teams and audits" at the foot of their tab, closed, with nothing removed;
//   the search, a link or an address opens the group on the way for the visit, the group's own button remembers; what needs a look shows
//   on the closed group; switching to a multi-user hub puts everything back;
// - a multi-user hub folds nothing and gets Mine and Everyone on Connect devices, with whose each row is under Everyone;
// - the places in the shared scripts this relies on are still there.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const standIn=require('./stand_in_dom.js');
const root=__dirname+'/../static/';
const src=fs.readFileSync(root+'js/hub-views.js','utf8'),page=fs.readFileSync(root+'js/settings-page.js','utf8');
// The real parts of the Settings tabs, read from settings-page.js, so a renamed part or panel shows here.
const pick=name=>{const m=page.match(new RegExp('const '+name+'=\\{[\\s\\S]*?\\};'));assert(m,name+' is in settings-page.js');return JSON.parse(JSON.stringify(vm.runInNewContext('('+m[0].slice(('const '+name+'=').length,-1)+')')))};
const SUBS=pick('SETTINGS_SUBS'),SUB_OF=pick('SETTINGS_SUB_OF');
const tick=()=>new Promise(r=>setImmediate(r));

function makeEnv({mode='single',hash='',store={},who,panes=true}={}){
  const {nodes,mk,walk,text}=standIn();
  const body=mk('body');
  const calls={open:[],reveal:[],api:[],select:[],sort:0,who:0,connections:0,notices:[]},listeners={},watchers=[];
  const env={el:mk,$:id=>{let n=nodes[id];if(!n)return null;for(let c=n;c;c=c.parentNode)if(c===body)return n;return null},
    localStorage:{getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v)},removeItem:k=>{delete store[k]}},
    location:{hash},currentView:'settings',Date,Promise,setTimeout,
    portalWho:fresh=>{calls.who+=fresh?1:0;return Promise.resolve(who===undefined?{mode:env.hubMode,hub_account:true}:who)},portalMay:()=>true,
    api:async(op,args)=>{calls.api.push(op);return env.answers[op]||{}},answers:{},hubMode:mode,
    openHubSettings:(tab,panel)=>{calls.open.push([tab,panel])},revealIn:node=>{calls.reveal.push(node.id)},
    notice:(t,e)=>calls.notices.push([t,!!e]),connectionsAgain:async()=>{calls.connections++},
    emptyState:(ill,title,note)=>{const n=mk('div','','empty');n.append(mk('strong',title),mk('p',note));return n},
    SETTINGS_TABS:[['general','General'],['data','Data'],['security','Security'],['plugins','Plugins']],SETTINGS_SUBS:SUBS,SETTINGS_SUB_OF:SUB_OF,settingsSubBars:{},
    SI_INTENTS:[{say:'Stop spending',tab:'usage'}],
    MutationObserver:class{constructor(fn){this.fn=fn;watchers.push(this)}observe(node){this.node=node}},
    addEventListener:(name,fn)=>{(listeners[name]=listeners[name]||[]).push(fn)},
    document:{querySelector:()=>null}};
  env.window=env;
  if(panes){
    const tabs=mk('div');body.append(tabs);
    const layout={data:['settings-data-retention','settings-data-holds','settings-data-export'],
      security:['settings-agents-stop','security-access','settings-key-hygiene','settings-admin-api','settings-share-links','settings-agent-keys','settings-detections','settings-flight','settings-provenance','settings-policy-code','settings-compliance','settings-audit','settings-open-doors'],
      plugins:['plugins-hub','market-hub','market-publish','market-sources']};
    for(const [tab,ids] of Object.entries(layout)){
      const b=mk('button',tab);b.id='settings-tabs-'+tab;tabs.append(b);
      const pane=mk('div','','pane');pane.id='settings-pane-'+tab;body.append(pane);
      for(const id of ids){const p=mk('article','','panel');p.id=id;pane.append(p)}
    }
    // A stand-in for the Security tab's menu of parts: a part shows while it has a panel that is not folded away (as settings-page.js sorts).
    const bar={current:'main',buttons:SUBS.security.map(([k])=>({dataset:{tab:k},hidden:false})),
      sort(){calls.sort++;for(const b of bar.buttons){const k=b.dataset.tab;
        const has=nodes['settings-pane-security'].children.some(n=>(SUB_OF[n.id]||'main')===k&&!n.classList.contains('hv-off')&&!n.classList.contains('settings-intro'));
        b.hidden=!(has||k==='main'||k===bar.current)}},
      select(k){bar.current=k;calls.select.push(k);bar.sort()}};
    env.settingsSubBars.security=bar;
  }
  vm.createContext(env);vm.runInContext(src,env);
  return {env,nodes,mk,walk,text,body,calls,listeners,watchers,store};
}
const ids=pane=>pane.children.map(n=>n.id);

(async()=>{
  /* ---- the rules ---- */
  {
    const {env}=makeEnv({panes:false,who:null});
    assert(env.hvFolds('single')&&!env.hvFolds('multi')&&!env.hvFolds(''),'only a one-person hub folds; an unknown mode folds nothing');
    assert(!env.hvOpenNow('single',false,false)&&env.hvOpenNow('single',true,false)&&env.hvOpenNow('single',false,true)&&env.hvOpenNow('multi',false,false));
    assert.deepEqual([...env.hvTabs()],['data','security','plugins']);
    for(const part of ['detect','flight','provenance','policy','comply'])assert(env.hvPartFolded('security',part,SUBS,SUB_OF),part+' holds only folded panels');
    for(const [tab,part] of [['security','main'],['security','access'],['security','agents'],['data','keep'],['data','export'],['account','signin'],['people','signin'],['security','nope']])
      assert(!env.hvPartFolded(tab,part,SUBS,SUB_OF),tab+'/'+part+' keeps its place');
    assert(env.hvHashFolded('#settings/security/flight',SUBS,SUB_OF)&&!env.hvHashFolded('#settings/security',SUBS,SUB_OF)&&!env.hvHashFolded('#board/detect',SUBS,SUB_OF));
    assert.equal(env.hvAbout(['Legal holds']),'Inside: Legal holds. These are for an organisation with several people or an auditor to answer to, and everything in here still works on a one-person hub.');
    assert.equal(env.hvList(['A','B','C']),'A, B and C');
    assert.equal(env.hvNeedText(1,'legal hold is in force','legal holds are in force'),'1 legal hold is in force');
    assert.equal(env.hvNeedLabel(1),'1 needs a look');assert.equal(env.hvNeedLabel(3),'3 need a look');
    // Mine and Everyone.
    const keys=[{id:'k1',label:'Desk'},{id:'k2',label:'Sam laptop',user:'u1',person:'Sam'},{id:'k3',label:'Ana laptop',user:'u2',person:'Ana'},{id:'oc_1',label:'An app'}];
    const hub={hub_account:true,mode:'multi'},sam={hub_account:false,user:'u1',mode:'multi'};
    assert.deepEqual(env.hvScopeKeys(keys,'mine',hub,'multi').map(t=>t.id),['k1','oc_1'],'the hub account holds the keys of no person');
    assert.deepEqual(env.hvScopeKeys(keys,'mine',sam,'multi').map(t=>t.id),['k2','oc_1'],'a hub admin holds their own keys');
    assert.equal(env.hvScopeKeys(keys,'everyone',hub,'multi').length,4);
    assert.equal(env.hvScopeKeys(keys,'mine',hub,'single').length,4,'a one-person hub lists every key');
    assert.equal(env.hvHeading('mine','multi'),'Your computers');assert.equal(env.hvHeading('everyone','multi'),'All computers');assert.equal(env.hvHeading('everyone','single'),'Your computers');
    assert.equal(env.hvWhoseText(keys[1],hub,'everyone','multi')[0],'Sam\'s');
    assert.equal(env.hvWhoseText(keys[0],hub,'everyone','multi')[0],'yours');
    assert.equal(env.hvWhoseText(keys[0],sam,'everyone','multi')[0],'hub account\'s');
    assert.equal(env.hvWhoseText(keys[1],sam,'everyone','multi')[0],'yours');
    assert.equal(env.hvWhoseText(keys[1],sam,'mine','multi'),null,'under Mine every row is yours');
    assert.equal(env.hvWhoseText(keys[1],hub,'mine','single')[0],'Sam\'s','a one-person hub marks rows as before');
    assert.equal(env.hvWhoseText(keys[0],hub,'mine','single'),null);
    assert.equal(env.hvScopeNote('mine',{total:7,mine:2}),'Showing your 2 of 7 keys on this hub.');
    assert.equal(env.hvScopeNote('everyone',{total:1,mine:1}),'Showing all 1 key on this hub. Each row says whose it is.');
    // Wording.
    assert.equal(env.hvSwap('lands until you allow it for a while.','until you allow it for a while','until someone allows it',true),'lands until someone allows it.');
    assert.equal(env.hvSwap('lands until someone allows it.','until you allow it for a while','until someone allows it',false),'lands until you allow it for a while.');
    assert.equal(env.hvSwap('other words','a','b',true),'other words','a sentence someone reworded is left alone');
    assert.equal(env.hvWords('Agents on your computers','multi'),'Agents on this hub\'s computers');
    assert.equal(env.hvWords('Agents on your computers','single'),'Agents on your computers');
    const textNode={nodeType:3,nodeValue:'Asks every enrolled computer seen in the last 30 days.'},button={nodeType:1,nodeValue:null};
    env.hvSwapIn({childNodes:[textNode,button]},'Asks every enrolled computer seen','Asks every enrolled computer on this hub, other people\'s too, seen',true);
    assert.equal(textNode.nodeValue,'Asks every enrolled computer on this hub, other people\'s too, seen in the last 30 days.');
    console.log('Rules: only a one-person hub folds, the five audit parts of Security leave its menu, Mine is the reader\'s own keys, wording swaps both ways');
  }

  /* ---- a one-person hub: folded, closed, nothing removed ---- */
  {
    const t=makeEnv({mode:'single'});const {env,nodes,calls,store,walk,text}=t;
    assert.equal(calls.sort,0,'nothing is folded before the hub answers');assert(!env.$('hv-fold-security'));
    await tick();
    const sec=nodes['settings-pane-security'];
    assert.deepEqual(ids(sec).slice(-7),['hv-fold-security','settings-admin-api','settings-detections','settings-flight','settings-provenance','settings-policy-code','settings-compliance'],'the group, then its panels, last on the tab');
    assert.deepEqual(ids(sec).slice(0,6),['settings-agents-stop','security-access','settings-key-hygiene','settings-share-links','settings-agent-keys','settings-audit'],'the other panels keep their order');
    assert.deepEqual(ids(nodes['settings-pane-data']),['settings-data-retention','settings-data-export','hv-fold-data','settings-data-holds']);
    assert.deepEqual(ids(nodes['settings-pane-plugins']),['plugins-hub','market-hub','market-sources','hv-fold-plugins','market-publish']);
    for(const f of env.hvTabs().flatMap(tab=>env.hvPanels(tab)))assert(f.node.classList.contains('hv-off'),f.id+' is folded away');
    const h=nodes['hv-fold-security'],btn=nodes['hv-fold-security-toggle'];
    assert(h.classList.contains('is-closed')&&h.classList.contains('settings-fold')&&h.classList.contains('settings-intro'));
    assert.equal(btn.attrs['aria-expanded'],'false');assert.equal(btn.attrs['aria-controls'],'hv-fold-security-body');assert.equal(nodes['hv-fold-security-body'].hidden,true);
    assert(text(h).includes('For teams and audits')&&text(h).includes('Inside: Admin API and metrics, Detections, Flight recorder, Signed provenance, Policy as code and Compliance evidence.')&&text(h).includes('still works on a one-person hub'));
    const bar=env.settingsSubBars.security;
    assert.deepEqual(bar.buttons.filter(b=>!b.hidden).map(b=>b.dataset.tab),['open','main','access','agents'],'the audit parts leave the Security menu while the group is closed');
    assert(env.SI_INTENTS.some(x=>x.hv&&x.panel==='hv-fold-security'),'Find a setting offers the group');
    assert.equal(store['hub.settings.open.for-teams'],undefined);
    // What needs a look shows on the closed group, each a way straight to it.
    env.answers={data_settings:{holds:[{id:'h1'}]},detection_cases:{counts:{open:2,acknowledged:4,closed:9}},admin_api_list:{keys:[{state:'ok'}]}};
    await env.hvAttention(true);
    assert.deepEqual(calls.api.slice(-3),['data_settings','detection_cases','admin_api_list']);
    const count=walk(btn).find(n=>n.classList&&n.classList.contains('hv-count'));
    assert.equal(count.textContent,'3 need a look');assert.equal(count.hidden,false);
    const needs=walk(h).filter(n=>n.tag==='button'&&n.classList.contains('link-button'));
    assert.deepEqual(needs.map(n=>n.textContent),['1 legal hold is in force','2 detection cases are open']);
    needs[0].onclick();assert.deepEqual(calls.open.pop(),['data','settings-data-holds']);
    assert(text(nodes['hv-fold-data']).includes('3 need a look'),'the note shows on the group on every tab');
    const asked=calls.api.length;await env.hvAttention();assert.equal(calls.api.length,asked,'asked at most once a minute');
    // The search, a link or Jump to reaches a folded panel: the group opens on the way, for this visit.
    env.revealIn(nodes['settings-detections']);
    assert.deepEqual(calls.reveal,['settings-detections'],'the page\'s own reveal still runs');
    assert(!nodes['settings-detections'].classList.contains('hv-off')&&!nodes['settings-data-holds'].classList.contains('hv-off'),'open on every tab');
    assert.equal(store['hub.settings.open.for-teams'],undefined,'not remembered: it was opened on the way');
    assert.equal(btn.attrs['aria-expanded'],'true');
    assert.deepEqual(bar.buttons.filter(b=>!b.hidden).map(b=>b.dataset.tab),SUBS.security.map(x=>x[0]),'every part is back');
    assert.equal(count.hidden,true,'open: nothing is buried, so no count');
    const inside=walk(nodes['hv-fold-security-body']).filter(n=>n.tag==='button');
    assert.deepEqual(inside.map(n=>n.textContent),['Admin API and metrics','Detections','Flight recorder','Signed provenance','Policy as code','Compliance evidence','Data','Plugins']);
    inside[2].onclick();assert.deepEqual(calls.open.pop(),['security','settings-flight']);
    inside[6].onclick();assert.deepEqual(calls.open.pop(),['data','hv-fold-data']);
    // The group's own button: closing and opening are remembered.
    bar.current='detect';
    btn.onclick();
    assert.equal(store['hub.settings.open.for-teams'],'false');assert(nodes['settings-flight'].classList.contains('hv-off'));
    assert.equal(bar.current,'open','a part that left the menu is not left showing');
    btn.onclick();
    assert.equal(store['hub.settings.open.for-teams'],'true');assert(!nodes['settings-flight'].classList.contains('hv-off'));
    btn.onclick();assert.equal(store['hub.settings.open.for-teams'],'false');
    // A panel that arrives later goes above the group; a hidden panel is not promised.
    const late=t.mk('article','','panel');late.id='settings-late';sec.append(late);
    t.watchers.find(w=>w.node===sec).fn([{type:'childList',target:sec}]);
    assert.equal(ids(sec).indexOf('settings-late'),ids(sec).indexOf('hv-fold-security')-1);
    nodes['market-publish'].hidden=true;
    t.watchers.find(w=>w.node===nodes['settings-pane-plugins']).fn([{type:'attributes',target:nodes['market-publish']}]);
    assert.equal(nodes['hv-fold-plugins'].hidden,true,'a tab with nothing to fold shows no group');
    // Jump to: each panel by name, while its tab is shown.
    assert.equal(env.hvJump().length,8);
    nodes['settings-tabs-data'].hidden=true;
    assert.deepEqual([...env.hvJump()].map(j=>j.label).slice(0,2),['Admin API and metrics','Detections']);
    env.hvJump()[1].run();assert.deepEqual(calls.open.pop(),['security','settings-detections']);
    nodes['settings-tabs-data'].hidden=false;
    // An address that names a folded part opens the group before the route looks for the part.
    env.location.hash='#settings/security/provenance';
    for(const fn of t.listeners.hashchange)fn();
    assert(!nodes['settings-provenance'].classList.contains('hv-off'));assert.equal(store['hub.settings.open.for-teams'],'false','for the visit only');
    assert.equal(bar.buttons.find(b=>b.dataset.tab==='provenance').hidden,false);
    // Switching the hub to more than one person: everything back, without a reload.
    env.hubMode='multi';env.hvModeChanged('multi');
    assert(!env.$('hv-fold-security')&&!env.$('hv-fold-data')&&!env.$('hv-fold-plugins'),'no group on a multi-user hub');
    assert(!walk(t.body).some(n=>n.classList&&n.classList.contains('hv-off')),'nothing is folded');
    assert.deepEqual(ids(nodes['settings-pane-data']),['settings-data-retention','settings-data-holds','settings-data-export'],'the panels are back where they were');
    assert.deepEqual(ids(sec).slice(0,5),['settings-agents-stop','security-access','settings-key-hygiene','settings-admin-api','settings-share-links']);
    assert.equal(calls.who,1,'who you are is read again, with the new mode');
    assert(!env.SI_INTENTS.some(x=>x.hv));
    env.revealIn(nodes['settings-detections']);assert(!env.$('hv-fold-security'));
    // And back to one person.
    env.hubMode='single';env.hvModeChanged('single');
    assert(env.$('hv-fold-security')&&nodes['settings-compliance'].classList.contains('hv-off'));
    console.log('One-person hub: one closed group per tab with its panels under it, nothing removed, opened on the way for the visit, remembered from its own button, what needs a look on the closed group, and gone on a multi-user hub');
  }

  /* ---- an address that names a folded part, and a remembered open group ---- */
  {
    const t=makeEnv({mode:'single',hash:'#settings/security/detect'});await tick();
    assert(!t.nodes['settings-detections'].classList.contains('hv-off'),'the address opens the group on the way');
    assert.equal(t.store['hub.settings.open.for-teams'],undefined);
    const u=makeEnv({mode:'single',store:{'hub.settings.open.for-teams':'true'}});await tick();
    assert(u.env.$('hv-fold-data')&&!u.nodes['settings-data-holds'].classList.contains('hv-off'),'opened before: open now');
    assert.equal(u.nodes['hv-fold-data-toggle'].attrs['aria-expanded'],'true');
    u.env.answers={data_settings:{holds:[{id:'h1'}]}};await u.env.hvAttention(true);
    assert(!u.calls.api.length,'an open group asks the hub nothing');
    // The choice arrives from another of your devices.
    u.store['hub.settings.open.for-teams']='false';
    for(const fn of u.listeners['aihub-prefs'])fn({detail:{changed:['hub.settings.open.for-teams']}});
    assert(u.nodes['settings-data-holds'].classList.contains('hv-off'));
    // A hub that does not say its mode (an older one), or no answer: everything as before.
    const v=makeEnv({who:{hub_account:true}});await tick();assert(!v.env.$('hv-fold-security'));
    const w=makeEnv({who:null});await tick();assert(!w.env.$('hv-fold-security'));
    console.log('An address to a folded part opens the group; a remembered choice holds and follows the account; an unknown mode folds nothing');
  }

  /* ---- a multi-user hub: nothing folded, Mine and Everyone on Connect devices ---- */
  {
    const t=makeEnv({mode:'multi'});const {env,nodes,mk,store,calls,walk}=t;await tick();
    assert(!env.$('hv-fold-security')&&!walk(t.body).some(n=>n.classList&&n.classList.contains('hv-off')),'a multi-user hub folds nothing');
    assert(!calls.api.length,'and asks nothing more');
    const panel=mk('article','','panel');panel.id='computers-panel';const h2=mk('h2','Your computers');const tokens=mk('div','','rows');tokens.id='tokens';panel.append(h2,tokens);t.body.append(panel);
    const keys=[{id:'k1',label:'Desk'},{id:'k2',label:'Sam laptop',user:'u1',person:'Sam'},{id:'oc_1',label:'An app'}];
    const hub={hub_account:true,mode:'multi'};
    assert.deepEqual(env.hvComputers(keys,hub).map(k=>k.id),['k1','oc_1'],'Mine by default');
    const box=nodes['hv-scope'];
    assert.equal(panel.children.indexOf(box),panel.children.indexOf(tokens)-1,'the switch sits above the list');
    assert.equal(box.attrs.role,'group');assert(box.attrs['aria-label']);
    const [mine,every]=[nodes['hv-scope-mine'],nodes['hv-scope-everyone']];
    assert.equal(mine.tag,'button');assert.equal(mine.attrs['aria-pressed'],'true');assert.equal(every.attrs['aria-pressed'],'false');
    assert.equal(h2.textContent,'Your computers');assert.equal(nodes['hv-scope-note'].textContent,'Showing your 1 of 2 keys on this hub.');
    assert.equal(env.hvWhose(keys[1]),null);
    await every.onclick();
    assert.equal(store['aihub.computers.scope'],'everyone');assert.equal(calls.connections,1,'the list is drawn again');
    assert.deepEqual(env.hvComputers(keys,hub).map(k=>k.id),['k1','k2','oc_1']);
    assert.equal(h2.textContent,'All computers');assert.equal(every.attrs['aria-pressed'],'true');assert.equal(mine.attrs['aria-pressed'],'false');
    assert.equal(env.hvWhose(keys[1])[0],'Sam\'s');assert.equal(env.hvWhose(keys[0])[0],'yours');
    await every.onclick();assert.equal(calls.connections,1,'pressing the chosen one again does nothing');
    assert.equal(walk(panel).filter(n=>n.id==='hv-scope').length,1,'one switch, however often the list is drawn');
    // Nothing of yours: say so, and how to see the rest.
    await mine.onclick();
    const sam={hub_account:false,user:'u9',mode:'multi'};
    assert.deepEqual(env.hvComputers(keys,sam).map(k=>k.id),['oc_1']);
    assert(t.text(env.hvComputersEmpty()).includes('Choose Everyone to see all 2.'));
    // The same page on a one-person hub: no switch, every key, the heading as it was.
    env.hvModeChanged('single');
    assert.equal(env.hvComputers(keys,{hub_account:true,mode:'single'}).length,3);
    assert(!env.$('hv-scope'));assert.equal(h2.textContent,'Your computers');assert.equal(env.hvComputersEmpty(),null);
    assert.equal(env.hvWhose(keys[1])[0],'Sam\'s');
    // The mode is taken from who is reading, so Connect devices is right even when it opens first.
    const first=makeEnv({mode:'multi',who:null});await tick();
    const p2=first.mk('article','','panel');p2.id='computers-panel';const t2=first.mk('div');t2.id='tokens';p2.append(first.mk('h2','Your computers'),t2);first.body.append(p2);
    assert.deepEqual(first.env.hvComputers(keys,hub).map(k=>k.id),['k1','oc_1']);assert(first.env.$('hv-scope'));
    console.log('Multi-user hub: nothing folded; Mine and Everyone above the computers, Mine first, remembered, whose each row is under Everyone, gone on a one-person hub');
  }

  /* ---- with the real menu of parts from settings-page.js (tabBar and settingsSubs, run as they are) ---- */
  {
    const {nodes,mk,walk}=standIn();
    const body=mk('body'),store={'hub.settings.sub.security':'flight'},opened=[];
    const env={el:mk,$:id=>{const n=nodes[id];if(!n)return null;for(let c=n;c;c=c.parentNode)if(c===body)return n;return null},
      localStorage:{getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v)}},location:{hash:''},currentView:'home',Date,Promise,
      portalWho:()=>Promise.resolve({mode:'single',hub_account:true}),portalMay:()=>true,api:async()=>({}),
      anim(){},settingsToTop(){},matchMedia:()=>({matches:false,addEventListener(){}}),requestAnimationFrame:fn=>fn(),
      MutationObserver:class{observe(){}},addEventListener(){},document:{querySelector:()=>null},
      SETTINGS_TABS:[['general','General'],['security','Security']],openHubSettings:(tab,panel)=>opened.push([tab,panel]),revealIn(){},settingsTabs:{wrap:mk('div'),current:'security'}};
    env.window=env;
    const pane=mk('div','','pane');pane.id='settings-pane-security';body.append(pane);
    const tab=mk('button');tab.id='settings-tabs-security';body.append(tab);
    for(const id of ['settings-open-doors','settings-agents-stop','security-access','settings-admin-api','settings-agent-keys','settings-detections','settings-flight','settings-provenance','settings-policy-code','settings-compliance','settings-audit']){
      const p=mk('article','','panel');p.id=id;Object.defineProperty(p,'childElementCount',{get:()=>p.children.length});pane.append(p)}
    const cut=(from,to)=>{const a=page.indexOf(from),b=page.indexOf(to,a);assert(a>=0&&b>a,from);return page.slice(a,b)};
    vm.createContext(env);
    vm.runInContext(cut('const tabBars=[];',"addEventListener('resize'")+cut('const SETTINGS_SUBS={','const TEAMWORK_MERGE='),env);
    vm.runInContext("settingsSubs('security')",env);
    const bar=vm.runInContext('settingsSubBars.security',env);
    assert(bar.wrap.parentNode===env.settingsTabs.wrap&&!bar.wrap.hidden,'the parts stand in the one Settings menu (1.286.0)');
    assert.equal(bar.current,'flight','the part you last had, before the hub says what kind it is');
    const shown=()=>[...bar.buttons].filter(b=>!b.hidden).map(b=>b.dataset.tab);   // a plain array of this context, for deepEqual
    assert.equal(shown().length,SUBS.security.filter(([k])=>['open','main','access','agents','detect','flight','provenance','policy','comply'].includes(k)).length);
    vm.runInContext(src,env);await tick();
    assert.equal(bar.current,'open','a part that is folded away is not left showing');
    assert.equal(store['hub.settings.sub.security'],'open');
    assert.deepEqual(shown(),['open','main','access','agents'],'the real menu drops the parts that hold only folded panels');
    const h=nodes['hv-fold-security'];
    assert.equal(h.dataset.settingsSub,'*','the group shows on every part');assert(!h.classList.contains('settings-sub-off'));
    assert(nodes['settings-admin-api'].classList.contains('hv-off')&&nodes['settings-admin-api'].dataset.settingsSub==='access','the admin API stays a panel of Access and API, folded');
    // Opened from its own button: the parts come back; choose one, then close the group while it shows.
    nodes['hv-fold-security-toggle'].onclick();
    assert.deepEqual(shown(),SUBS.security.map(x=>x[0]));
    bar.select('detect');
    assert(!nodes['settings-detections'].classList.contains('settings-sub-off')&&!nodes['settings-detections'].classList.contains('hv-off'));
    assert(nodes['settings-flight'].classList.contains('settings-sub-off'));
    nodes['hv-fold-security-toggle'].onclick();
    assert.equal(bar.current,'open');assert.deepEqual(shown(),['open','main','access','agents']);
    assert.equal(nodes['settings-pane-security'].children.filter(n=>n.classList.contains('panel')).length,12,'every panel is still on the page');
    console.log('The real menu of parts: folded parts leave it and come back, the group shows on every part, the open part is never left empty');
  }

  /* ---- the places in the shared scripts this relies on ---- */
  {
    const read=f=>fs.readFileSync(root+f,'utf8');
    assert(/const shows=n=>!n\.hidden&&!n\.classList\.contains\('hv-off'\)/.test(page),'a folded panel does not keep its part in the menu (settings-page.js settingsSubs)');
    assert(page.includes('t.sort=sort'),'the menu of parts can be sorted again (settings-page.js settingsSubs)');
    assert(page.includes("if(typeof hvModeChanged==='function')hvModeChanged(mode)"),'saving the hub mode tells this script (settings-page.js)');
    assert(page.includes("if(n.classList.contains('settings-intro'))return '*'"),'the group shows on every part of a tab (settings-page.js settingsSubOf)');
    assert(page.includes("node.closest('.settings-fold.is-closed')"),'revealing the closed group opens it (settings-page.js revealIn)');
    const conn=read('js/connections.js');
    assert(conn.includes("typeof hvComputers==='function'?hvComputers(allKeys,")&&conn.includes('hvWhose(t)')&&conn.includes('hvComputersEmpty()'));
    assert(read('ui/command-palette.js').includes('window.hvJump'));
    assert(read('js/prefs-sync.js').includes("'aihub.computers.scope'")&&read('js/prefs-sync.js').includes("'hub.settings.open.'"),'both choices follow the account');
    const html=read('index.html'),at=html.indexOf('static/js/hub-views.js');
    assert(at>html.indexOf('static/js/settings-groups.js')&&at>html.indexOf('static/js/settings-page.js')&&at<html.indexOf('static/js/route.js')&&at<html.indexOf('static/app.js'),'loaded after the Settings scripts and before the route');
    assert(html.includes('id="computers-panel"><h2>Your computers</h2>')&&html.includes('id="tokens"'));
    // Every folded panel is still built by some script, under the id used here, and on the tab named here.
    const {env}=makeEnv({panes:false,who:null});
    const others=fs.readdirSync(root+'js').filter(f=>f.endsWith('.js')&&f!=='hub-views.js').map(f=>read('js/'+f)).join('\n');
    const FOLD=vm.runInContext('HV_FOLD',env),NEEDS=vm.runInContext('HV_NEEDS',env);   // top-level constants of the script
    assert.equal(FOLD.length,8);
    for(const [tab,id] of FOLD)assert(new RegExp("settingsPanel\\('"+tab+"','"+id+"'").test(others),id+' is built on Settings, '+tab);
    for(const x of NEEDS)assert(FOLD.some(f=>f[0]===x.tab&&f[1]===x.panel),x.op+' points at a folded panel');
    const ops=fs.readFileSync(__dirname+'/../hubweb/operations.py','utf8');
    for(const x of NEEDS)assert(new RegExp("UNAUDITED\\+=\\([^)]*'"+x.op+"'").test(ops),x.op+' is a read that is not written to the audit log');
    assert(!/\.innerHTML|style="|\.style\./.test(src),'no innerHTML and no inline styles');
    console.log('Shared scripts: the Settings menu, the mode switch, Connect devices, Jump to, synced choices and the script order are as this needs');
  }
})().catch(e=>{console.error(e);process.exit(1)});
