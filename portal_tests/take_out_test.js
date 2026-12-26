// node portal_tests/take_out_test.js (hub_tests/take_out_cases.py runs it)
// Hub 1.271.0, static/js/take-out.js on a stand-in page: the mark on a card, what a task's pop-up offers, the window with its choices, a press while the project moved on,
// a second press, a late answer, nothing left, a revision's Changes, and what somebody who may not sees.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const V=(more={})=>({kind:'task',title:'Prices',project:'p',project_name:'Shop',task:'bt_1',revision:0,back:'',latest:9,revisions:[3,5],unknown:[],together:[],kept:[],clashes:0,nothing:false,later:[],later_tasks:0,later_saves:[],stays:{saves:0,same_files:0},uses:[],waits:'',out:0,look:'L1',
  files:[{path:'a.py',what:'changed',minus:2,plus:1,notes:[],diff:'--- a\n+++ a\n@@ -1 +1 @@\n-new\n+old\n'}],...more});
const K=(path,kind,more={})=>({path,what:'changed',minus:1,plus:1,notes:[],old:!['moved','blocked'].includes(kind),clash:[{kind,by:[{revision:7,task:'bt_2',title:'Shipping',by:'laptop'}],old:true,...(kind==='lines'?{regions:[{lines:[2,2],now:'price 3\n',before:'price 1\n',task:'price 2\n'}]}:{})}],...more});
function make(may=true){
  const p=env(['js/ask.js'],{ids:{'diff-dialog':'dialog','close-diff':'button'}});
  p.run(`var opened=[],decided=[],portalMay=()=>${may},boardOpen=async id=>{opened.push(id)},approvalsDecisionOpen=async k=>{decided.push(k)},projectReload=async()=>{opened.push('reload')};notice=(t,e)=>{toasts.push(t)}`);p.load('js/take-out.js');
  p.open=async(what={task:'bt_1'})=>{p.run(`takeOutOpen(${JSON.stringify(what)},async()=>{opened.push('after')})`);await settle()};
  p.text=n=>p.flat(n).replace(/ \| /g,' ').replace(/\s+/g,' ');p.calls=op=>JSON.parse(JSON.stringify(p.run('calls').filter(c=>c[0]===op).map(c=>c[1])));
  p.radio=(path,v)=>{const box=p.walk(p.nodes['take-out-body']).filter(n=>n.tag==='fieldset').find(n=>p.text(n).startsWith(path));return p.walk(box).find(n=>n.tag==='input'&&n.value===v)};
  p.pick=(path,v)=>{const r=p.radio(path,v);r.checked=true;r.onchange()};p.press=async b=>{b.onclick();await settle()};p.make=()=>p.button('take-out-actions','Make the change');
  p.part=t=>{const box=p.document.createElement('div');p.main.append(box);box.append(...p.run('takeOutPart')(t,async()=>{}));return box};
  return p;
}
const T=(take_out,more={})=>({id:'bt_1',kind:'task',status:'done',take_out,...more}),none={out:null,saved:true,waits:null,lead:null,agent:''};
(async()=>{
  /* ---- on a card and in the pop-up ---- */
  let p=make();assert.equal(p.run('takeOutCard')({}),null);assert.equal(p.text(p.run('takeOutCard')({taken_out:{revision:12}})),'Taken back out in revision 12');
  assert(p.button(p.part(T(none)),'Take this work back out'));assert(p.button(p.part(T(none,{kind:'product'})),'Take the whole item back out'));assert.equal(p.part(T(null)).children.length,0,'an older hub');
  for(const s of ['todo','underway'])assert.equal(p.part(T(none,{status:s})).children.length,0,s);assert.equal(p.part(T({...none,saved:false})).children.length,0,'nothing it saved: no button that only says no');
  let b=p.part(T({...none,out:{id:'to_1',revision:12,at:5}}));assert(/Taken back out in revision 12/.test(p.text(b)));p.run("auto=()=>undefined");p.button(b,'Put it back').onclick();await settle();assert.deepEqual(p.calls('take_out_look'),[{back:'to_1'}]);
  b=p.part(T({...none,waits:{change:'change:x',back:false}}));assert(/waits for a yes/.test(p.text(b)));assert.equal(p.button(b,/Take this/),undefined);await p.press(p.button(b,'Open it'));assert.equal(p.run('decided')[0],'change:x');
  assert(/saved together with Lead/.test(p.text(p.part(T({...none,saved:false,lead:{id:'bt_9',title:'Lead'}})))));
  b=make(false).part;p=make(false);assert.equal(p.button(p.part(T(none)),/back/),undefined,'who may not is offered nothing');assert(/revision 4/.test(p.text(p.part(T({...none,out:{id:'x',revision:4,at:1}})))));
  /* ---- a plain one: what goes, what stays, the press ---- */
  p=make();p.run(`auto=op=>op==='take_out_look'?${JSON.stringify(V({later_tasks:1,later:[{id:'bt_2',title:'Shipping',revisions:[6],paths:['a.py']}],stays:{saves:4,same_files:1},uses:['Site uses a.py']}))}:op==='take_out_make'?{made:true,change:'change:n',task:'',files:1}:undefined`);
  await p.open();let s=p.text('take-out-body');for(const w of [/everything saved after it stays/,/a\.py changed back, 2 lines go, 1 line comes back/,/4 later saves stay, 1 of them in the same files/,/1 later task changed the same files: Shipping/,/Used elsewhere: Site uses a\.py/,/deployed already, data in databases/])assert(w.test(s),w+' '+s);
  assert(!/undefined|null|revert|NaN/.test(s),s);assert.equal(p.nodes['take-out-dialog'].attrs['aria-labelledby'],'take-out-title');assert.equal(p.make().disabled,false);
  p.make().onclick();p.make().onclick();await settle();assert.deepEqual(p.calls('take_out_make'),[{task:'bt_1',look:'L1',choices:{}}],'a second press makes no second change');assert.equal(p.run('decided')[0],'change:n');assert(p.run('opened').includes('after'));assert.equal(p.nodes['take-out-dialog'].open,false);assert(/waits for your yes/.test(p.run('toasts')[0]));
  /* ---- clashes: a choice for each, both texts, who did it ---- */
  p=make();p.run(`auto=op=>op==='take_out_look'?${JSON.stringify(V({files:[K('b.py','lines'),K('c.py','moved'),V().files[0]],clashes:2}))}:undefined`);await p.open();s=p.text('take-out-body');
  assert(/2 files need your choice/.test(s)&&/Changed later in revision 7 by Shipping/.test(s)&&/Now price 3/.test(s)&&/Before this work price 1/.test(s),s);assert.equal(p.make().disabled,true);assert(/Choose for 2 more files first/.test(s));
  assert.equal(p.radio('c.py','old').disabled,true,'moved and changed: its old lines cannot come back');assert.equal(p.radio('b.py','old').disabled,false);assert.equal(new Set(p.walk(p.nodes['take-out-body']).filter(n=>n.tag==='input').map(n=>n.name)).size,2);
  p.pick('b.py','old');assert(/Choose for 1 more file first/.test(p.text('take-out-body')));p.pick('c.py','agent');assert.equal(p.make().disabled,false);
  /* ---- the project moved on: the new look, the choice that still fits stays, nothing made ---- */
  p.run(`auto=(op,a)=>op==='take_out_make'?(a.look==='L1'?{changed:true,view:${JSON.stringify(V({look:'L2',files:[K('b.py','lines'),K('d.py','whole')],clashes:2}))}}:{made:true,change:'',task:'bt_5'}):undefined`);
  await p.press(p.make());s=p.text('take-out-body');assert(/looks different now\. Nothing was made/.test(s),s);assert.equal(p.radio('b.py','old').checked,true);assert.equal(p.make().disabled,true);assert.equal(p.run('decided').length,0);
  p.pick('d.py','leave');await p.press(p.make());assert.deepEqual(p.calls('take_out_make')[1],{task:'bt_1',look:'L2',choices:{'b.py':'old','d.py':'leave'}});assert(/An agent gets the rest/.test(p.run('toasts').at(-1)));
  /* ---- everything left as it is; all for an agent at once; a refusal leaves the window usable ---- */
  p=make();p.run(`auto=op=>op==='take_out_look'?${JSON.stringify(V({files:[K('b.py','lines'),K('c.py','whole')]}))}:undefined`);await p.open();await p.press(p.button('take-out-body','Leave all of them as they are'));assert.equal(p.make().disabled,true);assert(/nothing to change/.test(p.text('take-out-body')));
  await p.press(p.button('take-out-body','Let an agent do all of them'));assert.equal(p.make().disabled,false);p.run("auto=op=>{if(op==='take_out_make')throw Error('Not now')}");p.run("run=f=>async()=>{try{await f()}catch(e){notice(e.message,true)}}");p.make().onclick&&await p.run('takeOutMake')().catch(e=>assert.equal(e.message,'Not now'));assert.equal(p.run('takeOutNow').sent,false);assert.equal(p.nodes['take-out-dialog'].open,true);
  /* ---- nothing left, a refusal, a late answer ---- */
  p=make();p.run(`auto=()=>(${JSON.stringify(V({files:[],nothing:true}))})`);await p.open();assert(/taken out already, or later work replaced all of it/.test(p.text('take-out-body')));assert.equal(p.make(),undefined);
  p=make();p.run("auto=()=>{throw Error('The hub knows no save of this task')}");await p.open();assert(/knows no save/.test(p.text('take-out-body')));assert.equal(p.walk(p.nodes['take-out-body'])[1].attrs.role,'alert');
  p=make();await p.open({task:'one'});await p.open({task:'two'});const held=p.run('held').take_out_look;held[1].y(V({title:'Two'}));await settle();held[0].y(V({title:'One'}));await settle();assert(/^Two/.test(p.text('take-out-meta')));
  p.nodes['take-out-dialog'].close();assert.equal(p.run('takeOutNow'),null);
  /* ---- a revision's Changes ---- */
  p=make();p.run("current={id:'p',history:[{revision:4},{revision:5,taken_out:8},{revision:8,takes_out:{id:'to_2',back:false}}]};currentView='detail'");const D=(a,b,restore)=>{p.run('takeOutDiff')({project:'p',a,b,restore});const n=p.nodes['diff-take-out'];return n&&p.html.contains(n)?p.text(n):''};
  assert.equal(D(3,4),'Take this revision back out');assert.equal(D(4,5),'Taken back out in revision 8');assert.equal(D(7,8),'Put it back');assert.equal(D(2,4),'','two revisions at once are not one save');assert.equal(D(0,1),'');assert.equal(D(3,4,3),'','a restore preview keeps its own button');
  D(3,4);p.nodes['diff-take-out'].onclick();await settle();assert.deepEqual(p.calls('take_out_look'),[{project_id:'p',revision:4}]);
  console.log('Take this work back out: mark, pop-up, window, choices, moved on, one press, late answers, revisions');
})().catch(e=>{console.error(e);process.exit(1)});
