/* When there is room (hub 1.274.0; hubstore/plan_room.py, docs/when-there-is-room.md): tasks and routines you mark go out only when a plan would otherwise lose its allowance.
   The tick in Add to the board, the part of a task's pop-up, several at once from the board's Select, the tick on a routine, which plans may be used this way (Settings,
   Tasks and board) and what waits in the seven days. Until a plan is ticked nothing marked goes out, and every place says so. Every top-level name here starts with room. */
const ROOM_WORDS='When there is room';
function roomMay(op){return typeof portalMay!=='function'||portalMay(op)}
function roomTime(t){return typeof laterWhen==='function'?laterWhen(t):new Date(t*1000).toLocaleString([],{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}
function roomZone(){return typeof laterZone==='function'?laterZone():Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'}
function roomDay(t){return typeof laterParts==='function'?laterParts(t,roomZone()).day:new Date(t*1000).toISOString().slice(0,10)}
/* The start of a day in the zone you read times in. */
function roomFrom(day){return typeof laterEpoch==='function'?laterEpoch(day,'00:00',roomZone()):new Date(day+'T00:00').getTime()/1000}
/* {box, get(): null or {by, tz}, put(v)}: the tick and its last day. */
let roomIds=0;
function roomPick(v){
  const box=el('div',undefined,'room-pick'),on=document.createElement('input'),l=el('label',undefined,'inline'),day=document.createElement('input'),dl=el('label','Or from this day on in any case (optional)'),n=++roomIds,note=el('p','','muted small-note');
  on.type='checkbox';l.append(on,' '+ROOM_WORDS);day.type='date';day.min=roomDay(Date.now()/1000+86400);dl.append(day);note.id='room-note-'+n;on.setAttribute('aria-describedby',note.id);
  note.textContent='It goes out only when a plan of yours would otherwise lose what it has left, for example the night before the week resets.';
  const show=()=>{dl.hidden=!on.checked};on.onchange=show;
  const put=x=>{on.checked=!!x;day.value=x&&x.by?roomDay(x.by):'';show()};put(v);box.append(l,note,dl);
  const get=()=>{if(!on.checked)return null;const by=day.value?roomFrom(day.value):null;if(by!==null&&by<=Date.now()/1000)throw Error('Pick a day after today, or none.');return {by,tz:roomZone()}};
  return {box,get,put,on,day};
}
async function roomUntold(note){   // no plan ticked: said where the tick is, with the way there
  const g=roomMay('plan_room_get')?await api('plan_room_get',{}).catch(()=>null):null;if(!g||g.ticked.length)return;
  const p=el('p','No plan may be used this way yet, so it would wait. ','board-note small-note');p.append(roomLink());note.append(p);
}
function roomLink(){const b=el('button','Choose a plan in Settings','link-button');b.type='button';b.onclick=run(async()=>{if(typeof openHubSettings==='function')await openHubSettings('tasks');const p=$('settings-room');if(p&&p.scrollIntoView)p.scrollIntoView({block:'start'})});return b}
/* Add to the board. */
function roomField(){
  if(!roomMay('board_room_set'))return null;
  const p=roomPick(null),more=el('div');p.box.append(more);let asked=false;p.on.addEventListener('change',()=>{if(p.on.checked&&!asked){asked=true;roomUntold(more)}});
  return {box:p.box,keep:()=>p.on.checked?{by:p.day.value?roomFrom(p.day.value):null}:null,put:p.put,get:()=>{const v=p.get();return v?{room:v}:{}}};
}
/* How a plan stands, in the times you read. */
function roomState(s){
  const left=s.left==null?'':`${Math.round(s.left)} percent left`,resets=s.resets?`${s.name} resets ${roomTime(s.resets)}`:s.name;
  if(s.state==='early')return `${resets}, ${left}. Starts ${roomTime(s.starts)} at the earliest.`;
  if(s.state==='open')return `${resets}, ${left}. There is room now.`;
  return s.words+(/[.]$/.test(s.words)?'':'.');
}
/* In a task's pop-up. after: draws it again. */
function roomPart(t,after){
  const waits=t.status==='todo'||t.kind==='product'&&t.status==='underway',may=roomMay('board_room_set');
  if(!t.room&&!(waits&&may))return [];
  const out=[el('h3',ROOM_WORDS)];
  if(t.room?.waits){
    if(t.room.plans?.length){const u=el('ul',undefined,'room-states');for(const s of t.room.plans)u.append(el('li',roomState(s)));out.push(u)}
    else if(t.room.plans){const p=el('p','It waits, and no plan may be used this way yet. ');p.append(roomLink());out.push(p)}
    if(t.room.by)out.push(el('p',`From ${roomTime(t.room.by)} on it goes out in any case.`,'small-note'));
    if(roomMay('board_task_go')){const a=el('div',undefined,'actions start');a.append(bButton('Send it now','sm',async()=>{await api('board_task_go',{id:t.id});notice('It goes out at the next look, as soon as an agent is free.');await after()}));out.push(a)}
  }else if(t.room&&waits)out.push(el('p','It no longer waits for room: it goes out like any other task.','muted small-note'));
  if(t.room&&!t.room.own){out.push(el('p','Its item is marked, so each of its tasks waits for room.','muted small-note'));return out}
  if(waits&&may){
    const p=roomPick(t.room&&t.room.own?{by:t.room.by}:null),row=el('div',undefined,'actions board-group-edit');
    row.append(bButton('Save','sm',async()=>{const v=p.get();await api('board_room_set',{ids:[t.id],on:!!v,...(v?v:{})});notice(v?'Saved: it goes out when there is room.':'Saved: it goes out as soon as its turn comes.');await after()}));
    out.push(p.box,row);
  }
  return out;
}
/* Several at once (the board's Select). tasks: what is ticked. Answers whether something was saved. */
async function roomBulk(tasks){
  const fit=tasks.filter(t=>t.status==='todo'||t.kind==='product'&&t.status==='underway'),left=tasks.length-fit.length;
  if(!fit.length)throw Error('None of the selected tasks still waits in To do.');
  const said=await askChoice({title:countNoun(fit.length,'task'),text:left?`${countNoun(left,'task')} ${left===1?'is':'are'} left out: only work that still waits in To do can wait for room.`:'',options:[{value:'on',label:ROOM_WORDS+': they go out when a plan would otherwise lose what it has left'},{value:'off',label:'As soon as their turn comes'}],value:'on',yes:'Save'});
  if(said===null)return false;
  const got=await api('board_room_set',{ids:fit.map(t=>t.id),on:said==='on'});
  notice(said==='on'&&!got.ticked?'Saved. No plan may be used this way yet, so they wait: choose one in Settings, Tasks and board.':'Saved.');return true;
}
/* ---- routines ---- */
function roomRoutineField(r){
  if(!roomMay('routine_room_set'))return null;
  const on=document.createElement('input'),l=el('label');on.type='checkbox';on.checked=!!r?.room;l.append(on,' '+ROOM_WORDS+': from its time on it waits until the plan of its agent would otherwise lose what it has left');
  return {box:l,save:async(id,timed)=>{const want=on.checked&&timed;if(want!==!!r?.room)await api('routine_room_set',{id,on:want})}};
}
function roomRoutineLine(r){return r.room?el('small',r.room.due?'Waits for room since '+roomTime(r.room.due)+'. '+r.room.words:ROOM_WORDS+', from its time on','muted'):null}
/* ---- the seven days ---- */
function roomWeek(g,open){
  if(!g.when_room?.length)return null;
  const box=el('section',undefined,'room-week'),h=el('h3',ROOM_WORDS),u=el('ul');h.id='room-week-h';box.setAttribute('aria-labelledby',h.id);
  for(const x of g.when_room){const li=el('li'),go=open(x);if(go){const b=el('button',x.name,'link-button');b.type='button';b.onclick=run(go);li.append(b)}else li.append(x.name);li.append(el('small',[x.kind==='routine'?'Routine':'Board',x.project_name,x.words].filter(Boolean).join(' · '),'muted'));u.append(li)}
  box.append(h,el('p','These have no set time: they go out when a plan would otherwise lose what it has left.','muted small-note'),u);return box;
}
/* ---- which plans (Settings, Tasks and board) ---- */
let roomSeq=0;
function roomBuild(){
  if($('settings-room')||!$('settings-pane-tasks')||!roomMay('plan_room_get'))return;
  const p=settingsPanel('tasks','settings-room',ROOM_WORDS,'A plan\'s allowance that is left when it resets is lost. Tick a plan, and the tasks and routines you mark "When there is room" use it up shortly before the reset. Until you tick one, nothing you mark goes out. A plan you pay for by use never counts.'),box=el('div');
  box.id='room-settings';p.append(box);
}
/* Read anew each time the tab opens, but not over choices that are not saved yet, nor by an answer that a later one or a Save has overtaken. */
async function roomLoad(){
  roomBuild();const p=$('settings-room'),box=$('room-settings');if(!p)return;
  const w=typeof portalWho==='function'?await portalWho():null;p.hidden=typeof portalMay==='function'&&!portalMay('plan_room_get',w);if(p.hidden||box._unsaved?.())return;
  const seq=++roomSeq,g=await api('plan_room_get',{}).catch(e=>({error:e.message}));if(seq!==roomSeq||box._unsaved?.())return;
  if(g.error){box._unsaved=null;box.replaceChildren(el('p','Could not read it: '+g.error,'muted small-note'));return}
  roomDraw(box,g);
}
function roomDraw(box,g){
  const may=roomMay('plan_room_set'),ticks=new Map(),list=el('div',undefined,'room-plans'),num=k=>{const i=document.createElement('input');i.type='number';i.min=g.ranges[k][0];i.max=g.ranges[k][1];i.step=1;i.value=g[k];i.disabled=!may;return i},field=(t,i)=>{const l=el('label',t);l.append(i);return l};
  for(const p of g.plans){
    const l=el('label',undefined,'room-plan'),i=document.createElement('input'),t=el('span');i.type='checkbox';i.checked=p.ticked;i.disabled=!may;ticks.set(p.id,i);
    t.append(el('strong',p.name),el('small',p.windows.map(x=>`${x.meter==='seven_day'?'Week':'Short window'}: ${x.resets&&x.resets*1000<=Date.now()?'has reset since, so what is left is not known':x.left+' percent left'+(x.resets?', resets '+roomTime(x.resets):'')}`).join('. ')||'Has not said yet what it has left','muted'),...(p.at?[el('small','Said ','muted')]:[]),...(p.ticked&&p.windows.length?[el('small',roomState({name:p.name,state:p.state,words:p.words,left:null,resets:null,starts:null}),'muted')]:[]));
    if(p.at)t.children[2].append(timeEl(p.at));l.append(i,t);list.append(l);
  }
  const f={from_left:num('from_left'),long_hours:num('long_hours'),short_hours:num('short_hours'),most_day:num('most_day'),keep:num('keep')},only=document.createElement('input'),ol=el('label',undefined,'inline'),a=document.createElement('input'),b=document.createElement('input'),hours=el('div',undefined,'field-pair');
  only.type='checkbox';only.checked=!!g.hours;ol.append(only,' Only at these hours');a.type=b.type='time';a.value=g.hours?.start||'22:00';b.value=g.hours?.end==='24:00'?'23:59':g.hours?.end||'07:00';for(const x of [only,a,b])x.disabled=!may;hours.append(field('From',a),field('To',b));
  const show=()=>{hours.hidden=!only.checked};only.onchange=show;show();
  const grid=el('div',undefined,'field-pair room-grid');grid.append(field('Only with more left than (percent)',f.from_left),field('How long before the week resets (hours)',f.long_hours),field('How long before the short window resets (hours, 0: not then)',f.short_hours),field('At most a day',f.most_day),field('Always keep for me (percent)',f.keep));
  const zone=g.tz||roomZone(),said=el('p',`${g.marked?countNoun(g.marked,'task or routine is','tasks and routines are')+' marked. ':'Nothing is marked yet: open a task in To do, or tick it in Add to the board or on a routine. '}${g.ran?countNoun(g.ran,'one','of them')+' went out this way in the last 7 days. ':''}Days and hours are in ${zone}.`,'muted small-note');
  const parts=[g.plans.length?list:el('p','No agent has said yet what its plan has left. Claude Code says it when you use it in a terminal on a computer with the AI Hub client.','muted'),grid,ol,hours,said];
  const state=()=>JSON.stringify([...[...ticks].map(([k,i])=>[k,i.checked]),...Object.values(f).map(i=>i.value),only.checked,a.value,b.value]),was=state();box._unsaved=()=>state()!==was;
  if(may){
    const save=el('button','Save','sm primary'),acts=el('div',undefined,'row-actions');save.type='button';
    save.onclick=busyHandler(save,async()=>{
      const got=await api('plan_room_set',{plans:[...ticks].filter(([,i])=>i.checked).map(([k])=>k),...Object.fromEntries(Object.entries(f).map(([k,i])=>[k,Math.round(Number(i.value))])),...(only.checked?{hours:{start:a.value,end:b.value}}:{any_hour:true}),tz:zone});
      roomSeq++;roomDraw(box,got);notice(got.ticked.length?'Saved. What you marked goes out when there is room.':'Saved. No plan is ticked, so nothing you marked goes out.');
    });
    acts.append(save);parts.push(acts);
  }
  box.replaceChildren(...parts);
}
