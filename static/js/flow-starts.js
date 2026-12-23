/* A flow that starts by itself (hub 1.242.0; hubstore/flow_starts.py, docs/recipes.md): the part of the flow editor (static/js/board.js
   recipeFlowOpen) that turns it on, shows when it runs next and what it decided lately, and tries the settings over the past without starting
   anything. The schedule boxes are the ones a routine has (static/js/routines.js). Off until you press Turn on. Every top-level name starts
   with flowStart. Nothing here uses innerHTML. */
const FLOW_START_STATES={started:['started','success'],running:['starting','info'],failed:['could not start','danger'],unknown:['not known','warn'],skipped:['left out','neutral'],ignored:['own work','neutral'],nomatch:['no match','neutral']};
const FLOW_START_RUN={running:'the run is going',done:'the run ended well',failed:'the run needs you',stopped:'the run was stopped'};
function flowStartHow(h){return h==='schedule'?'planned time':h==='save'?'a save':'an event rule'}
function flowStartTime(t){return typeof timeEl==='function'?timeEl(t):el('span',String(t))}
/* The schedule boxes, filled from a plan ({kind, minutes, days, at}); get() gives the text the hub takes, as routines.js writes it. */
function flowStartPlan(plan){
  const kind=el('select'),every=el('input'),unit=el('select'),at=el('input'),dayBox=el('span',undefined,'routine-days flow-start-days'),opt=(s,v,t)=>{const o=el('option',t);o.value=v;s.append(o)};
  opt(kind,'','Not on a schedule');opt(kind,'every','Every so often');opt(kind,'at','At a time of day');kind.value=plan.kind||'';
  const m=plan.minutes||1440,u=m%1440===0?['d',m/1440]:m%60===0?['h',m/60]:['m',m];
  every.type='number';every.min=1;every.max=10080;every.value=u[1];opt(unit,'m','minutes');opt(unit,'h','hours');opt(unit,'d','days');unit.value=u[0];at.type='time';at.value=plan.at||'02:00';
  const names=typeof weekOrder==='function'?weekOrder().map(n=>ROUTINE_DAYS[n]):ROUTINE_DAYS,on=plan.days&&plan.days.length?plan.days:ROUTINE_SETS.daily;
  const boxes=ROUTINE_DAYS.map(([v])=>{const i=el('input');i.type='checkbox';i.value=v;i.checked=on.includes(v);return i});
  for(const [v,t] of names){const l=el('label');l.append(boxes[ROUTINE_DAYS.findIndex(d=>d[0]===v)],' '+t);dayBox.append(l)}
  const everyL=el('span',undefined,'field-pair'),atL=el('span',undefined,'field-pair');everyL.append(routineField('Every',every),routineField('Unit',unit));atL.append(routineField('Time ('+(Intl.DateTimeFormat().resolvedOptions().timeZone||'this browser')+')',at));
  const show=()=>{everyL.hidden=kind.value!=='every';atL.hidden=dayBox.hidden=kind.value!=='at'};kind.onchange=show;show();
  return {nodes:[routineField('On a schedule',kind),everyL,atL,dayBox],kind,get:()=>routineSchedule(kind.value,every,unit,at,boxes)};
}
function flowStartLine(x){
  const [w,k]=FLOW_START_STATES[x.state]||[x.state,'neutral'],p=el('p',undefined,'small-note flow-start-line');
  p.append(pill(w,k),' ',flowStartTime(x.at),' · '+flowStartHow(x.how)+(x.times>1?` · ${x.times} times`:'')+(x.detail?' · '+x.detail:'')+(x.run_state?' · '+(FLOW_START_RUN[x.run_state]||x.run_state):''));
  return p;
}
function flowStartTried(g){
  const box=el('div',undefined,'note flow-start-tried'),when=t=>typeof fmtDateTime==='function'?fmtDateTime(t):new Date(t*1000).toLocaleString();box.setAttribute('role','status');
  box.append(el('strong',g.starts?`It would have started ${g.starts===1?'once':g.starts+' times'} in the last ${g.days} days`:`It would not have started in the last ${g.days} days`));
  box.append(el('p',(g.cut?`Looked at the newest saves only, back to ${when(g.looked_from)}. `:g.held_from&&g.held_from>g.looked_from?`The oldest save the hub still has is of ${when(g.held_from)}. `:'')+
    'Pauses, windows and how long a run took back then are not known, so they are not counted. '+g.does+'. Nothing was started.','muted small-note'));
  const list=el('div',undefined,'flow-start-rows');
  for(const x of g.rows.slice(0,30)){const p=el('p',undefined,'small-note');p.append(pill(x.state==='start'?'would start':(FLOW_START_STATES[x.state]||[x.state])[0],x.state==='start'?'success':'neutral'),' ',when(x.at)+' · '+x.what+(x.why?' · '+x.why:''));list.append(p)}
  if(g.rows.length>30||g.more)list.append(el('p',`${g.rows.length+g.more-30} more before that.`,'muted small-note'));
  box.append(list);
  if(g.next.length)box.append(el('p','Next planned times: '+g.next.map(when).join(', ')+'.','small-note'));
  return box;
}
/* r: the routine ({id, name}); saved(): whether the editor's steps are saved. Returns the section; it fills itself and stays closed until asked. */
function flowStartsPart(r,saved){
  const box=el('details',undefined,'flow-starts'),sum=el('summary','Start by itself'),body=el('div');box.append(sum,body);let seq=0,drawn=null;
  const load=async(keep)=>{
    const mine=++seq,g=await api('flow_starts_get',{id:r.id}).catch(()=>null);if(mine!==seq)return;
    if(!g){box.hidden=true;return}   // an older hub has none
    sum.textContent=g.on?'Starts by itself: '+[g.when.toLowerCase(),g.on_save?'after a save':''].filter(Boolean).join(', and '):g.off_why?'Start by itself: off, see why':'Start by itself: off';
    if(!keep||!drawn)drawn=form(g);
    body.replaceChildren(state(g),drawn,rules(g),log(g));
  };
  const state=g=>{
    const p=el('div');p.setAttribute('role','status');
    if(g.off_why)p.append(el('p',g.off_why+'.','warn-text small-note'));
    if(!g.on){p.append(el('p','Now it runs only when you press Run it now, or when an event rule starts it. Turn this on and it also starts at a time you pick, or after a save. Approvals, the step limit, the project\'s policy, pause and budgets hold as for a run by hand.','muted small-note'));return p}
    const line=el('p',undefined,'small-note');
    if(g.next_run)line.append('Next: ',flowStartTime(g.next_run),'. ');
    if(g.waiting)line.append(`Revision ${g.waiting.revision} was saved: it starts once the project is quiet, about `,flowStartTime(g.waiting.at),'. ');
    line.append(`Started ${g.started_today} of at most ${g.max_day} times in 24 hours.`);p.append(line);
    if(g.held)p.append(el('p','It would not start now: '+g.held+'.','warn-text small-note'));
    if(g.note)p.append(el('p',g.note+'.','muted small-note'));
    return p;
  };
  const form=g=>{
    const f=el('form',undefined,'flow-start-form'),plan=flowStartPlan(g.plan),check=(t,on)=>{const l=el('label'),i=el('input');i.type='checkbox';i.checked=on;l.append(i,' '+t);return [l,i]},num=(v,[lo,hi])=>{const i=el('input');i.type='number';i.min=lo;i.max=hi;i.value=v;return i};
    const [saveL,save]=check('After a save to its project, once nobody saved for a while',g.on_save),[newL,fresh]=check('Leave a planned time out when nothing new was saved since the last run',g.only_new);
    const paths=el('input');paths.value=g.paths.join(', ');paths.maxLength=2000;paths.placeholder='any file (or src/*, *.md)';const quiet=num(g.quiet,g.limits.quiet),cap=num(g.max_day,g.limits.max_day),back=el('select');
    for(const n of [7,14,30,60]){const o=el('option',`the last ${n} days`);o.value=n;back.append(o)}back.value='14';
    const more=el('span',undefined,'field-pair'),lim=el('span',undefined,'field-pair');more.append(routineField('Only when these change',paths),routineField('Quiet minutes',quiet));lim.append(routineField('Most starts in 24 hours',cap));
    const sync=()=>{more.hidden=!save.checked;newL.hidden=!plan.kind.value},was=plan.kind.onchange;save.onchange=sync;plan.kind.onchange=()=>{was();sync()};sync();
    const get=()=>({schedule:plan.get(),tz:Intl.DateTimeFormat().resolvedOptions().timeZone||'',utc_offset:-new Date().getTimezoneOffset(),on_save:save.checked,paths:save.checked?paths.value.split(',').map(x=>x.trim()).filter(Boolean):[],quiet:Number(quiet.value),max_day:Number(cap.value),only_new:!!plan.kind.value&&fresh.checked});
    const tried=el('div'),go=el('button',g.on?'Save':'Turn on','sm primary'),acts=el('div',undefined,'actions start'),btn=(t,c,fn)=>{const b=el('button',t,c);b.type='button';b.onclick=busyHandler(b,fn);return b};go.type='submit';
    const put=async on=>{
      if(on&&saved&&!saved())throw Error('Save the flow first: it starts with the saved steps.');
      const v=await api('flow_starts_set',{id:r.id,on,...get()});drawn=null;await load();notice(on?'On. '+(v.next_run?'It starts next '+(typeof fmtDateTime==='function'?fmtDateTime(v.next_run):'')+'.':'It looks at saves from now on.'):'Off: it no longer starts at a time or after a save.')};
    f.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return submit()};const submit=busyHandler(go,()=>put(true));
    acts.append(go);if(g.on)acts.append(btn('Turn off','sm',()=>put(false)));
    acts.append(btn('Try it over','sm ghost',async()=>{tried.replaceChildren(flowStartTried(await api('flow_starts_try',{id:r.id,...get(),days:Number(back.value)})))}),back);back.setAttribute('aria-label','How far back to try it');
    f.append(...plan.nodes,newL,saveL,more,lim,el('p','One run at a time. A save that a flow or an event rule made never starts one, and a time missed while the hub was off starts one run when it is back.','muted small-note'),acts,tried);
    return f;
  };
  const rules=g=>{
    const d=el('div');if(!g.rules.length)return d;
    d.append(el('h4','Event rules that start it'),...g.rules.map(x=>el('p',x.sentence+(x.on?'.':' (off).'),'small-note')));return d;
  };
  const log=g=>{
    const d=el('div');if(!g.log.length)return d;
    const all=el('button','Show more','link-button');all.type='button';all.onclick=busyHandler(all,async()=>{const rows=await api('flow_starts_log',{id:r.id,limit:200});d.replaceChildren(el('h4','What it decided'),...rows.map(flowStartLine))});
    d.append(el('h4','What it decided lately'),...g.log.map(flowStartLine));if(g.log.length>=10)d.append(all);return d;
  };
  box.reload=()=>load(true);load();return box;
}
