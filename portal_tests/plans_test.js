// node portal_tests/plans_test.js (hub_tests/plans_cases.py runs it)
// Hub 1.256.0, static/js/plans.js: Does my plan pay off?, on a stand-in page with a made-up hub: what each state says and what it never says, adding and
// changing a plan with a second question for the computers, Remove with Undo, an auditor's page, a price that is missing, and answers that come late.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wait=async()=>{for(let i=0;i<40;i++)await new Promise(r=>setImmediate(r))};
const P=(more={})=>({start:'2026-12-04',end:'2027-01-04',days:31,gone:19,running:true,cost:412.3,tokens:3e6,unpriced_tokens:0,unpriced:[],computers:3,silent:0,why:[],times:4.12,state:'worth',...more});
const B=(start,end,more)=>P({start,end,running:false,gone:30,days:30,...more});
const PLAN=(more={})=>({id:'pl_1',name:'Claude Max',agent:'claude',agent_name:'Claude Code',usd:100,day:4,keys:[],person:'',person_name:'',board:0,left:[],now:P(),before:[],...more});
function make({may=()=>true,mode='single',people=[]}={}){
  const calls=[],asks=[],replies=[],undone=[];
  const hub={plans:[],mode,agents:[{id:'claude',name:'Claude Code'},{id:'codex',name:'Codex'}],keys:[{id:'k1',label:'laptop'},{id:'k2',label:'desk'}],people,tz_minutes:0,keep_days:400};
  const over={};
  const p=page({globals:{Error,RegExp,String,Object,Array,Number,encodeURIComponent,portalMay:may,countNoun:(n,a,b)=>n+' '+(n===1?a:(b||a+'s')),fmtMoney:(x,o)=>o&&o.under&&x>0&&x<.01?'under $0.01':'$'+(Number.isInteger(x)?x:x.toFixed(2)),
    fmtDate:t=>'day '+t,fmtTime:t=>'time '+t,undoText:(n,v)=>v+' '+n,undoOffer:(t,g,after)=>undone.push([t,g.undo,after]),askForm:async o=>{asks.push(o);return replies.shift()??null},openHubSettings:(...a)=>calls.push(['settings',a]),popupCloseAll:()=>calls.push(['close']),
    busyHandler:(b,fn)=>async()=>{b.disabled=true;try{await fn()}catch(e){p.env.notice(e.message,true)}finally{b.disabled=false}},
    api:async(op,a)=>{calls.push([op,JSON.parse(JSON.stringify(a||{}))]);if(over[op])return over[op](a);if(op==='plan_worth')return JSON.parse(JSON.stringify(hub));if(op==='plan_delete'){hub.plans=[];return {undo:'u1'}}return {}}}});
  p.load('js/usage-cost.js');p.load('js/plans.js');
  const box=p.document.createElement('div');p.main.append(box);p.env.plansMount(box);
  const text=n=>p.walk(n||box).map(x=>x.children.length?'':x.textContent).join('').replace(/\s+/g,' '),btn=w=>{const b=p.walk(box).find(x=>x.tag==='button'&&x.textContent===w);assert(b,'no '+w+' in '+text());return b};
  return {p,hub,calls,asks,replies,undone,over,box,text,btn,read:async()=>{await p.env.plansRefresh();await wait()},show:async(...plans)=>{hub.plans=plans;await p.env.plansRefresh();await wait();return text()},last:op=>calls.filter(c=>c[0]===op).pop()[1],said:re=>p.env.notices.some(n=>re.test(n[0]))};
}
(async()=>{
  /* ---- 1. nothing yet: what it is for, and one button ---- */
  let t=make();await t.read();assert(t.text().includes('What do you pay for a plan? Add it and see what the same work would have cost by use.'));
  /* ---- 2. a verdict, what is not in it, and the periods before ---- */
  let s=await t.show(PLAN({board:14,left:[{meter:'seven_day',left:61.6,resets:t.p.env.Date.now()/1000+3*86400,at:1},{meter:'five_hour',left:9,resets:t.p.env.Date.now()/1000+3600,at:1}],now:P({unpriced_tokens:2.1e6,tokens:3e7,unpriced:[{model:'sky-2',tokens:2.1e6}]}),
    before:[B('2026-11-04','2026-12-04',{state:'less',cost:60,times:.6}),B('2026-10-04','2026-11-04',{state:'none',cost:0,times:null}),B('2026-09-04','2026-10-04',{state:'unknown',why:['silent'],silent:17,times:null})]}));
  assert(/Claude MaxClaude Code, \$100 a month/.test(s),s);assert(/Since December 4: about \$412\.30 of work at list prices, 4\.1 times what you pay\./.test(s),s);
  assert(s.includes('Counted from 3 computers. Not counted: 14 runs of board work, 2.1M tokens of models without a price (sky-2) Set a price. By use you might have used less, or a cheaper model.'),s);
  assert(/7-day limit: 62% left, back on day/.test(s)&&/5-hour limit: 9% left, back at time/.test(s),s);assert(/about \$60 ?0\.6 times/.test(s)&&s.includes('Nothing reported')&&s.includes('Too little known')&&s.includes('Nothing was reported on 17 days in a row, of 30.'),s);
  assert(!/cancel|forecast|should|save money/i.test(s),'no advice');
  t.btn('Set a price').click();await wait();same(t.calls.slice(-2),[['close'],['settings',['usage','usage-cost-limits']]]);
  /* ---- 3. not there yet, too little known, nothing reported: never a zero and never a verdict ---- */
  s=await t.show(PLAN({now:P({state:'early',cost:31,times:.31})}));assert(s.includes('About $31 of work for $100 so far, 19 of 31 days gone.')&&!/times/.test(s),s);assert(!t.p.walk(t.box).some(n=>n.tag==='table'),'no table of periods with nothing in them');
  s=await t.show(PLAN({now:P({state:'unknown',why:['unpriced','silent'],silent:12,unpriced_tokens:2e6,unpriced:[{model:'gpt-9',tokens:2e6}],times:null})}));
  assert(s.includes('Too little is known since December 4 to say. 2.0M of 3.0M tokens are of models without a price, most of them gpt-9.')&&s.includes('Nothing was reported on 12 days in a row, of 19 days gone.'),s);assert(!/\$412/.test(s)&&!/times/.test(s));
  s=await t.show(PLAN({now:P({state:'none',cost:0,tokens:0,computers:0,times:null})}));assert(s.includes('Nothing was reported since December 4.')&&!s.includes('$0')&&!s.includes('Counted from'),s);
  s=await t.show(PLAN({usd:2000,now:P({state:'gone',cost:0,times:null})}));assert(s.includes('keeps token reports for 400 days'),s);
  s=await t.show(PLAN({now:P({state:'shared',cost:300,times:null,shared:['Max Ben'],together:{usd:200,times:1.5}}),before:[B('2026-11-04','2026-12-04',{state:'shared',cost:150,times:null,shared:['Max Ben','Team plan']})]}));
  assert(s.includes('About $300 of work since December 4, also counted for Max Ben. Together you pay $200, and it is 1.5 times that.')&&s.includes('about $150Also counted for Max Ben and Team plan')&&!/what you pay|null/.test(s),s);
  s=await t.show(PLAN({now:P({state:'shared',cost:300,times:null,shared:['Max Ben'],together:null})}));assert(s.includes('So nothing can be said for this plan alone. Choose its computers'),s);
  t.replies.push(null);t.btn('Choose its computers').click();await wait();assert.equal(t.asks.at(-1).fields.find(f=>f.name==='some').value,true,'Only some is picked already');
  /* ---- 4. add: all computers in one question, some of them in a second one ---- */
  t=make();await t.read();t.replies.push({name:' Codex Pro ',agent:'codex',usd:'20',day:'9',some:false});t.btn('Add a plan').click();await wait();same(t.last('plan_set'),{name:'Codex Pro',agent:'codex',usd:20,day:9,keys:[],person:''});assert(!t.asks[0].fields.some(f=>f.name==='person'));
  t.replies.push({name:'A',agent:'claude',usd:'20',day:'9',some:true},{k0:false,k1:true});t.btn('Add a plan').click();await wait();same(t.last('plan_set').keys,['k2']);
  const n=t.calls.filter(c=>c[0]==='plan_set').length;t.replies.push({name:'A',agent:'claude',usd:'20',day:'9',some:true},{k0:false,k1:false});t.btn('Add a plan').click();await wait();assert.equal(t.calls.filter(c=>c[0]==='plan_set').length,n);assert(t.said(/No computer was ticked/));
  t.replies.push({name:'A',agent:'claude',usd:'20',day:'9',some:true});t.btn('Add a plan').click();await wait();assert.equal(t.calls.filter(c=>c[0]==='plan_set').length,n,'cancelled at the second question');
  /* ---- 5. change: what is there is filled in, a removed computer can stay; Remove with Undo ---- */
  await t.show(PLAN({keys:[{id:'gone',label:'old laptop'}]}));assert(t.text().includes('Counts old laptop.'));t.replies.push({name:'Claude Max',agent:'claude',usd:'90',day:'4',some:true},{k0:true,k1:false,k2:true});t.btn('Change').click();await wait();
  same(t.asks.at(-2).fields.map(f=>f.value),['Claude Max','claude','100','4',true]);same(t.last('plan_set'),{name:'Claude Max',agent:'claude',usd:90,day:4,keys:['k1','gone'],person:'',id:'pl_1'});
  t.btn('Remove').click();await wait();same(t.last('plan_delete'),{id:'pl_1',undo:true});same(t.undone[0].slice(0,2),['Removed Claude Max','u1']);assert(t.text().includes('What do you pay'));
  /* ---- 6. several people; a page that only reads; a late answer; a hub without it ---- */
  t=make({mode:'multi',people:[{id:'u1',name:'Sam'}]});await t.read();t.replies.push({name:'A',agent:'claude',usd:'20',day:'9',some:false,person:'u1'});t.btn('Add a plan').click();await wait();assert.equal(t.last('plan_set').person,'u1');
  s=await t.show(PLAN({person:'u1',person_name:'Sam'}));assert(s.includes("Counts Sam's computers."));
  t=make({may:op=>op==='plan_worth'});s=await t.show(PLAN({now:P({unpriced_tokens:10,unpriced:[{model:'x',tokens:10}]})}));assert(!t.p.walk(t.box).some(x=>x.tag==='button'),'an auditor reads, and is offered nothing to press');
  t=make();let first;t.hub.plans=[PLAN({name:'Old'})];t.over.plan_worth=()=>new Promise(y=>{first=y});const slow=t.p.env.plansRefresh();delete t.over.plan_worth;await t.show(PLAN({name:'New'}));first({...t.hub,plans:[PLAN({name:'Old'})]});await slow;await wait();assert(t.text().includes('New')&&!t.text().includes('Old'));
  t.over.plan_worth=()=>{throw Error('Unknown operation')};await t.read();assert(t.p.nodes.plans.hidden);
  t=make();t.over.plan_worth=()=>{throw Error('no line')};await t.read();assert(t.text().includes('could not be read: no line'));
  /* ---- 7. board work that is not counted: one button to count it, and not once it is (1.257.0, cost-stop.js) ---- */
  t=make();t.p.load('js/cost-stop.js');await t.show(PLAN({board:2}));t.btn('Count it from now on');t.hub.counting=true;s=await t.show(PLAN({board:2}));assert(s.includes('2 runs of board work')&&!s.includes('Count it from now on'),s);
  console.log('plans: ok');
})().catch(e=>{console.error(e);process.exit(1)});
