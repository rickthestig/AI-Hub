// ---- hub 1.122.0: watch and steer a running board task (hubstore/board_live.py; client aihub-1.60.0, aihubclient/task_live.py) ----
// In the task's pop-up while its work is out on a computer: what the agent prints, live, and the controls to nudge it with a note, pause it,
// let it go on, or take it over. Watching needs read access to the task; steering is the hub owner's (the hub refuses anyone else).
const BOARD_LIVE_STATES={running:['Running','success'],paused:['Paused','warn'],ended:['Ended','neutral']};
const BOARD_STEER_WORDS={nudge:'Note',pause:'Pause',resume:'Go on',takeover:'Take over',wrap:'Move to review'};
let boardLiveTimer=null;

function boardLivePart(t){
  const box=el('div',undefined,'board-live'),state=el('p',undefined,'muted small-note'),out=el('pre','','board-live-out');
  const none=el('p','','muted board-live-none');out.hidden=none.hidden=true;   // 1.323.0: an empty box says why it is empty
  out.setAttribute('aria-live','off');out.tabIndex=0;
  const controls=el('div',undefined,'board-live-controls'),history=el('ol',undefined,'board-events board-live-steers');
  const note=bArea('','A note for the agent: what to change or check. It stops, reads this, and carries on.',4000);note.rows=3;
  const pause=bButton('Pause the agent','sm',()=>steer('pause')),resume=bButton('Let it go on','sm',()=>steer('resume'));
  const send=bButton('Send the note','sm',async()=>{if(!note.value.trim())return notice('Write a note for the agent first.',true);await steer('nudge',note.value.trim());note.value=''});
  const take=bButton('Take over','sm danger',async()=>{
    if(!await askYesNo({title:'Take this task over?',text:'The agent stops now and its folder stays on that computer. The task moves to Needs you, and its note says how to carry on by hand there (aihub.py task takeover).',yes:'Take over',danger:true}))return;   // hub 1.226.0: the portal's own question
    await steer('takeover')});
  const row=el('div',undefined,'actions');row.append(send,pause,resume,take);
  controls.append(note,row);
  box.append(state,out,none,controls,el('h4','Steers'),history);
  let have=0,stopped=false,seen=false,half='';
  async function steer(kind,text){
    await api('board_steer',{task:t.id,kind,text:text||''});
    notice({nudge:'Note sent. The agent gets it in a few seconds.',pause:'Pausing the agent.',resume:'The agent goes on.',takeover:'Stopping the agent. The task moves to Needs you.'}[kind]);
    await poll();
  }
  function show(v){
    const [word,tone]=BOARD_LIVE_STATES[v.state]||['Waiting for output','neutral'];
    state.replaceChildren(pill(word,tone),' '+(v.steerable?'You see what the agent prints, a few seconds behind. Secrets the hub knows are taken out.':v.why||''));
    const wasEnd=out.scrollTop+out.clientHeight>=out.scrollHeight-8;
    if(v.cut)half='';
    let text=half+(v.text||'');const part=/\x1b(?:\[[0-?]*[ -\/]*|\][^\x07\x1b]{0,200})?$/.exec(text);   // 1.323.0: a colour code cut in two between two looks waits for its other half
    half=part?part[0]:'';if(part)text=text.slice(0,part.index);if(typeof termPlain==='function')text=termPlain(text);
    if(v.cut){out.textContent='[earlier output not kept]\n'+text}else if(text){out.textContent+=text}
    out.hidden=!out.textContent.trim();none.hidden=!out.hidden;none.textContent=v.state==='ended'?'It printed nothing.':'Nothing printed yet. Some agents only print when they finish.';
    if(out.textContent.length>400000)out.textContent=out.textContent.slice(-300000);
    if(wasEnd)out.scrollTop=out.scrollHeight;
    have=v.total;
    controls.hidden=!v.steerable;
    pause.hidden=v.state==='paused';resume.hidden=v.state!=='paused';
    history.replaceChildren();
    for(const s of v.steers||[]){
      const li=el('li');li.append(timeEl(s.at),' '+(s.by||'Someone')+': '+(s.kind==='wrap'&&s.text==='price'?'Stop at its price':s.text==='circle'&&['pause','wrap'].includes(s.kind)?(s.kind==='pause'?'Pause':'Stop')+', because it goes in circles':(BOARD_STEER_WORDS[s.kind]||s.kind)+(s.text?' "'+s.text+'"':''))+' ('+(s.state==='waiting'?'waiting for the computer':s.state==='sent'?'with the computer':s.state)+(s.result?': '+s.result:'')+')');
      history.append(li);
    }
    history.previousSibling.hidden=!(v.steers||[]).length;
  }
  async function poll(){
    if(stopped)return;
    const d=$('board-task-dialog');
    if(!d||!d.open||!box.isConnected){if(seen)stopped=true;return}   // the pop-up is not shown yet, or was closed
    seen=true;
    try{const v=await api('board_live_get',{task:t.id,after:have});show(v);if(!v.handoff&&v.state==='ended')stopped=true}
    catch(e){state.replaceChildren(el('span','Could not load the live view: '+(e.message||e),'muted'))}
  }
  clearInterval(boardLiveTimer);
  boardLiveTimer=setInterval(()=>{if(stopped){clearInterval(boardLiveTimer);return}poll()},2000);
  setTimeout(poll,0);   // once the pop-up shows this part
  return [el('h3','Watch and steer'),box];
}
