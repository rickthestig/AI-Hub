// node portal_tests/cost_stop_test.js (hub_tests/cost_stops_cases.py runs it)
// Hub 1.257.0, static/js/cost-stop.js: Stop at a price, on a stand-in page: the field in Add to the board, the part in a task's pop-up in each state, Go on,
// the line on a card, what someone who may only read sees, and that nothing shows for a task without a limit or from an older hub.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wait=async()=>{for(let i=0;i<40;i++)await new Promise(r=>setImmediate(r))};
const NOW=1766300000;
const C=(more={})=>({own:2,limits:[{whose:'task',usd:2,spent:1.32,why:''}],at:NOW-20,counting:1,missed:0,bare:'',stopped:null,...more});
const T=(cost,more={})=>({id:'bt_1',kind:'task',status:'underway',title:'Tidy',note:'',result:'',cost,...more});
function make({may=()=>true}={}){
  const calls=[],asks=[],yes=[],over={},prices=[];
  const p=page({globals:{Error,RegExp,String,Object,Array,Number,portalMay:may,countNoun:(n,a,b)=>n+' '+(n===1?a:(b||a+'s')),usageCostMoney:x=>'$'+(Number.isInteger(x)?x:x.toFixed(2)),
    timeEl:t=>p.env.el('time',(NOW-t)+' seconds ago'),plansPrice:m=>{prices.push(m);return p.env.el('button','Set a price')},askYesNo:async o=>{asks.push(o);return yes.shift()??false},
    busyHandler:(b,fn)=>async()=>{b.disabled=true;try{await fn()}catch(e){p.env.notice(e.message,true)}finally{b.disabled=false}},
    bButton:(t,cls,fn)=>{const b=p.env.el('button',t,cls);b.onclick=p.env.busyHandler(b,fn);return b},
    api:async(op,a)=>{calls.push([op,JSON.parse(JSON.stringify(a))]);if(over[op])return over[op](a);return {}}}});
  p.load('js/cost-stop.js');
  let drawn=0;
  const part=t=>{const box=p.document.createElement('div');p.main.append(box);box.append(...p.env.costStopPart(t,async()=>{drawn++}));return box};
  const text=n=>p.walk(n).map(x=>x.children.length?'':x.textContent).join(' ').replace(/\s+/g,' '),btn=(n,w)=>p.walk(n).find(x=>x.tag==='button'&&x.textContent===w),inputs=n=>p.walk(n).filter(x=>x.tag==='input');
  return {p,calls,asks,yes,over,prices,part,text,btn,inputs,drawn:()=>drawn,said:()=>p.env.notices.at(-1)};
}
(async()=>{
  /* ---- 1. Add to the board: empty is no limit, an odd amount is refused in words ---- */
  let t=make(),f=t.p.env.costStopField(),input=t.inputs(f.box)[0];
  assert(t.text(f.box).includes('At list prices. On a plan this is not money')&&t.text(f.box).includes('It can go a little over'));assert.equal(input.attrs['aria-describedby'],'cost-stop-hint');
  same(f.get(),{});input.value='2.5';same(f.get(),{stop_at:2.5});for(const bad of ['0','0.05','1001','-1','abc']){input.value=bad;assert.throws(()=>f.get(),/from \$0\.10 to \$1,000/,bad)}
  assert.equal(make({may:()=>false}).p.env.costStopField(),null);
  /* ---- 2. nothing without a limit but the field; nothing at all where there is nothing to do ---- */
  let b=t.part(T(null));assert(!/About|about \$|\$0/.test(t.text(b)),t.text(b));assert.equal(t.inputs(b).length,1);
  assert.equal(t.part(T(undefined)).children.length,0,'an older hub');assert.equal(t.part(T(null,{status:'done'})).children.length,0);assert.equal(make({may:()=>false}).part(T(null)).children.length,0);
  /* ---- 3. a limit while it runs; an item's; a group's; nothing counted is never $0 ---- */
  let s=t.text(t.part(T(C())));assert(/About \$1\.32 of \$2, counted 20 seconds ago/.test(s),s);
  s=t.text(t.part(T(C({own:null,limits:[{whose:'item',usd:5,spent:3,why:''}],missed:2}))));assert(/All tasks of its item: about \$3 of \$5/.test(s)&&/2 runs are not in it: nobody counted them/.test(s),s);
  s=t.text(t.part(T(C({own:null}))));assert(/Its task group: about/.test(s),s);
  s=t.text(t.part(T(C({at:null,limits:[{whose:'task',usd:2,spent:0,why:''}]}))));assert(/Nothing was counted yet, of \$2/.test(s)&&!/\$0/.test(s),s);
  s=t.text(t.part(T(C({bare:'gpt-9'}))));assert(/gpt-9 has no price, so what it used is not in this figure/.test(s)&&/Set a price/.test(s),s);assert.equal(t.prices.at(-1),'gpt-9');
  s=t.text(t.part(T(C({at:null}),{status:'todo',note:'Waits for Codex on laptop: sky-2 has no price, and it has a price limit'})));assert(/A model without a price can't keep a limit/.test(s),s);assert.equal(t.prices.at(-1),'sky-2');
  s=t.text(t.part(T(C({at:null}),{status:'todo',note:'laptop needs aihub-1.97.0 to keep its price limit'})));assert(/Run aihub\.py update there/.test(s),s);
  s=t.text(t.part(T(C({bare:'gpt-9',limits:[{whose:'task',usd:2,spent:0,why:''}]}))));assert(/Nothing with a price was counted yet, of \$2/.test(s)&&!/\$0/.test(s),s);
  assert(!/at most|never more/i.test(s));
  /* ---- 4. set it, and take it off ---- */
  b=t.part(T(C()));assert.equal(t.inputs(b)[0].value,'2');t.inputs(b)[0].value='3';t.btn(b,'Save limit').click();await wait();same(t.calls.at(-1),['cost_limit_set',{task:'bt_1',usd:3}]);assert(/stops at about \$3/.test(t.said()[0]));assert.equal(t.drawn(),1);
  t.inputs(b)[0].value='';t.btn(b,'Save limit').click();await wait();same(t.calls.at(-1),['cost_limit_set',{task:'bt_1',usd:0}]);
  const n=t.calls.length;t.inputs(b)[0].value='5000';t.btn(b,'Save limit').click();await wait();assert.equal(t.calls.length,n);assert(t.said()[1],'an error is said');
  /* ---- 5. stopped: go on with some more, the same amount filled in ---- */
  const over=T(C({counting:0,limits:[{whose:'task',usd:2,spent:2.1,why:'x'}],stopped:{usd:2,spent:2.1,at:NOW,bare:''}}),{status:'needs_you',result:'So far',note:'Stopped at about $2.10, your limit was $2'});
  b=t.part(over);s=t.text(b);assert(/It stopped at about \$2\.10\. Let it use some more, look at the work first, or leave it here\./.test(s)&&/above, under Result/.test(s),s);assert.equal(t.inputs(b)[0].value,'2');
  t.over.cost_go_on=()=>({went:['bt_1']});t.btn(b,'Go on').click();await wait();same(t.calls.at(-1),['cost_go_on',{task:'bt_1',usd:2}]);assert(/It goes on, with about \$2 more/.test(t.said()[0]));
  t.over.cost_go_on=()=>({went:['a','b','c']});t.btn(b,'Go on').click();await wait();assert(/3 go on, with about \$2 more for all of them/.test(t.said()[0]));
  const m=t.calls.length;t.inputs(b)[0].value='';t.btn(b,'Go on').click();await wait();assert.equal(t.calls.length,m);assert(/Say how much more/.test(t.said()[0]));
  s=t.text(t.part(T(C({bare:'gpt-9',stopped:{usd:2,spent:.2,at:NOW,bare:'gpt-9'}}),{status:'needs_you'})));assert(/It stopped because gpt-9 has no price\. Set one/.test(s),s);
  /* ---- 5b. finished work whose review waits, work that is not begun, a limit that was taken off: Go on is there each time and says what is true ---- */
  const gone=(more,at={},c={})=>{const x=t.part(T(C({own:null,counting:0,limits:[{whose:'item',usd:1,spent:1.2,why:'x'}],stopped:{usd:1,spent:1.2,at:NOW,bare:'',done:false,waits:false,...more},...c}),{status:'needs_you',result:'All of it.',...at}));assert(t.btn(x,'Go on'),t.text(x));return x};
  assert(/About \$1\.20 was used when its work was done\. Only the review waits/.test(s=t.text(gone({done:true})))&&!/Nothing of it was saved/.test(s),s);
  assert(/About \$1\.20 of \$1 is used, so nothing more starts/.test(s=t.text(gone({waits:true,at:null},{status:'todo',result:''}))),s);assert(t.btn(gone({done:true},{kind:'product',status:'underway'}),'Go on'));
  b=gone({},{},{limits:[]});assert(/It has no limit any more/.test(t.text(b))&&t.inputs(b).length===1,'only the field for a new limit');t.over.cost_go_on=()=>({went:['bt_1'],more:0});t.btn(b,'Go on').click();await wait();assert.equal(t.said()[0],'It goes on.');assert.equal(t.p.env.costStopCard(T(C({limits:[],stopped:{usd:1,spent:1,at:1,bare:''}}),{status:'needs_you'})),null);
  /* ---- 5c. a run that is not counted is said plainly, on the card, in the pop-up and when saved; and can be started again ---- */
  const loose=T(C({at:null,counting:0,limits:[{whose:'task',usd:1,spent:0,why:'',bare:''}],loose:['laptop needs aihub-1.97.0']}));b=t.part(loose);s=t.text(b);assert(/The run that is out now is not counted: laptop needs aihub-1\.97\.0\. The limit holds from the next one\./.test(s),s);
  assert.equal(t.p.env.costStopCard(loose).textContent,'Not counted now: from its next run on it stops at about $1');t.over.cost_limit_set=()=>({loose:['x']});t.btn(b,'Save limit').click();await wait();assert(/The run that is out now is not counted, so it stops at about \$2 from the next one on/.test(t.said()[0]),t.said()[0]);delete t.over.cost_limit_set;
  t.yes.push(true);t.btn(b,'Start it again').click();await wait();same(t.calls.at(-1),['board_task_set',{id:'bt_1',restart:true}]);assert(!t.btn(t.part({...loose,kind:'product'}),'Start it again'));
  /* ---- 5d. the unfinished change that was taken back is there to read ---- */
  t.over.review_diff=()=>({files:[{path:'a.txt',diff:'+half',truncated:false}],conflicts:[]});b=t.part(T(C({kept:['change:1a']})));const kept=t.p.walk(b).find(x=>x.tag==='details');kept.open=true;await kept.ontoggle();await wait();assert(/a\.txt \+half/.test(t.text(kept)),t.text(kept));same(t.calls.at(-1),['review_diff',{id:'change:1a'}]);
  /* ---- 6. an auditor reads the figure and is offered nothing to press ---- */
  const a=make({may:op=>op==='cost_view'});b=a.part(over);assert(/About \$2\.10 of \$2/.test(a.text(b)));assert.equal(a.inputs(b).length,0);assert(!a.p.walk(b).some(x=>x.tag==='button'));
  /* ---- 7. the card: one short line, the limit that is nearest, and nothing twice ---- */
  const card=x=>{const c=t.p.env.costStopCard(x);return c&&c.textContent};
  assert.equal(card(T(C())),'About $1.32 of $2 used');assert.equal(card(T(C({limits:[{whose:'task',usd:2,spent:.2},{whose:'item',usd:5,spent:4}]}))),'About $4 of $5 used by its item');
  assert.equal(card(T(C({at:null}))),'Stops at about $2');assert.equal(card(over),null,'its note says it');assert.equal(card(T(null)),null);assert.equal(card(T(C(),{status:'done'})),null);
  /* ---- 8. count board work: asked first, with what it changes ---- */
  let again=0;const c=t.p.env.costStopCount(async()=>{again++}),k=t.calls.length;t.p.main.append(c);c.click();await wait();assert.equal(t.calls.length,k);assert(/budgets and the spending caps/.test(t.asks.at(-1).text));
  t.yes.push(true);c.click();await wait();same(t.calls.at(-1),['cost_count_set',{on:true}]);assert.equal(again,1);
  console.log('cost stop: ok');
})().catch(e=>{console.error(e);process.exit(1)});
