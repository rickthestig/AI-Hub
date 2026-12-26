// node portal_tests/parts_and_notes_test.js (hub_tests/portal_data_cases.py runs it)
// A save made in parts is one line in History, and many notes on the Overview are a number with their names at a press (static/js/history.js, state.js).
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const ids={history:'div','history-note':'p','pane-overview':'div'};for(const i of ['diff-restore','close-diff','diff-dialog'])ids[i]='button';
  const p=env(['js/history.js','js/state.js'],{pre:'var opened=[],mdInto=()=>{};async function openProject(id,r){opened.push([id,r])}',ids});
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);n.closest=s=>{let x=n;while(x&&!(x.matches&&x.matches(s)))x=x.parentNode;return x||null};return n};
  const box=p.nodes.history,groups=()=>box.children.filter(n=>n.classList.contains('history-parts')),links=n=>p.walk(n).filter(x=>x.classList.contains('rev-link')).map(x=>+x.textContent.slice(9));
  const lines=()=>box.children.map(n=>n.classList.contains('history-parts')?p.walk(n).find(x=>x.tag==='strong').textContent+': '+n.querySelector('summary').textContent:links(n)[0]);
  p.run(`var T='Hub 1.305.0: Type it once',row=(revision,summary,auth='Desk',o={})=>({revision,created:revision,metadata:{summary,auth},...o});
   var show=(history,o={})=>{current={id:'A',name:'A',revision:history[0].revision,selected_revision:history[0].revision,history,history_total:history.length,pruned_total:0,...o};renderHistory()};
   var set=[row(1504,T+', part 4 of 4 (wired in)'),row(1503,T+', part 3 of 4 (tests)'),row(1502,'Something else','Phone'),row(1501,T+' (part 2 of 4: code)'),row(1500,T+', part 1 of 4 (new files first)'),row(1499,'Older'),row(1498,'Oldest')];show(set)`);
  const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
  same(lines(),['Hub 1.305.0: Type it once: 4 parts, revisions 1500 to 1504',1502,1499,1498]);
  // the group is the latest and the selected one, closed; the count of saves stays; the fold counts revisions
  let g=groups()[0];assert(g.classList.contains('selected'));assert.match(p.flat(g.children[0]),/latest/);assert(!g.querySelector('details').open);assert.match(p.nodes['history-note'].textContent,/^7 revisions kept/);
  same(links(g),[1504,1503,1501,1500]);same(p.walk(g).filter(x=>x.textContent==='Changes').length,4);assert(p.walk(g).some(x=>x.attrs&&x.attrs['aria-label']==='Name revision 1500'));
  p.walk(g).find(x=>x.textContent==='Revision 1501').onclick();await settle();same(p.run('opened'),[['A',1501]]);
  p.run('show(set,{selected_revision:1501})');g=groups()[0];assert(g.classList.contains('selected')&&g.querySelector('details').open,'it opens where the revision you look at is');
  // opened by hand stays open when it is drawn again, also with one more part
  p.run('show(set)');g=groups()[0];const d=g.querySelector('details');assert(!d.open);d.open=true;d.ontoggle();p.run('renderHistory()');assert(groups()[0].querySelector('details').open);
  p.run(`show([...set,...[1497,1496,1495].map(r=>row(r,'s'+r))])`);assert(p.walk(p.main).some(x=>x.tag==='button'&&x.textContent==='Show all 10 revisions'));
  // not all there; one alone; another key, number of parts or title; the same title saved twice; a pruned part; a worker's save
  p.run(`show([row(9,'Next, part 1 of 3'),row(8,T+', part 3 of 4'),row(7,T+', part 1 of 4'),row(6,T+', part 2 of 4','Phone'),row(5,T+', part 1 of 5'),row(4,'part 1 of 2: no title')])`);same(lines(),[9,'Hub 1.305.0: Type it once: 2 of 4 parts so far, revisions 7 to 8',6,5,4]);
  p.run(`show([row(7,'Docs, part 1 of 2'),row(6,'Docs, part 2 of 2'),row(5,'Docs, part 1 of 2'),row(4,'Docs, part 2 of 2'),row(3,'Docs, part 1 of 2','Desk',{pruned:true,name:'Sent'})])`);same(lines(),[7,'Docs: 2 parts, revisions 5 to 6','Docs: 2 parts, revisions 3 to 4']);assert.match(p.flat(groups()[1].children[0]),/Sent/,'a name shows on the line');
  p.run(`show([row(4,'Docs, part 3 of 3'),row(3,'Docs, part 2 of 3')])`);same(lines(),['Docs: 2 of 3 parts, revisions 3 to 4']);
  // older revisions whose first is inside a closed line: the focus goes to that line
  p.run(`show([row(4,'Docs, part 4 of 4'),row(3,'Docs, part 3 of 4')],{history_total:4});auto=op=>op==='project_history'?{history:[row(2,'Docs, part 2 of 4'),row(1,'Docs, part 1 of 4')],more:false}:undefined`);
  p.button(p.main,/^Show older revisions/).onclick();await settle();same(lines(),['Docs: 4 parts, revisions 1 to 4']);assert.equal(p.document.activeElement.textContent,'4 parts, revisions 1 to 4');
  // the notes
  p.run(`var state=n=>({state:{exists:false,file:'A.md',text:''},settings:{notes_dir:'docs/pending',archive_file:'docs/history.md',merge:'off'},memories:{stale:[],stale_days:0},notes:Array.from({length:n},(_,i)=>({title:'Note '+(i+1)}))}),N=172;auto=op=>op==='project_state'?state(N):undefined;current={id:'A'};renderProjectState()`);await settle();
  const s=p.nodes['state-notes'],names=p.nodes['state-notes-names'];assert.equal(s.textContent,'172 notes in docs/pending are not merged into docs/history.md yet.');assert(!names.hidden&&!names.open);assert.equal(names.querySelector('summary').textContent,'Show their names');assert.equal(names.querySelectorAll('li').length,172);
  names.open=true;p.run('renderProjectState()');await settle();assert(names.open,'read again: it stays open');
  p.run(`N=2;current={id:'B'};renderProjectState()`);await settle();assert.equal(s.textContent,'2 notes in docs/pending not merged into docs/history.md yet: Note 1, Note 2.');assert(names.hidden&&!names.open);assert.equal(names.querySelectorAll('li').length,0);
  // docs that tidy themselves (hub 1.326.0): offered when many notes wait and nothing merges them; its settings show only with it
  const offer=p.nodes['state-tidy-on'],tidy=p.nodes['state-tidy'],press=p.nodes['state-merge'],mode=p.nodes['state-merge-mode'];assert(offer.hidden&&tidy.hidden);assert.equal(press.textContent,'Merge notes now');
  p.run(`N=30;current={id:'A'};renderProjectState()`);await settle();assert(!offer.hidden,'offered');
  p.run(`var asked=[];auto=(op,a)=>{if(op==='project_state')return Object.assign(state(N),{settings:{notes_dir:'docs/pending',archive_file:'docs/history.md',merge:asked.length?'tidy':'off',open_file:'docs/open-items.md',releases_keep:0}});asked.push([op,a]);return {}}`);
  offer.onclick();await settle();await settle();same(p.run('asked'),[['project_state_configure',{project_id:'A',merge:'tidy'}]]);
  assert(offer.hidden&&!tidy.hidden);assert.equal(press.textContent,'Tidy the docs now');assert(!press.disabled);assert.equal(p.nodes['state-releases-keep'].value,'0');mode.value='off';mode.onchange();assert(tidy.hidden);
  console.log('parts and notes: ok');
})().catch(e=>{console.error(e);process.exit(1)});
