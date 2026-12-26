// node portal_tests/plugin_settings_test.js (hub_tests/plugin_host_cases.py runs it)
// Hub 1.310.0: Settings, Plugins for a plugin with screens (static/js/plugins.js, plugin-app.js): what Check says, the yes with where it may work, its files, a file by hand, an update
// from a file, a copy of what it kept, and what Remove says.
const assert=require('node:assert/strict'),{make,hub,wait,read}=require('./plugin_page.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const APP=()=>({screens:[{key:'main',title:'Library',where:'project'},{key:'all',title:'Everything',where:'hub'}],opens:[],files:{read:['*.pdf'],write:['library/']},data:[{name:'papers',agents:'read'},{name:'notes',agents:'write'},{name:'layout',agents:'none'}],board:true,previews:false,
  sites:[{host:'api.crossref.org',why:'Look up a paper by its DOI',optional:true},{host:'need.example',why:'It lives there',optional:false}],parts:[{key:'pdfjs',name:'PDF.js 6',license:'Apache-2.0',host:'registry.npmjs.org',ready:false,bytes:0}],ready:false,bytes_kept:0,items_kept:0});
const NEEDS=['screens','files_read[*.pdf]','site[need.example]','parts[registry.npmjs.org]'],WORDS=Object.fromEntries(NEEDS.map(k=>[k,'Words of '+k]));
function plugin(o={}){return {id:'lib',name:'Library',version:'1.0.0',description:'Papers',origin:'upload',removable:true,state:'off',active:false,widgets:[],agents:[],jobs:[],needs:NEEDS,approved:[],missing:NEEDS,perm_text:WORDS,settings:{projects:[],widgets_for:'everyone',app_projects:[],app_for:'everyone',sites:[],data_mb:50},app:APP(),log:[],...o}}
async function open(p0,o={}){
  const h=hub(),p=make(h,{files:[]});let row=p0;h.sent=[];
  h.ops={plugins_list:()=>({hub:{on:true,upload:true,github:true,updates:'ask',check_hours:24},may:{manage:true,turn_off:true},mode:o.mode||'single',perms:{screens:'Show screens'},choices:{projects:[{id:'P',name:'Thesis'},{id:'Q',name:'Other'}],groups:[{id:'g1',name:'Lab'}],computers:[]},plugins:[row]}),
    plugin_settings_set:a=>{h.sent.push(['set',a]);row={...row,settings:{...row.settings,...a}};return {}},plugin_turn_on:a=>{h.sent.push(['on',a]);row={...row,state:'on',active:true,approved:a.approve,missing:[]};return {}},
    plugin_parts_get:a=>{h.sent.push(['parts',a]);if(o.offline)throw Error('registry.npmjs.org cannot be reached.');row={...row,app:{...row.app,ready:true,parts:row.app.parts.map(x=>({...x,ready:true,bytes:9}))}};return {}},plugin_part_put:a=>{h.sent.push(['part',a]);return {}},
    plugin_update_put:a=>{h.sent.push(['update',a]);return {}},plugin_data_export:()=>({name:'lib-data.json',json:{papers:[1]}}),plugin_remove:a=>{h.sent.push(['remove',a]);return {}},plugin_check:()=>({...plugin(),planted:[],too_old:'',installed:null})};
  for(const id of ['plugins-hub','plugins-hub-body','plugins-add','plugins-add-body','plugins-list','plugins-list-body']){const n=p.el('div');n.id=id;p.doc.body.append(n)}
  p.run(`var Option=function(t,v){const o=el('option',t);o.value=v;return o};function settingsField(t,n){const l=el('label',t);l.append(n);return l}function settingsPanel(){return el('div')}`);
  for(const f of ['js/plugin-host.js','js/plugins.js','js/plugin-app.js'])p.run(read(f));await p.run('pluginsLoad()');
  p.list=()=>p.$('plugins-list-body');p.acts=()=>p.list().querySelector('.row-actions').children.map(b=>b.textContent);p.go=async t=>{await p.button(p.list(),t).click();await wait()};p.tick=(box,...v)=>{for(const i of p.$(box).querySelectorAll('input'))if(v.includes(i.value))i.checked=!i.checked};p.on=box=>p.$(box).querySelectorAll('input').filter(i=>i.checked).map(i=>i.value);
  p.extra=()=>p.$('plugins-extra-lib').textContent;return p;
}
(async()=>{
// one person: every permission in its own words, every project ticked, the optional site not; the files are fetched right after
let p=await open(plugin());same(p.acts(),['Turn on','Settings','Remove'],'a calm row');await p.go('Turn on');for(const k of NEEDS)assert(p.extra().includes('Words of '+k),k);
same([p.on('plugins-app-projects-lib'),p.$('plugins-app-for-lib'),p.$('plugins-app-site-lib-api.crossref.org').checked],[['all'],null,false]);assert.match(p.extra(),/the screen can send what it can read here to api\.crossref\.org/);
const go=()=>p.button(p.$('plugins-extra-lib'),'Turn on').click();await go();await wait();same(p.h.sent,[],'not without every tick');p.tick('plugins-approve-lib',...NEEDS);await go();await wait();
same(p.h.sent,[['set',{id:'lib',app_projects:'all',sites:[]}],['on',{id:'lib',approve:NEEDS}],['parts',{id:'lib'}]],'where it works is set before it is on');same(p.acts(),['Open Everything'].map(()=>'Open').concat(['Turn off','Settings','Remove']));same(p.list().querySelector('a').href,'static/plugin.html#lib/all');assert.match(p.list().textContent,/2 screens · in every project/);
// a team: nothing picked beforehand, and who may open it
p=await open(plugin(),{mode:'multi'});await p.go('Turn on');same([p.on('plugins-app-projects-lib'),p.on('plugins-app-for-lib')],[[],['everyone']]);p.tick('plugins-approve-lib',...NEEDS);p.tick('plugins-app-projects-lib','P');p.tick('plugins-app-for-lib','everyone','g1');p.$('plugins-app-site-lib-api.crossref.org').click();await go();await wait();
same(p.h.sent[0],['set',{id:'lib',app_projects:['P'],app_for:['g1'],sites:['api.crossref.org']}]);assert.match(p.list().textContent,/in 1 project/);
// no internet: it is on, says what waits, and the file can be added by hand
p=await open(plugin(),{offline:true});await p.go('Turn on');p.tick('plugins-approve-lib',...NEEDS);await go();await wait();assert.match(p.said.at(-1),/^! registry\.npmjs\.org cannot be reached\. Library is on, but its screens wait/);assert(p.acts().includes('Get its files'));assert(!p.acts().includes('Open'));assert.match(p.list().textContent,/Needs its files/);
await p.go('Settings');assert.match(p.extra(),/PDF\.js 6 MissingLicense: Apache-2\.0 · from registry\.npmjs\.org/);p.$('plugins-part-lib-pdfjs').files=[new File([new Uint8Array([1,2,3])],'x.tgz')];await p.go('Add this file');same(p.h.sent.at(-1),['part',{id:'lib',key:'pdfjs',data_b64:'AQID'}]);
// what it keeps: the limit, a copy, and what Remove says
const kept=plugin({state:'on',active:true,approved:NEEDS,missing:[],app:{...APP(),ready:true,parts:[],bytes_kept:2048,items_kept:3}});p=await open(kept);await p.go('Settings');p.$('plugins-app-mb-lib').value='900';await p.go('Save settings');same(p.h.sent.at(-1),['set',{id:'lib',app_projects:[],sites:[],data_mb:500}]);
let saved='';p.env.document.body.append=x=>{saved=x.download;x.click=()=>{};x.remove=()=>{}};await p.go('Settings');await p.go('Download what it kept');same(saved,'lib-data.json');
p.$('plugins-update-file-lib').files=[new File(['{"id":"lib"}'],'plugin.json')];await p.go('Check this version');same(p.h.sent.at(-1),['update',{id:'lib',manifest:'{"id":"lib"}'}]);assert.match(p.said.at(-1),/Nothing has changed yet/);
p.answers.push(false);await p.go('Remove');assert.match(p.asked.at(-1).text,/deleted for good: 3 items, 2048 B\. Download it first.*Files it saved in projects stay/);p.answers.push(false);await p.go('Turn off');assert.match(p.asked.at(-1).text,/Its screens close at once/);
// an update that wants more says each new thing in its own words
p=await open({...kept,pending:{version:'1.1.0',new_perms:['site[b.example]'],perm_text:{'site[b.example]':'Talk to b.example'}}});await p.go('Update to 1.1.0');assert.match(p.extra(),/Talk to b\.example/);
// Check, before anything is installed
p.$('plugins-file').files=[new File(['{}'],'plugin.json')];await p.button(p.$('plugins-add-body'),'Check').click();await wait();const t=p.$('plugins-preview').textContent;
for(const x of ['Library (on a project\'s page) and Everything (a page of its own)','cannot see your sign-in','Reads these project files: *.pdf; saves these: library/','Agents may read papers.','Agents may read and change notes.','press Send','May talk to api.crossref.org','Talks to need.example','PDF.js 6 (Apache-2.0, from registry.npmjs.org)'])assert(t.includes(x),x+' in '+t);
// a plugin of before, with none of it, looks as it did
p=await open(plugin({app:undefined,needs:['widgets'],missing:['widgets'],perm_text:{},widgets:[{title:'x'}]}));await p.go('Turn on');same(p.$('plugins-app-projects-lib'),null);p.tick('plugins-approve-lib','widgets');await go();await wait();same(p.h.sent,[['on',{id:'lib',approve:['widgets']}]]);
console.log('plugin screens, their settings: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
