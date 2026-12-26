// node portal_tests/who_wrote_test.js (hub_tests/file_lines_cases.py runs it)
// Hub 1.293.0 on a stand-in page: static/js/who-wrote.js (the lines cut from coloured text, the margin, the card, the keys, late and refused answers),
// file-notes.js (picking lines, notes kept in the browser, the task they become) and md-ticks.js (a box in Markdown: its line in the text, several
// presses as one save, a refused and a lost answer, Undo).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const IDS={box:'div','file-explorer-x':'div'};for(const m of fs.readFileSync(path.join(__dirname,'../static/js/files.js'),'utf8').matchAll(/\$\('([\w-]+)'\)/g))if(!/-history$/.test(m[1]))IDS[m[1]]='div';
/* What the stand-in lacks: a text as child nodes, text of an element with children, copies of an element. */
function real(n){
  let own=n.textContent;
  Object.defineProperty(n,'textContent',{configurable:true,get(){return n.children.length?n.children.map(c=>c.textContent).join(''):own},set(v){for(const c of n.children)c.parentNode=null;n.children=[];own=String(v)}});
  Object.defineProperty(n,'childNodes',{get(){return n.children.length?n.children.map(c=>c.tag==='#text'?{nodeType:3,nodeValue:c.textContent}:c):own?[{nodeType:3,nodeValue:own}]:[]}});
  return n;
}
function page(files,pre=''){
  const p=env([],{ids:{...IDS,'file-dialog':'dialog'},now:Date.now(),pre:"var window=globalThis;var portalMay=()=>true;"});
  const make=p.document.createElement;p.document.createElement=t=>{const n=real(make(t));n.cloneNode=()=>{const c=p.document.createElement(n.tag);c.className=n.className;return c};return n};
  Object.assign(p.env,{btoa:t=>t,TextEncoder,Intl,Uint8Array,NodeFilter:{SHOW_TEXT:4},requestAnimationFrame:f=>f(),__AIHUB_BUNDLED:1,crypto:{getRandomValues:a=>{for(let i=0;i<a.length;i++)a[i]=Math.floor(Math.random()*256);return a}},syntaxFor:()=>'',UNDO_MS:10000});
  p.document.createTreeWalker=()=>({nextNode:()=>null});p.document.createDocumentFragment=()=>p.document.createElement('div');
  for(const id of ['file-pane-body','file-dialog-body'])real(p.nodes[id]).offsetParent||0;
  p.nodes['file-dialog'].append(p.nodes['file-dialog-body'],p.nodes['download-file']);
  p.run("var added=[];function boardAdd(x){added.push(x)}var boardSettingsState={};var opened=[];function showPane(){}async function openProject(...a){opened.push(a)}async function boardOpen(id){opened.push(id)}function diffLines(t){return t.split('\\n').map(x=>({cls:'c',o:'',n:'',text:x}))}function diffRow(c,o,n,t){return el('span',t)}"+pre);
  for(const f of ['js/markdown.js','js/files.js','js/guided-review.js',...files])p.load(f);
  p.nodes['file-pane-download'].hidden=false;return p;
}
const FILE={project_id:'p',revision:5,path:'a.py',hash:'h',size:20,parts:false};
const GOT={lines:4,before:null,complete:true,runs:[[1,1,5],[2,2,1],[4,1,3]],revisions:{5:{at:Date.now()/1000-7200,by:'web',agent:'',model:'',summary:'Louder',prompt:'',name:'Final',before:4,pruned:false},
  1:{at:Date.now()/1000-86400*9,by:'laptop',agent:'claude',model:'m-1',summary:'<b>Start</b>',prompt:'Write it',prompt_cut:true,added:true,pruned:false,task:{id:'t1',title:'Start it'}},3:{at:Date.now()/1000-86400*400,by:'',agent:'',model:'gpt',summary:'',prompt:'',pruned:true,between:[2]}}};
if(require.main===module)(async()=>{
  const TEXT='one\ntwo\n\nfour';
  const p=page(['js/who-wrote.js','js/file-notes.js']),box=p.nodes['file-pane-body'],who=()=>p.nodes['file-pane-who'];
  // Lines out of coloured text: a string over two lines keeps its colour in both, and the text is the same.
  p.env.f_=p;const lines=p.run(`(()=>{const pre=el('pre'),s=el('span',undefined,'syn-string'),m=el('mark','c','hl');s.append('b\\n',m,'\\n\\nd');pre.append('a ',s,' e\\n');window.split_=wwSplit(pre,()=>el('span',undefined,'ww-line'));return split_})()`);
  same(lines.map(l=>l.textContent),['a b\n','c\n','\n','d e\n']);assert.equal(lines[1].children[0].className,'syn-string');assert.equal(lines[1].children[0].children[0].tag,'mark');
  assert(who().hidden,'no text, no button');
  let blame=()=>GOT;p.env.answer_=(op,a)=>op==='read_file'?{text:TEXT,size:14}:op==='file_lines'?blame(a):op==='diff_revisions'?{file:{diff:'+one'}}:undefined;p.run('auto=(op,a)=>answer_(op,a)');
  const show=async()=>{p.env.file_={...FILE};p.run("renderPreview($('file-pane-body'),file_)");await settle();p.run("wwSync($('file-pane-body'))")};
  const press=async b=>{assert(b,'a button to press');p.fire(b,'click');await settle()};
  await show();assert.equal(who().hidden,false);await press(who());p.run("wwSync($('file-pane-body'))");assert.equal(who().getAttribute('aria-pressed'),'true');
  const all=()=>box.querySelectorAll('.ww-line'),card=()=>box.querySelector('.ww-card');
  same(all().map(l=>l.textContent),['one\n','two\n','\n','four']);same(box.querySelectorAll('.ww-name').map(n=>n.textContent),['Portal','Claude','gpt']);same(box.querySelectorAll('.ww-age').map(n=>n.textContent),['2 h','9 d','13 mo']);
  same(box.querySelectorAll('.ww-run').map(r=>r.dataset.kind),['0','1','2']);assert.match(box.querySelectorAll('.ww-mark')[1].getAttribute('aria-label'),/^Lines 2 to 3: Claude, 9 d ago/);
  // A press, by mouse and by key.
  p.env.getSelection=()=>({isCollapsed:true});const code=box.querySelector('.ww-code'),key=(k,t,o={})=>{const target=t;return p.fire(code,'keydown',{key:k,target,...o})};
  p.fire(code,'click',{target:all()[2]});await settle();let t=p.flat(card());assert.match(t,/Lines 2 to 3/);assert.match(t,/What was asked \| Write it…/);assert.match(t,/<b>Start<\/b>/);assert.match(t,/Saved by laptop · agent Claude · m-1/);assert.match(t,/The file was made in this revision/);assert(!p.button(card(),'See the change'));
  assert.equal(all()[2].nextSibling,card(),'right under the line');await press(p.button(card(),'Open the task'));same(p.run('opened'),['t1']);
  key('Escape',all()[2]);assert(!card());
  key('ArrowUp',all()[2]);assert.equal(p.document.activeElement,all()[1]);key('Home',all()[1]);key('Enter',all()[0]);assert.match(p.flat(card()),/Louder/);assert.match(p.flat(card()),/Final/);
  const see=p.button(card(),'See the change');await press(see);assert.equal(see.textContent,'Hide the change');same(p.run("calls.filter(c=>c[0]==='diff_revisions')[0][1]"),{project_id:'p',a:4,b:5,path:'a.py'});await press(see);await press(see);assert.equal(p.run("calls.filter(c=>c[0]==='diff_revisions').length"),1);
  p.fire(code,'click',{target:all()[3]});t=p.flat(card());assert.match(t,/neither what was asked/);assert.match(t,/revision 2: that version/);assert(!p.button(card(),'Open revision'));
  p.fire(code,'click',{target:all()[3]});assert(!card(),'the same line again closes it');
  await press(who());assert(!box.querySelector('.ww'));assert.equal(box.querySelector('.preview-text').textContent,TEXT);
  // Refused, lost, and an answer that comes after something else was opened.
  blame=()=>{throw Error('This is not a text file')};await press(who());assert.match(p.flat(box),/not a text file/);assert(!p.button(box,'Try again'));await press(p.button(box,'Back to the file'));
  blame=()=>{const e=Error('Could not reach the hub.');e.unreachable=true;throw e};await press(who());blame=()=>GOT;await press(p.button(box,'Try again'));assert.equal(all().length,4);
  await press(who());blame=()=>undefined;p.fire(who(),'click');await settle();await show();p.run('held.file_lines[0].y('+JSON.stringify(GOT)+')');await settle();assert(!box.querySelector('.ww'),'the late answer draws nothing');
  blame=()=>({...GOT,lines:9});await press(who());assert.match(p.flat(box),/changed meanwhile/);blame=()=>GOT;await show();
  // Ask for a change: the first line, then the last; the note is kept here, and three become one task.
  await press(who());await press(p.button(box,'Ask for a change'));const part=()=>box.querySelector('.ww-lines'),click=n=>p.fire(part(),'click',{target:all()[n]});
  click(1);assert(box.querySelector('.gv-edit'));click(3);assert.match(p.flat(box),/Note on lines 2 to 4/);same(all().map(l=>l.classList.contains('gv-picked')),[false,true,true,true]);
  const write=async words=>{const f=box.querySelector('.gv-edit'),ta=f.querySelector('textarea');ta.value=words;ta.oninput();await f.onsubmit({preventDefault(){}});await settle()};
  await write('To be deleted');assert(all()[2].classList.contains('ww-noted'));await press(p.nodes['file-pane-who-notes']);{   // hub 1.307.0: deleted in the list, gone from the lines
    const list=p.nodes['file-notes-dialog'],del=p.button(list,'Delete');p.env.draw_=0;p.run("var notice0=notice");await press(del);
    assert(!all().some(l=>l.classList.contains('ww-noted')));assert.match(p.flat(box),/No note waits/);assert.doesNotMatch(p.flat(box),/1 note waits/);p.run("$('file-notes-dialog').close()");click(1);click(3)}
  await write('Say it in words\nplease');assert(!box.querySelector('.gv-edit'));assert(all()[2].classList.contains('ww-noted'));const chip=p.nodes['file-pane-who-notes'];assert.equal(chip.textContent,'1 note');assert.equal(chip.hidden,false);
  p.fire(part(),'keydown',{key:'ArrowDown',target:all()[0],shiftKey:true});same(all().map(l=>l.classList.contains('gv-picked')),[true,true,false,false]);p.fire(part(),'keydown',{key:'Enter',target:all()[1]});assert.match(p.flat(box),/Note on lines 1 to 2/);await write('Second');
  assert.equal(p.run('fnAll().length'),2);assert.equal(p.run("calls.some(c=>/review_note|board/.test(c[0]))"),false,'nothing went out');
  await press(chip);const d=p.nodes['file-notes-dialog'];assert(d.open);await press(p.button(d,'Make a task of these 2'));const g=p.run('added[0].given');assert.equal(g.title,'2 changes in a.py');assert.equal(g.project,'p');
  assert.match(g.detail,/1\. a\.py, lines 1 to 2 \(revision 5\)\n> one\n> two\nSecond\n\n2\. a\.py, lines 2 to 4 \(revision 5\)\n> two\n> \n> four\nSay it in words\nplease$/);assert.equal(p.run('fnAll().length'),2,'kept until Add');
  p.env.answer_=op=>({id:'x'});await g.send({title:g.title});g.done({needs_yes:false});assert.equal(p.run('fnAll().length'),0);assert(chip.hidden);
  p.run("portalWhoData={user:'u1'};fnSave([{project:'p',path:'a.py',line:1,lines:1,quote:[],note:'mine',who:'u1'}]);portalWhoData={user:'u2'}");assert.equal(p.run('fnAll().length'),0,'another account in this browser');p.run("fnSave([{project:'p',path:'a.py',line:1,lines:1,quote:[],note:'theirs',who:'u2'}]);portalWhoData={user:'u1'}");same(p.run('fnAll().map(n=>n.note)'),['mine']);
  const many=Array.from({length:60},(_,i)=>({path:'f'+i%7+'.py',line:i+1,lines:9,revision:3,quote:Array(7).fill('x'.repeat(170)),note:'n'.repeat(300)})),big=(p.env.many_=many,p.run('fnTask(many_)'));
  assert(big.detail.length<=7600&&big.sent.length>10&&big.sent.length<60);assert.equal(big.title,`${big.sent.length} changes in ${new Set(big.sent.map(n=>n.path)).size} files`);

  /* ---- Boxes in Markdown ---- */
  const q=page(['js/who-wrote.js','js/md-ticks.js']),toggle=(t,k,on)=>{q.env.a_=[t,k,on];return q.run('mtToggle(...a_)')},names=t=>{q.env.a_=[t];return q.run('mtTasks(mdParse(a_[0])).map(x=>[x.on,x.name])')};
  const DOC='# List\r\n\r\n```\r\n- [ ] not a box\r\n```\r\n- [ ] Buy milk\r\n- [x] Buy milk\r\n  1. [ ] **Oat** one\r\n> - [ ] quoted\r\n\r\n- - [X] twice in\r\n';
  same(names(DOC),[[false,'Buy milk'],[true,'Buy milk'],[false,'Oat one'],[false,'quoted'],[true,'twice in']]);
  assert.equal(toggle(DOC,0,true),DOC.replace('- [ ] Buy milk','- [x] Buy milk'));assert.equal(toggle(DOC,1,false),DOC.replace('- [x] Buy','- [ ] Buy'));assert.equal(toggle(DOC,2,true),DOC.replace('1. [ ]','1. [x]'));
  assert.equal(toggle(DOC,3,true),DOC.replace('> - [ ]','> - [x]'));assert.equal(toggle(DOC,4,false),DOC.replace('[X]','[ ]'));assert.equal(toggle(DOC,9,true),null);assert.equal(toggle(DOC,1,true),DOC);
  let seed=7;const rnd=n=>{seed=(seed*1103515245+12345)%2147483648;return seed%n};
  for(let r=0;r<150;r++){   // random lists, code and quotes: exactly that box changes, and one character of the text
    const doc=Array.from({length:3+rnd(14)},()=>['','    ','  '][rnd(3)]+['- [ ] a','- [x] a','* [ ] b','1. [ ] c','text','```','> - [ ] a','','- plain','- [ ]x'][rnd(10)]).join('\n'),was=names(doc);
    was.forEach(([on],k)=>{const t=toggle(doc,k,!on);if(t===null)return;const now=names(t);assert.equal(now.length,was.length);now.forEach((x,i)=>assert.equal(x[0],i===k?!was[i][0]:was[i][0]));assert.equal([...t].filter((c,i)=>c!==doc[i]).length,1)});
  }
  assert.equal(q.run("mtSummary('- [ ] a\\n- [x] b\\n','- [x] a\\n- [ ] b\\n')"),'Ticked in the portal: a; unticked: b');
  same([q.run("mtBack('- [ ] a\\n- [ ] a\\n','- [ ] a\\n- [x] a\\n','new\\n- [ ] a\\n- [x] a\\r\\n')"),q.run("mtBack('- [ ] a','- [x] a','- [ ] a')")],['new\n- [ ] a\n- [ ] a\r\n',null]);
  const MD='- [ ] one\n- [ ] two\n- [ ] three\n';let access={may_edit:true,archived:false,review:'save',revision:5},saves=[],save=a=>({revision:a.base_revision+1,hashes:{'n.md':'h'+saves.length}});
  q.env.edAccess=async()=>access;q.env.answer_=(op,a)=>op==='read_file'?{text:MD,size:30}:op==='patch_files'?(saves.push(a),save(a)):undefined;q.run('auto=(op,a)=>answer_(op,a);var said=[];notice=(t,bad,o)=>{said.push([t,!!bad,o])}');
  const mbox=q.nodes['file-pane-body'],open=async()=>{q.env.file_={project_id:'p',revision:5,path:'n.md',hash:'h',size:30,parts:false};q.run("renderPreview($('file-pane-body'),file_)");await settle()},boxes=()=>mbox.querySelectorAll('input');
  await open();same(boxes().map(b=>[b.disabled,b.checked,b.getAttribute('aria-label')]),[[false,false,'one'],[false,false,'two'],[false,false,'three']]);
  const tick=(k,on)=>{const b=boxes()[k];b.checked=on;b.onchange()},wait=async()=>{await q.advance(1000);await settle()};
  tick(0,true);tick(1,true);tick(2,true);tick(2,false);await wait();assert.equal(saves.length,1,'one save for several presses');same([saves[0].edits[0].content,saves[0].summary,saves[0].base_revision,saves[0].merge],['- [x] one\n- [x] two\n- [ ] three\n','Ticked in the portal: one, two',5,true]);
  tick(1,false);tick(1,true);await wait();assert.equal(saves.length,1,'back as it was: nothing to save');tick(2,true);await wait();assert.equal(saves[1].base_revision,6);assert.equal(q.run('file_.revision'),7);
  const last=q.run('said[said.length-1]');assert.equal(last[0],'Ticked: three.');q.run('auto=(op,a)=>op==="read_file"?{text:"- [x] one\\n- [x] two\\n- [ ] three\\n",size:3}:answer_(op,a)');await last[2].action.run();await settle();assert.equal(saves[2].edits[0].content,'- [x] one\n- [x] two\n- [ ] three\n');assert.equal(saves[2].base_revision,7);same(boxes().map(b=>b.checked),[true,true,false]);
  // Refused: the box goes back. Lost: asked again with the same id.
  q.run('auto=(op,a)=>answer_(op,a)');saves=[];await open();save=()=>{throw Error('Someone else changed the same lines')};tick(0,true);await wait();assert.equal(boxes()[0].checked,false);assert(q.run('said[said.length-1][1]'));
  let n=0;save=a=>{if(!n++){const e=Error('Could not reach the hub.');e.unreachable=true;throw e}return {revision:9,duplicate:true}};saves=[];tick(0,true);await q.advance(1000);await settle();await q.advance(2000);await settle();assert.equal(saves.length,2);assert.equal(saves[0].event_id,saves[1].event_id);assert.equal(boxes()[0].checked,true);
  // Pressed while a save that is merged over somebody else's is on its way: it is saved as well, not drawn away.
  let text2=MD,go=null;saves=[];q.run("edAfterSave=async()=>{};said=[];auto=(op,a)=>op==='patch_files'?undefined:answer_(op,a)");const plain=q.env.answer_;q.env.answer_=(op,a)=>op==='read_file'?{text:text2,size:30}:plain(op,a);await open();tick(0,true);await wait();tick(1,true);
  const line=q.run('held.patch_files');text2='- [x] one\n- [x] two\n- [ ] three\nmore\n';q.run("auto=(op,a)=>answer_(op,a)");save=a=>({revision:9,merged_over:[7]});line[line.length-1].y({revision:8,merged_over:[7]});await wait();
  assert.equal(saves.length,1);same([saves[0].edits[0].content,saves[0].base_revision,saves[0].summary],['- [x] one\n- [x] two\n- [ ] three\n',5,'Ticked in the portal: two']);same(boxes().map(b=>b.checked),[true,true,false]);assert.equal(q.run('said[said.length-1][0]'),'Ticked: one, two.');
  // Nobody else may press: a viewer, a project whose changes wait for review, an archived one, an older revision.
  for(const [k,v] of [['may_edit',false],['review','propose'],['archived',true],['revision',8]]){access={may_edit:true,archived:false,review:'save',revision:5,[k]:v};await open();assert(boxes().every(b=>b.disabled),k)}
  console.log('who wrote this, notes on files, boxes: ok');
})().catch(e=>{console.error(e);process.exit(1)});
module.exports={page};   // for who_wrote_live.js
