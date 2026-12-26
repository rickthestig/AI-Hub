// node portal_tests/settings_intents_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.199.0 (UX-SETTINGS; static/js/settings-intents.js): plain requests find the right setting with where it leads and what it does,
// a hidden tab's entry stays out, and the suggestions sit first in Settings' results so Enter opens them.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const search=mk('input');search.id='settings-search';search.value='';let listener=null;search.addEventListener=(k,f)=>{listener=f};
const results=mk('div');results.id='settings-results';results.hidden=true;
const tabs={};for(const k of ['general','usage','infrastructure','tasks','security','approvals','updates','data']){const t=mk('button');t.id='settings-tabs-'+k;tabs[k]=t}
let opened=null,viewed=null;
const env={el:mk,$:id=>nodes[id],openHubSettings:(tab,panel)=>{opened=[tab,panel]},view:n=>{viewed=n},connections:()=>{viewed='connections'}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/word-match.js','utf8'),env);vm.runInContext(fs.readFileSync(__dirname+'/../static/js/settings-intents.js','utf8'),env);
const first=q=>{const r=env.siMatch(q,env.siShown);return r.length?r[0].say:''};
assert.equal(first('stop spending'),'Stop spending');
assert(env.siMatch('stop spending')[0].why.includes('never stop an agent'),'says how a budget differs from a limit');
assert.equal(first('keep it working when my laptop is off'),'Keep working overnight');
assert.equal(first('laptop off'),'Keep working overnight');
assert.equal(first('keep code private'),'Do not send code outside');
assert.equal(first('task stuck'),'Why is my task stuck?');
assert.equal(first('rollback'),'Undo an update');
assert.equal(first('migrate'),'Move my hub');
same(env.siMatch('zebra'),[]);
// Setup and routing is a panel of General, wherever it is named.
const spend=env.siMatch('routing limit',env.siShown)[0];same([spend.say,spend.tab,spend.panel],['Limit what the board may spend','general','settings-setup-discovery']);
for(const it of vm.runInContext('SI_INTENTS',env))assert(!/Infrastructure(?:,| ›) Setup and routing/.test(it.where+' '+it.why)&&(it.panel!=='settings-setup-discovery'||it.tab==='general'&&it.where==='General › Setup and routing'),it.say);
assert(/settingsPanel\('general','settings-setup-discovery'/.test(fs.readFileSync(__dirname+'/../static/js/setup-discovery.js','utf8')));
// Thinking has a panel of its own right after it (1.269.0).
for(const q of ['thinking','how hard agents think','plan lasts longer']){const it=env.siMatch(q,env.siShown)[0];same([it.say,it.tab,it.panel,it.where],['Choose how hard agents think','general','settings-thinking','General › Thinking'],q)}
assert(/settingsPanel\('general','settings-thinking','Thinking'/.test(fs.readFileSync(__dirname+'/../static/js/thinking.js','utf8')));
// A tab this person cannot see: its entry stays out.
tabs.usage.hidden=true;
assert.notEqual(first('budget'),'Stop spending');
// 1.208.0 (UX-21): in the page it shows locked, with who can change it, and opens nothing.
search.value='stop spending';listener();
const lockedBox=walk(results).find(n=>n.classList&&n.classList.contains('si-locked'));
assert(lockedBox&&text(lockedBox).includes('A hub owner changes this')&&!lockedBox.onclick);
results.replaceChildren();
tabs.usage.hidden=false;
// In the page: suggestions first, with where they lead; pressing one opens it.
search.value='stop spending';results.append(mk('button','Usage and alerts / Usage alerts'));listener();
assert(!results.hidden);
const box=results.children[0];
assert(box.classList.contains('si-suggested'),'suggestions come first');
assert(text(box).includes('Settings › Usage and alerts › Spending limits'));
walk(box).find(n=>n.classList&&n.classList.contains('si-item')).onclick();
same(opened,['usage','settings-slot-usage-cost-limits']);
search.value='task stuck';listener();walk(results).find(n=>n.classList&&n.classList.contains('si-item')).onclick();
assert.equal(viewed,'board');
console.log('Settings by intent: plain requests, hidden tabs left out, suggestions first and opening their place');
