// node portal_tests/nav_settings_pilots_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.286.0: one Settings menu (static/js/settings-groups.js): on a narrow window a button says which page and part are open, opens the menu, and a
// choice closes it, but a page with parts keeps it open for the part. And moreMenu (static/js/views.js) with projectMenu (static/js/actions.js): the
// project header keeps its name, a copy, Archive and Delete in More, in that order, whichever script's button comes last.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk}=require('./stand_in_dom.js')();
const read=f=>fs.readFileSync(__dirname+'/../static/js/'+f,'utf8');
const on={};
const wrap=mk('div');wrap.addEventListener=(k,f)=>{on[k]=f};
const tab=(key,label,page)=>{const b=mk('button',label);b.dataset.tab=key;b.page=page;b.closest=s=>s==='[role=tab]'?b:s==='.settings-subnav'?(page?null:b):null;return b};
const env={el:mk,$:id=>nodes[id]&&(nodes[id].parentNode||nodes[id].top)?nodes[id]:null,settingsTabs:{wrap,current:'general',buttons:[tab('general','General',true),tab('security','Security',true)]},
  settingsSubBars:{security:{current:'open',buttons:[tab('open','Open to the outside'),tab('access','Access and API')]}},document:{activeElement:null,addEventListener(){},querySelector:s=>s==='.project-actions'?nodes.acts:null}};
vm.createContext(env);vm.runInContext(read('settings-groups.js'),env);
env.sgDraw();const b=nodes['settings-where'];
assert.equal(b.children[1].textContent,'General');assert.equal(b.getAttribute('aria-expanded'),'false');
b.onclick();assert(wrap.classList.contains('is-open'));assert.equal(b.getAttribute('aria-expanded'),'true');
env.settingsTabs.current='security';env.sgDraw();on.click({target:env.settingsTabs.buttons[1]});
assert.equal(b.children[1].textContent,'Security, Open to the outside');assert(wrap.classList.contains('is-open'),'its parts are shown, and one can still be chosen');
on.click({target:env.settingsSubBars.security.buttons[1]});assert(!wrap.classList.contains('is-open'),'a part is the choice');
b.onclick();on.click({target:env.settingsTabs.buttons[0]});assert(!wrap.classList.contains('is-open'),'so is a page without parts');
env.settingsSubBars.security.buttons[1].hidden=true;env.sgDraw();assert.equal(b.children[1].textContent,'Security','one part alone is not named');
console.log('One Settings menu: the button says where you are, opens the menu, and a choice closes it');
const acts=mk('div','','project-actions');acts.id='acts';acts.top=true;
for(const id of ['archive-project','delete-project']){const x=mk('button',id);x.id=id;acts.append(x)}
const cut=(f,a,z)=>{const s=read(f),i=s.indexOf(a),j=s.indexOf(z,i);assert(i>=0&&j>i,a);return s.slice(i,j)};
vm.runInContext(cut('views.js','function moreMenu','/* ---- Status pills ---- */')+cut('actions.js','function projectMenu','function renderProjectActions'),env);
env.projectMenu();const menu=nodes['project-more-button-menu'];
assert.deepEqual(menu.children.map(n=>n.id),['archive-project','delete-project']);assert(menu.hidden);
const copy=mk('button');copy.id='project-copy';acts.append(copy);const edit=mk('button');edit.id='project-edit';acts.append(edit);
env.projectMenu();assert.deepEqual(menu.children.map(n=>n.id),['project-edit','project-copy','archive-project','delete-project']);
nodes['project-more-button'].onclick();assert(!menu.hidden);assert.equal(nodes['project-more-button'].getAttribute('aria-expanded'),'true');
nodes['project-more-button'].onclick();assert(menu.hidden);
console.log('More in the project header: name, copy, Archive and Delete, in that order');
