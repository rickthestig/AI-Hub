// node portal_tests/thinking_test.js (hub_tests/thinking_cases.py runs it)
// Hub 1.268.0, static/js/thinking.js on a stand-in page: the rules with Suggest, what is greyed and why, the choice in Add to the board, on a sub agent and in a
// task's pop-up, the line on a card, what a person who may only read sees, an older hub, and a cost that is not known.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wait=async()=>{for(let i=0;i<40;i++)await new Promise(r=>setImmediate(r))};
const KINDS=['planning','small','big','fix','review','readme','routine'];
const ST=(more={})=>({kinds:KINDS.map(id=>({id,title:'Kind '+id,level:''})),step_up:false,steps:['low','medium','high','highest'],agents:['claude','codex','opencode'],needs:'aihub-1.98.0',entries:{},can:true,
  where:[{target:'pc-1',label:'laptop',agent:'claude',name:'Claude Code',ok:true,why:''},{target:'pc-2',label:'old',agent:'claude',name:'Claude Code',ok:false,why:'needs aihub-1.98.0 there'},{target:'pc-1',label:'laptop',agent:'aider',name:'Aider',ok:false,why:'this agent has no such setting'}],...more});
const NONE=ST({can:false,where:[ST().where[1]]});
function make({may=()=>true,state=ST()}={}){
  const calls=[];
  const p=page({globals:{Error,RegExp,String,Object,Array,Number,portalMay:may,countNoun:(n,a,b)=>n+' '+(n===1?a:(b||a+'s')),fmtMoney:x=>'$'+x.toFixed(2),
    busyHandler:(b,fn)=>async()=>{try{await fn()}catch(e){p.env.notice(e.message,true)}},bButton:(t,cls,fn)=>{const b=p.env.el('button',t,cls);b.onclick=p.env.busyHandler(b,fn);return b},
    api:async(op,a)=>{if(op==='thinking_get'){if(!state)throw Error('Unknown operation');return state}calls.push([op,JSON.parse(JSON.stringify(a))]);
      if(op==='thinking_rules_set')return state={...state,kinds:state.kinds.map(k=>({...k,level:a.levels[k.id]})),step_up:a.step_up};return {}}}});
  p.load('js/thinking.js');let drawn=0;
  const put=nodes=>{const box=p.document.createElement('div');p.main.append(box);box.append(...nodes);return box};
  const text=n=>p.walk(n).filter(x=>!x.hidden).map(x=>x.children.length?'':x.textContent).join(' ').replace(/\s+/g,' '),selects=n=>p.walk(n).filter(x=>x.tag==='select'),btn=(n,w)=>p.walk(n).find(x=>x.tag==='button'&&x.textContent===w);
  const off=s=>s.children.filter(o=>o.disabled).map(o=>o.value);
  return {p,calls,put,text,selects,btn,off,part:t=>put(p.env.thinkPart(t,async()=>{drawn++})),drawn:()=>drawn,said:()=>p.env.notices.at(-1)};
}
const T=(thinking,more={})=>({id:'bt_1',kind:'task',status:'todo',handoff:'',thinking,...more});
const V=(more={})=>({own:'',item:'',now:null,next:null,...more});
(async()=>{
  /* ---- 1. the rules: nothing chosen, Suggest fills and saves nothing, Save sends it ---- */
  let t=make(),box=t.put([]);await t.p.env.thinkRules(box);let s=t.selects(box);assert.equal(s.length,7);assert(s.every(x=>!x.value&&!x.disabled));assert.equal(s[0].children[0].textContent,'As set on the computer');assert.equal(s[3].children[0].textContent,'As for its size');
  assert(s.every(x=>x.attrs['aria-label'])&&t.text(box).includes('One step higher after a failed try'));
  t.btn(box,'Suggest').click();same(s.map(x=>x.value),['high','low','medium','','high','low','']);same(t.calls,[]);assert(/not saved yet/.test(t.text(box)));
  s[1].value='medium';t.btn(box,'Save').click();await wait();same(t.calls,[['thinking_rules_set',{levels:{planning:'high',small:'medium',big:'medium',fix:'',review:'high',readme:'low',routine:''},step_up:false}]]);assert(/holds from the next work/.test(t.said()[0]));
  same(t.selects(box).map(x=>x.value),['high','medium','medium','','high','low','']);assert(!/not saved yet/.test(t.text(box)));
  /* ---- 2. no computer can: greyed, with the reason, and a rule that is set can still be taken off ---- */
  t=make({state:{...NONE,kinds:NONE.kinds.map(k=>k.id==='small'?{...k,level:'low'}:k)}});box=t.put([]);await t.p.env.thinkRules(box);s=t.selects(box);same(t.off(s[0]),['low','medium','high','highest']);same(t.off(s[1]),['medium','high','highest']);assert(/it needs aihub-1\.98\.0 there/.test(t.text(box)));assert(t.btn(box,'Suggest').disabled);assert(s[0].attrs['aria-describedby']);
  /* ---- 3. who may only read, and an older hub ---- */
  t=make({may:op=>op==='thinking_get'});box=t.put([]);await t.p.env.thinkRules(box);assert(t.selects(box).every(x=>x.disabled));assert(!t.btn(box,'Save'));assert.equal(t.p.env.thinkField(),null);assert.equal(t.p.env.thinkAgentField(null,()=>({})),null);assert.equal(t.part(T(V())).children.length,0);
  t=make({state:null});box=t.put([]);await t.p.env.thinkRules(box);assert(box.hidden);let f=t.p.env.thinkField();await wait();assert(f.box.hidden);same(f.get(),{});assert.equal(t.part(T(undefined)).children.length,0);assert.equal(t.p.env.thinkCard(T(undefined)),null);
  /* ---- 4. Add to the board ---- */
  t=make();f=t.p.env.thinkField();t.put([f.box]);await wait();same(f.get(),{});t.selects(f.box)[0].value='high';same([f.get(),f.keep()],[{thinking:'high'},'high']);f.put('');same(f.get(),{});same(t.off(t.selects(f.box)[0]),[]);
  t=make({state:NONE});f=t.p.env.thinkField();t.put([f.box]);await wait();same(t.off(t.selects(f.box)[0]),['low','medium','high','highest']);assert(/needs aihub-1\.98\.0 there/.test(t.text(f.box)));
  /* ---- 5. a sub agent: what that computer's agent can ---- */
  t=make();let at={target:'pc-1',agent:'claude'};f=t.p.env.thinkAgentField({thinking:'low'},()=>at);t.put([f.box]);await wait();let sel=t.selects(f.box)[0];assert.equal(sel.value,'low');same(t.off(sel),[]);
  at={target:'pc-2',agent:'claude'};f.look();same(t.off(sel),['medium','high','highest']);assert(/Needs aihub-1\.98\.0 there\./.test(t.text(f.box)));at={target:'',agent:'claude'};f.look();same(t.off(sel),[]);assert(!/Needs/.test(t.text(f.box)));at={target:'pc-1',agent:'aider'};f.look();assert(/This agent has no such setting\./.test(t.text(f.box)));sel.value='';same(f.get(),{thinking:''});
  at={target:'',agent:'copilot'};f.look();assert(/This agent has no such setting\./.test(t.text(f.box)),'one no computer spoke of, and no update helps');assert(!/aihub-/.test(t.text(f.box)));at={target:'',agent:'codex'};f.look();assert(/No computer has said yet/.test(t.text(f.box)));
  /* ---- 6. the card and the pop-up ---- */
  t=make();const card=v=>t.p.env.thinkCard(T(v))?.textContent??null,now=(state,used,level='high')=>({level,state,used,why:'your rule for small tasks',kind:'small',at:1});
  same([card(null),card(V()),card(V({own:'high'})),card(V({next:{level:'low',why:'',kind:'small'}})),card(V({now:now('told','unknown')})),card(V({now:now('ran','medium')})),card(V({now:now('old','set')})),card(V({own:'set'}))],[null,null,'Thinking: high','Thinking: low','Thinking: high','Thinking: medium',null,null]);
  const said=v=>t.text(t.part(T(V(v),{status:'underway',handoff:'h'})));
  assert(/Its last run thinks at high \(your rule for small tasks\)\./.test(said({now:now('ran','high')})));assert(/does not have that, so it thinks at high\./.test(said({now:now('ran','high','highest')})));assert(/needs aihub-1\.98\.0 for it\. It ran as set there/.test(said({now:now('old','set')})));
  assert(/did not take that/.test(said({now:now('refused','set')})));assert(/has no such setting/.test(said({now:now('none','set')})));assert(/That holds/.test(said({now:now('own','set')})));assert(/has not said yet/.test(said({now:now('told','unknown')})));
  let b=t.part(T(V({next:{level:'low',why:'your rule for small tasks',kind:'small'}})));assert(/Next time: low \(your rule for small tasks\)\./.test(t.text(b)));t.selects(b)[0].value='highest';t.btn(b,'Save thinking').click();await wait();same(t.calls.at(-1),['thinking_task_set',{task:'bt_1',level:'highest'}]);assert.equal(t.drawn(),1);
  b=t.part(T(V({item:'high'}),{status:'underway',handoff:'h'}));assert.equal(t.selects(b)[0].children[0].textContent,'As its item (high)');t.btn(b,'Save thinking').click();await wait();assert(/out now goes on as it is/.test(t.said()[0]));
  assert.equal(t.part(T(V(),{status:'done'})).children.length,0);
  /* ---- 7. what each step cost: not known is never $0 ---- */
  same(t.p.env.thinkLedger([{key:'set',attempts:4,known:0,cost:null,looked:4,first:3}]).length,0);same(t.p.env.thinkLedger(undefined).length,0);
  s=t.text(t.put(t.p.env.thinkLedger([{key:'set',attempts:4,known:0,cost:null,looked:4,first:3},{key:'low',attempts:3,known:2,cost:.9,looked:1,first:1},{key:'high',attempts:1,known:1,cost:2,looked:0,first:0}])));
  assert(/As set on the computer 4 3 of 4 tasks Not known Low 3 1 of 1 task About \$0\.90 for 2 of 3 High 1 Nothing finished yet About \$2\.00/.test(s),s);assert(!/\$0\.00/.test(s));
  console.log('Thinking: the rules, Suggest, greyed with a reason, the choices, the card, the pop-up and the costs');
})().catch(e=>{console.error(e);process.exit(1)});
