// node portal_tests/look_three_test.js (hub_tests/look_three_cases.py runs it)
// Hub 1.258.1: faults seen on the live hub: where the focus goes after a pop-up that a busy button opened, the notice about a list you have left, errors
// that stay after they are put right, Agents now beside work on the board, the cost ledger's Task column, the tools of the Work Log, a folded list that
// goes on, and a project's start page as Markdown.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page}=require('./smalls_env.js'),{env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),between=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)));
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
function focusPage(){   // a page whose buttons lose the focus while they are off, as in a browser
  const p=page(),{env:e,document:doc,main}=p,make=p.make;
  e.HTMLDialogElement=class{};e.HTMLDialogElement.prototype.showModal=function(){this.open=true};
  p.add=(tag,text,to=main)=>{const n=make(tag);if(text)n.textContent=text;let off=false;
    n.focus=()=>{doc.activeElement=n};Object.defineProperty(n,'disabled',{get:()=>off,set:v=>{off=v;if(v&&doc.activeElement===n)doc.activeElement=doc.body}});
    if(tag==='dialog'){n.nodeType=1;n.showModal=function(){e.HTMLDialogElement.prototype.showModal.call(this)};n.close=()=>{n.open=false;p.fire(n,'close');p.fire(doc,'close',{target:n})}}
    n.nodeType=1;to.append(n);return n};
  p.load('js/helpers.js');p.load('js/access-keys.js');return p;
}
(async()=>{
  { // a pop-up opened after an answer from the hub: the focus goes back to the button that asked for it
    const p=focusPage(),b=p.add('button','Cloud agents'),d=p.add('dialog');b.focus();
    const going=p.env.withBusy(b,async()=>{await Promise.resolve();assert.equal(p.document.activeElement,p.document.body);d.showModal();d.focus()});await going;
    assert.equal(p.document.activeElement,d,'the pop-up keeps the focus while it is open');p.document.activeElement=p.document.body;d.close();await p.advance(1);assert.equal(p.document.activeElement,b);
    // closed while the button still works: it takes the focus itself when it is done; one that was never focused takes none
    b.focus();let go;const long=p.env.withBusy(b,async()=>{d.showModal();await new Promise(r=>go=r)});p.document.activeElement=p.document.body;d.close();await p.advance(1);
    assert.equal(p.env.notices.length,0);assert.equal(p.document.activeElement,p.document.body);go();await long;assert.equal(p.document.activeElement,b);
    p.document.activeElement=p.document.body;await p.env.withBusy(b,async()=>{});assert.equal(p.document.activeElement,p.document.body);
    const other=p.add('input');b.focus();await p.env.withBusy(b,async()=>other.focus());assert.equal(p.document.activeElement,other,'focus that went on stays there');
  }
  { // the item's row: gone from the list you are looking at is said, a list on a page you left is not
    const p=focusPage(),view=p.add('section'),list=p.add('div','',view),h=p.add('h3','Done',view),row=id=>{const r=p.add('div','',list);r.dataset.id=id;return p.add('button','Open',r)},d=p.add('dialog');list.id='cards';
    const a=row('one');row('two');a.focus();d.showModal();view.hidden=true;p.document.activeElement=p.document.body;d.close();await p.advance(1);assert.equal(p.env.notices.length,0,'the page is another one');
    view.hidden=false;a.focus();d.showModal();a.parentNode.remove();a.isConnected=false;p.document.activeElement=p.document.body;d.close();await p.advance(1);assert.match(p.env.notices[0][0],/no longer in this list/);
  }
  { // an error leaves when the same button succeeds or you go elsewhere; another button's success and an error nobody pressed for leave it
    const p=page(),box=p.make('div');box.id='notice';p.body.append(box);const base=read('js/base.js');p.env.anim=()=>null;p.env.SPRING='';
    p.run(`{const el=window.el,$=window.$,icon=window.icon;${between(base,'const TOAST_MS','const API_BAD').replace(/^const noticeListeners.*$/m,'').replace('const notice=','window.notice=')}window.dismissToast=dismissToast}
     var currentView='board';${between(base,'const RUN_BUSY_MS','/* ---- Dialogs')}window.run=run`);
    const err=()=>p.walk(box).filter(n=>n.classList.contains('error')&&!n.classList.contains('leaving')).map(n=>p.text(n));
    const one=p.make('button'),two=p.make('button');let bad=true;const press=(b,f)=>p.env.run(f)({preventDefault(){},currentTarget:b}),tryIt=async()=>{if(bad)throw Error('Name the files')};
    await press(one,tryIt);assert.equal(err().length,1);await press(two,async()=>{});assert.equal(err().length,1);await press(one,tryIt);assert.equal(err().length,1);bad=false;await press(one,tryIt);assert.deepEqual(err(),[]);
    bad=true;await press(one,tryIt);p.env.notice('Offline',true);p.env.noticeSettled();assert.equal(err().length,1);assert.match(err()[0],/Offline/);
    const view=read('js/views.js');assert.match(between(view,'function view(name)','for(const v'),/\(prev!==name\|\|name==='detail'\)&&typeof noticeSettled==='function'\)noticeSettled\(\)/);
  }
  { // 1.306.3: on a phone the menu row steps aside while you type and is back after the press that leaves the field, never in the middle of it
    const p=page(),doc=p.document,body=p.body,q=p.make('input'),b=p.make('button'),box=p.make('input');q.type='search';box.type='checkbox';p.main.append(q,b,box);p.load('js/nav-simple.js');
    const at=n=>{doc.activeElement=n},on=()=>body.classList.contains('nv-typing'),type=()=>{at(q);p.fire(doc,'focusin',{target:q})},leave=to=>{at(to);p.fire(doc,'focusout',{target:q});if(to!==body)p.fire(doc,'focusin',{target:to})};
    type();assert.ok(on());p.fire(doc,'pointerdown');p.fire(doc,'pointerup');leave(b);assert.ok(on(),'a tap: the button is still where it was when the click comes');await p.advance(400);assert.ok(!on());
    type();p.fire(doc,'pointerdown');leave(b);await p.advance(5000);assert.ok(on(),'a held button does not move');p.fire(doc,'pointerup');assert.ok(on());await p.advance(400);assert.ok(!on());
    type();leave(q);await p.advance(400);assert.ok(on(),'on to another field: the row stays away');leave(body);await p.advance(400);assert.ok(!on());at(box);p.fire(doc,'focusin',{target:box});assert.ok(!on(),'a tick box has no keyboard');
  }
  { // Agents now knows what sessions report, not that nobody works
    const p=page();p.env.MutationObserver=class{observe(){}};p.run(`var currentView='home',rows=[{client:'k',client_label:'x',agent:'claude',session:'s',state:'working',task:'T',updated:Date.now()/1000-3600,stale:true}];function pill(t){return el('span',t)}function timeEl(){return el('time')}
     function motionOK(){return false}function anim(){return null}function api(){return Promise.resolve(rows)}`);
    const home=p.make('section'),wrap=p.make('div'),t=p.make('button');home.id='home-view';t.id='toggle-archived';wrap.append(t);home.append(wrap);p.main.append(home);p.load('js/agents-now.js');await p.run('agentsNow()');
    const said=p.text(p.document.getElementById('now-front'));assert.match(said,/No agent reports work right now\./);assert.doesNotMatch(said,/No agent is working/);
  }
  { // the Work Log's tools: a title once, every field with a name, the task by its name, and why a cost is unknown
    const src=read('js/board.js'),p=env([],{pre:`function bButton(t,c,f){const b=el('button',t);b.onclick=f;return b}function bField(l,i){const n=el('label',l);n.append(i);return n}function bCheck(t,c){const i=el('input');i.type='checkbox';i.checked=c;const l=el('label',t);l.append(i);return [l,i]}
      function bSelect(o,v){const s=el('select');for(const [k,t] of o){const x=el('option',t);x.value=k;s.append(x)}s.value=v;return s}function bNum(v){const i=el('input');i.value=v;return i}function wlUl(x){const u=el('ul');u.append(...x);return u}function fmtMoney(n){return '$'+n.toFixed(2)}`});
    for(const [a,b] of [['function wlLedgerTask','// hub 1.173.0: the cost ledger'],['const CL_STATE','// hub 1.175.0: automation control'],['async function wlQueue','// hub 1.179.0'],['async function wlContinuity','async function wlDrift'],['const MT_WORDS','async function wlRepairs']])if(src.includes(a))p.run(between(src,a,b));
    p.run(between(src,'async function wlTests','\n}\n')+'\n}');
    const at=(n,more)=>({task:'t'+n,title:'Task '+n,label:'opencode on pc',at:1,stage:'work',estimate:null,state:'unknown',cost:null,reports:0,...more}),totals={estimated:0,attempts:2,held:0,held_attempts:0,settled:0,settled_attempts:0,unknown_attempts:2,unknown_estimate:0};
    p.run('var ans={};auto=(op)=>ans[op]');const ans=p.env.ans;ans.cost_ledger={month:'2026-12',totals,carried:{attempts:0},attempts:[at(1),at(2,{state:'held'}),at(3,{title:''})]};
    ans.queue_view={settings:{on:true,reserve_interactive:1,maintenance_share:.5,aging_hours:4},running:{by_kind:{interactive:0,maintenance:0},by_project:{}},parallel:2,waiting:[]};
    ans.continuity_status={projects:[],rehearsals:[],backup_hours:6};ans.list_projects=[{id:'p',name:'P'}];
    ans.maint_tests_get={schedules:[]};ans.maint_tests_inventory={how:'To add one, run it. The hub never sends a command.',checks:[],seen:[],hosts:[],workflows:[]};
    const draw=async f=>{const out=p.make('div');p.main.append(out);await p.env[f](out,'p');return out};
    const led=await draw('wlLedger'),rows=p.walk(led).filter(n=>n.tag==='tr').slice(1).map(r=>r.children.map(c=>p.flat(c)));
    assert.match(rows[0][1],/^Task 1/);assert.match(rows[0][1],/opencode on pc/);assert.match(rows[2][1],/^t3/);assert.deepEqual(rows.map(r=>r[5]),['unknown','not reported yet','unknown']);assert.match(p.flat(led),/no usage report named that hand-off/);
    ans.cost_ledger.attempts=[at(4,{state:'settled',cost:1,reports:2})];assert.doesNotMatch(p.flat(await draw('wlLedger')),/no usage report named/);
    const named=n=>n.attrs['aria-label']||(n.parentNode&&n.parentNode.tag==='label');
    for(const f of ['wlQueue','wlContinuity','wlTests','wlLedger']){const out=await draw(f);assert.notEqual(out.children[0].tag,'h4',f+' has its title above it already');
      const bare=p.walk(out).filter(n=>/^(input|select)$/.test(n.tag)&&!named(n));assert.equal(bare.length,0,f+': '+bare.length+' fields without a name')}
    const tests=await draw('wlTests'),labels=p.walk(tests).filter(n=>n.tag==='label').map(n=>n.textContent);assert.equal(new Set(labels).size,labels.length,labels.join());assert.doesNotMatch(p.flat(tests),/\([^)]*\([^)]*\)/);
    assert.doesNotMatch(src.slice(src.indexOf('async function workLogOpen')),/el\('label','[^']*'\),(?!\w+\.)\w+[,)]/,'a label holds its field');
  }
  { // a folded list has one button, and calls its newest rows newest
    const p=env([],{ids:{'t-list':'div'}});p.run(`function drawT(n){const b=$('t-list');b.replaceChildren(...Array.from({length:Math.min(n,20)},(_,i)=>el('div','r'+i)));fold(b,{keep:4,noun:'tasks',key:'t'});listEnd(b,{key:'t',start:20,cap:200,got:n,noun:'tasks',foldKey:'t',load(){}})}`);
    const seen=()=>{const out=[];const go=n=>{if(n.hidden)return;if(n.children.length)n.children.forEach(go);else if(n.textContent)out.push(n.textContent)};go(p.main);return out.filter(t=>!/^r\d/.test(t))};
    p.run('drawT(21)');assert.deepEqual(seen(),['Show the newest 20 tasks']);p.button(p.main,/^Show the newest/).onclick();assert.deepEqual(seen(),['Show fewer','Show more','Newest 20 tasks shown.']);
    p.button(p.main,'Show fewer').onclick();p.run('drawT(12)');assert.deepEqual(seen(),['Show all 12 tasks']);p.run(`drawT(21);fold($('t-list'),{rows:[]})`);assert.deepEqual(seen(),['Show more','Newest 20 tasks shown.']);
  }
  { // the start page and the state page: Markdown, without the hub's marker lines, and never HTML
    const p=env(['js/markdown.js'],{ids:{box:'div'}});p.env.text='# Shop\n<!-- aihub:start -->\n**Next:** <img src=x>\n\n- one\n<!-- /aihub:start -->\n`<!-- kept -->`';p.run(`mdInto($('box'),text)`);
    const all=p.walk(p.nodes.box),said=p.flat('box');assert.doesNotMatch(said,/aihub:|\*\*|^#/);assert.match(said,/Shop/);assert.match(said,/<img src=x>/);assert.match(said,/<!-- kept -->/);assert(all.some(n=>n.tag==='strong')&&all.some(n=>n.tag==='li')&&!all.some(n=>n.tag==='img'));
    p.run(`mdInto($('box'))`);assert.equal(p.flat('box'),'');
    for(const [f,id] of [['js/state.js','state-text'],['js/start-page.js','start-page-text']])assert.match(read(f),new RegExp(`mdInto\\(\\$\\('${id}'\\)`));
  }
  done=true;console.log('look three: ok');
})().catch(e=>{console.error(e);process.exitCode=1;done=true});
