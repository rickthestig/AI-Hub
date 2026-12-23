// node portal_tests/calendar_feed_test.js (hub_tests/calendar_feed_cases.py runs it, also against a real hub over HTTP)
// Hub 1.255.0 (static/js/calendar-feed.js): off until made, what it says before, the address shown once with where to paste it, names, a new address,
// off; answers that come late or while the pop-up is closed; a hub at a private address; who may not.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const off={on:false,names:false,made:null,read_at:null,tz:'',titles:[],days:14},on={...off,on:true,made:1},A='remote/calendar/cal_first.ics',B='remote/calendar/cal_second.ics';
const start=(host='hub.example.org',pre='')=>env(['js/send-later.js','js/copy.js','js/calendar-feed.js','js/week.js'],{pre:`var window=globalThis,copied=[];var location={origin:'https://${host}',hostname:'${host}',pathname:'/ai/'};var navigator={clipboard:{async writeText(t){copied.push(t)}}};`+pre});
const see=p=>p.flat('calendar-feed-body'),sent=(p,op)=>p.run('calls').filter(c=>c[0]===op).length;
const open=async p=>{p.run('calendarFeedOpen()');await settle()},press=async(p,label)=>{p.button('calendar-feed-body',label).onclick();await settle()};
async function make(){
  const p=start();p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(off)}:undefined`);await open(p);
  assert.match(see(p),/opens without a sign-in, because your calendar's provider reads it\. It says "Routine" or "Scheduled test" and when, nothing else\./);assert.match(see(p),/Google Calendar looks only every few hours, some calendars once a day/);assert.doesNotMatch(see(p),/of your own network/);
  assert.equal(p.nodes['calendar-feed-names'].checked,false);assert.equal(sent(p,'calendar_feed_make'),0);
  p.nodes['calendar-feed-names'].checked=true;await press(p,'Make the address');const [,a]=p.run('calls').find(c=>c[0]==='calendar_feed_make');assert.equal(a.names,true);assert(a.tz);assert.equal(typeof a.utc_offset,'number');
  p.run(`held.calendar_feed_make[0].y(${JSON.stringify({...on,names:true,path:A})})`);await settle();
  assert.match(see(p),/https:\/\/hub\.example\.org\/ai\/remote\/calendar\/cal_first\.ics/);assert.match(see(p),/shown this once/);assert.match(see(p),/From URL/);assert.match(see(p),/Not read yet/);assert.equal(p.document.activeElement.tag,'pre');
  await press(p,'Copy');assert.deepEqual([...p.run('copied')],['https://hub.example.org/ai/'+A]);
  // names off, and a new address on its way at the same time: the old address does not come back
  const n=p.nodes['calendar-feed-names'];n.checked=false;n.onchange();await settle();await press(p,'New address');assert.match(p.run('asked').at(-1).text,/stops now/);
  p.run(`held.calendar_feed_renew[0].y(${JSON.stringify({...on,names:true,path:B})})`);await settle();p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(on)}:undefined;held.calendar_feed_names[0].y(${JSON.stringify(on)})`);await settle();
  assert.match(see(p),/cal_second/);assert.doesNotMatch(see(p),/cal_first/);assert.equal(p.nodes['calendar-feed-names'].checked,false);
  // closed and opened again: never shown a second time
  p.nodes['calendar-feed-dialog'].open=false;p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify({...on,read_at:5})}:undefined`);await open(p);assert.doesNotMatch(see(p),/cal_second/);assert.match(see(p),/Last read ago\. It shows the next 14 days/);
  await press(p,'Turn off');p.run(`held.calendar_feed_off[0].y(${JSON.stringify(off)})`);await settle();assert(p.button('calendar-feed-body','Make the address'));assert.match(p.run('toasts').at(-1),/opens nothing now/);
}
async function plain(){   // a hub at http://192.168...: a browser has navigator.clipboard only over https
  for(const works of [true,false]){
    const p=start('192.168.1.4','navigator={};');let took=[];p.document.execCommand=c=>{const t=p.walk(p.html).find(n=>n.tag==='textarea');took.push([c,t&&t.value,!!t&&p.nodes['calendar-feed-dialog'].contains(t)]);return works};
    const mk=p.document.createElement;p.document.createElement=t=>{const n=mk(t);n.select=()=>{};n.closest=s=>{let x=n;while(x&&x.tag!=='dialog')x=x.parentNode;return x||null};return n};
    p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(off)}:undefined`);await open(p);await press(p,'Make the address');p.run(`held.calendar_feed_make[0].y(${JSON.stringify({...on,path:A})})`);await settle();await press(p,'Copy');
    assert.deepEqual(took,[['copy','https://192.168.1.4/ai/'+A,true]],'from inside the open pop-up');assert.match(p.run('toasts').at(-1),works?/Address copied\./:/copy it by hand/);assert.match(see(p),/cal_first/,'the address stays');
  }
}
async function late(){
  const p=start();p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(off)}:undefined`);await open(p);p.run('auto=()=>undefined');await press(p,'Make the address');
  p.nodes['calendar-feed-dialog'].open=false;p.run(`held.calendar_feed_make[0].y(${JSON.stringify({...on,path:A})})`);await settle();assert.equal(p.nodes['calendar-feed-dialog'].open,true,'an address shown once is not lost in a closed pop-up');assert.match(see(p),/cal_first/);
  // a read that was asked for before the press answers after it
  const q=start();q.run('auto=()=>undefined;calendarFeedOpen()');await settle();q.run(`calendarFeedSet(${JSON.stringify({...on,path:A})})`);q.run(`held.calendar_feed_get[0].y(${JSON.stringify(off)})`);await settle();assert.match(see(q),/cal_first/);
  // no is no; an error puts the tick back
  const r=start();r.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(on)}:undefined;answer=async()=>false`);await open(r);await press(r,'New address');await press(r,'Turn off');assert.equal(sent(r,'calendar_feed_renew')+sent(r,'calendar_feed_off'),0);
  const n=r.nodes['calendar-feed-names'];n.checked=true;n.onchange();await settle();r.run("held.calendar_feed_names[0].n(Error('Confirm it is you'))");await settle();assert.equal(n.checked,false);assert.equal(n.disabled,false);assert.match(r.run('toasts').join(),/Confirm it is you/);
  r.nodes['calendar-feed-dialog'].open=false;r.run("auto=()=>{throw Error('no answer')}");await open(r);assert.match(see(r),/Could not load this: no answer/);
}
async function places(){
  for(const h of ['192.168.1.4','10.0.0.2','100.101.2.3','hub','hub.local','hub.tail1.ts.net'])assert.equal(start(h).run(`calendarFeedPrivate('${h}')`),true,h);
  for(const h of ['hub.example.org','8.8.8.8','172.40.1.1'])assert.equal(start(h).run(`calendarFeedPrivate('${h}')`),false,h);
  const p=start('192.168.1.4');p.run(`auto=op=>op==='calendar_feed_get'?${JSON.stringify(off)}:undefined`);await open(p);assert.match(see(p),/Only calendars on your network can reach it/);
  const w=start();w.run("auto=op=>op==='week_runs'?{now:1,zone:'UTC',today:'2027-01-13',kinds:{},total:0,days:[]}:undefined;weekOpen()");await settle();assert(w.button('week-dialog','See it in your calendar'));assert.equal(w.run('jumpToExtras').flatMap(f=>f()).filter(x=>/calendar/.test(x.label)).length,1);
  const no=start('hub.example.org',"function portalMay(op){return !/^calendar/.test(op)}");assert.equal(no.run('calendarFeedLink()'),null);assert.equal(no.run('jumpToExtras').flatMap(f=>f()).filter(x=>/calendar/.test(x.label)).length,0);
}
async function realHub(url){
  const p=start(),get=async path=>{const r=await fetch(url+'/'+path);return [r.status,await r.text()]},shown=()=>/remote\/calendar\/cal_[\w-]+\.ics/.exec(see(p))[0],wait=async(ok)=>{for(let i=0;i<600;i++){if(ok())return;await new Promise(y=>setTimeout(y,50))}throw Error('waited too long: '+see(p)+p.run('toasts'))};
  globalThis.hubCall=async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args:args||{}})}),b=await r.json();if(!r.ok)throw Error(b.error);return JSON.stringify(b)};
  p.run('(f)=>{api=async(op,a)=>JSON.parse(await f(op,a&&JSON.parse(JSON.stringify(a))))}')(globalThis.hubCall);
  await open(p);await wait(()=>p.button('calendar-feed-body','Make the address'));p.button('calendar-feed-body','Make the address').onclick();await wait(()=>/cal_/.test(see(p)));
  const one=shown(),[first,plain]=await get(one);const n=p.nodes['calendar-feed-names'];n.checked=true;n.onchange();await wait(()=>/shows names now/.test(p.run('toasts').join()));const [,named]=await get(one);
  p.button('calendar-feed-body','New address').onclick();await wait(()=>shown()!==one);const two=shown(),[old]=await get(one),[fresh]=await get(two);
  p.nodes['calendar-feed-dialog'].open=false;await open(p);await wait(()=>/Last read/.test(see(p)));const said=see(p);p.button('calendar-feed-body','Turn off').onclick();await wait(()=>p.button('calendar-feed-body','Make the address'));const [gone]=await get(two);
  console.log(JSON.stringify({first,plain,named,old,new:fresh,said,off:gone}));process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_FEED_HUB)return realHub(process.env.AIHUB_FEED_HUB);
  for(const f of [make,plain,late,places]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}
  console.log('calendar-feed.js: ok');
})().catch(e=>{console.error(e);process.exit(1)});
