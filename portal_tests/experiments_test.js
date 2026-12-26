// node portal_tests/experiments_test.js (hub_tests/experiments_cases.py runs it)
// Hub 1.324.0: Experiments (static/js/experiments.js) on a stand-in page: the plan that is made from what is typed and back, nothing runs before a yes, what a
// result shows (words as text, a strip per setting, the table), the limit asked for when it stopped at one, and late answers.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
function page(){
  const p=env([],{now:Date.now(),ids:{box:'div','ptool-dialog':'dialog'},pre:"var window=globalThis;var portalMay=()=>true;var said=[],copied=[],opened=[],timers=[];async function copyText(t){copied.push(t);return true}async function boardOpen(id){opened.push(id)}"});
  p.nodes['ptool-dialog'].append(p.nodes.box);p.nodes['ptool-dialog'].open=true;p.load('js/experiments.js');p.run("notice=(t,bad)=>{said.push([t,!!bad])};setTimeout=(f,ms)=>{timers.push([f,ms]);return timers.length};clearTimeout=n=>{if(timers[n-1])timers[n-1][0]=null}");return p;
}
const CAN={project:'p',revision:4,kinds:[{id:'command',title:'A command'},{id:'question',title:'A question'},{id:'task',title:'A task'}],computers:[{key:'k1',label:'desk',online:false},{key:'k2',label:'lab',online:true}],checks:['train'],writers:[{id:'pc|ollama|a',label:'a on lab (stays on that computer)',local:true},{id:'pc|claude|',label:'Claude Code on lab (uses your plan)'}],
  agents:[{id:'ag1',label:'one'}],tasks:[{id:'bt1',title:'README'}],hows:[{id:'answer',title:'The expected one'},{id:'has',title:'Contains'}],limits:{},experiments:[{id:'xp_1',name:'Old <b>one</b>',state:'running',over:2,runs:8,wait:'Waiting for lab'}]};
const LAST=plan=>({ok:true,problem:'',runs:12,combinations:4,each:6,guess:{usd:0.12,seconds:1200,basis:['earlier runs'],unknown:[]},notes:['Seeds are written down.'],plan:{limits:{usd:1},repeats:3,compare:'style',measures:[{name:'right'}],factors:[{name:'model',levels:[{label:'a on lab'}]},{name:'style',levels:[{label:'x'},{label:'y'}]}]}});
const T=(i,label,vs)=>({i,label,runs:3,done:vs.length,failed:3-vs.length,lost:0,open:0,measures:{right:{n:vs.length,mean:.5,ci:[.2,.8],text:'0.5 ± 0.1'}},points:vs.map((v,k)=>({v,text:String(v),run:`xt_${i}${k}`,round:k+1}))});
const VIEW={id:'xp_1',project:'p',name:'Does it <i>help</i>?',state:'done',why:'',wait:'',started:1,fingerprint:'abc',limits:{usd:1,hours:24},log:[{at:1,text:'Started.'}],plan:{question:'Q',expect:'',what:{kind:'question',text:'T'},factors:[{name:'style',levels:[{label:'x'},{label:'y'}]}],repeats:3,seed:1,main:'right',better:'higher'},fixed:{},count:{waiting:0,sent:0,running:0,done:5,failed:1,lost:0},runs:6,repeats:3,spent:.02,unknown_cost:0,ahead:{},
  measures:[{name:'right',title:'right',main:true}],table:[T(0,'x',[0,1,.5]),T(1,'y',[.4,.6])],chart:{low:0,high:1,ticks:[{at:0,text:'0'},{at:1,text:'1'}]},says:['No clear difference between y and x.'],notes:['1 of 6 runs gave no result.'],trials:[{id:'xt_00',place:1,combo:0,round:1,seed:1,state:'done',why:'',tries:0,finished:2},{id:'xt_12',place:6,combo:1,round:3,seed:3,state:'failed',why:'boom',tries:1,finished:3}]};
(async()=>{
  const p=page(),box=p.nodes.box,answers={experiment_list:()=>CAN,experiment_check:a=>LAST(a.plan)};p.env.answer_=(op,a)=>{const f=answers[op];return typeof f==='function'?f(a):f};p.run('auto=(op,a)=>answer_(op,a)');
  const press=async label=>{const b=p.button(box,label);assert(b&&!b.disabled,label+' in '+p.flat(box));p.fire(b,'click');await settle()},sent=op=>p.run(`calls.filter(c=>c[0]==='${op}').map(c=>JSON.parse(JSON.stringify(c[1])))`),last=()=>p.run('said[said.length-1]'),type=(id,v)=>{const n=p.nodes[id];assert(n,id);n.value=v;n.oninput()},tick=async()=>{const t=p.run('timers.splice(0)');for(const [f] of t)if(f)await f();await settle()};
  p.run("xpInto($('box'),'p')");await settle();let t=p.flat(box);assert.match(t,/Old <b>one<\/b>/);assert.match(t,/2 of 8 runs · Waiting for lab/);
  // The form. A question first, since a model is there; the plan is made from what is typed.
  await press('New experiment');type('xp-question','Which style?');type('xp-text','{style}: {sum}');type('xp-f-0','style');type('xp-l-0','x\n\n y ');await press('Add something that varies');assert.equal(p.nodes['xp-question'].value,'Which style?');type('xp-f-1','sum');type('xp-l-1','a => b => 4\nplain');type('xp-repeats','3');await tick();
  let plan=sent('experiment_check').pop().plan;same(plan.what,{kind:'question',text:'{style}: {sum}'});same(plan.factors,[{name:'model',levels:[{value:'pc|ollama|a',label:'a on lab'}]},{name:'style',levels:[{value:'x'},{value:'y'}]},{name:'sum',levels:[{value:'a => b',expected:'4'},{value:'plain'}]}]);same([plan.repeats,plan.limits,plan.measures],[3,{usd:1,no_usd:false,hours:24},[{name:'right',how:'answer'}]]);
  t=p.flat(box);assert.match(t,/12 runs/);assert.match(t,/4 combinations, 3 times each. About \$0.12, going by earlier runs. About 20 minutes. It stops at \$1/);assert.match(t,/Seeds are written down/);
  same(p.run(`xpLevels('one\\ntwo\\n---\\nthree\\n',false)`),[{value:'one\ntwo'},{value:'three'}]);
  // There and back: a draft opens as it was typed.
  same(p.run(`JSON.stringify(xpPlan(xpFormOf({can:${JSON.stringify(CAN)}},JSON.parse(${JSON.stringify(JSON.stringify(plan))}),'')).factors.map(f=>[f.name,f.levels.map(l=>l.value+(l.expected||''))]))`),JSON.stringify([['model',['pc|ollama|a']],['style',['x','y']],['sum',['a => b4','plain']]]));
  // A plan that can't be: said in the form, and nothing starts.
  answers.experiment_check=()=>({ok:false,problem:'Choose at least one model'});await press('Start');assert.match(last()[0],/Choose at least one model/);assert.equal(sent('experiment_save').length,0);answers.experiment_check=a=>LAST(a.plan);
  p.run('answer=async()=>false');await press('Start');assert.equal(sent('experiment_start').length,0);assert.match(p.run('asked[asked.length-1].title'),/Start 12 runs\?/);
  // Closed and opened again: what was typed is still there.
  await press('Back to the list');await press('Go on with the new one');assert.equal(p.nodes['xp-l-0'].value,'x\n\n y ');
  answers.experiment_save=()=>({id:'xp_1'});answers.experiment_start=()=>VIEW;p.run('answer=async()=>true');await press('Run one first');same(sent('experiment_start')[0],{id:'xp_1',one:true});
  // The result: words as text, a dot a run, the table, the runs.
  t=p.flat(box);assert.match(t,/Does it <i>help<\/i>\?/);assert.match(t,/Done: 6 of 6 runs. 1 failed. \$0.02 used/);assert.match(t,/No clear difference between y and x/);assert.match(t,/2 of 3, 1 failed/);assert.match(t,/0.5 ± 0.1/);
  const strips=box.querySelectorAll('.xp-dot');assert.equal(strips.length,5);assert.equal(strips[2].style.left,'50.00%');assert.equal(box.querySelectorAll('.xp-ci')[0].style.width,'60.00%');
  answers.experiment_run_get=()=>({settings:[{name:'style',label:'y'}],seed:3,facts:{seed:'not given',model:'m'},seconds:1.5,cost:0,output:'<b>raw</b>',tries:[{state:'lost',why:'Docker'}],task:''});await press('Look');t=p.flat(box);assert.match(t,/<b>raw<\/b>/);assert.match(t,/seed 3 \(this model takes none\)/);assert.match(t,/Earlier: did not run. Docker/);
  await press('Try the 1 without a result again');same(sent('experiment_go_on')[0],{id:'xp_1',again:true});
  // Stopped at the limit: Go on asks for a new one.
  answers.experiment_get=()=>({...VIEW,state:'paused',why:'The limit of $1.00 is reached.',count:{...VIEW.count,done:2,waiting:3}});answers.experiment_go_on=()=>({...VIEW,state:'running',count:{...VIEW.count,done:2,waiting:3}});await press('Back to the list');await press('Open');p.run("answer=async()=>'5'");await press('Go on');same(sent('experiment_go_on').pop(),{id:'xp_1',limits:{usd:5,no_usd:false,hours:24}});
  assert(p.button(box,'Stop'));assert(!p.button(box,'Add runs'));
  // While it runs it is asked for again, and closed it is not.
  let n=sent('experiment_get').length;await tick();assert.equal(sent('experiment_get').length,n+1);p.nodes['ptool-dialog'].open=false;await tick();n=sent('experiment_get').length;await tick();assert.equal(sent('experiment_get').length,n);p.nodes['ptool-dialog'].open=true;
  // An answer that was asked for before a press does not draw over what the press brought.
  await press('Go on');let free;answers.experiment_get=()=>new Promise(r=>{free=()=>r({...VIEW,state:'running',count:{...VIEW.count,done:3,waiting:2}})});const slow=p.run('timers.splice(0)').map(([f])=>f&&f());answers.experiment_stop=()=>({...VIEW,state:'paused',why:'You stopped it.',count:{...VIEW.count,done:2,waiting:3}});await press('Stop');free();await Promise.all(slow);await settle();assert.match(p.flat(box),/Stopped: 3 of 6/);
  // A run's number beside it in the list.
  assert.match(p.flat(box),/done · right 0 /);
  // A draft with an agent that is gone can still be unticked; two drafts and the new one keep their own words; a measure that decides keeps deciding under a new name.
  answers.experiment_get=()=>({state:'draft',plan:{question:'Draft one',what:{kind:'question',text:'t'},factors:[{name:'model',levels:[{value:'pc|gone|big'}]},{name:'long',levels:[{value:'a\nb'}]}],measures:[{name:'right',how:'answer'}],main:'right',limits:{}}});
  p.run("$('box')._xp=null;xpKept.clear()");p.run("xpInto($('box'),'p')");await settle();await press('New experiment');type('xp-question','Mine');await press('Back to the list');await press('Open');assert.equal(p.nodes['xp-question'].value,'Draft one');assert.match(p.flat(box),/gone big \(not there now\)/);
  type('xp-n-0','good');await tick();plan=sent('experiment_check').pop().plan;same([plan.main,plan.factors[1].levels],['good',[{value:'a\nb'}]]);await press('Back to the list');await press('Go on with the new one');assert.equal(p.nodes['xp-question'].value,'Mine');await press('Back to the list');await press('Open');assert.equal(p.nodes['xp-n-0'].value,'good');p.run('xpKept.clear()');
  // The other kinds.
  p.run("$('box')._xp=null");p.run("xpInto($('box'),'p')");await settle();await press('New experiment');p.nodes['xp-kind'].value='command';p.nodes['xp-kind'].onchange();await settle();type('xp-f-0','rate');type('xp-l-0','0.1\n0.5');type('xp-fields','accuracy, loss');await tick();plan=sent('experiment_check').pop().plan;same([plan.what.check,plan.what.host,plan.what.minutes,plan.what.usd_each,plan.measures],['train','k2',30,null,[{name:'accuracy'},{name:'loss'}]]);assert.match(p.flat(box),/--rate \{rate\} --seed \{seed\}/);
  p.nodes['xp-kind'].value='task';p.nodes['xp-kind'].onchange();await settle();for(const id of ['xp-t-bt1','xp-a-ag1']){p.nodes[id].checked=true;p.nodes[id].onchange()}await tick();plan=sent('experiment_check').pop().plan;same([plan.what.tasks,plan.factors[0]],[['bt1'],{name:'agent',levels:[{value:'ag1',label:'one'}]}]);
  console.log('ok');
})().catch(e=>{console.error(e);process.exit(1)});
