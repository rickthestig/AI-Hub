// node portal_tests/shortcuts_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.220.0 (static/js/shortcuts.js, static/ui/command-palette.js, static/js/look.js): the shortcut sheet lists keys the way this
// computer names them and only for places this person can open; g then a key goes to a page, never while typing, with a pop-up open,
// after the short wait, or with single keys turned off; Ctrl or ⌘ and Enter sends the form once; the quick tools keep their order; Jump
// to loads alone in the Classic look, once, and never beside the Animated layer; it lists Home and the lines other scripts add.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');

const p=page({globals:{}});
p.window.shortcutsNoStart=true;
for(const id of ['home','projects','board','connections','skills','memories','status','settings']){const b=p.make('button');b.id=id+'-tab';p.body.append(b);b.onclick=()=>{p.env.went=id}}
p.env.openHubSettings=()=>{p.env.went='settings-page'};
p.load('js/shortcuts.js');
const run=p.run;

// 1. Keys are named for the computer in front of the person.
assert.equal(run("shortcutsMac({platform:'MacIntel'})"),true);assert.equal(run("shortcutsMac({platform:'Win32'})"),false);
assert.equal(run("shortcutsMac({userAgentData:{platform:'macOS'},platform:''})"),true);
const shown=(spec,mac)=>{p.env.spec=spec;p.env.mac=mac;return JSON.parse(run('JSON.stringify(shortcutsParse(spec,mac).map(c=>c.map(p=>p.map(k=>k.show))))'))};
assert.deepEqual(shown('Mod+K',false),[[['Ctrl','K']]]);assert.deepEqual(shown('Mod+K',true),[[['⌘','K']]]);
assert.deepEqual(shown('g p',false),[[['g'],['p']]]);assert.deepEqual(shown('g ,',false),[[['g'],[',']]]);
assert.deepEqual(shown('Alt+Left / Alt+Right',true),[[['⌥','←']],[['⌥','→']]]);
assert.deepEqual(shown('/',false),[[['/']]]);assert.deepEqual(shown('?',false),[[['?']]]);
assert.equal(run("shortcutsSay('Mod+Enter',true)"),'Command Enter');assert.equal(run("shortcutsSay('Mod+Enter',false)"),'Control Enter');
assert.equal(run("shortcutsSay('g p',false)"),'G, then P');assert.equal(run("shortcutsSay('Left / Right',false)"),'Left arrow, or Right arrow');
assert.equal(run("shortcutsSay('Esc Tab',false)"),'Escape, then Tab');

// 2. The list: go-to keys for every page; a page this person cannot open is left out; the Animated-only line shows only with the layer.
const groups=()=>JSON.parse(run('JSON.stringify(shortcutsGroups())'));
let g=groups();
const goto=g.find(x=>x[0].startsWith('Go to a page'))[1];
assert.deepEqual(goto.map(r=>r[0]),['g h','g p','g b','g c','g s','g m','g t','g ,']);
assert.deepEqual(goto.map(r=>r[1]),['Home','Projects','Board','Connect devices','Skills','Memories','Status','Settings']);
assert(g[0][1].some(r=>r[0]==='?')&&g[0][1].some(r=>r[0]==='Mod+K')&&g[0][1].some(r=>r[0]==='Mod+Enter')&&g[0][1].some(r=>r[0]==='Esc'));
assert(!g.some(x=>x[0].includes('Animated')),'no pinned-card line without the layer');
p.html.classList.add('ui-layer');assert(groups().some(x=>x[0].includes('Animated')&&x[1][0][0]==='Alt+Left / Alt+Right'));p.html.classList.remove('ui-layer');
p.document.getElementById('skills-tab').hidden=true;
assert(!groups().find(x=>x[0].startsWith('Go to a page'))[1].some(r=>r[1]==='Skills'),'a hidden page has no go-to key in the list');
// every line that names a file's handler still has that handler in the code
assert(read('js/projects.js').includes("e.key!=='/'"),'"/" is still handled in projects.js');
assert(read('js/file-editor.js').includes("e.key.toLowerCase()==='s'"),'Ctrl or ⌘ S is still handled in the file editor');
assert(read('js/file-explorer.js').includes("e.key==='Backspace'"),'Backspace still goes up a folder');
assert(read('ui/project-order.js').includes("e.key !== 'ArrowLeft'"),'Alt and the arrows still move a pinned card');
assert(read('js/detail.js').includes("e.key==='Home'")&&read('js/settings-page.js').includes("e.key==='End'"),'tab bars still take Home and End');

// 3. The key handler.
const key=(k,o={})=>{const e={key:k,target:o.target||p.body,ctrlKey:!!o.ctrl,metaKey:!!o.meta,altKey:!!o.alt,shiftKey:!!o.shift,repeat:!!o.repeat,defaultPrevented:false,isComposing:!!o.composing,
  preventDefault(){e.defaultPrevented=true},stopPropagation(){e.stopped=true}};p.env.e=e;p.env.at=o.at||1000;e.did=run('shortcutsKey(e,at)');return e};
p.env.went='';
assert.equal(key('g',{at:1000}).did,'wait');let e=key('b',{at:1900});assert.equal(e.did,'go');assert.equal(p.env.went,'board');assert.equal(e.defaultPrevented,true);
p.env.went='';assert.equal(key('b',{at:2000}).did,'','a letter alone does nothing');assert.equal(p.env.went,'');
key('g',{at:1000});assert.equal(key('p',{at:1000+1501}).did,'','after the short wait the second key is not taken');assert.equal(p.env.went,'');
key('g',{at:1000});assert.equal(key(',',{at:1200}).did,'go');assert.equal(p.env.went,'settings-page');
p.env.went='';key('g',{at:1000});assert.equal(key('s',{at:1100}).did,'','a hidden page is not opened');assert.equal(p.env.went,'');
key('g',{at:1000});assert.equal(key('H',{at:1100,shift:true}).did,'go');assert.equal(p.env.went,'home');
// never while typing in a field
const input=p.make('input'),area=p.make('textarea'),sel=p.make('select');
for(const t of [input,area,sel]){p.env.went='';assert.equal(key('g',{target:t}).did,'');assert.equal(key('p',{target:t,at:1100}).did,'');assert.equal(p.env.went,'');assert.equal(key('?',{target:t}).did,'')}
assert.equal(key('g',{target:{isContentEditable:true,tagName:'DIV'}}).did,'');
// a modifier is somebody else's shortcut
assert.equal(key('g',{ctrl:true}).did,'');assert.equal(key('?',{alt:true}).did,'');
// "?" opens the sheet; with a pop-up open nothing fires and nothing opens over it
e=key('?',{shift:true});assert.equal(e.did,'sheet');assert.equal(e.defaultPrevented,true);
const sheet=p.document.getElementById('shortcuts-dialog');assert(sheet&&sheet.open,'the sheet is open');
assert.equal(sheet.getAttribute('aria-labelledby'),'shortcuts-title');assert.equal(p.document.getElementById('shortcuts-title').textContent,'Keyboard shortcuts');
const cells=p.walk(sheet).filter(n=>n.tag==='kbd').map(n=>n.textContent);
assert(cells.includes('Ctrl')&&cells.includes('?')&&cells.includes('g')&&!cells.includes('⌘'),'the keys of this computer');
assert(p.walk(sheet).some(n=>n.className==='sr-only'&&n.textContent==='Control K'),'the keys are also spelled out for a screen reader');
assert(p.walk(sheet).some(n=>n.tag==='th'&&n.textContent==='What it does'),'a table with its headings');
const fakeQS=p.document.querySelector;p.document.querySelector=s=>s.startsWith('dialog[open]')?(sheet.open?sheet:null):fakeQS(s);
p.env.went='';key('g',{at:1000});assert.equal(key('b',{at:1100}).did,'');assert.equal(p.env.went,'','no go-to key under a pop-up');
assert.equal(run('shortcutsOpen()'),false,'never over another pop-up');
sheet.close();
// single keys can be turned off: "?", g and "/" all stay quiet, Ctrl or ⌘ and Enter still sends
run('shortcutsSingleSet(false)');assert.equal(p.local.getItem('aihub-single-keys'),'off');
assert.equal(key('?').did,'');key('g',{at:1000});assert.equal(key('b',{at:1100}).did,'');
e={key:'/',target:p.body,stopPropagation(){e.stopped=true}};p.env.e=e;assert.equal(run('shortcutsQuiet(e)'),true);assert.equal(e.stopped,true);
assert(!groups().some(x=>x[0].startsWith('Go to a page'))&&!groups()[0][1].some(r=>r[0]==='?'),'the list leaves out what is turned off');
run('shortcutsSingleSet(true)');assert.equal(p.local.getItem('aihub-single-keys'),null);
e={key:'/',target:p.body,stopPropagation(){e.stopped=true}};p.env.e=e;assert.equal(run('shortcutsQuiet(e)'),false);assert.equal(e.stopped,undefined);
e={key:'/',target:input,stopPropagation(){e.stopped=true}};p.env.e=e;run('shortcutsSingleSet(false)');assert.equal(run('shortcutsQuiet(e)'),false,'typing a slash is never touched');run('shortcutsSingleSet(true)');

// 4. Ctrl or ⌘ and Enter sends the form the box is in, once.
const form=p.make('form'),go=p.make('button'),box=p.make('textarea');form.append(box,go);box.form=form;
let sent=0;form.querySelector=()=>go;form.requestSubmit=b=>{sent++;assert.equal(b,go)};
e=key('Enter',{ctrl:true,target:box});assert.equal(e.did,'send');assert.equal(sent,1);assert.equal(e.defaultPrevented,true);
assert.equal(key('Enter',{meta:true,target:box}).did,'send');assert.equal(sent,2);
go.setAttribute('aria-busy','true');assert.equal(key('Enter',{ctrl:true,target:box}).did,'send');assert.equal(sent,2,'not sent twice while the first is on its way');
go.removeAttribute('aria-busy');go.disabled=true;key('Enter',{ctrl:true,target:box});assert.equal(sent,2);go.disabled=false;
assert.equal(key('Enter',{target:box}).did,'','Enter alone is a new line');assert.equal(key('Enter',{ctrl:true,shift:true,target:box}).did,'');
assert.equal(key('Enter',{ctrl:true,target:input}).did,'','only multi-line boxes');
box.readOnly=true;assert.equal(key('Enter',{ctrl:true,target:box}).did,'');box.readOnly=false;
// the handoff note is not in a form: it presses Send
const note=p.make('textarea'),send=p.make('button');note.id='handoff-note';send.id='handoff-send';p.body.append(note,send);let pressed=0;send.onclick=()=>pressed++;
assert.equal(key('Enter',{ctrl:true,target:note}).did,'send');assert.equal(pressed,1);
send.disabled=true;key('Enter',{ctrl:true,target:note});assert.equal(pressed,1);
const lone=p.make('textarea');assert.equal(key('Enter',{ctrl:true,target:lone}).did,'','a box that sends nothing is left alone');
for(const f of ['js/projects.js','js/board.js','js/memories.js'])assert(read(f).includes('.onsubmit='),f+' still sends through its form');

// 5. The quick tools: made once, first in the page, in their order; phone-only ones are marked.
const a=run("hubToolButton({id:'t-b',label:'B',order:30,paths:['M0 0']})"),b=run("hubToolButton({id:'t-a',label:'A',order:10,phone:true,paths:[]})"),c=run("hubToolButton({id:'t-c',label:'C',paths:['M1 1','M2 2']})");
const tools=p.document.getElementById('hub-tools');
assert.equal(p.main.children[0],tools);assert.deepEqual(tools.children.map(x=>x.id),['t-a','t-b','t-c']);
assert.equal(run("hubToolButton({id:'t-b',label:'again'})"),a,'asked for twice, made once');assert.equal(tools.children.length,3);
assert(b.classList.contains('hub-tool-phone')&&!a.classList.contains('hub-tool-phone'));
assert.equal(a.getAttribute('aria-label'),'B');assert.equal(a.type,'button');assert.equal(c.children[0].children.length,2);
assert(p.body.classList.contains('has-hub-tools'));

// 6. Jump to in the Classic look: one script, never beside the layer.
const added=()=>p.body.children.filter(n=>n.tag==='script');
p.html.classList.add('ui-layer');assert.equal(run('shortcutsJumpClassic()'),false);assert.equal(added().length,0);p.html.classList.remove('ui-layer');
assert.equal(run('shortcutsJumpClassic()'),true);assert.equal(added().length,1);assert.equal(added()[0].src,'static/ui/command-palette.js');
assert(p.html.classList.contains('jump-classic'));
assert.equal(run('shortcutsJumpClassic()'),false);assert.equal(added().length,1,'asked twice, loaded once');
// with versioned assets the address carries the version
const p2=page();p2.window.shortcutsNoStart=true;p2.window.__AIHUB_ASSET_V='abc123';p2.load('js/shortcuts.js');p2.run('shortcutsJumpClassic()');
assert.equal(p2.body.children.find(n=>n.tag==='script').src,'static/ui/command-palette.js?v=abc123');
// look.js asks for it wherever it does not add the layers; the classic page, which has no look.js, asks at start
const look=read('js/look.js');
assert.equal((look.match(/jump\(\)/g)||[]).length,3,'look.js: the Classic look, a narrower admin, and a hub that cannot say');
assert(look.includes("if(look==='animated')addLayers();else jump();"));
assert(read('js/shortcuts.js').includes("if(!document.getElementById('look-toggle'))shortcutsJumpClassic()"));
assert(look.includes("'command-palette'"),'the Animated look still loads Jump to with its layer');

// 7. The page as it starts: the phone's two buttons, the Settings menu entry above the line, Jump to's extra lines.
const p3=page();
for(const id of ['settings-toggle','settings-menu','settings-sep','theme-toggle','look-toggle','board-tab'])p3.make(id==='settings-menu'?'div':'button').id=id;
const m3=p3.nodes['settings-menu'],sep=p3.nodes['settings-sep'],tog=p3.nodes['settings-toggle'],theme=p3.nodes['theme-toggle'];
m3.append(sep);p3.body.append(tog,m3,theme,p3.nodes['look-toggle'],p3.nodes['board-tab']);
theme.textContent='Theme · Auto';theme.onclick=()=>{theme.textContent='Theme · Dark'};
p3.env.homeContinueProject=async()=>{p3.env.newTask=true};
p3.load('js/shortcuts.js');
assert.deepEqual(p3.document.getElementById('hub-tools').children.map(x=>x.id),['hub-tool-jump','hub-tool-theme']);
assert(p3.nodes['hub-tool-jump'].classList.contains('hub-tool-phone')&&p3.nodes['hub-tool-theme'].classList.contains('hub-tool-phone'));
assert.deepEqual(m3.children.map(x=>x.id),['shortcuts-open','settings-sep']);
m3.append(p3.nodes['shortcuts-open']);m3.append(sep);m3.prepend(p3.nodes['shortcuts-open']);tog.click();assert.deepEqual(m3.children.map(x=>x.id),['shortcuts-open','settings-sep']);
assert.equal(p3.body.children.filter(n=>n.tag==='script').length,0,'with a Look switch on the page, look.js decides');
p3.nodes['hub-tool-theme'].click();
assert.deepEqual(p3.env.notices.pop().slice(0,2),['Theme: Dark.',false]);assert.equal(p3.nodes['hub-tool-theme'].getAttribute('aria-label'),'Colour theme: Dark. Activate to change.');
p3.nodes['hub-tool-jump'].click();assert.equal(p3.env.notices.pop()[0],'Jump to is still loading. Try again in a moment.');
const extras=p3.window.jumpToExtras[0]();assert.deepEqual([...extras.map(x=>x.label)],['New task','Keyboard shortcuts']);
p3.env.portalMay=()=>false;assert.deepEqual([...p3.window.jumpToExtras[0]().map(x=>x.label)],['Keyboard shortcuts']);
// the classic page: no Look switch, so it loads Jump to itself
const p4=page();p4.load('js/shortcuts.js');assert.equal(p4.body.children.filter(n=>n.tag==='script').length,1);

// 8. Jump to runs without the layer's helpers, starts once, lists Home first and the lines other scripts add.
const p5=page();
for(const id of ['home','projects','board']){const t=p5.make('button');t.id=id+'-tab';p5.body.append(t);t.onclick=()=>{p5.env.went=id}}
const side=p5.make('div');side.className='aside-bottom';p5.body.append(side);
p5.window.jumpToExtras=[()=>[{label:'Keyboard shortcuts',hint:'Help',run:()=>{p5.env.went='sheet'}},{label:'no run'}],()=>{throw Error('broken')}];
p5.window.api=async()=>[];p5.env.projects=[{id:'p1',name:'Garden notes',revision:3}];
p5.env.navigator=p5.window.navigator;p5.window.portalMay=()=>true;
p5.document.querySelector=s=>s==='.aside-bottom'?side:null;
p5.load('js/word-match.js');p5.load('ui/command-palette.js');
const U=p5.window.AIHubUI;assert.equal(typeof U.startCommandPalette,'function');
U.startCommandPalette();U.startCommandPalette();
assert.equal(side.children.filter(n=>n.id==='cmdk-open').length,1,'one button, however often it is started');
assert.equal(side.children[0].getAttribute('aria-keyshortcuts'),'Control+K');
const pal=()=>p5.document.getElementById('cmdk');
U.openCommandPalette();assert(pal().open);
const labels=p5.walk(pal()).filter(n=>n.className==='cmdk-label').map(n=>n.textContent);
assert.equal(labels[0],'Home');assert(labels.includes('Keyboard shortcuts')&&labels.includes('Garden notes')&&!labels.includes('no run'));
const opt=p5.walk(pal()).find(n=>n.className==='cmdk-item'&&n.children[0].textContent==='Keyboard shortcuts');opt.onclick();
assert.equal(p5.env.went,'sheet');assert.equal(pal().open,false);
// Hub 1.227.0, in the Classic look and on a phone too (this same file): a setting another script adds is found by its words and comes
// before a skill with the same letters; choosing it runs its own way of opening (portal_tests/jump_settings_test.js has the rest).
p5.window.jumpToExtras.push(()=>[{label:'Infrastructure settings',hint:'Settings',words:'Infrastructure',at:'infrastructure',run:()=>{p5.env.went='infrastructure'}},
  {label:'Dates, times and money',hint:'Settings, General',words:'Dates, times and money dates times clock time zone currency',at:'general/settings-display',run:()=>{p5.env.went='general/settings-display'}}]);
const skillsTab=p5.make('button');skillsTab.id='skills-tab';p5.body.append(skillsTab);p5.env.skillList=[{name:'infographics'},{name:'infra-notes'},{name:'genomic-coordinates'}];
const ask=q=>{U.openCommandPalette();const box=p5.walk(pal()).find(n=>n.className==='cmdk-input');box.value=q;box.oninput();return p5.walk(pal()).filter(n=>n.className==='cmdk-item')};
let lines=ask('infra');
assert.equal(lines[0].children[0].textContent,'Infrastructure settings');assert.equal(lines[0].children[1].textContent,'Settings');assert.equal(lines[0].getAttribute('aria-selected'),'true');
assert(lines.findIndex(n=>n.children[0].textContent==='infra-notes')>0,'the skill is listed after the setting');
lines=ask('time zone');assert.equal(lines[0].children[0].textContent,'Dates, times and money');assert.equal(lines[0].children[1].textContent,'Settings, General');
lines[0].onclick();assert.equal(p5.env.went,'general/settings-display');assert.equal(pal().open,false);
assert(read('js/settings-page.js').includes('window.jumpToExtras.push(settingsJump)'),'Settings adds its tabs and panels to Jump to in both looks');
// both stylesheets style it: the layer's own, and the page's for the Classic look
assert(read('style.css').includes('html.jump-classic dialog.cmdk{')&&read('ui/extras.css').includes('dialog.cmdk{'));
assert(read('index.html').includes('<script src="static/js/polish.js" defer></script><script src="static/js/shortcuts.js" defer></script>'));
console.log('Shortcuts: the sheet, go-to keys, send with Ctrl or ⌘ and Enter, the quick tools and Jump to in both looks behave');
