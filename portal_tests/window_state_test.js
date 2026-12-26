// node portal_tests/window_state_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.200.0 (UX-SAFETY, UX-STATE; static/js/board.js wlControl and wlRetry) against a stand-in page: an exact 23:59 end round-trips and the
// end of the day is a choice of its own; a window keeps its time zone name; Save runs the dry run first and Cancel sends nothing; a Work Log
// part that failed says so with a Retry that reads only that part.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const make=tag=>{const n=mk(tag);if(tag==='select')Object.defineProperty(n,'value',{get(){return (n.children.find(o=>o.selected)||n.children[0]||{}).value??''},set(v){for(const o of n.children)o.selected=o.value===v}});return n};
let calls=[],answer=true,policy;
const env={el:mk,$:id=>nodes[id],document:{createElement:make},Option:function(t,v){const o=mk('option',t);o.value=v;return o},
  busyHandler:(_,fn)=>fn,run:f=>async()=>f(),askYesNo:async()=>answer,askText:async()=>null,said:[],notice(t){env.said.push(t)},Intl:{DateTimeFormat:()=>({resolvedOptions:()=>({timeZone:'America/Chicago'})})},
  api:async(op,args)=>{calls.push([op,args]);if(op==='control_get')return {state:'on',set:true,policy,running:{board:[],tasks:[],deploys_held_by_policy:[]},history:[]};
    if(op==='control_dry_run')return {summary:'everything by itself',actions:[{words:'Hand board work out',allowed:true,why:'Allowed by the policy'}],window:{set:true,inside:true,next_change:'',zone:'America/Chicago',follows:'local time',next:[{opens:1,closes:2,open_now:true}]},spending:[],stops_met:[],ready_tasks:[]};
    return {}}};
vm.createContext(env);
vm.runInContext(cut('function bField','function bPre')+cut('function wlRetry(','function wlTool(')+cut('const AC_DAYS','// hub 1.176.0'),env);
const base=end=>({actions:{hand_out:true,merge:true,deploy:true},window:{days:[0,1,2,3,4],start:'09:00',end,tz_minutes:-360,tz:'America/Chicago'},spending:{spend_day:0,spend_month:0},stop:{failures_in_row:0,unknown_cost_usd:0,failed_deploy:false}});
const press=(out,label)=>walk(out).find(n=>n.tag==='button'&&n.textContent===label).onclick();
(async()=>{
  // An exact 23:59 stays 23:59; the zone name stays.
  policy=base('23:59');const out=mk('div');await env.wlControl(out,'p1');
  const sent=()=>calls.filter(c=>c[0]==='control_set').map(c=>c[1].policy.window);
  answer=false;calls=[];await press(out,'Save policy');
  same(calls.map(c=>c[0]),['control_dry_run'],'Save runs the dry run first; Cancel sends nothing more');
  assert.equal(calls[0][1].policy.window.end,'23:59');
  assert.equal(calls[0][1].policy.window.tz,'America/Chicago');
  assert(text(out).includes('The next windows')&&text(out).includes('It follows local time (America/Chicago).'));
  answer=true;calls=[];await press(out,'Save policy');
  same(env.said,['Policy saved.'],'and says so (hub 1.307.0)');
  same(sent().map(w=>[w.end,w.tz]),[['23:59','America/Chicago']]);
  // The end of the day is its own choice and saves as 24:00.
  policy=base('24:00');const out2=mk('div');await env.wlControl(out2,'p1');
  const eod=walk(out2).find(n=>n.tag==='label'&&text(n).includes('Until the end of the day')).children[0];
  assert(eod.checked,'24:00 shows as the end of the day');
  calls=[];await press(out2,'Save policy');
  same(sent().map(w=>w.end),['24:00']);
  // A failed Work Log part: its own message and a Retry that reads only it again.
  let reads=0;const part=env.wlRetry('Saved filters',async()=>{reads++},Error('timeout'));
  assert(text(part).includes('Saved filters could not load: timeout. The rest of the Work Log is unaffected.'));
  await walk(part).find(n=>n.tag==='button').onclick();
  assert.equal(reads,1);
  assert(src.includes("catch(e){saved.replaceChildren(wlRetry('Saved filters',drawSaved,e));return}")&&src.includes("wlRetry('How work went',drawPerf,e)"),'the Work Log uses it for its parts');
  console.log('Automation windows: 23:59 round-trips, end of day apart, zone kept, dry run before save, Cancel sends nothing; Work Log parts retry alone');
})().catch(e=>{console.error(e);process.exitCode=1});
