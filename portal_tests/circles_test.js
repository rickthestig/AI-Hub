// node portal_tests/circles_test.js (hub_tests/circles_cases.py runs it)
// Hub 1.267.0, static/js/circles.js: a run that goes in circles, on a stand-in page: the line on a card, the question with its four ways on, a second press, a
// refusal, what an admin who may not answer sees, a worker no note can reach, a computer that is away, and the choice in Board settings.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wait=async()=>{for(let i=0;i<40;i++)await new Promise(r=>setImmediate(r))};
const NOW=1766300000;
const C=(more={})=>({state:'asked',says:'ran `npm test` 9 times with the same error',waits:true,since:NOW-600,asked:NOW-60,until:NOW+7140,can_note:true,spent:1.32,away:null,kept:[],...more});
const T=(circle,more={})=>({id:'bt_1',kind:'task',status:'needs_you',title:'Tidy',note:'',result:'',circle,...more});
function make({may=()=>true}={}){
  const calls=[],over={},kept=[];
  const p=page({globals:{Error,String,Object,Array,portalMay:may,usageCostMoney:x=>'$'+x.toFixed(2),timeEl:t=>p.env.el('time',(t-NOW)+' s'),costStopKept:id=>{kept.push(id);return p.env.el('details','the change '+id)},
    bButton:(t,cls,fn)=>{const b=p.env.el('button',t,cls);b.type='button';b.onclick=async()=>{try{await fn()}catch(e){p.env.notice(e.message,true)}};return b},
    api:async(op,a)=>{calls.push([op,JSON.parse(JSON.stringify(a))]);if(over[op])return over[op](a);return {}}}});
  p.load('js/circles.js');let drawn=0;
  const part=t=>{const box=p.document.createElement('div');p.main.append(box);box.append(...p.env.circlePart(t,async()=>{drawn++}));return box};
  const text=n=>p.walk(n).map(x=>x.children.length?'':x.textContent).join(' ').replace(/\s+/g,' '),btns=n=>p.walk(n).filter(x=>x.tag==='button'),btn=(n,w)=>btns(n).find(x=>x.textContent===w),all=(n,tag)=>p.walk(n).filter(x=>x.tag===tag);
  return {p,calls,over,kept,part,text,btns,btn,all,drawn:()=>drawn,said:()=>p.env.notices.at(-1)};
}
(async()=>{
  /* ---- 1. on a card: a first sign, what the computer is doing, nothing when it waits (its note says it) or when there is nothing ---- */
  let t=make();const card=c=>t.p.env.circleCard(T(c));
  assert(/May be going in circles: ran npm test 6 times with the same error/.test(t.text(card(C({state:'told',waits:false,says:'ran `npm test` 6 times with the same error'})))));same(t.all(card(C({state:'told',waits:false})),'code').map(x=>x.textContent),['npm test']);
  for(const s of ['pausing','going','noting','moving','stopping'])assert(t.text(card(C({state:s,waits:false}))).length>10,s);
  assert.equal(card(C()),null);assert.equal(card(null),null);assert.equal(card(C({state:'',waits:false,says:''})),null);assert.equal(t.part(T(null)).children.length,0);assert.equal(t.part(T(undefined)).children.length,0,'an older hub');
  /* ---- 2. the question: what, how often, since when, about how much, and until when ---- */
  let b=t.part(T(C())),s=t.text(b);assert(/The agent ran npm test 9 times with the same error/.test(s)&&/It began -600 s , and no file changed/.test(s)&&/about \$1\.32 so far/.test(s)&&/With no answer it is stopped 7140 s/.test(s)&&/comes from the run itself/.test(s),s);
  const box=t.all(b,'section')[0];assert.equal(box.attrs['aria-labelledby'],t.all(b,'h3')[0].id);assert.equal(t.all(b,'label')[0].htmlFor,t.all(b,'textarea')[0].id);same(t.btns(b).map(x=>x.textContent),['Go on','Move to review','Stop','Send a note']);
  assert(!/\$/.test(t.text(t.part(T(C({spent:null}))))),'what is not known is not said');assert(!/loop|snapshot|undefined|null/i.test(s),s);
  /* ---- 3. each way on, once: a second press while the first is on its way does nothing ---- */
  let let_;t.over.circle_answer=()=>new Promise(r=>{let_=r});t.btn(b,'Go on').onclick();assert(t.btns(b).every(x=>x.disabled));let_({});await wait();same(t.calls,[['circle_answer',{task:'bt_1',how:'on'}]]);assert(/not asked about this step again/.test(t.said()[0]));assert.equal(t.drawn(),1);
  t.over.circle_answer=null;for(const [w,how] of [['Move to review','review'],['Stop','stop']]){b=t.part(T(C()));t.btn(b,w).onclick();await wait();same(t.calls.at(-1),['circle_answer',{task:'bt_1',how}])}
  b=t.part(T(C()));const n=t.calls.length;t.btn(b,'Send a note').onclick();await wait();assert.equal(t.calls.length,n);assert(/Write what the agent should do/.test(t.said()[0]));t.all(b,'textarea')[0].value='  Look at the build file. ';t.btn(b,'Send a note').onclick();await wait();same(t.calls.at(-1),['circle_answer',{task:'bt_1',how:'note',note:'Look at the build file.'}]);
  /* ---- 4. refused: said, and the buttons are there again ---- */
  b=t.part(T(C()));t.over.circle_answer=()=>{throw Error('That was answered already')};t.btn(b,'Go on').onclick();await wait();assert(/answered already/.test(t.said()[0]));assert(t.btns(b).every(x=>!x.disabled));
  /* ---- 5. no note there, a computer that is away, an admin who may only read ---- */
  s=t.text(b=t.part(T(C({can_note:false,away:NOW-900}))));assert(/A note can't reach this kind of worker/.test(s)&&/has not been heard from/.test(s));assert.equal(t.all(b,'textarea').length,0);
  const r=make({may:()=>false});b=r.part(T(C()));assert.equal(r.btns(b).length,0);assert(/An owner of this hub decides/.test(r.text(b)));
  /* ---- 6. text from the run stays text; what was taken back can be read ---- */
  b=t.part(T(C({says:'ran `<img src=x onerror=1>` and ` alone 9 times'})));assert.equal(t.all(b,'img').length,0);assert(/<img src=x onerror=1>/.test(t.text(b))&&/` alone/.test(t.text(b)));
  t.part(T(C({state:'',waits:false,says:'',kept:['change:c1']})));same(t.kept,['change:c1']);
  /* ---- 7. the choice ---- */
  const sel=t.p.env.circleSetting('tell');same(sel.children.map(o=>[o.value,o.textContent,!!o.selected]),[['ask','Pause and ask me',false],['tell','Only tell me',true],['off','Do nothing',false]]);
  /* ---- 8. what the choice does, under it, and it follows what is picked (hub 1.269.0) ---- */
  const field=t.p.env.el('label','When an agent goes in circles'),pick=t.p.env.circleSetting('ask');field.append(pick);const part=t.p.env.circleChoice(field,pick,'ask'),about=part.children[1];
  assert(part.children[0]===field);assert.equal(pick.attrs['aria-describedby'],about.id);assert.equal(about.textContent,'When it repeats the same step or error and no file changes, it is paused. With no answer for 2 hours it is stopped.');
  for(const [v,w] of [['tell',/its card says so\. It is never paused\./],['off',/do not look for it/],['ask',/no answer for 2 hours/]]){pick.value=v;t.p.fire(pick,'change');assert.match(about.textContent,w)}
  console.log('Going in circles: the card, the question, its four ways on, refusals, who may answer, and the choice');
})().catch(e=>{console.error(e);process.exit(1)});
