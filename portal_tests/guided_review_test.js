// node portal_tests/guided_review_test.js (hub_tests/guided_review_cases.py runs it)
// Hub 1.243.0: reading a change (static/js/guided-review.js) on a stand-in page: the order and the folded files, By name kept, marks where the
// last press counts, unread by key, lines drawn in parts, a note on a line and on a few, notes that found their place, changed or are gone,
// sending to the agent, to nobody (a board task) and more than fit, a late answer that draws nothing, and a page without notes (/me).
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const IDS={'diff-dialog':'dialog','diff-title':0,'diff-summary':0,'diff-paths':0,'diff-file':'pre','diff-restore':'button','close-diff':'button',host:0};
const file=(path,o={})=>({path,status:'changed',add:1,del:1,why:'the largest change',sig:path.padEnd(32,'0').slice(0,32),read:'',diff:`--- a/${path}\n+++ b/${path}\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three`,cut:false,...o});
const guide=(o={})=>({kind:'change',scope:'change:1',version:'change:1',title:'Fix',project:'p',project_name:'P',a:null,b:null,partial:'',about:'',conflicts:[],counts:{},notes:[],answer:{how:'change',to:'Fixer',item:'change:1',why:''},
  sections:[{id:'core',title:'Start here',about:'',files:[file('z/core.py')]},{id:'uses',title:'What builds on it',about:'',files:[file('b/app.py',{why:'uses core.py'})]},
    {id:'folded',title:'Folded',about:'Nothing here was written by hand',files:[file('new.py',{status:'moved',was:'old.py',add:0,del:0,why:'moved from old.py, nothing else changed',fold:'moved',diff:undefined,later:true}),file('package-lock.json',{fold:'lock',why:'a lock file',diff:undefined,later:true})]}],...o});
const note=(o={})=>({id:'n1',path:'z/core.py',side:'new',line:2,lines:1,note:'Why?',quote:['TWO'],state:'draft',place:{state:'same',line:2,lines:1,now:[]},answer:{how:'change',to:'Fixer',item:'change:1',why:''},...o});
async function page(g,q="{item:'change:1'}",o='{}'){
  const p=env(['js/guided-review.js'],{ids:IDS,pre:"var portalMay=()=>true;"});p.g=g;p.saved=[];
  p.env.answers=(op,a)=>{p.saved.push([op,a]);return p.on&&p.on(op,a)};
  p.run(`auto=(op,a)=>{const r=answers(op,a);return r===undefined?null:r}`);
  p.on=op=>op==='review_guide'?JSON.parse(JSON.stringify(p.g)):{};
  p.run(`var v=null;gvMount($('host'),${q},${o}).then(x=>{v=x})`);await settle();
  p.v=()=>p.run('v');p.file=path=>p.v().files.get(path);p.press=async b=>{p.fire(b,'click');await settle()};
  return p;
}
const lines=(p,path)=>p.file(path).lineNodes;
(async()=>{
  let p=await page(guide()),flat=p.flat('host');
  // The order, the reasons and the folded files, each with a line; the first unread file is open.
  same(p.nodes.host.querySelectorAll('.gv-path').map(n=>n.textContent),['z/core.py','b/app.py','new.py','package-lock.json']);
  for(const want of ['Start here','What builds on it','uses core.py','Folded','1 lock file, 1 moved or renamed file','moved from old.py, nothing else changed','0 of 2 files read','2 folded files, not counted'])assert(flat.includes(want),want+'\n'+flat);
  same([p.file('z/core.py').det.open,p.file('b/app.py').det.open],[true,false]);
  same(lines(p,'z/core.py').map(n=>[n.dataset.side,n.dataset.line,n.textContent]),[['new','1',' one'],['old','2','-two'],['new','2','+TWO'],['new','3',' three']]);
  assert.equal(lines(p,'z/core.py')[2].getAttribute('aria-label'),'Line 2, added: TWO');
  // By name: one plain list, kept for next time.
  await p.press(p.button('host','By name'));
  same(p.nodes.host.querySelectorAll('.gv-path').map(n=>n.textContent),['b/app.py','new.py','package-lock.json','z/core.py']);
  assert.equal(p.local.getItem('aihub-review-order'),'name');await p.press(p.button('host','Reading order'));
  // Marks: a second press while the first is on its way is not lost, and the last one counts.
  p.run('auto=(op,a)=>op==="review_mark"?undefined:answers(op,a)');
  const f=p.file('z/core.py');f.box.checked=true;f.box.onchange();f.box.checked=false;f.box.onchange();f.box.checked=true;f.box.onchange();await settle();
  assert(p.flat('host').includes('1 of 2 files read'));assert.equal(p.run('held.review_mark.length'),1);
  p.run('held.review_mark.shift().y({})');await settle();same(p.run('calls').filter(c=>c[0]==='review_mark').map(c=>c[1].read),[true,true]);
  p.run('held.review_mark.shift().n(Error("No room"))');await settle();
  assert.equal(p.file('z/core.py').read,'read');assert(p.run('toasts').includes('No room'));   // what the hub took last stays
  // Keys: n opens the next unread file, r marks it and goes on; not while typing, not when single keys are off, not under another pop-up.
  p.run('auto=(op,a)=>answers(op,a)||{}');
  const key=(k,o={})=>p.run('gvKey')({key:k,target:p.nodes.host,preventDefault(){},...o});
  assert.equal(key('n',{target:{tagName:'TEXTAREA'}}),'');assert.equal(key('n',{ctrlKey:true}),'');p.local.setItem('aihub-single-keys','off');assert.equal(key('n'),'');p.local.removeItem('aihub-single-keys');
  assert.equal(key('n'),'n');assert(p.file('b/app.py').det.open);assert.equal(p.document.activeElement,p.file('b/app.py').sum);
  assert.equal(key('r'),'r');await settle();assert(p.flat('host').includes('2 of 2 files read'));assert(p.run('toasts').some(t=>t.includes('read every file')));
  const over=p.document.createElement('dialog');over.open=true;p.body.append(over);assert.equal(key('n'),'');over.remove();
  // Changed since you read it; a file fetched when it opens; a moved one says so.
  p=await page(guide({sections:[{id:'core',title:'Start here',about:'',files:[file('a.py',{read:'changed'}),file('m.py',{read:'read',status:'moved',was:'o.py',later:true,diff:undefined})]}]}));
  assert(p.flat('host').includes('Changed since you read it')&&p.flat('host').includes('1 of 2 files read · 1 changed since you read it'));
  p.on=op=>op==='review_file'?{path:'m.py',diff:'',cut:false}:{};p.run("gvOpen(v,v.files.get('m.py'),true)");await settle();assert(p.flat('host').includes('Moved from o.py. Nothing else changed.'));
  // A long file comes in parts; a line that looks like a heading inside a hunk stays a line.
  const long='--- a/l\n+++ b/l\n@@ -0,0 +1,2000 @@\n'+Array.from({length:2000},(_,i)=>i===5?'+@@ -1 +1 @@':'+line '+(i+1)).join('\n');
  p=await page(guide({sections:[{id:'core',title:'Start here',about:'',files:[file('l',{diff:long})]}]}));
  assert.equal(lines(p,'l').length,799);await p.press(p.button('host',/Show the next 800 of 1201/));assert.equal(lines(p,'l').length,1599);assert.equal(lines(p,'l')[5].dataset.line,'6');
  // Many files: the first ones, and more when asked.
  p=await page(guide({sections:[{id:'core',title:'Start here',about:'',files:Array.from({length:150},(_,i)=>file('f'+i))}]}));
  assert.equal(p.nodes.host.querySelectorAll('.gv-row').length,60);await p.press(p.button('host',/Show 60 more of 90/));assert.equal(p.nodes.host.querySelectorAll('.gv-row').length,120);
  // A note on a line: press it, type, keep. It stands under its line and is offered for sending.
  p=await page(guide());let pre=p.file('z/core.py').pre;
  p.fire(pre,'click',{target:lines(p,'z/core.py')[2]});let edit=pre.querySelector('.gv-edit');assert(edit&&p.flat(edit).includes('Note on line 2'));
  await p.press(p.button(edit,'One line more below'));assert(p.flat(edit).includes('Note on lines 2 to 3'));assert.equal(lines(p,'z/core.py').filter(n=>n.classList.contains('gv-picked')).length,2);
  const area=edit.querySelector('textarea');await edit.onsubmit();assert(!p.saved.some(s=>s[0]==='review_note_save'),'an empty note is not kept');
  area.value='Say why';area.oninput();p.on=(op,a)=>op==='review_note_save'?note({line:2,lines:2,note:a.note,place:{state:'same',line:2,lines:2,now:[]}}):op==='review_guide'?p.g:{};
  await edit.onsubmit();await settle();
  same({...p.saved.find(s=>s[0]==='review_note_save')[1]},{item:'change:1',note:'Say why',path:'z/core.py',side:'new',line:2,lines:2});
  assert(p.flat('host').includes('1 note not sent yet.')&&p.flat('host').includes('It goes to Fixer, in one message.'));
  pre=p.file('z/core.py').pre;const at=pre.children.findIndex(n=>n.classList.contains('gv-note'));assert.equal(pre.children[at-1].dataset.line,'3');assert(p.flat('host').includes('1 note'));
  // A few lines selected with the mouse; the words being written survive a redraw of the page.
  const [a,b]=[lines(p,'z/core.py')[0],lines(p,'z/core.py')[3]];p.env.getSelection=()=>({isCollapsed:false,anchorNode:a,focusNode:b,removeAllRanges(){}});
  p.fire(pre,'click',{target:pre});edit=pre.querySelector('.gv-edit');assert(p.flat(edit).includes('Note on lines 1 to 3'));edit.querySelector('textarea').value='half';edit.querySelector('textarea').oninput();
  p.env.getSelection=()=>({isCollapsed:true});p.run("gvMount($('host'),{item:'change:1'}).then(x=>{v=x})");await settle();
  assert.equal(p.file('z/core.py').pre.querySelector('.gv-edit').querySelector('textarea').value,'half');
  // By keyboard: arrows move between lines, Enter opens the box, Escape in an empty one goes back.
  p=await page(guide());pre=p.file('z/core.py').pre;const L=lines(p,'z/core.py');p.fire(pre,'keydown',{key:'ArrowDown',target:L[0]});assert.equal(p.document.activeElement,L[1]);same([L[0].tabIndex,L[1].tabIndex],[-1,0]);
  p.fire(pre,'keydown',{key:'Enter',target:L[1]});edit=pre.querySelector('.gv-edit');assert(p.flat(edit).includes('line 2 of the version before'));p.fire(edit.querySelector('textarea'),'keydown',{key:'Escape'});assert(!pre.querySelector('.gv-edit'));assert.equal(p.document.activeElement,L[1]);
  // What became of the notes that were sent, and drafts whose line is gone.
  p=await page(guide({notes:[note({id:'s1',state:'sent',sent_to:'Fixer',outcome:'changed',place:{state:'changed',line:2,lines:1,now:['TWO']},quote:['tw0']}),note({id:'s2',state:'sent',sent_to:'Fixer',outcome:'gone',line:9,place:{state:'gone',line:0,lines:0,now:[]}}),
    note({id:'s3',state:'sent',sent_to:'Fixer',outcome:''}),note({id:'d1',place:{state:'gone',line:0,lines:0,now:[]},quote:['was here']}),note({id:'d2',path:'gone.py',file_gone:true,place:{state:'gone',line:0,lines:0,now:[]}})]}));
  flat=p.flat('host');for(const want of ['Changed in the newer version. It now reads:','That line is gone in the newer version.','No newer version yet.','That line is gone from this version.','was here','Notes on files that are not in this version','That file is gone from this version.','2 notes not sent yet.'])assert(flat.includes(want),want);
  // Sending: one message, then the page is read again. Held: the version still waits, and declining it is asked, never done.
  p=await page(guide({notes:[note()],answer:{how:'task',to:'the agent',task:'t',held:'change:1'}}));p.g.notes[0].answer={how:'task',to:'the agent',task:'t',held:'change:1'};
  p.on=(op,a)=>op==='review_notes_send'?{sent:1,to:['the agent'],how:['task'],held:'change:1',tasks:[]}:op==='review_guide'?p.g:{};
  p.run('answer=async o=>false');await p.press(p.button('host','Send 1 note'));
  same({...p.saved.find(s=>s[0]==='review_notes_send')[1]},{item:'change:1',ids:['n1']});assert(p.run('asked').some(o=>/Decline this version/.test(o.title)));assert(!p.saved.some(s=>s[0]==='approval_decline'));
  p.run('answer=async o=>true');await p.press(p.button('host','Send 1 note'));assert(p.saved.some(s=>s[0]==='approval_decline'));
  // Nobody answers: it says so and offers a task, asked first.
  const none={how:'none',to:'',why:'Revision 2 was saved in the portal by a person, so no agent waits for an answer.'};
  p=await page(guide({kind:'compare',answer:none,notes:[note({answer:none})]}),"{project_id:'p',a:1,b:2}");assert(p.flat('host').includes('no agent waits for an answer. You can start a board task'));
  p.run('answer=async o=>false');await p.press(p.button('host','Start a task from this note'));assert(!p.saved.some(s=>s[0]==='review_notes_send'));
  p.on=op=>op==='review_notes_send'?{sent:1,to:['a new board item'],how:['board'],held:'',tasks:['t9']}:p.g;p.run('answer=async o=>true');await p.press(p.button('host','Start a task from this note'));
  same({...p.saved.find(s=>s[0]==='review_notes_send')[1]},{project_id:'p',a:1,b:2,ids:['n1'],start_task:true});
  // More than fits in one message: the first ones are offered.
  p=await page(guide({notes:[note({id:'x',line:9}),note({id:'y',line:1})]}));p.run('answer=async o=>true');
  p.on=(op,a)=>{if(op==='review_notes_send'){if(a.ids.length>1)throw Error('These 2 notes are too long for one message. The first 1 fit: send those first, then the rest.');return {sent:1,to:['Fixer'],how:['change'],held:''}}return p.g};
  await p.press(p.button('host','Send 2 notes'));same(p.saved.filter(s=>s[0]==='review_notes_send').map(s=>[...s[1].ids]),[['x','y'],['y']]);
  // A late answer never draws over what was asked for after it.
  p=await page(guide());p.run("auto=()=>undefined;gvMount($('host'),{item:'change:old'});gvMount($('host'),{item:'change:new'})");
  p.env.newer=guide({sections:[{id:'core',title:'Start here',about:'',files:[file('newer.py')]}]});p.env.older=guide();p.run('held.review_guide[1].y(newer);held.review_guide[0].y(older)');await settle();
  same(p.nodes.host.querySelectorAll('.gv-path').map(n=>n.textContent),['newer.py']);
  // The dialog of a comparison: the plain list steps aside, and comes back when the hub cannot answer.
  p=await page(guide());p.run("gvDialog({project_id:'p',a:1,b:2})");await settle();assert(p.nodes['diff-paths'].hidden&&p.flat('diff-guided').includes('Start here'));
  p.on=()=>{throw Error('Busy')};p.run("gvDialog({project_id:'p',a:1,b:3})");await settle();assert(!p.nodes['diff-paths'].hidden&&p.nodes['diff-guided'].hidden);
  // Side by side: pairs, and a note under the whole row.
  p=await page(guide(),"{item:'change:1'}","{side:true}");pre=p.file('z/core.py').pre;assert(pre.classList.contains('gv-side'));p.fire(pre,'click',{target:pre.children.find(n=>n.classList.contains('sd'))});
  let i=pre.children.findIndex(n=>n.classList.contains('gv-edit'));assert(pre.children[i-1].classList.contains('sa'));assert(p.flat(pre.children[i]).includes('of the version before'));
  p.fire(pre,'click',{target:pre.children.filter(n=>n.classList.contains('sc'))[1]});assert(p.flat(pre.querySelector('.gv-edit')).includes('Note on line 1'));   // the right half of an unchanged line
  // A person's own page: read and marked, no notes.
  p=await page(guide({notes:undefined,answer:undefined}),"{item:'change:1'}","{ops:{guide:'review_guide',file:'me_review_file',mark:'me_review_mark'},args:{id:'change:1'},notes:false}");
  same({...p.saved[0][1]},{id:'change:1'});p.file('z/core.py').box.checked=true;p.file('z/core.py').box.onchange();await settle();assert.equal(p.saved.at(-1)[0],'me_review_mark');assert.equal(p.saved.at(-1)[1].id,'change:1');
  assert(!p.flat('host').includes('write a note'));assert.equal(lines(p,'z/core.py')[0].getAttribute('role'),undefined);
  // A board task's own work: the line in its pop-up, and a task that saved nothing says so without an empty pop-up.
  p=await page(guide());assert.equal(p.run("gvTaskLink({kind:'product',project:'p',result:'x'})"),null);assert.equal(p.run("gvTaskLink({kind:'task',project:'p'})"),null);
  await p.press(p.run("gvTaskLink({id:'t1',title:'Fix it',kind:'task',project:'p',result:'x'})").children[0]);assert(p.nodes['diff-dialog'].open&&p.nodes['diff-title'].textContent.includes('Fix it')&&p.flat('diff-guided').includes('Start here'));
  assert.equal(p.saved.filter(s=>s[0]==='review_guide'&&s[1].task==='t1').length,1);p.nodes['diff-dialog'].open=false;p.on=()=>{throw Error('This task has saved no change yet')};
  await p.press(p.run("gvTaskLink({id:'t2',title:'New',kind:'task',project:'p',handoff:'h'})").children[0]);assert(!p.nodes['diff-dialog'].open&&p.run('toasts').includes('This task has saved no change yet'));
  // A name on a revision (static/js/history.js): asked, saved, shown; cancelled or unchanged asks the hub nothing.
  p=env(['js/history.js'],{ids:{...IDS,history:0,'history-note':0},pre:"var portalMay=()=>true;"});
  p.run("current={id:'p',revision:2,selected_revision:2,history_total:2,pruned_total:0,history:[{revision:2,created:1,metadata:{summary:'b'}},{revision:1,created:1,metadata:{summary:'a'}}]};auto=(op,a)=>op==='revision_name_set'?{revision:a.revision,name:a.name.trim()}:{};renderHistory()");
  p.run("answer=async()=>null");await p.fire(p.button('history','Name'),'click');await settle();assert.equal(p.run('calls').length,0);
  p.run("answer=async()=>' sent to my professor '");p.fire(p.button('history','Name'),'click');await settle();
  same({...p.run('calls')[0][1]},{project_id:'p',revision:2,name:' sent to my professor '});assert(p.flat('history').includes('sent to my professor')&&p.button('history','Rename'));
  // A note whose file left the change: named with its file, and no Change button that would do nothing; one left on a decided change says where from.
  p=await page(guide({notes:[note({id:'l1',path:'kept.py',left:{title:'First try',state:'declined'}})]}));flat=p.flat('host');
  assert(flat.includes('kept.py, line 2')&&flat.includes('This version does not change that file.')&&flat.includes('“First try”, a change before this one that was declined'),flat);assert(!p.button('host','Change'));assert(p.button('host','Delete'));
  // Deciding with notes not sent: asked first, in Approvals and on the decision page; Go back decides nothing. Without any, no question.
  p=env(['js/guided-review.js','js/approvals.js'],{ids:{...IDS,decided:0},pre:"var portalMay=()=>true,addEventListener=()=>{},navigator={},CONTENT=[];"});
  p.run(`var drafts=2;approvalsLoad=async()=>{};auto=(op,a)=>op==='review_drafts'?{drafts}:op==='decision_page'?{key:'k',what:'Change a',state:'open',next:'',risk:[],evidence:{},cost:{},owner:{},history:[],items:[{id:'change:1'}]}:{revision:3}`);
  const did=()=>p.run('calls').filter(c=>/^approval_/.test(c[0])).map(c=>c[0]);
  p.run("answer=async o=>!/not sent/.test(o.title);$('decided').append(approvalsRow({id:'change:1',kind:'change',what:'change a',asked_by:'Fixer',project_name:'P',at:1}))");
  for(const b of ['Approve','Decline']){p.fire(p.button('decided',b),'click');await settle()}
  same(did(),[]);same(p.run('asked').filter(o=>/not sent/.test(o.title)).map(o=>[o.title,o.yes]),[['Approve with 2 notes not sent?','Approve anyway'],['Decline with 2 notes not sent?','Decline anyway']]);
  p.run("approvalsDecisionOpen('k')");await settle();const box=p.run('approvalsDecisionDialog');for(const b of ['Approve','Decline']){p.fire(p.button(box,b),'click');await settle()}
  same(did(),[]);p.run('answer=async()=>true');p.fire(p.button(box,'Decline'),'click');await settle();same(did(),['approval_decline']);
  p.run('drafts=0;asked=[];calls=[]');p.fire(p.button('decided','Decline'),'click');await settle();same(did(),['approval_decline']);assert.equal(p.run('asked.length'),0);
  console.log('guided review: ok');
})().catch(e=>{console.error(e);process.exitCode=1});
