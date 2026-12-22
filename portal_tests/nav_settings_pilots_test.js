// node portal_tests/nav_settings_pilots_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.210.0 (UI-03, UI-04 pilots; static/js/nav-simple.js and static/js/settings-groups.js): the shorter menu adds Review and More and
// folds the rest without removing a page; More lists only pages shown to you, in order; Settings by area groups every tab into seven
// areas, leaves out pages you may not open, opens the same tab with a trail, and Back to areas brings your search back.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const prefs={};
const body=mk('body');const nav=mk('nav','', 'nav-list');const aside=mk('div','','aside-bottom');body.append(nav,aside);
for(const id of ['home-tab','projects-tab','connections-tab','board-tab','skills-tab','memories-tab','status-tab','settings-tab']){const b=mk('button',id);b.id=id;nav.append(b)}
nav.insertBefore=(x,ref)=>{const i=nav.children.indexOf(ref);x.parentNode=nav;nav.children.splice(i<0?nav.children.length:i,0,x);return x};
let opened=null,approvals=0;
const doc={body,readyState:'complete',querySelector:s=>s==='.nav-list'?nav:s==='.aside-bottom'?aside:null,addEventListener(){}};
const env={el:mk,$:id=>{const n=nodes[id];return n&&(n.parentNode||n===body)?n:null},document:doc,prefGet:(k,f)=>prefs[k]??f,prefSet:(k,v)=>{prefs[k]=v},
  approvalsOpen:()=>{approvals++},workLogOpen:()=>{opened='worklog'},setTimeout:()=>{},
  SETTINGS_TABS:[['general','General'],['account','Your account'],['updates','Updates'],['data','Data'],['security','Security'],['approvals','Approvals'],['people','People'],['projects','Projects'],['infrastructure','Infrastructure'],['teamwork','Teamwork'],['tasks','Tasks and board'],['skills','Skills and memories'],['usage','Usage and alerts'],['integrations','Integrations'],['plugins','Plugins']],
  settingsTabs:{current:'usage'},openHubSettings:k=>{opened=k;env.settingsTabs.current=k}};
env.window=env;vm.createContext(env);
for(const f of ['nav-simple.js','settings-groups.js'])vm.runInContext(fs.readFileSync(__dirname+'/../static/js/'+f,'utf8'),env);
// The menu: classic by default, then the shorter one.
env.nvApply();assert(!env.$('review-tab'));assert.equal(nodes['nv-switch'].textContent,'Try the shorter menu');
nodes['nv-switch'].onclick();
assert.equal(body.dataset.nav,'simple');
const order=nav.children.map(n=>n.id).filter(Boolean);
assert.deepEqual(order.slice(0,5),['home-tab','projects-tab','connections-tab','board-tab','review-tab'],'Review right after Board');
assert(order.includes('more-tab')&&order.indexOf('more-tab')<order.indexOf('settings-tab'));
nodes['review-tab'].onclick();assert.equal(approvals,1,'Review opens the decisions');
nodes['skills-tab'].hidden=true;   // a page this person may not open
const items=env.nvMoreItems(id=>!!nodes[id].hidden,true).map(x=>x.label);
assert.equal(JSON.stringify(items),JSON.stringify(['Connect devices','Memories','Status','Work Log']),'More: only pages shown, in order');
assert(['connections-tab','skills-tab','memories-tab','status-tab'].every(id=>nodes[id]),'nothing is removed');
nodes['nv-switch'].onclick();assert(!env.$('review-tab')&&!env.$('more-tab'),'back to the full menu');
console.log('Shorter menu: Review and More added, nothing removed, More lists only what you may open, one press back');
// Settings by area.
const shown=new Set(env.SETTINGS_TABS.map(([k])=>k));shown.delete('people');
const areas=env.sgAreas(k=>shown.has(k),Object.fromEntries(env.SETTINGS_TABS));
assert.equal(areas.length,7);
const all=areas.flatMap(a=>a.pages.map(p=>p.key));
assert.equal(new Set(all).size,all.length,'each tab once');
assert.deepEqual([...shown].filter(k=>!all.includes(k)),[],'every shown tab has an area');
assert(!all.includes('people'),'a page you may not open is left out');
assert.equal(areas.find(a=>a.title==='Usage and limits').pages.map(p=>p.label).join(),'Usage and alerts');
const view=mk('section');view.id='settings-view';body.append(view);const search=mk('input');search.id='settings-search';view.append(search);
for(const [k] of env.SETTINGS_TABS){const t=mk('button');t.id='settings-tabs-'+k;t.hidden=!shown.has(k);body.append(t)}
env.sgDraw();nodes['sg-switch'].onclick();
assert.equal(view.dataset.layout,'areas');
search.value='budget';search.oninput=()=>{};
const usageBtn=walk(nodes['sg-areas']).find(n=>n.tag==='button'&&n.textContent==='Usage and alerts');usageBtn.onclick();
assert.equal(opened,'usage');assert(text(nodes['sg-trail']).includes('Settings › Usage and limits › Usage and alerts'));
search.value='';walk(nodes['sg-trail']).find(n=>n.tag==='button').onclick();
assert.equal(search.value,'budget','Back brings your search back');
console.log('Settings by area: seven areas, each tab once, hidden pages left out, a trail and Back to areas');
