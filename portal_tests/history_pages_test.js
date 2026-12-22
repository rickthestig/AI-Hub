// node portal_tests/history_pages_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: a project's History goes back to its first revision, a page at a time, kept and pruned in one order, nothing twice; the pages
// stay while the project is opened again and go after a prune; any revision opens by its number.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const ids={history:'div','history-note':'p'};for(const i of ['diff-restore','close-diff','diff-dialog'])ids[i]='button';
  const p=env(['js/history.js'],{pre:`var opened=[];async function openProject(id,r){opened.push([id,r])}`,ids});
  // 700 revisions: 1 to 400 pruned except every 50th, the rest kept. The hub's project read lists kept ones first, 200 of them.
  p.run(`var pruned=r=>r<=400&&r%50!==0,row=r=>({revision:r,created:r,metadata:{summary:'s'+r},...(pruned(r)?{pruned:true}:{})}),ALL=Array.from({length:700},(_,i)=>row(700-i)),KEPT=ALL.filter(h=>!h.pruned);
   var open=(id)=>({id,name:id,revision:700,selected_revision:700,history:KEPT.slice(0,200),history_total:KEPT.length,pruned_total:ALL.length-KEPT.length});
   auto=(op,a)=>{if(op!=='project_history')return {};const l=ALL.filter(h=>!a.before||h.revision<a.before);return {history:l.slice(0,a.limit),more:l.length>a.limit}}
   current=open('A');renderHistory()`);
  const rows=()=>p.walk(p.nodes.history).filter(n=>n.classList.contains('rev-link')).map(n=>+n.textContent.slice(9)),older=()=>p.button(p.main,/^Show older revisions/);
  assert.equal(rows().length,200);assert.equal(older().textContent,'Show older revisions (500 more)');assert.match(p.nodes['history-note'].textContent,/showing 200 of 700/);
  older().onclick();await settle();
  assert.equal(rows().length,400);assert.equal(p.document.activeElement.textContent,'Revision 500','the first one that is new');
  older().onclick();await settle();assert.equal(rows().length,600);
  // Opened again after a save: what was read is still there, and nothing is missing between the pages.
  p.run(`{const c=open('A');ALL.unshift(row(701));c.revision=c.selected_revision=701;c.history=[row(701),...KEPT.slice(0,199)];c.history_total++;current=c;renderHistory()}`);
  assert.equal(rows().length,601);
  older().onclick();await settle();
  assert.deepEqual(rows(),Array.from({length:701},(_,i)=>701-i),'every revision once, newest first');assert.equal(older(),undefined,'nothing older: no button');
  assert.doesNotMatch(p.nodes['history-note'].textContent,/showing/);
  // A gap the first read left (a kept one listed before the pruned ones above it) is filled from the first missing number.
  p.run(`historyPaged=null;current={...open('B'),history:[row(700),row(699),row(50)]};renderHistory();calls.length=0`);older().onclick();await settle();
  assert.equal(p.run('calls[0][1].before'),699);assert.equal(rows()[2],698);assert.equal(new Set(rows()).size,rows().length);
  // Pruned meanwhile, or another project: the pages are not mixed in.
  p.run(`{const c=open('B');c.pruned_total+=5;c.history_total-=5;current=c;renderHistory()}`);assert.equal(rows().length,200);
  p.run(`current=open('A');renderHistory()`);older().onclick();p.run(`current=open('C');renderHistory()`);await settle();assert.equal(rows().length,200);
  // A page that comes after another project was opened is dropped.
  p.run(`var was=auto;auto=()=>undefined;current=open('A');renderHistory()`);older().onclick();p.run(`current=open('D');renderHistory();held.project_history[0].y({history:[row(3)],more:true})`);await settle();
  assert(!rows().includes(3));
  // By number.
  const n=p.nodes['history-open-number'],form=p.nodes['history-open'];n.value='7';form.onsubmit();await settle();assert.deepEqual([...p.run('opened[0]')],['D',7]);
  n.value='9000';form.onsubmit();await settle();assert.equal(p.run('toasts[toasts.length-1]'),'Type a number from 1 to 700.');assert.equal(p.run('opened.length'),1);
  assert.equal(p.walk(p.main).filter(x=>x.id==='history-open').length,1);
  console.log('history pages: ok');
})().catch(e=>{console.error(e);process.exit(1)});
