/* Why a task is stuck, the same way everywhere (hub 1.206.0; UX-19 in docs/orchestration-roadmap.md).
   uxBlocker(task) reads a board task as the Board, its pop-up and Since you last looked all receive it, and says in one place: why it is not
   moving, how old that evidence is, who can resolve it, the one safe next step, and whether it can go on if this device goes offline. A
   healthy quiet worker, a stopped computer, a usage hold, a waiting approval and a missing folder each get their own next step. When the
   hub has no recent sign from the computer running it, it never says this device may be turned off. Top-level names start with ux. */
function uxAgo(ts,now){
  if(!ts)return '';
  if(typeof fmtAgo==='function')return fmtAgo(ts,now?{now}:undefined);   // hub 1.217.0: static/js/display.js
  const m=Math.max(0,Math.round(((now||Date.now()/1000)-ts)/60));
  return m<1?'just now':m<60?m+' min ago':m<48*60?Math.round(m/60)+' h ago':Math.round(m/1440)+' days ago';
}
function uxBlocker(t,now){
  now=now||Date.now()/1000;
  if(!t||['done','cancelled'].includes(t.status))return null;
  const p=t.pickup||{},who=p.taken_by?p.computer||p.taken_by:'',beat=p.heartbeat||null,fresh=beat&&now-beat<15*60;
  const on=who?'on '+who:'';
  const reason=String(p.retry_reason||'');
  if(t.waits_person)return {kind:'person',why:t.paused_too?'It is paused, and it waits for a person to do something first.':'It waits for a person to do something first.',age:uxAgo(p.since||t.updated,now),who:typeof pplWho==='function'&&pplWho(t.id)!=='a person'?pplWho(t.id).replace(/^you/,'You'):'The person it waits for',
    action:t.paused_too?'Tick their task off under For people on the Board, and resume it.':'Tick their task off under For people on the Board, or press Resume to go on without it.',offline:'It does not run until then.'};   // hub 1.259.0
  if(t.flow_waits)return t.flow_waits==='approval'?{kind:'approval',why:'It is a step of a flow that waits for your approval.',age:uxAgo(p.since||t.updated,now),who:'You, or a hub admin',action:"Press Approve in the flow's run (the project's Tools, Runs by itself).",offline:'No agent gets it. The flow goes on once you approve.'}
    :{kind:'person',why:'It is a step of a flow that waits for a person.',age:uxAgo(p.since||t.updated,now),who:'The person the flow asked',action:'Tick their task off under For people on the Board, or mark this one done.',offline:'No agent gets it.'};   // hub 1.280.2
  if(t.paused)return {kind:'paused',why:'It is paused'+(typeof t.paused==='string'?': '+t.paused:'')+'.',age:uxAgo(p.since||t.updated,now),who:'You, or a hub admin',
    action:'Resume it from its pop-up or the Board.',offline:'It does not run while paused.'};
  if(t.not_before&&t.not_before>now&&!t.needs_yes)return {kind:'later',why:'It does not go out before '+new Date(t.not_before*1000).toLocaleString([],{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})+'.',
    age:uxAgo(p.since||t.updated,now),who:'Nobody needs to act: it goes out from then on',action:'Wait, or change the time under Not before in its pop-up.',offline:'It goes to whichever computer takes it then.'};   // hub 1.242.0
  if(t.held==='room')return {kind:'later',why:(t.note||'').replace(/[.]?$/,'.'),age:uxAgo(p.since||t.updated,now),who:'Nobody has to act: it goes out by itself',
    action:'Wait, or press Send it now in its pop-up.',offline:'It waits for that plan, and for a computer that uses it.'};   // hub 1.274.0 (static/js/plan-room.js)
  if(t.held==='look')return {kind:'look',why:(t.note||'').replace(/^Waits: (\d)/,'$1')+'.',age:uxAgo(p.since||t.updated,now),who:'You, or whoever decides in that project',
    action:'Decide one of them, and the next task goes out. Or press Send it now in its pop-up.',offline:'It does not run until a place is free.'};   // hub 1.273.0 (static/js/look-limit.js)
  if(t.needs_yes||t.tools?.state==='needs_ok'||t.folder_ask)return {kind:'approval',why:t.needs_yes?'It waits for your yes before it runs.':'It waits for your OK on what it asked to use.',
    age:uxAgo(p.since||t.updated,now),who:'You, or whoever may approve on this hub',action:'Open Approvals and approve or decline it.',offline:'Nothing runs until someone answers, from any device.'};
  if(t.plan)return {kind:'approval',why:'Its plan is ready and waits for you: '+countNoun(t.plan.tasks,'task')+'.',age:uxAgo(t.plan.at,now),who:'You, or another owner of the hub',
    action:'Press Look at the plan, change what you like, then start it.',offline:'Nothing of it runs before you start it.'};   // hub 1.264.0
  if(t.status==='needs_you')return {kind:'answer',why:t.note?'It asks: '+t.note:'It waits for your answer or review.',age:uxAgo(t.updated,now),who:'You',
    action:t.result||t.review?'Review its result in its pop-up.':'Reply to the agent in its pop-up.',offline:'Nothing runs until you answer.'};
  if(/no such file|not found|missing (folder|mount|directory)|mount/i.test(reason))return {kind:'mount',why:'The computer could not find something it needs: '+reason,
    age:uxAgo(p.since,now),who:'You, on '+(who||'the computer that tried'),action:'Make the folder available there, allow another folder in Approvals, or send the task to another computer.',
    offline:'Not until that folder is there.'};
  if(p.retry_at&&p.retry_at>now)return {kind:'budget',why:'Held: the agent ran out of usage'+(reason?' ('+reason+')':'')+'.',age:uxAgo(p.since,now),
    who:'Nobody needs to act: it waits for the usage to reset',action:'Wait until '+new Date(p.retry_at*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'})+', or raise the limit in Settings, Usage and alerts.',
    offline:'It goes on after the reset on whichever computer is online then; the hub cannot promise that is not this one.'};
  if(t.status==='underway'){
    if(p.lease==='lost'||p.alert==='stalled'||(beat&&!fresh&&p.phase!=='dispatched'))return {kind:'receiver',why:'The computer running it stopped answering'+(on?' ('+who+')':'')+'.',
      age:beat?'last sign '+uxAgo(beat,now):uxAgo(p.since,now),who:'Whoever can reach '+(who||'that computer'),
      action:'Check that the AI Hub client there is running (aihub.py status). The board hands the task out again when its hold runs out.',
      offline:'Unknown: the hub has no recent sign from that computer, so keep this device on until the task moves.'};
    if(p.alert==='unclaimed'||p.phase==='dispatched')return {kind:'unclaimed',why:'No computer has taken it yet.',age:uxAgo(p.since,now),who:'You',
      action:'Start or wake a computer that has its agent (Connections), or change where the board sends work.',
      offline:'That depends on which computer takes it; the hub cannot say yet.'};
    if(p.alert==='quiet')return {kind:'quiet',why:'It is running '+on+' with no output for '+uxAgo(p.progress||p.since,now).replace(' ago','')+': a long build is normal.',
      age:beat?'last sign '+uxAgo(beat,now):'',who:'Nobody yet',action:'Wait, or reply to the agent if it seems stuck.',
      offline:who&&fresh?'It runs on '+who+', so it can go on without this device while that computer stays on.':'Unknown which computer is running it.'};
    return {kind:'healthy',why:'Nothing is blocking it: it is running'+(on?' '+on:'')+'.',age:beat?'last sign '+uxAgo(beat,now):'',who:'Nobody',action:'Nothing to do now.',
      offline:who&&fresh?'It runs on '+who+', so it can go on without this device while that computer stays on.':'Unknown which computer is running it.'};
  }
  const open=(t.depends||[]).filter(id=>{const d=typeof boardTasks!=='undefined'&&boardTasks.get?boardTasks.get(id):null;return !d||!['done','cancelled'].includes(d.status)});
  if(open.length||p.blocking?.length)return {kind:'deps',why:'It waits for '+(open.length||p.blocking.length)+' other task'+((open.length||p.blocking.length)===1?'':'s')+' to finish.',
    age:uxAgo(t.updated,now),who:'Nobody: it starts when they finish',action:'Nothing to do, or open the task it waits for.',offline:'It waits for the other tasks, not for this device.'};
  if(t.status==='review')return {kind:'review',why:'It is being reviewed.',age:uxAgo(t.updated,now),who:'The reviewer agent',action:'Nothing to do now.',offline:'The review runs on the hub and its computers.'};
  if(reason)return {kind:'retry',why:'Its last try ended: '+reason,age:uxAgo(p.since,now),who:'The board tries again by itself',action:'Read the last try in its pop-up; change the task if the same thing will fail again.',
    offline:'It goes on when a computer takes it again.'};
  return {kind:'queued',why:'It waits its turn.',age:uxAgo(t.updated,now),who:'Nobody',action:'Nothing to do now.',offline:'It goes to whichever computer is free.'};
}
// The same explanation as a block of the page.
function uxBlockerBlock(t){
  const b=uxBlocker(t);if(!b)return null;
  const box=el('div',undefined,'ux-blocker ux-'+b.kind);
  const line=(k,v)=>{if(!v)return;const p=el('p');p.append(el('strong',k+': '),v);box.append(p)};
  line('Why',b.why+(b.age?' ('+b.age+')':''));line('Who can resolve it',b.who);line('Next step',b.action);line('If this device goes offline',b.offline);
  return box;
}
