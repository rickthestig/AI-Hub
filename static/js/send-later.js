/* Send it later (hub 1.242.0; hubstore/send_later.py, docs/send-later.md): a quick task or a saved prompt that goes out once at a time you pick
   or when an agent's usage limit resets, and board work that does not go out before a time.
   - Beside Send task and beside a routine's Send now there is Later: tonight, tomorrow morning, a day and time in your own zone, or the reset of
     that agent's limit where the hub knows it.
   - What is kept shows under the quick tasks form, in Coming up behind the bell and in the week (static/js/week.js), with Change, Send now and
     Cancel; what went out, or did not and why, stays in the list for a week.
   - A board task or item has "Not before" when you add it and in its pop-up.
   Loaded before prompt-handoffs.js, routines.js and board.js use it. Every top-level name starts with later. Nothing here uses innerHTML. */
const LATER_STATES={waiting:['waiting','info'],sending:['being sent','info'],sent:['sent','success'],failed:['not sent','danger'],missed:['not sent','danger'],unknown:['not known','warn'],cancelled:['cancelled','neutral']};
function laterZone(){return typeof displayZone==='function'&&displayZone()||Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'}   // the zone you read times in
/* The day and time a moment has in a zone, and back. A time the clocks skip becomes the one an hour on. */
function laterParts(t,zone){
  const p=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:zone,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).formatToParts(new Date(t*1000)).map(x=>[x.type,x.value]));
  return {day:`${p.year}-${p.month}-${p.day}`,time:`${p.hour}:${p.minute}`,wall:Date.UTC(+p.year,p.month-1,+p.day,+p.hour,+p.minute,+p.second)/1000};
}
function laterEpoch(day,time,zone){
  const d=/^(\d{4})-(\d\d)-(\d\d)$/.exec(day||''),h=/^(\d\d):(\d\d)/.exec(time||'');if(!d||!h)return NaN;
  const wall=Date.UTC(+d[1],d[2]-1,+d[3],+h[1],+h[2])/1000,off=t=>laterParts(t,zone).wall-t;
  const first=wall-off(wall),t=wall-off(first);
  return laterParts(t,zone).wall===wall?t:Math.max(first,t);
}
function laterDay(day,n){const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
function laterWhen(t){return typeof fmtDateTime==='function'?fmtDateTime(t):new Date(t*1000).toLocaleString([],{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}
function laterClock(t){return typeof fmtTime==='function'?fmtTime(t):new Date(t*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}
/* The ready-made times, as they stand now: tonight while there is still an evening, tomorrow morning, and Monday when that is not tomorrow. */
function laterChoices(now,zone){
  const {day}=laterParts(now,zone),out=[],tonight=laterEpoch(day,'22:00',zone),wd=new Date(day+'T12:00:00Z').getUTCDay(),toMonday=(8-wd)%7||7;
  if(tonight>now+300)out.push({id:'tonight',label:'Tonight at '+laterClock(tonight),at:tonight});
  const am=laterEpoch(laterDay(day,1),'08:00',zone);out.push({id:'morning',label:'Tomorrow at '+laterClock(am),at:am});
  if(toMonday>1){const mon=laterEpoch(laterDay(day,toMonday),'08:00',zone);out.push({id:'monday',label:'Monday at '+laterClock(mon),at:mon})}
  return out;
}
function laterResetText(r){return (r.out?`When ${r.agent}'s usage limit resets (`:`When ${r.agent}'s next usage window starts (`)+laterWhen(r.at)+')'}
/* The boxes to pick a time. o: at (a time to start from), none (words for "no time"), resets (from later_options). get() gives {kind, at, tz}, or null. */
function laterPicker(o={}){
  const zone=laterZone(),now=Date.now()/1000,quick=laterChoices(now,zone),box=el('div',undefined,'later-pick'),pick=el('select'),day=el('input'),time=el('input'),own=el('span',undefined,'field-pair');
  day.type='date';time.type='time';
  const add=(v,t)=>{const x=el('option',t);x.value=v;pick.append(x)};
  if(o.none)add('',o.none);
  for(const q of quick)add(q.id,q.label);
  (o.resets||[]).forEach((r,i)=>add('reset'+i,laterResetText(r)));
  add('own','A day and time');
  const start=laterParts(o.at>now?o.at:quick[0].at,zone);day.value=start.day;time.value=start.time;day.min=laterParts(now,zone).day;
  const l=(t,i)=>{const x=el('label',t);x.append(i);return x};
  own.append(l('Day',day),l('Time ('+zone+')',time));
  const sync=()=>{own.hidden=pick.value!=='own'};pick.onchange=sync;pick.value=o.at>now?'own':o.none?'':quick[0].id;sync();
  box.append(l(o.label||'When',pick),own);
  // keep() and put() (1.258.1): what is picked, as it stands, for a form that is opened again; null is no time.
  return {box,pick,day,time,keep:()=>pick.value?{pick:pick.value,day:day.value,time:time.value}:null,put(d){
    pick.value=d&&[...pick.options].some(x=>x.value===d.pick)?d.pick:'';if(d&&d.pick==='own'){day.value=d.day;time.value=d.time}sync();
  },get(){
    if(!pick.value)return null;
    if(pick.value.startsWith('reset'))return {kind:'reset',tz:zone,agent:o.resets[+pick.value.slice(5)].agent};
    const at=pick.value==='own'?laterEpoch(day.value,time.value,zone):quick.find(q=>q.id===pick.value).at;
    if(!(at>0))throw Error('Pick a day and a time.');
    if(at<Date.now()/1000)throw Error('That time has passed. Pick a later one.');
    return {kind:'at',at,tz:zone};
  }};
}
function laterDialog(title){
  let d=$('later-dialog');
  if(!d){d=el('dialog');d.id='later-dialog';d.setAttribute('aria-labelledby','later-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const h=el('h2',title),body=el('div',undefined,'later-body'),acts=el('div',undefined,'actions');h.id='later-title';
  d.replaceChildren(h,body,acts);return {d,body,acts};
}
function laterButton(text,cls,fn){const b=el('button',text,cls);b.type='button';b.onclick=busyHandler(b,fn);return b}
/* Ask when, and keep it. what: {prompt, to, agent} or {routine, name, to, agent}; done(view) runs once it is kept. */
async function laterAsk(what,done){
  const got=await api('later_options',{to:what.to||'',agent:what.agent||''}).catch(()=>({resets:[]}));
  const {d,body,acts}=laterDialog(what.routine?`Send "${what.name}" later`:'Send this later'),p=laterPicker({resets:got.resets});
  body.append(p.box,el('p',(what.values?'It goes once, with the finished text you just saw, also when the saved prompt changes before then. ':what.routine?'It goes once, with the words the saved prompt has then. ':'It goes once, as an ordinary quick task: the computer there asks its person as always. ')+
    'If the hub is off at that time, it goes when the hub is back, up to 12 hours later.','muted small-note'));
  if(!got.resets.length)body.append(el('p','No usage reset is known for this choice, so only times are offered.','muted small-note'));
  const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>shut(d);
  acts.append(cancel,laterButton('Send later','primary',async()=>{
    const w=p.get(),kept=await api('send_later',{kind:w.kind,tz:w.tz,...(w.at?{at:w.at}:{}),...(what.routine?{routine:what.routine,...(what.values?{values:what.values}:{})}:{prompt:what.prompt,to:what.to||'',agent:w.agent&&!what.agent?w.agent:what.agent||''})});
    shut(d);notice(`Kept for later: it goes to ${kept.to_label} ${laterWhen(kept.at)}.`);if(done)done(kept);await laterRefresh(true);
  }));
  openDialog(d);p.pick.focus();
}
/* One hook in the quick tasks form (static/js/prompt-handoffs.js): Later beside Send task. read() gives {prompt, to, agent}; clear() empties the form. */
function laterAttach(form,read,clear){
  const b=laterButton('Later…','',async()=>{
    if(form.querySelector&&(form.querySelector('.rf-item')||[...form.querySelectorAll('input[type="file"]')].some(f=>f.files&&f.files.length)))throw Error('Files cannot be sent later yet. Send it now, or take the files off.');
    const what=read();if(!what.prompt.trim())throw Error('Write the task first.');
    await laterAsk(what,()=>clear());
  });
  b.title='Send this once at a time you pick, or when a usage limit resets';(form.querySelector&&form.querySelector('.actions.start')||form).append(' ',b);
}
function laterRoutine(r){const b=laterButton('Later…','sm',async()=>{const values=typeof pbLater==='function'?await pbLater(r):undefined;if(values!==null)await laterAsk({routine:r.id,name:r.name,to:r.to,agent:r.agent,values})});b.setAttribute('aria-label',`Send "${r.name}" once, later`);return b}
/* What one that is kept can do, for every list that shows it: Change, Send now, Cancel. */
function laterActions(x,after){
  const out=[],end=async()=>{await laterRefresh(true);if(after)await after()};
  if(['waiting','cancelled','missed','failed'].includes(x.state))out.push(laterButton(x.state==='waiting'?'Change':'Pick a new time','sm',()=>laterChange(x,end)));
  if(x.state!=='sent'&&x.state!=='sending'&&x.state!=='cancelled')out.push(laterButton('Send now','sm',async()=>{
    const r=await api('later_now',{id:x.id});notice(r.state==='sent'?`Sent to ${r.to_label}.`:r.detail,r.state!=='sent');await end();if(typeof promptRefresh==='function')await promptRefresh()}));
  if(x.state==='waiting')out.push(laterButton('Cancel','sm',async()=>{await api('later_cancel',{id:x.id});
    notice('Cancelled: it will not be sent.',false,{action:{label:'Undo',run:async()=>{await api('later_change',{id:x.id,kind:x.kind,...(x.kind==='at'?{at:x.at}:{})});await end()}}});await end()}));
  return out;
}
async function laterChange(x,after){
  if(!x.routine&&x.prompt_length>x.prompt.length)x=await api('later_read',{id:x.id});   // a list holds the start of its words
  const got=await api('later_options',{to:x.to||'',agent:x.agent||''}).catch(()=>({resets:[]})),{d,body,acts}=laterDialog(x.routine?`"${x.name}", later`:'Change what is sent later'),p=laterPicker({at:x.at,resets:got.resets});
  let text=null;
  if(!x.routine){text=el('textarea');text.maxLength=20000;text.rows=5;text.value=x.prompt;const l=el('label','Task');l.append(text);body.append(el('p','To '+x.to_label+(x.agent?', agent '+x.agent:''),'muted small-note'),l)}
  if(x.kind==='reset'&&x.state==='waiting'){const i=[...p.pick.children].findIndex(o=>o.value.startsWith('reset'));if(i>=0){p.pick.value=p.pick.children[i].value;p.pick.onchange()}}
  body.append(p.box);
  const cancel=el('button','Close');cancel.type='button';cancel.onclick=()=>shut(d);
  acts.append(cancel,laterButton('Save','primary',async()=>{
    const w=p.get(),r=await api('later_change',{id:x.id,kind:w.kind,tz:w.tz,...(w.at?{at:w.at}:{}),...(text&&text.value!==x.prompt?{prompt:text.value}:{})});
    shut(d);notice('Saved: it goes '+laterWhen(r.at)+'.');if(after)await after()}));
  openDialog(d);p.pick.focus();
}
function laterRow(x,after){
  const row=el('div',undefined,'token-row later-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),acts=el('span',undefined,'row-actions'),[word,kind]=LATER_STATES[x.state]||[x.state,'neutral'];
  row.dataset.id=x.id;head.append(el('strong',x.name),' ',pill(word,kind));
  const when=x.state==='waiting'?(x.kind==='reset'?`when ${x.limit_agent}'s limit resets, ${laterWhen(x.at)}`:laterWhen(x.at)):x.sent?laterWhen(x.sent):'was for '+laterWhen(x.at);
  info.append(head,el('small',`${when} · → ${x.to_label}`+(x.agent?' · agent '+x.agent:'')+(x.by&&!/^You/.test(x.by)?' · by '+x.by:''),'muted'));
  if(x.detail)info.append(el('small',x.detail+(/[.?!]$/.test(x.detail)?'':'.'),x.state==='failed'||x.state==='missed'?'warn-text':'muted'));
  acts.append(...laterActions(x,after));row.append(info,acts);return row;
}
/* Open one from elsewhere (Home, the week): the same row, in a pop-up. */
async function laterOpen(id,after){
  const x=await api('later_read',{id});
  const {d,body,acts}=laterDialog('Sent later'),again=async()=>{shut(d);if(after)await after()},close=el('button','Close');
  close.type='button';close.onclick=()=>shut(d);body.append(laterRow(x,again));if(x.prompt)body.append(el('p',x.prompt,'later-words'));acts.append(close);openDialog(d);close.focus();
}
let laterSeq=0;
/* The list under the quick tasks form. Nothing shows while nothing was ever kept. */
async function laterRefresh(now){
  const form=$('prompt-form');if(!form||(!now&&(document.hidden||currentView!=='connections')))return;
  const seq=++laterSeq,g=await api('later_list').catch(()=>null);if(seq!==laterSeq)return;   // an older hub has none
  let box=$('later-list');
  if(!g||!g.waiting.length&&!g.past.length){if(box)box.remove();return}
  if(!box){box=el('details',undefined,'later-list');box.id='later-list';box.open=true;box.append(el('summary'),el('div',undefined,'rows'));form.after(box)}
  if(document.activeElement&&box.contains(document.activeElement)&&!now)return;
  box.children[0].textContent=g.waiting.length?`Sent later (${g.waiting.length} waiting)`:'Sent later (nothing waiting)';
  box.children[1].replaceChildren(...g.waiting.map(x=>laterRow(x)),...g.past.slice(0,5).map(x=>laterRow(x)));
}
/* ---- board work with "not before" ---- */
function laterTaskField(){const p=laterPicker({none:'As soon as its turn comes',label:'Goes out'});return {box:p.box,keep:p.keep,put:p.put,get:()=>{const w=p.get();return w?{not_before:w.at,not_before_tz:w.tz}:{}}}}
function laterTaskPart(t,after){
  if(!(t.status==='todo'||t.kind==='product'&&t.status==='underway'&&t.not_before))return [];
  const p=laterPicker({none:'As soon as its turn comes',at:t.not_before,label:'Goes out'}),row=el('div',undefined,'actions board-group-edit');
  row.append(p.box,laterButton('Save time','sm',async()=>{const w=p.get();await api('board_not_before_set',{id:t.id,at:w?w.at:null,tz:w?w.tz:''});
    notice(w?'Saved: it does not go out before '+laterWhen(w.at)+'.':'Saved: it goes out as soon as its turn comes.');await after()}));
  return [el('h3','Not before'),el('p',t.not_before?`It stays in To do until ${laterWhen(t.not_before)}. After that it goes out like any other task.`:'Keep it in To do until a time you pick, for example tonight.','muted small-note'),row];
}
if(typeof setInterval==='function'&&typeof document!=='undefined'){
  setInterval(()=>laterRefresh(false),20000);
  new MutationObserver(()=>laterRefresh(false)).observe(document.body,{attributes:true,attributeFilter:['data-view']});
}
